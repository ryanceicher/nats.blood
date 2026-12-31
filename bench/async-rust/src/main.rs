//! The production Rust client baseline. Keep native/control.rs separate:
//! that minimal protocol loop intentionally bypasses async-nats.
mod jetstream;
mod parallel;
mod stores;
mod traffic;

use async_nats::Client;
use futures_util::StreamExt;
use std::{env, error::Error, time::Instant};
use tokio::runtime::Builder;

type Result<T> = std::result::Result<T, Box<dyn Error + Send + Sync>>;
const TOPIC: &str = "bench.loop";
const MIB: usize = 1_048_576;

#[derive(Clone, Copy)]
struct Work {
    count: usize,
    size: usize,
    batch: usize,
}

impl Work {
    fn parse(args: &[String], js: bool) -> Result<Self> {
        let [count, size, batch] = args else {
            return Err("expected count, size, batch".into());
        };
        let work = Self {
            count: count.parse()?,
            size: size.parse()?,
            batch: batch.parse()?,
        };
        let Self { count, size, batch } = work;
        if !(1..=100_000_000).contains(&count)
            || !(8..=MIB).contains(&size)
            || !(1..=4096).contains(&batch)
            || size * batch > MIB
            || (js && (count > 1_000_000 || count * size > 128 * MIB))
        {
            return Err("invalid workload".into());
        }
        Ok(work)
    }

    fn samples(self) -> Vec<u64> {
        Vec::with_capacity(if self.batch == 1 { self.count } else { 0 })
    }

    fn report(self, elapsed: u128, mut samples: Vec<u64>) {
        let (p50, p99) = if self.batch == 1 || !samples.is_empty() {
            assert_eq!(samples.len(), self.count);
            samples.sort_unstable();
            (
                samples[(self.count - 1) / 2],
                samples[(self.count * 99 - 1) / 100],
            )
        } else {
            (0, 0)
        };
        println!("{} {elapsed} {p50} {p99}", self.count);
    }
}

fn prepare(data: &mut [u8], seq: usize) {
    data[..8].copy_from_slice(&(seq as u64).to_le_bytes());
}

async fn core(client: &Client, work: Work, rpc: bool) -> Result<()> {
    if rpc && work.batch != 1 {
        return Err("RPC requires batch 1".into());
    }
    let mut sub = if rpc {
        None
    } else {
        Some(client.subscribe(TOPIC).await?)
    };
    client.flush().await?;
    let Work { count, size, batch } = work;
    let mut data = vec![b'x'; size];
    let mut exchange = async |first: usize, n: usize| -> Result<()> {
        let Some(sub) = &mut sub else {
            prepare(&mut data, first);
            let reply = client.request("bench.echo", data.clone().into()).await?;
            if reply.payload[..] != data[..] {
                return Err("request response mismatch".into());
            }
            return Ok(());
        };
        for i in first..first + n {
            prepare(&mut data, i);
            // async-nats takes ownership. A queued message must remain
            // immutable when we update the next sequence number.
            client.publish(TOPIC, data.clone().into()).await?;
        }
        for i in first..first + n {
            let msg = sub.next().await.ok_or("short delivery")?;
            prepare(&mut data, i);
            if msg.subject.as_str() != TOPIC || msg.payload[..] != data[..] {
                return Err(format!("invalid delivery {i}").into());
            }
        }
        Ok(())
    };
    for i in 0..=(1024.min(MIB / size) / batch) {
        exchange(count + i * batch, batch).await?;
    }
    let mut samples = work.samples();
    let start = Instant::now();
    for done in (0..count).step_by(batch) {
        let before = (batch == 1).then(Instant::now);
        exchange(done, batch.min(count - done)).await?;
        if let Some(t) = before {
            samples.push(t.elapsed().as_nanos() as u64);
        }
    }
    work.report(start.elapsed().as_nanos(), samples);
    Ok(())
}

fn storage() -> async_nats::jetstream::stream::StorageType {
    use async_nats::jetstream::stream::StorageType;
    match env::var("BENCH_STORAGE").as_deref() {
        Ok("file") => StorageType::File,
        _ => StorageType::Memory,
    }
}

async fn run() -> Result<()> {
    let args = env::args().skip(1).collect::<Vec<_>>();
    let mut options = async_nats::ConnectOptions::new();
    if let Some(ca) = env::var_os("NATS_CA_FILE") {
        options = options.require_tls(true).add_root_certificates(ca.into());
    }
    let client = options
        .connect(format!("nats://{}", env::var("NATS_ADDR")?))
        .await?;
    match args.as_slice() {
        [cmd, rest @ ..] if cmd == "bench" || cmd == "rpcbench" => {
            core(&client, Work::parse(rest, false)?, cmd == "rpcbench").await?
        }
        [cmd, rest @ ..] if cmd == "rpc-parallel" => {
            parallel::run(&client, Work::parse(rest, false)?).await?
        }
        [cmd, mode, rest @ ..] if cmd == "traffic" => {
            traffic::run(&client, Work::parse(rest, false)?, mode).await?
        }
        [cmd, mode, rest @ ..] if cmd == "jsbench" => {
            jetstream::run(&client, Work::parse(rest, true)?, mode).await?
        }
        _ => return Err("unrecognized benchmark command".into()),
    }
    Ok(())
}

fn main() -> Result<()> {
    // Expose a separate runtime option for testing scheduler sensitivity.
    let workers: usize = env::var("BENCH_TOKIO_WORKERS")
        .unwrap_or_else(|_| "0".into())
        .parse()?;
    let mut runtime = if workers == 0 {
        Builder::new_current_thread()
    } else {
        let mut pool = Builder::new_multi_thread();
        pool.worker_threads(workers);
        pool
    };
    runtime.enable_all().build()?.block_on(run())
}

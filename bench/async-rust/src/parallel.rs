use super::{Client, MIB, Result, Work, prepare};
use std::time::Instant;
use tokio::{
    sync::{mpsc, watch},
    task::JoinSet,
};

async fn request(client: &Client, data: &mut [u8], seq: usize) -> Result<()> {
    prepare(data, seq);
    let reply = client.request("bench.echo", data.to_vec().into()).await?;
    if reply.payload[..] != *data {
        return Err("request response mismatch".into());
    }
    Ok(())
}

pub(super) async fn run(client: &Client, work: Work) -> Result<()> {
    let Work {
        count,
        size,
        batch: workers,
    } = work;
    if workers > 128 || count < workers || count > 10_000_000 {
        return Err("invalid parallel workload".into());
    }
    let warmup = workers.max(1024.min(MIB / size) + 1);
    let (ready, mut arrivals) = mpsc::channel(workers);
    let (start, signal) = watch::channel(false);
    let mut tasks = JoinSet::new();
    client.flush().await?;
    for id in 0..workers {
        let ready = ready.clone();
        let mut signal = signal.clone();
        let client = client.clone();
        tasks.spawn(async move {
            let mut data = vec![b'x'; size];
            let mut samples = Vec::with_capacity(count / workers + 1);
            for i in (id..warmup).step_by(workers) {
                request(&client, &mut data, count + i).await?;
            }
            ready.send(()).await?;
            drop(ready);
            signal.changed().await?;
            for i in (id..count).step_by(workers) {
                let before = Instant::now();
                request(&client, &mut data, i).await?;
                samples.push(before.elapsed().as_nanos() as u64);
            }
            Result::Ok((Instant::now(), samples))
        });
    }
    drop(ready);
    for _ in 0..workers {
        arrivals
            .recv()
            .await
            .ok_or("parallel worker failed during warmup")?;
    }
    let start_time = Instant::now();
    start.send(true)?;
    let mut elapsed = 0;
    let mut samples = Vec::with_capacity(count);
    while let Some(outcome) = tasks.join_next().await {
        let (end, mut values) = outcome??;
        elapsed = elapsed.max(end.duration_since(start_time).as_nanos());
        samples.append(&mut values);
    }
    assert_eq!(samples.len(), count);
    work.report(elapsed, samples);
    Ok(())
}

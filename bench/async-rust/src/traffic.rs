//! Extended Core workloads. Keep the timed work aligned with cli/bench/traffic.blood.
use super::{Client, Instant, MIB, Result, TOPIC, Work, prepare};
use async_nats::{HeaderMap, Subject};
use bytes::Bytes;
use futures_util::{StreamExt, future::try_join_all};

// Mirror the 257-step variable length sequence in cli/bench/traffic.blood.
fn varying_size(maximum: usize, seq: usize) -> usize {
    8 + ((seq % 257) * 73 % 257) * (maximum - 8) / 256
}

pub(super) async fn run(client: &Client, work: Work, mode: &str) -> Result<()> {
    let Work { count, size, batch } = work;
    match mode {
        "topics" | "headers" | "immutable" | "varying" | "publisher" | "subscriber" => (),
        "fanout" if batch * size <= MIB / 4 => (),
        "pipeline" if batch <= 1024 => (),
        _ => return Err("invalid traffic workload".into()),
    }
    let mut data = vec![b'x'; size];
    let mut subs = Vec::new();
    let mut headers = None;
    let mut ring = Vec::new();
    let varying = mode == "varying";
    let topics: Vec<Subject> = if mode == "topics" {
        (0..256)
            .map(|i| format!("bench.topic.{i}").into())
            .collect()
    } else {
        vec![TOPIC.into()]
    };
    if mode != "pipeline" {
        let filter = match mode {
            "topics" => "bench.topic.*",
            "publisher" => "bench.flow.control",
            "subscriber" => "bench.flow.data",
            _ => TOPIC,
        };
        for _ in 0..if mode == "fanout" { 4 } else { 1 } {
            subs.push(client.subscribe(filter).await?);
        }
    }
    if mode == "headers" {
        let mut fields = HeaderMap::new();
        fields.insert("X-Trace", "0123456789abcdef0123456789abcdef");
        fields.append("X-Tag", "alpha");
        fields.append("X-Tag", "beta");
        headers = Some(fields);
    }
    if mode == "immutable" {
        for i in 0..256.min(4 * MIB / size) {
            prepare(&mut data, i);
            ring.push(Bytes::copy_from_slice(&data));
        }
    }
    client.flush().await?;
    let mut exchange = async |first: usize, n: usize| -> Result<()> {
        if matches!(mode, "publisher" | "subscriber") {
            return transfer(client, &mut subs[0], mode, &mut data, first, n).await;
        }
        if subs.is_empty() {
            let requests = (first..first + n).map(|i| {
                prepare(&mut data, i);
                client.request("bench.echo", data.clone().into())
            });
            for (i, reply) in try_join_all(requests).await?.into_iter().enumerate() {
                prepare(&mut data, first + i);
                if reply.payload[..] != data[..] {
                    return Err("incorrect pipelined reply".into());
                }
            }
            return Ok(());
        }
        for i in first..first + n {
            let subject = topics[i % topics.len()].clone();
            let payload = if ring.is_empty() {
                prepare(&mut data, i);
                if varying {
                    Bytes::copy_from_slice(&data[..varying_size(size, i)])
                } else {
                    data.clone().into()
                }
            } else {
                ring[i % ring.len()].clone()
            };
            if let Some(fields) = &headers {
                client
                    .publish_with_headers(subject, fields.clone(), payload)
                    .await?;
            } else {
                client.publish(subject, payload).await?;
            }
        }
        for i in first..first + n {
            for sub in &mut subs {
                let m = sub.next().await.ok_or("short delivery")?;
                let expected = if ring.is_empty() {
                    prepare(&mut data, i);
                    let n = if varying { varying_size(size, i) } else { size };
                    &data[..n]
                } else {
                    &ring[i % ring.len()][..]
                };
                if m.subject != topics[i % topics.len()]
                    || m.headers != headers
                    || m.payload[..] != *expected
                {
                    return Err(format!("incorrect traffic delivery {i}").into());
                }
            }
        }
        Ok(())
    };
    let warm = 1024.min(MIB / size) + 1;
    for i in (0..warm).step_by(batch) {
        exchange(count + i, batch.min(warm - i)).await?;
    }
    let mut samples = work.samples();
    let start = Instant::now();
    for i in (0..count).step_by(batch) {
        let before = (batch == 1).then(Instant::now);
        exchange(i, batch.min(count - i)).await?;
        if let Some(t) = before {
            samples.push(t.elapsed().as_nanos() as u64);
        }
    }
    work.report(start.elapsed().as_nanos(), samples);
    Ok(())
}

async fn transfer(
    client: &Client,
    sub: &mut async_nats::Subscriber,
    mode: &str,
    data: &mut [u8],
    first: usize,
    n: usize,
) -> Result<()> {
    const PAYLOAD: &str = "bench.flow.data";
    const CONTROL: &str = "bench.flow.control";
    if mode == "publisher" {
        for i in first..first + n {
            prepare(data, i);
            client
                .publish(PAYLOAD, Bytes::copy_from_slice(data))
                .await?;
        }
        let receipt = sub.next().await.ok_or("missing group receipt")?;
        if receipt.subject.as_str() != CONTROL || receipt.payload[..] != data[..8] {
            return Err("incorrect group receipt".into());
        }
    } else {
        prepare(data, first);
        client
            .publish(CONTROL, Bytes::copy_from_slice(&data[..8]))
            .await?;
        for i in first..first + n {
            let m = sub.next().await.ok_or("short transfer")?;
            prepare(data, i);
            if m.subject.as_str() != PAYLOAD || m.payload[..] != *data {
                return Err(format!("invalid transfer at {i}").into());
            }
        }
    }
    Ok(())
}

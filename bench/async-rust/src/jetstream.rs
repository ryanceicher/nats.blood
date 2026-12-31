use super::{Client, Instant, MIB, Result, Work, prepare};
use async_nats::{
    Subject,
    jetstream::{self, consumer, context::PublishAckFuture, stream},
};
use futures_util::StreamExt;
use std::time::Duration;

struct Bench {
    js: jetstream::Context,
    reader: Option<consumer::PullConsumer>,
    subject: Subject,
    data: Vec<u8>,
    acks: Vec<PublishAckFuture>,
}

impl Bench {
    async fn write(&mut self, first: usize, n: usize) -> Result<()> {
        for i in first..first + n {
            prepare(&mut self.data, i);
            self.acks.push(
                self.js
                    .publish(self.subject.clone(), self.data.clone().into())
                    .await?,
            );
        }
        for (i, future) in self.acks.drain(..).enumerate() {
            let ack = future.await?;
            if ack.sequence != (first + i) as u64 || ack.duplicate {
                return Err("publication ack mismatch".into());
            }
        }
        Ok(())
    }

    async fn exchange(&mut self, mode: &str, first: usize, n: usize) -> Result<()> {
        if mode != "pull" {
            self.write(first, n).await?;
        }
        if let Some(reader) = &self.reader {
            let mut batch = reader
                .batch()
                .max_messages(n)
                .expires(Duration::from_secs(5))
                .messages()
                .await?;
            for seq in first..first + n {
                let msg = batch.next().await.ok_or("short JetStream fetch")??;
                prepare(&mut self.data, seq);
                if msg.subject != self.subject || msg.payload[..] != self.data[..] {
                    return Err(format!("invalid delivery {seq}").into());
                }
                msg.ack().await?;
            }
        }
        Ok(())
    }
}

pub(super) async fn run(client: &Client, work: Work, mode: &str) -> Result<()> {
    let Work { count, size, batch } = work;
    let js = jetstream::new(client.clone());
    let name = format!("BENCH_{}", client.new_inbox().trim_start_matches("_INBOX."));
    if !matches!(mode, "pub" | "pull" | "round") {
        return super::stores::run(&js, name, work, mode).await;
    }
    let subject = format!("bench.{name}");
    let replicas = if std::env::var("BENCH_REPLICAS").as_deref() == Ok("3") {
        3
    } else {
        1
    };
    let mut stream = js
        .create_stream(stream::Config {
            name: name.clone(),
            subjects: vec![subject.clone()],
            storage: crate::storage(),
            num_replicas: replicas,
            ..Default::default()
        })
        .await?;
    let reader = if mode == "pub" {
        None
    } else {
        Some(
            stream
                .create_consumer(consumer::pull::Config {
                    durable_name: Some("reader".to_owned()),
                    max_ack_pending: 8192,
                    ack_policy: consumer::AckPolicy::Explicit,
                    ..Default::default()
                })
                .await?,
        )
    };
    let mut b = Bench {
        js,
        subject: subject.into(),
        reader,
        data: vec![b'x'; size],
        acks: Vec::with_capacity(batch),
    };
    let warm = (512.min(MIB / size) / batch + 1) * batch;
    if mode == "pull" {
        for sent in (0..warm + count).step_by(batch) {
            b.write(sent + 1, batch.min(warm + count - sent)).await?;
        }
    }
    for i in (0..warm).step_by(batch) {
        b.exchange(mode, i + 1, batch).await?;
    }
    client.flush().await?;
    let mut samples = work.samples();
    let start = Instant::now();
    for done in (0..count).step_by(batch) {
        let before = (batch == 1).then(Instant::now);
        b.exchange(mode, warm + done + 1, batch.min(count - done))
            .await?;
        if let Some(t) = before {
            samples.push(t.elapsed().as_nanos() as u64);
        }
    }
    client.flush().await?;
    let elapsed = start.elapsed().as_nanos();
    let expected = (count + warm) as u64;
    let info = stream.info().await?;
    if replicas == 3 {
        let cluster = info.cluster.as_ref().ok_or("missing stream cluster")?;
        if info.config.num_replicas != 3 || cluster.replicas.len() != 2 {
            return Err("wrong replica count".into());
        }
        print!("{} ", cluster.leader.as_deref().ok_or("no leader")?);
    }
    let state = &info.state;
    if state.messages != expected || state.last_sequence != expected {
        return Err("stream count mismatch".into());
    }
    if let Some(reader) = &mut b.reader {
        verify_consumer(reader, expected).await?;
    }
    b.js.delete_stream(name).await?;
    work.report(elapsed, samples);
    Ok(())
}

// A server flush can precede processing of the last consumer ACK.
async fn verify_consumer(reader: &mut consumer::PullConsumer, expected: u64) -> Result<()> {
    let start = Instant::now();
    loop {
        let ci = reader.info().await?;
        if ci.num_pending != 0
            || ci.num_redelivered != 0
            || ci.delivered.stream_sequence != expected
            || ci.delivered.consumer_sequence != expected
        {
            return Err(format!("consumer delivery mismatch for {expected} messages").into());
        }
        let stream = ci.ack_floor.stream_sequence;
        let consumer = ci.ack_floor.consumer_sequence;
        let pending = ci.num_ack_pending;
        if pending == 0 && stream == expected && consumer == expected {
            return Ok(());
        }
        if stream > expected || consumer > expected || start.elapsed() >= Duration::from_secs(1) {
            return Err(format!(
                "consumer acknowledgment mismatch: expected {expected}, stream {stream}, consumer {consumer}, pending {pending}"
            ).into());
        }
        tokio::time::sleep(Duration::from_millis(2)).await;
    }
}

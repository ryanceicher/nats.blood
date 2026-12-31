use super::{Instant, Result, Work, prepare};
use async_nats::jetstream::{Context, kv, object_store};
use tokio::io::AsyncReadExt;

async fn verify_kv(store: &kv::Store, data: &[u8], rev: u64) -> Result<()> {
    let entry = store.entry("key").await?.ok_or("missing key")?;
    if entry.revision != rev || entry.value[..] != data[..] {
        return Err("KV revision or payload mismatch".into());
    }
    Ok(())
}

async fn verify_object(store: &object_store::ObjectStore, data: &[u8]) -> Result<()> {
    let mut object = store.get("blob").await?;
    let mut downloaded = Vec::with_capacity(data.len());
    object.read_to_end(&mut downloaded).await?;
    if downloaded != data {
        return Err("object payload mismatch".into());
    }
    Ok(())
}

pub(super) async fn run(js: &Context, bucket: String, work: Work, mode: &str) -> Result<()> {
    if work.batch != 1 {
        return Err("store benchmarks require batch size one".into());
    }
    let mut data = vec![b'x'; work.size];
    prepare(&mut data, 0);
    let mut samples = work.samples();
    match mode {
        "kv-get" | "kv-put" | "kv-cas" => {
            let store = js
                .create_key_value(kv::Config {
                    bucket: bucket.clone(),
                    storage: crate::storage(),
                    ..Default::default()
                })
                .await?;
            let mut rev = store.put("key", data.clone().into()).await?;
            if rev != 1 {
                return Err("expected an empty bucket".into());
            }
            let mut start = Instant::now();
            for i in 1..=64 + work.count {
                if i == 65 {
                    start = Instant::now();
                }
                let before = Instant::now();
                if mode == "kv-get" {
                    verify_kv(&store, &data, rev).await?;
                } else {
                    prepare(&mut data, i);
                    let next = if mode == "kv-cas" {
                        store.update("key", data.clone().into(), rev).await?
                    } else {
                        store.put("key", data.clone().into()).await?
                    };
                    if next != rev + 1 {
                        return Err("KV revision mismatch".into());
                    }
                    rev = next;
                }
                if i > 64 {
                    samples.push(before.elapsed().as_nanos() as u64);
                }
            }
            let elapsed = start.elapsed().as_nanos();
            verify_kv(&store, &data, rev).await?;
            js.delete_key_value(&bucket).await?;
            work.report(elapsed, samples);
        }
        "obj-get" | "obj-put" => {
            let store = js
                .create_object_store(object_store::Config {
                    bucket: bucket.clone(),
                    storage: crate::storage(),
                    ..Default::default()
                })
                .await?;
            store.put("blob", &mut data.as_slice()).await?;
            let mut start = Instant::now();
            for i in 1..=3 + work.count {
                if i == 4 {
                    start = Instant::now();
                }
                let before = Instant::now();
                if mode == "obj-get" {
                    verify_object(&store, &data).await?;
                } else {
                    prepare(&mut data, i);
                    let info = store.put("blob", &mut data.as_slice()).await?;
                    if info.size != work.size || info.chunks != work.size.div_ceil(131072) {
                        return Err("object size mismatch".into());
                    }
                }
                if i > 3 {
                    samples.push(before.elapsed().as_nanos() as u64);
                }
            }
            let elapsed = start.elapsed().as_nanos();
            verify_object(&store, &data).await?;
            js.delete_object_store(&bucket).await?;
            work.report(elapsed, samples);
        }
        _ => return Err("unknown JetStream workload".into()),
    }
    Ok(())
}

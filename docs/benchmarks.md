# Benchmarking the Blood client

Use the [benchmark tools](../bench) to compare client builds on Linux. The runners start disposable loopback brokers. They require no account or production credentials. The application package in [lib](../lib) has no benchmark dependencies.

Choose a workload similar to your application. A Core round trip, concurrent requests on a shared connection and a confirmed JetStream write measure different things. Keep the raw trials with the build IDs and configuration so you can explain any differences.

## Compare Blood with async-nats

Start with the [checkout prerequisites](README.md#build-from-a-checkout) and Rust with Cargo and edition 2024 support. This comparison uses [async-nats](../bench/async-rust/Cargo.toml), the official Rust client. It also builds a Go peer and NATS Server. To try one small case, run the following from the repository root.

```sh
make rust-compare ARGS="--quick --mode core --size 128 --batch 128 --runs 2 --output dist/core.json"
```

The [runner](../bench/rust_compare.py) prints per-case medians and saves the individual trials. Use a new output path for each experiment. Drop `--quick` for measurements. Select cases with repeated `--mode`, `--size` and `--batch` flags. The default set combines 40 standard and 104 expanded cases across 19 workloads. The separate `--group sustained` runs 17 longer cases.

```sh
make rust-compare RUST_PROFILE=full-lto ARGS="--group standard --runs 6 --output dist/standard.json"
make rust-compare ARGS="--mode parallel --tokio-workers 4 --runs 6 --output dist/parallel.json"
make rust-compare ARGS="--mode pub --tls --storage file --runs 6 --output dist/secure.json"
```

Blood uses `--release --opt 3 --lto full`. The default Rust profile, `stock`, matches Cargo's ordinary release settings. `full-lto` uses full link-time optimization and one code generation unit. `release` enables overflow checks for the four-client suite. All use the same locked dependencies.

Use `--before /path/to/older/nats` for a three-way comparison. Build the same CLI with a different revision of the library and the same compiler and flags to isolate library changes. Six runs put each of three clients in each position twice. Choose disjoint CPU sets with `--client-cpus` and `--server-cpus` if you want fixed placement.

The runner records Git state, hashes of binaries and scripts, versions, workload parameters and completed cases. After an interruption, add `--resume` to the same arguments. The runner verifies the inputs and resumes at the first unfinished case. Use a new output file for a different build.

### Repeat the full Rust comparison

The [matrix](../bench/rust_matrix.py) launches 21,816 timed client processes. Start from a clean Git checkout on a quiet host. Adapt the example CPU numbers to your machine. Supply a separate previous CLI executable and a new output directory.

```sh
make rust-matrix BEFORE=/path/to/prior/nats \
  ARGS="--output dist/rust-runs --client-cpus 0,2 --server-cpus 4,6"
make rust-report
make rust-report ARGS="--check"
```

The main profiles interleave both Blood builds and full-LTO Rust on Tokio's current thread for 12 trials per case. They use TCP with memory streams and TLS with file streams. Six-run controls vary the Rust build, worker count and storage. The storage controls cover the 45 JetStream, KV and Object Store cases.

- To resume without rebuilding, run `python3 bench/rust_matrix.py --resume --before /path/to/prior/nats` with the original output and CPU flags.
- For optional follow-ups, [rust_repeat.py](../bench/rust_repeat.py) rechecks changes above 5% with 24 trials per build. [allocations.py](../bench/allocations.py) measures heap allocations separately. Use their `--help` for arguments and keep the original binaries. The report also accepts the two `--group sustained` profiles as `sustained-tcp.json` and `sustained-tls.json` with the main profile settings.
- `make rust-report` reads all ten completed profiles in `dist/rust-runs/` and writes `comparison.md` and `comparison.html` there. A single `rust-compare` run has its own terminal summary.

## Compare four clients

The four-client suite adds [nats.go](../bench/go.mod) and [nats.c](../bench/native/baseline.c). See the [additional build tools](../dependencies.md#for-contributors), including OpenSSL development headers for nats.c. The [runner](../bench/suite.py) rotates the four clients through all positions and reverses the order every four repetitions.

```sh
make suite-check
make suite ARGS="--mode core --size 128 --runs 8"
make suite ARGS="--mode pub --mode pull --mode round --size 128 --tls --storage file --runs 4 --output dist/js.json"
make replicated ARGS="--quick --runs 1"
```

`make suite-check` exercises small TCP and TLS workloads, the [delayed and dropped ACK test](../bench/test_ack.py), report arithmetic and Rust tooling. `make suite` writes `bench/bin/results-suite.json` by default. The additional `Blood-reuse` and `Rust-wire` programs are Core controls. `make bench` uses the [small plaintext Rust control](../bench/native/control.rs). Use `make rust-compare` to measure async-nats.

For the [full suite](../bench/matrix.py), preview the workload list first. The complete run launches thousands of client and broker processes.

```sh
make matrix ARGS="--dry-run"
make matrix
make report ARGS="--check"
```

The matrix writes JSON, `results.md` and `results.html` under `bench/bin/matrix/`. `make report` rebuilds the reports. Use `--output DIR` for a new experiment, `--only replicated` for one group or `--resume` to check the existing [input hashes](../bench/evidence.py) and continue an interrupted run. Keep the same binaries, CPU sets and optional groups. To replace a damaged group, use `--resume --only GROUP` and then resume the full run.

## Working with reports

Both report generators accept `ARGS="--input DIR"` to select a completed matrix. The Markdown and offline HTML go beside the samples. Use `--output PATH.md` to choose a different location, or `--check` to verify existing files without rewriting them. `make report-check` runs the offline tests with synthetic data.

Benchmark commands and report generators accept output paths under `bench/bin/`, under `dist/` or outside the checkout. For a pull request, summarize the workload, builds, hardware, CPU placement, trial count, medians and variation. Review machine details and paths before sharing raw samples as attachments.

## Workloads

| Mode | What counts as one operation |
| --- | --- |
| `core` | Publish on a subscribed connection, read back and verify the sequence and payload. |
| `topics`, `varying`, `immutable`, `headers` | Exercise [subject rotation, changing payload lengths, reusable buffers or repeated headers](../cli/bench/traffic.blood) with the same boundaries in [Rust](../bench/async-rust/src/traffic.rs). |
| `fanout` | Deliver one publication to four subscriptions and verify all four. |
| `publisher`, `subscriber` | Transfer a message to or from a [separate Go peer](../bench/flow.go). Each group includes a control message. |
| `rpc`, `pipeline`, `parallel` | Verify an echo reply with one outstanding request, a pipeline on one connection or independently scheduled callers on a [shared connection](../cli/bench/parallel.blood). |
| `pub`, `pull`, `round` | Publish and collect a JetStream receipt, fetch and acknowledge a preloaded message, or complete both. Verify counts and the final acknowledgment floor. |
| `kv-put`, `kv-cas`, `kv-get` | Write, conditionally update or read a key. Check revisions and bytes without a competing writer. |
| `obj-put`, `obj-get` | Transfer and verify one [complete object](../cli/bench/stores.blood). Sizes include a short chunk, a partial final chunk and exactly eight chunks. |

## Conditions and interpretation

- **Throughput** counts completed logical operations after warmup. [JetStream timing](../cli/bench/js.blood) includes a final flush. Setup, preload and subsequent broker inspection are outside that timer. A peer or the broker can limit end-to-end throughput.
- **Latency** is sampled for single-operation loops and parallel requests. The tables show medians of trial percentiles. These closed loops wait for completion before issuing more work. Test sustained overload separately.
- **CPU and memory** come from [the client process](../bench/native/measure.c). CPU includes startup, validation, shutdown and any preload. RSS is the peak for the whole process. Neither includes the broker or Go peer.
- **Storage and TLS** vary together in the main profiles. Use the crossed profiles to isolate them. File storage uses the broker's default sync interval. A publish acknowledgment alone cannot establish that each message reached disk.
- **Replication** uses [three local servers](../bench/replicated.py) on one machine and device. Entry nodes rotate. Compare results within each route and account for leadership changes.
- **Client choices** can be measured with `make sharedbench`, `make reusebench` and `make ingest`. The [variants](../bench/variants.py) change handoffs, buffer ownership or acknowledgment behavior. Check that both paths meet your delivery requirements.
- **Retained memory** can be sampled after repeated bursts with `make soak ARGS="--mode shared --transport ws-deflate --rounds 1024"`. Use `--mode backlog --transport tcp --rounds 8 --count 65536` to exercise queue cleanup. See the [driver](../bench/soak.py) and [Blood scenario](../integration/soak.blood).
- **Build changes** can be measured with `make compare BEFORE=/path/to/previous/nats`. Add `ARGS="--mode obj-put --runs 10"` for uploads across the 128 KiB chunk boundary. The [matrix](../bench/matrix.py) accepts `--before` and `--upload-before` to include these comparisons.

Repeat representative cases on your target hardware with a disposable test account. Include realistic network distance, payload sizes, caller counts and failure conditions. Consider the [known client differences](parity.md) alongside performance.

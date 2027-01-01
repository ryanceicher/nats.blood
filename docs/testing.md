# Verification and deployment notes

Run these commands from the workspace root so [the toolchain pin](../workspace.blood) applies. The [Makefile](../Makefile) selects release builds for integration tests. Run sanitizer and release targets sequentially. They share output paths. The development broker target `make server-js` is unnecessary for tests.

Start with `make check` for the [Git index check](../CONTRIBUTING.md#local-git-checks), library boundaries, Blood tests, type checking, lint, generated signatures and C adapters. The [diagnostic check](../tools/checks.py) also rejects advice-only Blood findings. It does not install Go fixtures or start a broker. Use `make test` for live scenarios and Go interop, or the [live client guide](../.agents/skills/verify-nats-blood/SKILL.md) for focused runs with saved transcripts. For a faster development build use `make test BLOOD_RELEASE_FLAGS=--dev`. Run the default release profile before submitting a change.

```sh
make test
make demo
make starter-check
make compat
make suite-check
make properties
make guards
make asan
make ubsan
make tsan
```

## Looking up a declaration

Use `blood guide effects` for services in [main.blood](../main.blood) and `blood guide std` for standard signatures. Try `blood map --sig 'std.sys.Env*'` and `blood show --docs std.sys.Env.Test`, or `blood map --sig 'nats.*'` and `blood show --docs nats.with_client`. Use `python3 tools/api.py --go Conn.Request` for a Go equivalent and `python3 tools/api.py --type Options` for fields and defaults.

## Reproduce CI

The client job checks the proposed source tree and all commits introduced by the change. Run `make repo-check REPO_BASE="$(git rev-parse origin/main)"` to compare with a fetched base branch. In a local checkout without a remote, use the full ID of the last reviewed commit. Omit `REPO_BASE` to check only the index.

The default [CI workflow](../.github/workflows/ci.yml) runs on Ubuntu 24.04. The [toolchain step](../.github/actions/setup/action.yml) installs Clang, LLD, the Clang sanitizer runtime, the OpenSSL command for test certificates and pkg-config. Only the `nats.c` benchmark needs OpenSSL development headers (`libssl-dev`). Install those packages with Make, Bash, Git, a C toolchain, Python 3.11.4+, curl, tar, coreutils and [the Go version in the fixture module](../bench/go.mod). On Linux x86-64 and ARM64 the [installer](../tools/install-blood.sh) checks the [0.0.30 compiler archive](https://github.com/anomalyco/blood/releases/tag/v0.0.30) against a pinned SHA-256 before extraction. Point `BLOOD_ARCHIVE` to a local copy for offline installation. The destination must be new.

```sh
tools/install-blood.sh "$HOME/blood-0.0.30"
export PATH="$HOME/blood-0.0.30:$PATH"
export BLOOD_THREADS=1 BLOOD_NO_VERDICT_CACHE=1
blood pkg fetch
blood pkg fetch --offline
make test demo docs-check package-check starter-check properties guards
make conformance-check
make conformance-regression ARGS="--verify -j 3 --output bench/bin/ports.json"
```

The [release check](releasing.md) exercises the extracted source distribution and compares two builds of both local archives. Use `make release-check` from a Git checkout after committing the changes being evaluated.

The workflow checks the client and the upstream regression suite in separate jobs. A successful regression comparison means there are no new regressions against the checked-in reference. Inspect the JSON artifact for all results, including known partials and skips. A manual run can also exercise `make compat`, `make asan`, `make ubsan`, `make tsan`, `make suite-check` and `make release-check` in separate jobs. The workflow has read-only repository permissions and no publishing step.

### Changing the toolchain

1. Read `blood guide upgrading`. Check the [upstream skill](https://github.com/anomalyco/blood/tree/c28f09053cb2fdabfd3bd6ee6aa8222ad3614309/skills/blood) against the release. For local discovery copy the full release `share/skill/` directory to the ignored `.agents/skills/blood/` with the release's MIT `LICENSE` alongside `SKILL.md`. Refresh `.version`, `std.sig`, `pkg.sig` and examples together. If a reference differs, verify with a compiler test.
2. Compare the [library archive digests](../lib/package.blood) with `pkg/tls/awslc/package.blood` at the pinned compiler revision. Check the MinGW source revision against the Windows archive's `metadata.json` with [the Windows build](windows.md#build-from-linux).
3. Recheck installer digests, [CI](../.github/workflows/ci.yml), [sanitizer assumptions](#runtime-diagnostics), `make package-check` and `make starter-check`. Repeat the package checks for changes to dependency metadata.

### Choosing Clang

Use Clang 16+ for x86-64. [Blood 0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30) requires Clang 18+ for Linux and macOS ARM64 targets, including cross-builds. Apple Clang 17+ also works on macOS ARM64. Ubuntu 24.04 ships Clang 18.

Blood 0.0.30 [warns about incorrect optimized code](https://github.com/anomalyco/blood/blob/c28f09053cb2fdabfd3bd6ee6aa8222ad3614309/compiler/drive_core/toolchain/link_toolchain.blood#L682-L694) with upstream Clang 23.1.0 through 23.1.6. For release builds use the Ubuntu 24.04 toolchain above or [LLVM 23.1.8](https://github.com/llvm/llvm-project/releases/tag/llvmorg-23.1.8) with its matching LLD. On Linux, Blood can pick a versioned driver such as `clang-23` even when `clang --version` reports a different compiler. To choose a specific installation, set `BLOOD_CC` to the full path of its Clang driver and put that installation's `bin` first on `PATH`.

### Windows x64

Use `make windows-test` on Linux x86-64 or `python tools/windows.py --test` on Windows x64. The manual extended workflow adds a [standard Windows runner](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) to exercise the native build with the Windows SDK. Select [Windows only](windows.md#test-on-a-windows-runner) to run that job by itself. See [Windows setup and test coverage](windows.md) for prerequisites and host-specific checks.

### Linux ARM64

Linux x86-64 is the primary test platform. ARM64 support is experimental. The [extended workflow](../.github/workflows/ci.yml) includes `make test` on GitHub's [Ubuntu ARM64 runner](https://docs.github.com/en/actions/reference/runners/github-hosted-runners). On your own ARM64 host, run the installer above and `make test demo` with the native Go toolchain. The installer selects `linux-arm64` on `aarch64` and checks its own release digest before extraction. The test targets use the Python standard library.

The first local check used [QEMU user-mode emulation](https://www.qemu.org/docs/master/user/main.html) with Ubuntu 24.04 ARM64, Blood 0.0.21, Clang 18 and OpenSSL 3. The compiler, CLI and native library code ran as ARM64 executables against a local x86-64 NATS server and Go peer. Emulation is useful for functional checks. Measure performance, timeouts and scheduling behavior on native hardware.

### Python and Go tooling

The client and live test scripts use the Python standard library. To check edits to the test runner, CI helpers or benchmarks, CI installs [Ruff](https://docs.astral.sh/ruff/configuration/) in a separate environment and checks all Go fixtures with the pinned toolchain's `gofmt`. [The lint dependency](../tools/requirements-lint.txt) pins the hashes of the [Linux x86-64 and ARM64 wheels](https://pypi.org/project/ruff/0.17.8/). These checks also exercise the arithmetic used for performance reports.

```sh
python3 -m venv .venv
.venv/bin/pip install --only-binary=:all: --require-hashes -r tools/requirements-lint.txt
make tools-check RUFF=.venv/bin/ruff
```

For changes to the workflow, run [actionlint](https://github.com/rhysd/actionlint) and `shellcheck tools/install-blood.sh`. To check for accidentally committed credentials, run `gitleaks git --redact` with [Gitleaks](https://github.com/gitleaks/gitleaks) 8.30.1. The [single exception](../.gitleaks.toml) is the exact public WebSocket handshake example in its test file.

## Tests ported from nats.go

The [upstream test guide](conformance.md) covers the separate 818-test suite, the saved pass and failure counts, focused reruns and the Go controls. Run `make conformance-check` to validate the inventory and test runner. Run `make conformance-regression` to exercise the Blood ports against disposable brokers and compare with [the current results](../conformance/current.json). To compare with the [original baseline](../conformance/baseline.json) offline, run `make conformance-report` and open `bench/bin/go-suite/report.html`.

## What is exercised

The client suite is independent of the upstream test ports, broker compatibility matrix and benchmark controls. The default native property run exercises 196,608 seeded cases.

- `make package-check` tests both documented Git installation commands against a [disposable workspace](../tests/downstream.py) with the root CLI and sibling packages. It runs the [README program](../README.md#publish-and-subscribe) by revision and all ten examples by tag. It checks the resolved commit and offline fetch, then compares every installed file with the library sources, including the license and notices. It does not create a tag in the checkout or contact a public client repository.
- The [leader-read scenario](../integration/object_leader.blood) writes through the stream leader and reads through a follower on a three-node cluster. It counts direct and leader requests for both client modes, including linked and deleted objects. The [CLI check](../tests/test_object.py) also exercises links between buckets with different direct-read settings.
- `make test` builds the client and [integration executable](../integration/verify.blood), runs Python fixtures, runs [the examples](../examples), tests the Blood workspace, checks types, lint and generated signatures, vets Go fixtures and checks interop in [the Core harness](../bench/run.py). The example service also has a unit test that runs with a recording layer and no network. Use `BLOOD_NO_VERDICT_CACHE=1 make test` to force execution of cached Blood cases.
- `make demo` checks the end-to-end CLI. `make cli-demo` runs the [documented CLI commands](cli.md#try-a-jetstream-order) in a temporary directory. It confirms the recorded sequence on the consumer, the KV revision and the stored object. `make compat` repeats this check on every supported server. `make examples` checks just the sample package. The sample and verification packages depend on the public API. Client tests also exercise private state machines and layout budgets. `make starter-check` extracts the [starter](starter.md) into a new directory, runs its tests, type checker and linter, builds the sample there and executes every mode on a temporary broker.
- `make integration` uses [loopback brokers and scripted sockets](../tests/support.py). The tests cover truncated and malformed frames, incorrect lengths, timeouts in the middle of frames, slow receivers, overlapping requests, denied subscriptions, cancellation, reconnect, shutdown, discovery, secrets and TLS. [Go interop](../bench/interop) also exercises JetStream, KV, Object Store, microservices and JSON wire models.
- The [WebSocket tests](../tests/test_websocket.py) verify [PING/PONG payloads](https://www.rfc-editor.org/rfc/rfc6455.html#section-5.5.3) before and after a deadline. A [test layer](../integration/websocket_deadline.blood) advances the clock when a PONG is masked. The next read or write must send the intact reply exactly once. The [TLS test](../lib/security/tls_tests.blood) exercises the case where the TLS engine has already removed a record from its output queue.
- The [Object Store rename tests](../integration/rename.blood) pause the request after publishing the new metadata. A second connection overwrites the source or both names. Each server version runs all eight combinations of driver, competing writes and storage type. The tests check the conflict and read back the surviving data.
- [Cluster tests](../tests/test_cluster.py) use a real three-node replicated stream, remove a leader and verify recovery and catch-up. The [shared scenario](../integration/shared_cluster.blood) interrupts outstanding publishes and a prefetched consumer. It collects known receipts and reconciles unresolved messages using stable IDs. [Leaf tests](../tests/test_leaf.py) exercise mirrored KV writes and a disconnected origin.
- `make properties` runs three [seeded native properties](../lib/core/fragment_tests.blood) with 65,536 seeds each by default. They check fragmented adjacent frames, oversized length claims before allocation and unsigned JetStream sequence metadata. Set `SEEDS` to adjust the count. Replay one with `blood test -k "seeded wire" --seed 42 --engine native`.
- `make guards` runs native Blood tests with guard pages on both sides in separate invocations. `make suite-check` includes the C and Rust Core benchmark controls, tests the report arithmetic, checks formatting and Clippy for the async Rust baseline and runs short four-client trials over TCP and verified TLS. See [performance methodology](benchmarks.md) for full runs and memory sampling.

To run one group after `make integration`, use `PYTHONPATH=tests python3 -m unittest -v test_object`. For concurrency work use `BLOOD_RT_LOCKDEP=strict` with the relevant scenarios. Destructive tests run against disposable brokers. Do not point automated scenarios at a live account.

`make port-check` compares the [porting index](porting.md) with the Go syntax tree and the installed Blood compiler's public definitions. `make docs-check` also checks benchmark tables, local links and Blood snippets. The checks are independent of the broker tests.

### A connection that stops responding

Run `PYTHONPATH=.:tests python3 -m unittest -v test_retry.Retry.test_heartbeat_during_short_flushes` after `make integration`. The [first peer](../tests/test_retry.py) leaves the socket open while [both client modes](../integration/heartbeat.blood) issue flushes with 15 ms deadlines. In one case it withholds all replies. The test requires detection of a stale connection, one reconnect to a real broker and a delivery on the original subscription. In the other case the peer answers after three timeouts, one longer flush and the first heartbeat. The original connection must remain in use.

### Missing and late receipts

After `make integration`, run `PYTHONPATH=.:tests python3 -m unittest -v test_loss` for the [receipt checks](../tests/test_loss.py). A one-shot relay and a real local JetStream server test both sides of a lost acknowledgment. Each driver sends a publish with a message ID and, separately, a confirmed consumer ACK. The relay drops the request, drops the response after seeing broker acceptance, or returns it during the following request. A separate connection checks the final stream and durable state. See [recovery guidance](client.md#when-a-receipt-goes-missing).

### Checking a million push deliveries

`make push-pressure ARGS='--runs 5 --output bench/bin/pressure.json'` runs two acknowledgment modes per repetition in alternating order. Each trial starts a fresh local server and publishes one million two-byte messages to a memory stream. The [producer](../integration/push_pressure.blood) keeps up to 256 JetStream publications in flight and checks every receipt and the resulting stream boundaries. The [test](../tests/test_pressure.py) verifies the delivery order, payloads, absence of redeliveries, five-second delivery budget, confirmed consumer and stream acknowledgment floors, pending count and client drops. `make test` uses 2,048 messages per mode.

This separates consumer behavior from the [disabled upstream stress case](conformance.md#additional-checks-outside-the-score), which sends unconfirmed Core publications. Its immediate stored-count assertion can fail before the first consumer is started. The control experiment contributes no passes to the upstream score.

### Checking a million shared pull deliveries

`make pull-pressure ARGS='--runs 5 --output bench/bin/pull-pressure.json'` starts a fresh memory stream for each run. The [four workers](../integration/pull_pressure.blood) share one connection and compete for work on an explicit-ack durable. They fetch up to 128 items at a time and request exactly one retry for stream sequences 1, 258, 515 and so on. Each worker checks numbered bodies against the message metadata. The merged records must contain every original and retry exactly once, and every consumer sequence with no gaps.

A separate connection checks publication receipts, stream size, both acknowledgment floors, pending work and outstanding redeliveries. The driver must release its temporary subscriptions and pending delivery memory without dropping messages. Runs alternate individual buffered ACKs and `SharedClient.post_acks` on contiguous groups of completed jobs. Both modes use explicit acknowledgments. The 1 MiB limit applies to the driver's estimated pending memory. The fixture's own verification records, returned batches and process RSS are separate. `make test` covers 1, 257 and 4,097 messages, including partial final batches and workers with no work.

## Server releases

`make compat` builds versioned local broker binaries and runs [an explicit matrix](../tests/compatibility.py). It verifies the reported version of each historical binary. The workload grows with the broker version. Each broker also runs all ten [examples](../examples/README.md). A [loopback monitoring check](../tests/examples.py) verifies that no sample leaves behind a stream or consumer, including streams backing KV and Object Store. Each row adds three separate cross-client scenarios in which Go provisions resources, Blood reads and writes them, and Go checks the results.

| NATS Server | Scenarios | Go interop | Additional coverage |
| --- | ---: | ---: | --- |
| 2.10.29 | 40 | 3 | Core, shared driver, common streams and buckets, watches, ordered recovery, services, backup and restore |
| 2.11.17 | 47 | 3 | Direct batches, point-in-time KV reads, filtered keys and publishing |
| 2.12.15 | 49 | 3 | Advanced publication options and priority groups |
| 2.14.11 | 57 | 3 | Atomic and fast batch publishing, handles, consumer management |
| 2.15.4 | 57 | 3 | Same matrix as 2.14.11 plus the main integration suite in `make test` |

The table covers specific scenarios on each release. It does not establish the first server version supporting each option. The main integration suite runs against the primary broker version.

### Rolling upgrades

Run `make rolling-check` for two local upgrades, 2.12.15 to 2.14.11 and 2.14.11 to 2.15.4. This also runs as part of `make compat`. Each pair starts a fresh three-node cluster with a file-backed stream and three durable consumers, all with three replicas.

The [fixture](../tests/rolling.py) follows the [NATS upgrade order](https://docs.nats.io/learn/deployment/rolling-upgrades). It puts one server in lame duck mode, checks the two live nodes, then starts the replacement on the same ports and storage. It waits for the metadata group, stream and all consumers to catch up before touching the next node. The original metadata leader goes last.

Each [Blood worker](../integration/rolling.blood) starts with one seed, discovers two peers and keeps a Core subscription through the upgrade. During each outage it receives a request, retries the last confirmed message ID, publishes a new record, reads it through its durable and confirms the acknowledgment. The workers repeat this after all nodes return. A pass requires 15 unique deliveries, 12 duplicate receipts, sequential consumer positions, no dropped deliveries, a shutdown notice and a successful reconnect for every worker. This exercises the listed paths on loopback. It cannot establish a safe upgrade procedure for a deployment with different stream configurations or topology.

### Certificate rotation

The [live mutual TLS test](../tests/test_tls.py) checks a server reload, new trust roots and client credentials, rejection of stale identities, both clients' negotiated certificate fingerprints and restored subscriptions. See [the rotation checklist](security.md#rehearse-a-certificate-rotation).

## Runtime diagnostics

All three sanitizer targets use the pinned Blood 0.0.30 compiler and standard library. Each target runs native Blood tests, the examples and the live integration tests. They stop on a sanitizer finding. The project supplies no sanitizer exclusions. The precompiled AWS-LC objects have no sanitizer instrumentation. A clean run covers the schedules and inputs exercised in that run.

| Target | Diagnostic | Additional check |
| --- | --- | --- |
| `make asan` | AddressSanitizer with leak detection | `make pool-probe` starts and joins a task |
| `make ubsan` | UndefinedBehaviorSanitizer | Stack traces enabled |
| `make tsan` | ThreadSanitizer | `make shared-probe` releases two references concurrently |

Install LLVM with `llvm-symbolizer` on `PATH`. Ubuntu 24.04 provides the symbolizer in `llvm` and the sanitizer libraries in `libclang-rt-dev`. Check for symbolizer warnings before interpreting a report.

The [two standalone probes](../tests/probe) run without the NATS client. On Blood 0.0.19, the task probe reported 147,456 bytes of retained allocations and the shared reference probe triggered a race warning. Each diagnostic reproduced in 20 of 20 local runs. On 0.0.21, each probe passed all 20 runs across one, two, four and eight worker threads. Keep them in the upgrade checks so a runtime regression can be distinguished from a client bug.

Clang and LLD 23.1.5 on the test host intermittently aborted during `-O3` code generation in `ReachingDefInfoWrapperPass`. This has occurred during per-object builds, ThinLTO and full LTO links for the CLI and the combined port suite. The CLI rebuilt unchanged. All 104 LLVM files emitted for the affected CLI and 269 for the port suite passed `opt -passes=verify -disable-output`. The underlying compiler failure is unresolved.

The default release profile uses `--release --opt 3 --lto full` with LLD. The CLI and combined port suite both linked with these flags using Clang and LLD 18.1.3 on [Ubuntu 24.04](#reproduce-ci). Preserve the compiler version, failed command, generated IR and stack trace if the failure recurs.

## Before a production pilot

Run the suite on the intended OS and toolchain. Test the actual authentication, CA rotation, cluster and stream settings. Exercise loss during both publication and consumer acknowledgment, measure backlog recovery and confirm that retries cannot duplicate business actions. Measure latency and memory at real network distances and payload distributions. Rehearse restoring a backup and rolling a deployment back to the existing client. Review the [known differences](parity.md).

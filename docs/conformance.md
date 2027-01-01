# Blood results on the nats.go suite

The Blood client passes **808 of 810 active tests (99.75%)** ported from [nats.go v1.56.0](https://github.com/nats-io/nats.go/tree/v1.56.0). Two tests remain partial. No active test failed or varied between the recorded runs. Eight upstream skips bring the inventory to 818.

Run `make conformance-report` and open `bench/bin/go-suite/report.html` to find a test, compare its results, inspect a named subtest or copy a rerun command. Select **New passes** to see all 267 gains. The report locates each [Blood port](../conformance/cases) in the current checkout by its Go test ID. Saved snapshots retain the original paths and outcomes. Only the GitHub links need a network connection.

## Current results

The [recorded results](../conformance/current.json) count each upstream function once. A pass requires every repetition and every named subtest to pass. The regular suite ran five times on a development build and five times on an optimized build. The snapshot also includes 20 development repeats of the pull limits group and ten of the restart group. The four full Go controls passed all 810 active tests.

| Upstream area | Passed | Partial | Skipped | Total |
| --- | ---: | ---: | ---: | ---: |
| Core NATS | 295 | 1 | 1 | 297 |
| JetStream | 143 | 0 | 0 | 143 |
| Legacy JetStream | 112 | 0 | 6 | 118 |
| Key-value store | 63 | 0 | 0 | 63 |
| Codecs and channels | 54 | 0 | 0 | 54 |
| Object store | 52 | 0 | 0 | 52 |
| Services | 28 | 0 | 0 | 28 |
| WebSockets | 25 | 1 | 1 | 27 |
| Test utilities | 26 | 0 | 0 | 26 |
| Compatibility | 10 | 0 | 0 | 10 |
| **All functions** | **808** | **2** | **8** | **818** |

The separate count of **1,209 named subtests** under 204 parents includes intermediate groups. There were **1,207 consistent passes and two partials**. The two partials are the compression variants of one WebSocket test. Excluding the 26 utility tests leaves **782 passes out of 784 active client tests**. The [area mapping](../conformance/snapshot.py) groups functions by upstream source.

The score measures behavior exercised by the ports. Some Go APIs have a different shape in Blood. A green result does not guarantee interchangeable APIs, production readiness or better performance. See the [differences](parity.md), [porting index](porting.md) and [benchmark methodology](benchmarks.md).

### Why two tests are partial

Both Go tests explicitly opt out of certificate verification for one successful connection. The Blood client always verifies the peer. These ports exercise the verified paths and retain their partial classifications.

- [TestTLSDontSkipVerify](../conformance/cases/security/tls.blood) checks a TLS upgrade from `nats://`, rejects an IP missing from the certificate's subject alternative names, succeeds with an explicit matching name, checks that the override did not persist and succeeds with the DNS URL.
- [TestWSWithTLS](../conformance/cases/ws/connection.blood) rejects plaintext, an unknown issuer and a trusted certificate with the wrong name. A trusted CA and matching name allow a verified round trip with and without compression.

For a local server, trust its CA through `TlsOptions.ca_file`. Use `TlsOptions.server_name` when the dial address differs from the verified name. See the [TLS settings](../lib/security/tls.blood) and [live tests](../tests/test_tls.py).

### What changed

Every one of the original 541 passes was retained. All 173 failures and both intermittent tests became consistent passes. Of the 94 partial ports, 92 now pass. The [original baseline](../conformance/baseline.json) remains available for comparison.

- [Reconnect handling](../lib/shared/publisher/connection.blood) invalidates outstanding publication receipts when the connection changes. New requests cannot wait on an old reply inbox while the driver reconnects.
- [Pull recovery](../lib/jetstream/pull_retry.blood) backs off when a cluster temporarily loses interest in the consumer's request subject. A fresh managed pull can recover from an explicit 503 before any delivery. A timeout or a partial batch never triggers that retry.
- [Prioritized delivery](../lib/jetstream/priority_window.blood) preserves arrival order across overlapping requests. [Shared readers](../lib/shared/priority_credit.blood) replenish consumed capacity while staying within the configured window.
- [Managed subscriptions](../lib/jetstream/subscription.blood) handle automatic acknowledgments, joining existing consumers and cleanup. [Ordered delivery](../lib/jetstream/ordered_recovery.blood) and [delivery routing](../lib/jetstream/delivery_routes.blood) handle lost messages, stale replies and deletion.
- [KV watchers](../lib/shared/kv/channels.blood), [object links](../lib/object/links.blood) and [service errors](../lib/service/notifications.blood) gained coverage of cancellation, cross-account delivery, metadata and overload.
- The ports exercise public [encoded clients](../lib/codec/client.blood), [channel bindings](../lib/codec/channel.blood), [event handlers](../lib/core/event_handlers.blood) and [transport providers](../lib/core/provider.blood). They use explicit schemas for Gob and Protobuf. Some invalid Go calls now have runtime checks on dynamic Blood options as well as compile-time checks on typed calls.

### Original baseline

The first measurement passed 66.79% of active functions. Among named subtests, 892 passed, 183 failed, 131 were partial and three were intermittent.

| Upstream area | Passed | Failed | Partial | Intermittent | Skipped | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Core NATS | 207 | 68 | 21 | 0 | 1 | 297 |
| JetStream | 92 | 25 | 25 | 1 | 0 | 143 |
| Legacy JetStream | 58 | 41 | 12 | 1 | 6 | 118 |
| Key-value store | 52 | 10 | 1 | 0 | 0 | 63 |
| Codecs and channels | 30 | 4 | 20 | 0 | 0 | 54 |
| Object store | 38 | 12 | 2 | 0 | 0 | 52 |
| Services | 10 | 9 | 9 | 0 | 0 | 28 |
| WebSockets | 19 | 4 | 3 | 0 | 1 | 27 |
| Test utilities | 25 | 0 | 1 | 0 | 0 | 26 |
| Compatibility | 10 | 0 | 0 | 0 | 0 | 10 |
| **All functions** | **541** | **173** | **94** | **2** | **8** | **818** |

Run `make conformance-report ARGS='--table'` to print the current table or `make conformance-report ARGS='conformance/baseline.json --table'` to print the original.

### Reading an outcome

- **Passed** means all runs and named children succeeded with no known coverage limitation on the port.
- **Failed** means an assertion or expected operation failed. A failure takes precedence over partial coverage. The recorded diagnostic can be the first of several differences.
- **Partial** means all checks that ran succeeded but the port omits part of the Go contract. It earns no pass.
- **Intermittent** means results varied across runs. Even one failure disqualifies a pass.
- **Skipped** follows upstream conditions. Four [legacy tests](../conformance/cases/legacy/skipped.blood) consist solely of a skip. Three million-message workloads are disabled upstream. The version check runs only for a release tag.

A missing registration, fixture error, process crash, invalid result, runner timeout or unreached named case prevents a clean measurement. The [runner](../conformance/run.py) records every repetition. The [snapshot tool](../conformance/snapshot.py) checks the source fingerprints and outcome counts before combining runs.

## Running the Blood tests

Run commands from the repository root with the [workspace pin](../workspace.blood), currently Blood 0.0.30. The recorded comparison used Linux x86-64, Blood 0.0.19, NATS Server 2.15.4, Go 1.27.5 and Python 3.14. The regression target compares a fresh run with that record and leaves the historical files intact.

In [the callback order case](../conformance/cases/core/order.blood), the caller opens and closes a raw loopback connection before counting file descriptors. [Blood's networking runtime](https://github.com/anomalyco/blood/blob/c28f09053cb2fdabfd3bd6ee6aa8222ad3614309/std/sys/net.blood#L675-L687) caches a cancellation handle on the thread's first scoped network wait. The case still requires all NATS sockets, pollers and driver tasks to return to that baseline after reconnect and shutdown.

See the [build prerequisites](README.md#build-from-a-checkout). The first build can download dependencies. No running NATS account is required. The fixtures create temporary local brokers, stores, accounts, keys and certificates.

```sh
make conformance-inventory
make conformance-check
make conformance-regression ARGS='--verify'
make conformance ARGS='--exact test/headers.TestBasicHeaders'
python3 conformance/run.py --list TestKeyValueWatch
make conformance ARGS='--release --repeat 5 TestPublishAsyncResetPendingOnReconnect'
```

- `conformance-inventory` regenerates the Go inventory, compares it with [upstream.tsv](../conformance/upstream.tsv) and checks the ID registrations. `conformance-check` also regenerates [codec samples](../conformance/vectors/samples.json), runs Go vet and checks the test machinery.
- `conformance` is strict. It exits nonzero if any selected test fails, has partial coverage, varies between runs or skips. The full run currently returns nonzero by design. Inspect the JSON report even on that exit.
- `conformance-regression` checks for regressions against [the current results](../conformance/current.json), including named children of already failing tests. It allows a known intermittent outcome or an improvement. It does not compare diagnostic wording or the failure rate within a known intermittent test. Use the strict target when working on a specific failure.
- `--verify` runs Blood tests, type checking and lint on the staged package before building the test executable. `--release` uses `--opt 3 --lto full`. If the optimizer aborts with LLVM 23.1.5, see the [compiler diagnostics](testing.md#runtime-diagnostics).
- The default selection is the entire inventory. Supply case-sensitive substrings, quoted shell globs or `--exact` with one or more complete IDs. `--list` shows the Blood file and line, fixture and declared limitation. `-j` controls parallel processes (default four). `--timeout` sets the per-case time budget in seconds (120 normally, 1,200 for stress).
- Raw results go to `bench/bin/go-suite/results.json` or `selection.json` for a filtered run. Use `--output PATH` under `bench/bin/`, under `dist/` or outside the checkout to retain multiple runs. Run `make conformance-report ARGS='bench/bin/go-suite/results.json --output bench/bin/go-suite/latest.html'` to inspect a fresh run without changing the saved report.

### How the port works

The [Go syntax tree inventory](../conformance/inventory.go) found 47 files with test functions among 60 `_test.go` files. It records the module-relative file, line range and SHA-256 of each function. The 818 include 803 default tests, five enabled by `internal_testing` and ten by `compat`. The non-race tests are included. `TestMain`, benchmarks, examples, fuzz targets and helper functions are excluded.

Each `// @go` annotation in [cases](../conformance/cases) names one original test and optionally its fixture and limitation. Closely related tests share parameterized code, with an independent process and outcome per ID. The runner builds a dispatcher over a staged copy of [the library](../lib) so package-internal tests can reach private state. The dispatcher and test helpers stay outside the distributed library.

The Blood cases drive the client. [Python fixtures](../conformance/fixtures.py) start real brokers and clusters or act as protocol peers for faults such as broken frames and stalled handshakes. The runner uses disposable loopback addresses and removes inherited NATS connection settings. Test-only adapters and a [Go controller](../conformance/peer/main.go) handle interoperability checks. The ten compatibility tests use this same local controller for Blood and Go. They do not require the external compatibility service.

The [named subtest inventory](../conformance/subtests.json) comes from the observed Go executions. A Blood case reports each named outcome with its index. The runner checks for missing or duplicate evidence and verifies the process exit and final marker. For type-system differences, [negative examples](../conformance/rejections.blood.in) are checked before the build. A rejection must match the expected function and compiler diagnostic category. The recorded run recognized 61 such rejections.

## Comparing with Go

```sh
make conformance-reference
make conformance-reference ARGS='--match-server'
make conformance-reference ARGS='--match-server --focus restart --repeat 10'
make conformance ARGS='--focus restart --repeat 10'
```

The [Go runner](../conformance/reference.py) makes a temporary copy of the pinned module, resolves dependencies and runs the tests on loopback in a private Linux network namespace. It requires `unshare`, `ip` and permission to create an unprivileged user and network namespace. The ordinary control uses upstream's `go_test.mod` with NATS Server 2.15.3. `--match-server` changes the server dependency in the temporary module to 2.15.4, allowing the Go tool to resolve its transitive dependencies. The ten compatibility tests run separately against the local 2.15.4 broker in both configurations.

The full Go command uses `-tags=internal_testing -run '^Test' -count=1 -p=1 -json` and the upstream in-process test service. Compatibility responders are compiled with `-tags=compat` from the original Go test file. The controller checks messages and requires a named Go pass for each one. The runner reconciles the Go package, function and subtest names with the Blood inventory. Raw Go events for the main command go to `bench/bin/go-suite/go-reference.events.jsonl`. The combined JSON includes compatibility outcomes. The matched-server results add `-matched` to the name. Set `--output PATH` to preserve earlier runs.

Each focus name below works on either runner. The Blood runner exercises the entire function, even when only some of the Go subtests are of interest.

| Focus | Cases |
| --- | --- |
| `alternates` | Modern and legacy stream alternate discovery before and after creating a mirror |
| `publish` | Modern and legacy pending asynchronous publishes during disconnect |
| `cluster` | Six consumption, resubscription and restart cases with one and three replicas |
| `subscribers` | Six legacy queue, pull and concurrent batch fetch cases with one and three nodes |
| `restart` | Five ordered and pull consumer functions. Go filters to eight named shutdown and restart cases |
| `delivery` | Eight priority, KV watcher, concurrent purge and service backpressure functions |
| `limits` | Eight subtests for legacy pull limits, expiry, batch delivery, drain and unsubscribe |

### Checking timing-sensitive cases

A new cluster can elect a leader while a third server is still catching up. This can cause a three-replica stream creation to fail with `10005` (no suitable peers). On startup and after a fresh reset, the [fixture](../conformance/js_fixtures.py) waits for every node to report the same metadata leader and for that leader to report all expected replicas as current and online. The [pull test](../conformance/cases/consume/cluster.blood) still issues each stream creation once. During a simulated outage the client must recover on the live connection.

A JetStream metadata leader can appear in `/jsz` before it starts serving management requests. The [cluster cases](../conformance/cases/js/common.blood) wait for a successful account-info request on the test connection, as in [the upstream helper](https://github.com/nats-io/nats.go/blob/v1.56.0/jetstream/test/testservice_helper_test.go). This readiness check has a ten-second deadline. The mirror test performs each creation once and checks the alternates immediately. Repeat this pair with `make conformance ARGS='--focus alternates --repeat 100 -j 2'`.

The original cluster case passed 17 of 40 times. The legacy asynchronous publisher missed the 100 ms disconnect deadline in seven of 2,400 focused executions. Neither outcome can be established from a single green run. The full and focused Blood runs feed the same [measurement](../conformance/current.json). Every failure in either group counts against that test.

The matched Go control for [concurrent subscribers](../conformance/cases/legacy/cluster.blood) passed 18 of 20 repeats. The three-node multi-fetch subtest received zero of 100 expected messages twice. The [recorded Go controls](../conformance/current.json) preserve the affected names and counts. This is a timing-sensitive case and the two implementations use different schedulers.

### Additional checks outside the score

```sh
make conformance ARGS='--verify --release --stress -j 1 TestJetStreamPublishAsyncPerf TestNoRaceJetStreamConsumerSlowConsumer TestWSStress'
make conformance-reference ARGS='--match-server --stress-only'
make push-pressure ARGS='--runs 5 --output bench/bin/pressure.json'
make conformance ARGS='--sanitizer asan --verify --repeat-focus limits=30'
make conformance ARGS='--sanitizer ubsan --verify --repeat-focus limits=30'
make conformance ARGS='--sanitizer tsan --verify --repeat-focus limits=30'
```

The Blood `--stress` flag enables the three disabled workloads. The Go `--stress-only` control verifies each function hash and removes exactly one `t.SkipNow()` in each of the three tests in a temporary copy. This modifies the Go suite for this experiment only.

Both clients passed the million-message asynchronous publication and WebSocket workloads with NATS Server 2.15.4. Both failed the disabled slow-consumer workload before starting the consumer. The test publishes one million messages with Core NATS, calls `Flush` and immediately checks JetStream storage. The broker logged a stream ingest queue overflow. The saved Blood execution counted 801,129 messages at the flush and 917,679 after ten more seconds. Go counted 849,879 at the immediate check. The upstream assertion remains intact.

In the [separate producer control](testing.md#checking-a-million-push-deliveries), every publication required a JetStream receipt. All ten million-message trials finished in order with zero drops, no redeliveries and every acknowledgment confirmed. Median consumption across five trials per mode took 1.99 seconds with immediate acknowledgments and 1.36 seconds with buffered acknowledgments. Every trial met the five-second delivery budget. The timer excludes publication and the final broker confirmation. This control isolates the consumer and contributes no pass to the upstream total.

The four skip-only Go bodies stay skipped. With a simulated tag environment, the Blood version test accepted `v0.2.0` and rejected `v0.2.1`. The [sanitizer notes](testing.md#runtime-diagnostics) explain how to run the same standalone checks with the pinned runtime. The port runner uses the same sanitizer settings as the integration tests.

## Rebuilding the comparison

The snapshot records source fingerprints, build flags, worker counts, selections and repetitions. An additional repetition can disqualify a pass. It cannot increase the denominator. Use distinct paths for each build and Go control.

The `--repeat-focus` flag reuses the verified executable after the full suite. Each focus writes a separate file such as `dev-limits.json`. An error in any selection affects the exit status. The runner checks that the client and fixtures remain unchanged throughout.

```sh
d=bench/bin/go-suite/candidate
mkdir -p "$d"
focus="--repeat-focus limits=20 --repeat-focus delivery=20 --repeat-focus cluster=20 --repeat-focus alternates=100"
focus="$focus --repeat-focus publish=1200 --repeat-focus subscribers=20 --repeat-focus restart=10"
make conformance-regression ARGS="--verify -j 5 --repeat 5 $focus --output $d/dev.json"
make conformance-regression ARGS="--verify --release -j 5 --repeat 5 $focus --output $d/release.json"
make conformance-reference ARGS="--output $d/go.json"
make conformance-reference ARGS="--match-server --output $d/go-matched.json"
python3 conformance/snapshot.py "$d/dev.json" "$d/release.json" \
  "$d"/dev-*.json "$d"/release-*.json \
  --reference "$d/go.json" --reference "$d/go-matched.json" -o "$d/candidate.json"
make conformance-report ARGS="$d/candidate.json --against conformance/current.json --output $d/candidate.html"
```

This example runs extra repetitions for timing-sensitive cases and includes one full Go control per server version. Supply a separate `--reference` path for each additional full or focused Go run. The snapshot tool rejects duplicate Blood inputs, incomplete rounds, incompatible source, server or toolchain fingerprints and missing named results. It validates the Go controls against the ordinary inventory and each focus's expected names. Keep the sanitizer and modified stress controls separate.

Keep the raw runs and rendered HTML outside Git. The two compact JSON snapshots are the regression references. `make conformance-check` verifies the report against both snapshots and checks the tables in this guide. The [Apache 2.0 license](../conformance/LICENSE) applies to the upstream material adapted here.

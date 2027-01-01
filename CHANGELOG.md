# Changelog

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and uses [Semantic Versioning](https://semver.org/). The public API is experimental during initial development.

## 0.2.0 (unreleased)

First experimental release candidate for `ryanceicher/nats.blood`. Applications install the `nats` package from `lib/`. The root package builds the optional development CLI.

### Added

- [Windows x64 builds](docs/windows.md) from Linux and Windows, a Wine integration suite and an optional native Windows CI job.
- A Git-installable Blood package with Core NATS, JetStream, Key Value, Object Store and service discovery. Choose a direct connection or share one background driver across tasks.
- [`ObjectStore.leader_reads()` and `SharedObjectStore.leader_reads()`](docs/client.md#read-a-recent-write) for checking recent writes across object links. Set `NATS_LEADER_READS=1` to select the same policy for KV and Object Store in the CLI.
- Verified TLS, WebSockets, NKeys, credential rotation and configurable reconnect policies.
- A CLI, ten [examples](examples), a [client guide](docs/client.md), an [API index](docs/api.md), [fields and defaults](docs/types.md) and a [Go porting guide](docs/porting.md).
- `Headers.max_body_size` and `PublishOptions.max_body_size` to budget input before allocating a publication. The CLI stops reading an oversized body after a one-byte overflow check.
- Typed [CLI error reports](docs/cli.md#handling-a-failed-command) on the last line of stderr in JSON mode, including broker and JetStream error codes.
- Optional [JSON Lines](docs/cli.md#machine-readable-output) for Core and JetStream deliveries, broker information and round-trip times.
- `SharedClient.wait_connected(timeout_ms)` for services that need to wait for startup or recovery without interrupting reconnect backoff.
- `SharedClient.queue_stats()` for command queue usage, admission failures and driver-side refusals, including when no driver command can be submitted.
- Grouped explicit acknowledgments using `SharedClient.post_acks` and a concurrent [pull worker test](docs/testing.md#checking-a-million-shared-pull-deliveries) that checks redelivery and server acknowledgment floors.
- Interoperability checks, [ported nats.go tests](docs/conformance.md) and [local benchmarks](docs/benchmarks.md) against Go, C and Rust clients. The [async-nats comparison](docs/benchmarks.md#compare-blood-with-async-nats) covers 19 workloads and can generate offline charts.
- Live checks for mutual TLS rotation and two rolling broker upgrades with replicated streams and durable consumers.
- Local distribution checks for the starter archive, the full source tree and Git dependency installs.

### Changed

- Replaced the system OpenSSL dependency with [Blood's pinned AWS-LC archives](docs/README.md#upgrading-from-blood-0027) for TLS and NKey signing. Run `blood pkg fetch` before a frozen build. The Windows build no longer requires vcpkg.
- Use `std.sys.TlsRoots` for system trust. Move `SSL_CERT_FILE` and `SSL_CERT_DIR` overrides to `ca_file` or `ca_files`. A broker certificate with `CA:TRUE` now fails verification.
- [Upgraded to Blood 0.0.30](docs/README.md#upgrading-to-blood-0030) for the workspace, CI, package checks and sanitizer runs. Linux and macOS ARM64 builds now require Clang 18+ or Apple Clang 17+.
- [Typed JSON and encoded listeners](docs/README.md#upgrading-from-blood-0021) now require `std.Storable` on decoded payloads. Generic callers may need to add the bound. Applications on 0.0.26 should check [transitive grants](docs/README.md#upgrading-from-blood-0026).
- The CLI reports `NotPermitted` separately from `Denied` in JSON I/O errors.
- Process up to four already buffered replies together for small groups of shared TCP requests. TLS and WebSocket connections keep their existing read limits.
- Reuse matching delivery lines, write headers directly into the output buffer and reduce allocation in JetStream confirmations. Large plaintext publishes can use vectored writes starting at 64 KiB.
- The CLI escapes controls in terminal previews and diagnostics. Redirected payloads and explicit `NATS_RAW=1` output preserve the original bytes.
- Running the CLI without arguments prints help. Use `./nats demo` to publish a greeting. Usage errors and invalid boolean settings fail before dialing.
- Queued deliveries share a 256 MiB connection budget by default. Set `Options.max_pending_memory` and monitor `Stats.pending_memory` and `Stats.memory_drops`. Per-subscription limits continue to apply.
- TLS certificate matching requires a subject alternative name. A server-name override must identify a single host.

### Fixed

- The shared publish queue accounts for extra vector capacity before batching so a valid message can still be sent individually under a tight command budget.
- Read the local Windows endpoint through a pinned Winsock handle and avoid replaying an offline batch after an ambiguous send failure.
- Limit cleanup of the previous ordered consumer during shared failover. A timeout retiring it is reported by `release_shared_messages`.
- Preserved lookup errors such as `.Deleted` and `.NotFound` in `SharedObjectStore.get_string`. Only a successfully downloaded object with invalid text produces the UTF-8 error.
- Detected concurrent source replacement during Object Store renames. Revision-bounded cleanup removes the stale destination while preserving newer writes to either name.
- Preserved unsent WebSocket PONGs across read timeouts. A partially written control frame or a lost TLS output record now retires the session.
- Made `SharedClient.stop()` interrupt the built-in TCP dial during startup and reconnect. A custom resolver can return `TcpRoutes` to keep the same stop behavior.
- Separated heartbeat probes from application flushes. A busy caller can no longer keep a silent peer alive by flushing or exhaust the heartbeat limit with a burst of flushes.
- Preserved the TLS requirement and transport family when a shared client replaces its server pool before the first successful connection.
- Fixed premature failures in all four JetStream benchmarks when the broker was still processing consumer acknowledgments after a flush.
- Bound shared requests to their originating client before connection startup. Stopping a driver before it runs now settles queued calls and releases their memory.
- Retired a failed streaming pull even if the caller's deadline expires while handling a 503. A subsequent read keeps its retry delay and any valid prefetched messages.
- Kept recovered JetStream push channels out of the public subscription registry so closing their private inboxes releases all lifecycle state.
- Preserved partial JetStream fetch results when the shared driver stops or another socket operation blocks at the caller's deadline. Expired pulls no longer take up command slots.
- Kept unfinished shared JetStream batches in the connection's memory budget until handoff or cancellation. `Stats.fetch_memory` reports their share.
- Applied shared publish deadlines to immediate socket writes for Core messages, batches and JetStream publish windows. A blocked send no longer ties up the driver for the socket's full write timeout.
- Reported delivery drops during CLI subscription startup before printing or responding to a partial batch.
- Preserved earlier buffered publishes when a deadline expires before a write and retained unsent offline data across incomplete subscription recovery.
- Made driver shutdown interrupt stalled handshakes, subscription restoration and blocked socket writes. Preserved cleanup for active subscriptions when a task is cancelled.
- Delivered to waiting Core readers under queue pressure, reported slow-consumer errors on batch reads and kept readers in order after cancellation.
- Woke blocked JetStream receivers as soon as a slot opens. A zero-timeout poll now returns buffered deliveries before the terminal result.
- Reduced memory retained by drained delivery queues and large header writes. Accounted for the storage cost of repeated headers in asynchronous publish windows.
- Rejected malformed server information and ambiguous JetStream API responses. Bounded header decoding and reduced repeated parsing of fragmented messages.

### Known limitations

Blood 0.0.30 is pre-alpha. Linux x86-64 is the primary test platform. [Linux ARM64](docs/testing.md#linux-arm64) and [Windows x64](docs/windows.md) are experimental. Two upstream test ports remain partial because this client always verifies TLS certificates. Review the [compatibility notes](docs/parity.md) and [runtime diagnostics](docs/testing.md#runtime-diagnostics) before adoption.

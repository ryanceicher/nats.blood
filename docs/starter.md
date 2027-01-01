# NATS for Blood starter

This experimental source package includes the NATS client for Blood. It contains `lib`, [runnable applications](../examples/README.md) and the [signature index](../docs/api.md) and [public types and defaults](../docs/types.md). The client implements NATS protocol operations in Blood and uses statically linked AWS-LC for TLS and signing. It works with an external NATS server.

The client is distributed under the [Apache License 2.0](../LICENSE). Verify a downloaded source archive with its accompanying checksum from the distribution directory, for example `sha256sum -c blood-nats-0.2.0.tar.gz.sha256`. Check the digest against a trusted copy before building.

## Run the samples

Install the pinned Blood 0.0.30 toolchain, Clang 16+, LLD and C development headers. Linux and macOS ARM64 targets require Clang 18+ or Apple Clang 17+. Run these commands in the extracted workspace. The first fetch verifies the pinned AWS-LC archive for the host. Keep the package cache for offline builds. Blood and its TLS bindings are pre-alpha and unaudited. Use this starter for evaluation only.

```sh
blood pkg fetch
blood test --frozen
blood build --release --opt 3 --lto full sample.main -o sample
```

On Windows x64, use the Visual Studio x64 developer shell with the Windows SDK and LLVM on `PATH`. Run `blood pkg fetch` and `blood build --frozen --release --opt 2 sample.main -o sample.exe`, then `./sample.exe core`. Windows support is experimental.

For a temporary development server, run `nats-server -a 127.0.0.1 -p 4222 -js -sd ./sample-store` in another terminal with the NATS server installed. Use an isolated directory. Stop it with Ctrl+C when finished. The examples use `nats://127.0.0.1:4222` by default. Set `NATS_ADDR` to select a different test broker. Run them against disposable development data. The JetStream and store examples create and remove resources.

```sh
./sample core        # Hello from Blood!
./sample request     # blue has 7 in stock
./sample queue       # Drained 24 jobs from one queue group
./sample metrics     # Prometheus counters and gauges
./sample recovery    # Received before and after on the same subscription
./sample services    # A created 42, B created 43
./sample jetstream   # Confirmed order 42 at sequence 1
./sample publisher   # 32 confirmations for 32 orders
./sample worker      # 2 deliveries, one result at revision 1
./sample stores      # order 42 is paid
```

## Write an application

Use `examples/package.blood` and `examples/main.blood` as a starting point. Another package in this workspace needs `Dep { name: "nats", allow_ffi: true }` in its dependencies. A workspace needs the entire `lib` directory, including `lib/native`, as a member. Keep the toolchain pin when copying it. For a Git dependency, use the external capability grants in [lib/README.md](../lib/README.md). Run `blood map --sig 'nats.JetStream.*'` or `blood show --docs nats.with_shared` to explore the API.

- For a dedicated producer or consumer, use `with_client`. Own the socket in one task and call `poll` between reads when you need to process heartbeats or other traffic.
- For a long-lived service, use `with_shared`. It starts a scoped driver. Supply `Messaging.Shared(bus)` to application code, finish child tasks inside the scope and batch independent work when possible.
- A Core publish can be buffered. Flush to establish that the server processed preceding traffic. To confirm JetStream storage, check a publish acknowledgment. To confirm consumer acknowledgment, use `double_ack`.
- A timeout can leave an operation's outcome unknown. Use stable message IDs, bounded retries and application-level idempotency. Release readers, subscriptions, watchers and outstanding handles on every exit path.
- Client timeouts with `_ms` use milliseconds. JetStream wire durations use nanoseconds. The client limits a frame to 64 MiB. Brokers can impose lower limits.

## Deployment caveats

This package has no production-readiness or complete nats.go parity guarantee. Test the target cluster, trust roots, permissions, routing, backpressure and failure behavior. The Blood compiler is pre-alpha. Optimized builds can encounter an intermittent LLVM 23.1.5 assertion, including during full LTO. If you encounter it, try Clang and LLD 18 on Ubuntu 24.04. Consult the main workspace's verification, compatibility and benchmark notes before a deployment.

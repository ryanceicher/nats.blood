# NATS for Blood documentation

[Start with one message](../README.md#publish-and-subscribe) or [run an example](../examples/README.md). The dependency is [`nats`](../lib/README.md). Only the library and its native adapters are needed by your application.

## Build an application

| Task | Guide |
| --- | --- |
| Add `nats` to your project | [Git revision](../README.md#add-the-client-to-an-application) · [Local checkout](#install-from-a-local-checkout) · [Release tag](#install-from-a-tag) · [Starter archive](starter.md) |
| Build for Windows x64 | [From Linux, from Windows or as a dependency](windows.md) |
| Pick a connection and handle shutdown | [Direct and shared clients](client.md#which-connection-should-i-open) · [Failover](client.md#failover-and-shutdown) |
| Connect to a protected server | [TLS and authentication](security.md) · [Certificate rotation](security.md#rehearse-a-certificate-rotation) |
| Process messages reliably | [JetStream](client.md#jetstream) · [Lost receipts](client.md#when-a-receipt-goes-missing) · [KV, objects and backups](client.md#kv-objects-and-backups) |
| Choose limits and observe load | [Default budgets](client.md#default-budgets) · [Shared connection metrics](client.md#monitoring-a-shared-connection) |
| Look up a method or default | [Signatures](api.md) · [Types and fields](types.md) · [Go porting index](porting.md) |
| Explore commands interactively | [CLI walkthrough](cli.md#try-a-jetstream-order) · [Environment variables](cli.md#environment-reference) |

## Install from a local checkout

To try the latest committed library without a remote, run these commands at the top of a Git clone. Your working tree edits are excluded.

```sh
NATS_REPO="file://$(pwd)"
NATS_REV=$(git rev-parse HEAD)
cd "$(mktemp -d)"
```

In the same shell, continue with [the application setup](../README.md#add-the-client-to-an-application). For a shared application, use a Git URL accessible to everyone building the project. For a development broker, run `make server` from the checkout in a separate terminal. It listens on `127.0.0.1:4222`.

## Install from a tag

If your Git remote has a published release tag, set `NATS_REPO` to the Git URL and `NATS_TAG` to that tag. In your application directory, use these commands in place of the revision-based install. A version in the package manifest alone does not establish that a release exists.

```sh
blood toolchain use 0.0.30
blood pkg add "$NATS_REPO" --tag "$NATS_TAG" --path lib --name nats \
  --allow-ffi --caps Clock,Env,Fs,Net,Random,Scheduler
blood pkg lock
blood pkg fetch
```

Check the resolved commit in `package.lock` against the release notes. Commit the lockfile with `package.blood`.

## Upgrading to Blood 0.0.30

The [workspace](../workspace.blood) already selects [Blood 0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30). For an existing application, update the NATS revision and the application's own toolchain pin together. Direct NATS dependencies keep the same capabilities and `allow_ffi`. If you also depend on Blood's `crypto.awslc`, add `.Random` to that package's `Dep` or `Grant` capabilities before updating the lockfile. On Linux and macOS ARM64, check the [new Clang requirements](testing.md#choosing-clang).

Blood 0.0.30 refuses checkout pins below 0.0.30. On a trusted POSIX checkout, install the new toolchain and preview the migration with an explicit version. Substitute your previous version for `0.0.28` in both rewrite commands. Review the [0.0.29](https://github.com/anomalyco/blood/releases/download/v0.0.29/UPGRADE.md) and [0.0.30](https://github.com/anomalyco/blood/releases/download/v0.0.30/UPGRADE.md) migration notes first. If upgrading from an earlier version, check the sections below for manifest changes.

```sh
blood toolchain install 0.0.30
BLOOD_TOOLCHAIN=0.0.30 blood pkg update
BLOOD_TOOLCHAIN=0.0.30 blood pkg fetch
BLOOD_TOOLCHAIN=0.0.30 blood rewrite --to 0.0.30 --from 0.0.28
```

Review the manifest, lockfile and proposed rewrites. Commit any reviewed dependency edits before applying the rewrite, which expects a clean Git checkout. The rewrite updates the root pin. Address any manual migration notes before running `blood load .`. On Windows, [install the ZIP](windows.md#build-on-windows), run `blood toolchain use 0.0.30` and apply the source changes manually. The rewrite tool requires POSIX.

```sh
BLOOD_TOOLCHAIN=0.0.30 blood rewrite --to 0.0.30 --from 0.0.28 --apply
blood load .
blood check --frozen
blood lint --frozen
blood build --frozen
```

If the application has tests, also run `blood test --frozen`. For the [one-message example](../README.md#publish-and-subscribe), run `blood run --frozen` against a development broker instead.

If your application works with raw sockets, `std.os.from_raw` now needs `std.os.Libc`. The NATS client keeps socket ownership in `std.sys.Net`, including during Linux Multipath TCP setup. Applications using `nats.Network` need no new native permissions. Keep a single owner for each `std.sys.Poller` and share its waker across tasks.

Recheck tight [queue budgets](client.md#default-budgets) with representative payloads. Blood can reserve more space than requested for vectors and byte buffers. The shared publisher falls back to individual sends when the batch would exceed the command budget. A single message can still return `.Busy` if its reserved capacity plus headers and subjects exceeds `max_queued_bytes`.

### Upgrading from Blood 0.0.21

To check a trusted older revision with its original compiler, use a one-command override such as `BLOOD_TOOLCHAIN=0.0.21 blood check`.

- [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) moved the default workspace and package stores to the user cache. A warning about an ignored local `.blood/` directory is expected. Leave it in place if you still use the older compiler. [Since 0.0.24](https://github.com/anomalyco/blood/releases/tag/v0.0.24), `--frozen` combines locked dependencies and offline operation. It still permits cache writes.
- Generic helpers that forward decoded payloads may need [`std.Storable`](client.md#encoded-payloads-and-channels). Use [`event.error()`](../lib/client.blood) to inspect an event's cause. The compiler now enforces the privacy of `Event.cause` across package boundaries.
- Check shorthand field patterns against constants and unit variants. In `if packet is .Data { CODE }`, `CODE` now binds the incoming value. Write `.Data { CODE: CODE }` to compare it with the constant. Run `blood guide upgrading` for the migration tools and other language changes.

### Upgrading from Blood 0.0.26

Check transitive grants before running the upgrade commands. The [0.0.27 migration notes](https://github.com/anomalyco/blood/releases/download/v0.0.27/UPGRADE.md) cover the new compiler cache and manifest checks.

- A direct NATS dependency keeps its `Dep` capabilities and `allow_ffi`. It needs no extra grant.
- If the root manifest contains a transitive `Grant`, add `source` before changing the pin. The new compiler rejects a grant without a source even during `blood rewrite`. For a Git dependency use the exact URL and package path from the dependency declaration, without a revision or tag. For example, a grant through a wrapper might include `source: .Git { url: "https://github.com/ryanceicher/nats.blood.git", path: "lib" }`. Use `source: .Blood` for a compiler package. Keep the existing `via` path and permissions.
- The first-party `tls.Tls` and `crypto.Crypto` services are separate from the [NATS adapter](../lib/native). Existing `provide { nats.Network }` blocks still work.
- If your application forks a task that uses a stateful layer, install the layer outside that task scope or open a new scope inside the layer. Check generic repeat-fill constructors such as `Vec.filled` for the new `std.Clone` requirement, even at length zero.

### Upgrading from Blood 0.0.27

Read the [release notes](https://github.com/anomalyco/blood/releases/tag/v0.0.28) and [migration sheet](https://github.com/anomalyco/blood/releases/download/v0.0.28/UPGRADE.md). Update your application's NATS revision. If your application directly used `tls.openssl` or `crypto.openssl`, change those dependencies, transitive grants and providers to `tls.awslc` or `crypto.awslc` first. A direct dependency on `nats` keeps its existing permissions.

- **Native code.** TLS and NKey signing now use [AWS-LC](https://github.com/anomalyco/awslc/releases/tag/v5.19.0-1) through [Blood's archive pins](../lib/package.blood). Rebuild your application to update the linked library. The NATS adapter keeps TLS 1.2, mutual TLS and `tls_state` leaf fingerprints. Blood's [`tls.awslc` service](https://github.com/anomalyco/blood/blob/c28f09053cb2fdabfd3bd6ee6aa8222ad3614309/pkg/tls/awslc/README.md) handles TLS 1.3 only and exposes different peer metadata.
- **Trust.** `nats.Network` now includes `std.sys.TlsRoots.Live`. If you assemble the capabilities individually, provide `std.sys.TlsRoots` too. For a custom CA, move from `SSL_CERT_FILE` or `SSL_CERT_DIR` to [explicit PEM files](security.md#server-identity). Certificates marked as CAs cannot serve as broker leaves.
- **Offline builds.** `blood pkg lock` records the Git source. `blood pkg fetch` also caches the host's native archive. `--frozen`, `--offline` and `BLOOD_OFFLINE=1` prohibit downloading it. `--read-only-store` alone allows native downloads. The [Windows cross-build](windows.md#build-from-linux) uses a separate target archive.
- **Other changes.** If you use `std.cli.report` directly, a stdout failure other than a broken pipe now exits with status 1. Check exhaustive UI wheel patterns and telemetry headers in applications using those packages.

## Build from a checkout

The [workspace](../workspace.blood) contains the [`nats` library](../lib/README.md) and an [optional CLI](cli.md) at the root. `make build` builds the CLI as `./nats`. The [dependency list](../dependencies.md) separates application needs from contributor tools.

The primary build uses Linux x86-64, Blood 0.0.30, Clang, LLD and the pinned AWS-LC archive. The Linux release profile uses full link-time optimization. See [Windows x64](windows.md) for native and cross-build instructions. The [toolchain guide](testing.md#reproduce-ci) includes setup for Ubuntu.

- `make demo`, `make examples` and `make cli-demo` use Make, Python 3.11+ and Go. The first run installs NATS Server 2.15.4 under `bench/bin`. The Makefile uses `mise exec go@1.27.5` when available and otherwise uses `go` on your path.
- `make check` runs local checks without a broker. `make test` adds live clients and interoperability. See [testing](testing.md) for prerequisites and the [server matrix](testing.md#server-releases).
- `make suite-check` adds the C and Rust comparison clients. For that target, install CMake, curl, sha256sum, tar, and Rust with edition 2024, rustfmt and Clippy. See [benchmark setup](benchmarks.md#compare-four-clients).

## Evaluate or contribute

- [Supported behavior and limitations](parity.md) · [Go test results](conformance.md) · [Before a pilot](testing.md#before-a-production-pilot)
- [Compare with async-nats](benchmarks.md#compare-blood-with-async-nats) · [Run the four-client suite](benchmarks.md#compare-four-clients) · [Interpret measurements](benchmarks.md#conditions-and-interpretation)
- [Repository map](../CONTRIBUTING.md#where-to-change-things) · [Agent guidance](../AGENTS.md) · [Release process](releasing.md) · [Security policy](../SECURITY.md)

For an API lookup, run `python3 tools/api.py --go jetstream.Consumer.Fetch`, `python3 tools/api.py --type Options.max_pending_memory` or `blood map --sig 'nats.JetStream.*'` at the workspace root.

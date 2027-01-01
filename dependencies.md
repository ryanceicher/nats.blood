# Dependencies

Install [`nats`](lib/README.md) from `lib/`. The [library manifest](lib/package.blood) has no other Blood package dependencies. The CLI, test servers and comparison clients stay in this repository.

## For applications

| Stage | What you need |
| --- | --- |
| Fetch the source | Git for the [revision-based install](README.md#add-the-client-to-an-application), or a [starter archive](docs/starter.md) |
| Compile | [Blood 0.0.30](workspace.blood), [Clang](docs/testing.md#choosing-clang) 16+ on x64 or Clang 18+ (Apple Clang 17+) on Linux and macOS ARM64, C development headers and the [AWS-LC 5.19.0 archive](https://github.com/anomalyco/awslc/releases/tag/v5.19.0-1) fetched by Blood. Add LLD for the full LTO release profile. |
| Run | A reachable NATS server. Use a trusted system certificate store or an explicit CA bundle for TLS. Enable JetStream for streams, KV or Object Store. |

The [native adapters](lib/native) handle socket addresses, Linux Multipath TCP setup, TLS and NKey signing. The [package manifest](lib/package.blood) pins the same symbol-prefixed static AWS-LC archives as Blood's [`tls.awslc`](https://github.com/anomalyco/blood/blob/c28f09053cb2fdabfd3bd6ee6aa8222ad3614309/pkg/tls/awslc/README.md) on Linux (glibc) and macOS x64/ARM64 and Windows x64. The archive also contains Argon2, which the client does not link. A pin for a platform is not a test result. Read the [capability grants](lib/README.md#using-this-package) before adding the package.

Fetch the archive once per host with `blood pkg fetch` before working offline. A missing target archive fails the build. Applications need no system OpenSSL library. Rebuild to pick up AWS-LC fixes. When distributing a binary include `LICENSE.aws-lc` and `NOTICE.aws-lc` from the archive's `licenses/` directory.

The primary test platform is Linux x86-64. See [Linux ARM64](docs/testing.md#linux-arm64), [Windows x64](docs/windows.md) and the [tested server versions](docs/testing.md#server-releases).

## For contributors

| Task | Additional tools or fixtures |
| --- | --- |
| Build the CLI | GNU Make and LLD. The [root manifest](package.blood) builds `natscli` as `./nats` with `make build`. |
| Build for Windows x64 | [Native Windows or Linux cross-build](docs/windows.md). Native builds need the Microsoft SDK. The cross-build uses LLVM-MinGW and builds AWS-LC with CMake, Ninja, NASM and Perl. Wine tests add embedded Windows Python and the MSYS2 OpenSSL command for test certificates. |
| Run examples and integration tests | Bash, Python 3.11+, the OpenSSL command and [Go 1.27.5](bench/go.mod). The [Makefile](Makefile) installs disposable NATS Server binaries under `bench/bin/`. The primary broker is 2.15.4. |
| Check interoperability | [nats.go v1.56.0](bench/go.mod) and the [Go test fixtures](tests/authfixture/go.mod). See the [conformance guide](docs/conformance.md) for the port inventory. |
| Lint and package | [Ruff](tools/requirements-lint.txt) for the Python tools. The [distribution checks](docs/releasing.md) use Python 3.11.4+ with the tar extraction filter. |
| Compare clients | [nats.c 3.15.0](Makefile), [async-nats 0.53.0](bench/async-rust/Cargo.toml) and the Go client. Install CMake, OpenSSL development headers for nats.c, curl, tar, sha256sum and a Rust 2024 toolchain with Cargo, rustfmt and Clippy. |

The [CI setup](docs/testing.md#reproduce-ci) lists the Ubuntu packages and the commands used to verify the client.

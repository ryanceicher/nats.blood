# nats

A community [NATS](https://nats.io) client for Blood. This directory contains the entire library, its native adapters and its [Apache-2.0 license](LICENSE). The command-line application and the test server live outside this package.

## Using this package

Use Blood 0.0.30, Clang 16+ and C development headers. Linux and macOS ARM64 targets require Clang 18+ or Apple Clang 17+. Linux x86-64 is the primary platform. For experimental Windows x64 builds, use the Windows SDK and LLVM from a Visual Studio x64 developer shell. Set `NATS_REPO` to the Git URL of this repository and `NATS_REV` to its full commit ID. Run these commands in your application directory.

```sh
blood toolchain use 0.0.30
blood pkg add "$NATS_REPO" --rev "$NATS_REV" --path lib --name nats \
  --allow-ffi --caps Clock,Env,Fs,Net,Random,Scheduler
blood pkg lock
blood pkg fetch
```

Blood verifies and caches the [AWS-LC 5.19.0 archive](https://github.com/anomalyco/awslc/releases/tag/v5.19.0-1) selected by [the manifest](package.blood). Fetch it on each build host before using `--frozen`. Both TLS and NKey signing link statically. Rebuild after a library update. Keep the AWS-LC license and notice with distributed binaries.

A custom `ca_file` or `ca_files` bundle replaces system roots. Otherwise `nats.Network` provides `std.sys.TlsRoots.Live`. Set these options explicitly if you previously used `SSL_CERT_FILE` or `SSL_CERT_DIR`. Blood and the native bindings are experimental and unaudited. Do not use them in production.

Commit `package.blood` and `package.lock`. Review the pinned code before granting native access. The C adapters handle TLS, NKey signing, socket addresses and Linux Multipath TCP setup. The Blood client uses the clock for deadlines, randomness for identifiers, networking for connections and the scheduler for background work. Filesystem and environment access support local credentials and home-directory expansion. Your application supplies broker addresses and client options.

Run `blood show --docs nats.with_client` for a scoped connection or `blood show --docs nats.with_shared` for a long-running service. See the repository README for a complete application, supported features and known limits. This is an experimental community client. Test failure and recovery on your own infrastructure before adopting it.

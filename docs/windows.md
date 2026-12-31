# Windows x64

Windows support is experimental. [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28) targets 64-bit Windows 10 and 11. The first local checks used Windows executables under Wine 11.23. The [manual Windows CI job](../.github/workflows/ci.yml) runs the native compiler and SDK on a Windows host. Check its result for the revision you intend to use.

| Goal | Command |
| --- | --- |
| Build the Windows CLI on Linux x86-64 | `make windows` |
| Cross-compile [your application](#cross-compile-a-blood-application) | `python3 /path/to/nats.blood/tools/windows.py --app hello.main` from the application directory |
| Exercise Windows clients and servers on Linux | `make windows-test` |
| Build on Windows x64 | `python tools/windows.py` |
| Run the native Windows suite | `python tools/windows.py --test` |
| Enable the [local Git checks](../CONTRIBUTING.md#local-git-checks) on Windows | `python -m tools.hooks --install` |

Use the repository root unless the command specifies the application directory. Both CLI builds place `nats.exe` and license notices in `dist/windows-x86_64/`. The executable includes AWS-LC 5.19.0 for TLS and NKey signing. Rebuild it to pick up library updates. The [release archives](releasing.md) contain source. These commands work locally.

## Test on a Windows runner

From GitHub, open **Actions → CI → Run workflow**, select the branch and tick **Run only the native Windows x64 job** (`windows_only`). This starts one [standard Windows runner](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) and skips the Linux matrix. The full manual run also includes Windows. Pushes and pull requests use Linux. The workflow has read-only repository permissions and no publish step.

## Build from Linux

Start with the [Linux compiler setup](testing.md#reproduce-ci). Install Python 3.11+, curl, GNU tar, xz, CMake, Ninja, NASM and Perl. On a Linux x86-64 host run

```sh
make windows
file dist/windows-x86_64/nats.exe
```

The [cross-build](../tools/windows_cross.py) uses Blood to generate Windows LLVM IR, C headers and the executable manifest. [LLVM-MinGW 20261215](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261215) compiles that IR and the three NATS C adapters. The executable targets baseline x86-64 and uses the Windows Universal C Runtime.

Blood's [Windows archive](https://github.com/anomalyco/awslc/releases/tag/v5.19.0-1) contains Microsoft C++ objects. The MinGW cross-build compiles [the same AWS-LC revision](https://github.com/aws/aws-lc/tree/99ba05918ab9a80159d7404f8aefc2c21fb668ed) from a SHA-256-pinned source archive with the symbol prefix headers from Blood. The [native Windows build](#build-on-windows) links the Microsoft libraries directly.

Add zstd, Wine with 64-bit support and [Go 1.27.5](../bench/go.mod) to run the suite. The Makefile uses `mise exec` when available. Wine needs to be able to create a fresh prefix without a desktop session. Only the test fixtures use the MSYS2 OpenSSL command to generate certificates.

```sh
make windows-test
```

The runner creates a disposable Wine prefix and launches [Windows Python](https://www.python.org/downloads/release/python-31410/), Windows builds of the Go peers, NATS Server and the Blood programs. The test brokers listen on loopback and use temporary data. Wine provides a compatibility layer. Native scheduling, terminal behavior and Windows access controls need separate validation on Windows.

The first build downloads LLVM-MinGW and the AWS-LC sources to `$XDG_CACHE_HOME/nats-blood/windows` or `~/.cache/nats-blood/windows`. Each use checks the pinned SHA-256 digests before extraction. Keep the downloads to reuse them. For example, `make windows ARGS="--jobs 2 --cache /tmp/nats-toolchains"` limits concurrent compilers. The Go module cache is separate. Run Blood commands in sequence.

`blood pkg fetch` caches the host archive. On Linux the first cross-build also asks Blood to emit the repository CLI for the Windows target to fetch the Windows archive. Keep both the tool downloads and Blood's package cache for offline builds. `BLOOD_OFFLINE=1` controls Blood only.

## Cross-compile a Blood application

On Linux x86-64, [add the client to your application](../README.md#add-the-client-to-an-application). Use a checkout of this repository at the same revision as the dependency. For the README application, run these commands from the directory containing its `package.lock`.

```sh
blood pkg fetch
blood check --frozen
python3 /path/to/nats.blood/tools/windows.py --app hello.main
file dist/windows-x86_64/hello.exe
```

Replace `hello.main` with your application's entry point. The builder runs `blood build --frozen`, targets Windows and places the executable in the application's own `dist/windows-x86_64/` directory. Keep the dependency license notices with the executable and supply your application's license separately.

This route supports single-package applications where NATS supplies the only native code. It checks all three C adapters against the checkout before compiling them. Applications with additional native libraries should use the Windows SDK and their own link configuration.

## Build on Windows

Use an x64 Visual Studio Developer PowerShell session with the C++ desktop workload, the Windows 10 or 11 SDK, LLVM with Clang and LLD, Python 3.11+ and PowerShell 7. See [Blood's Windows prerequisites](https://github.com/anomalyco/blood/blob/c3b7430d145ebedb7248e0b92a86780d14c8c211/docs/windows-bootstrap.md). Keep LF line endings in the checkout.

The [installer](../tools/install-blood.ps1) verifies the pinned release ZIP and requires a new destination. Set `BLOOD_ARCHIVE` to an existing ZIP to use a local copy.

```powershell
$blood = Join-Path $env:LOCALAPPDATA 'nats-blood-0.0.28'
./tools/install-blood.ps1 $blood
$env:PATH = "$blood\bin;$env:PATH"
python tools/windows.py
./dist/windows-x86_64/nats.exe --version
```

The [builder](../tools/windows.py) runs `blood pkg fetch` and then builds with `--frozen`. To run the native suite, also put Git, Go 1.27.5 and the OpenSSL command on `PATH`, then run `python tools/windows.py --test`.

With a development server on loopback you can try a round trip in PowerShell.

```powershell
$env:NATS_ADDR = '127.0.0.1:4222'
./dist/windows-x86_64/nats.exe demo
```

## Use the library in a Windows application

The public package is the same [`lib/` dependency](../lib/README.md). Use an x64 developer shell. To target baseline x86-64 set

```powershell
$env:BLOOD_CPU = 'x86-64'
```

Use the Microsoft SDK headers for this build. Blood checks the preprocessed C of external packages and rejects inline assembly on this target. Substituting MinGW headers can trigger that check even on a standard C include. The [Linux cross-build](#cross-compile-a-blood-application) compiles the emitted Windows IR and adapters separately.

Set `NATS_REPO` to the Git URL and `NATS_REV` to a reviewed full commit ID. Run the following in the application workspace and keep its lockfile.

```powershell
blood toolchain use 0.0.28
blood pkg add "$env:NATS_REPO" --rev "$env:NATS_REV" --path lib --name nats --allow-ffi --caps Clock,Env,Fs,Net,Random,Scheduler
blood pkg lock
blood pkg fetch
blood build --frozen
```

The [manifest](../lib/package.blood) links `anomaly_awslc_ssl.lib` and `anomaly_awslc_crypto.lib` statically. No vcpkg setup or OpenSSL DLLs are required. When distributing binaries include the AWS-LC license and notice from the archive. The CLI builder copies them to `licenses/AWS-LC/`.

## Coverage and limits

- The suite checks [ten examples](../tests/examples.py), two-way interoperability with Go, [socket addresses](../tests/test_core.py), [TLS](../tests/test_tls.py), [credentials](../tests/test_auth.py), WebSocket, reconnects, JetStream, KV and Object Store. The native job also runs Blood checks and unit tests. It [installs the package](../tests/downstream.py) in two new applications by Git revision and tag, checks the frozen lockfile and runs the results. Linux remains the platform for the full [conformance suite](conformance.md), sanitizers and performance measurements.
- Linux Multipath TCP requests fall back to TCP. Windows uses the actual Winsock handle while reading a local address. A failed send can leave delivery uncertain. The client discards an ambiguous offline batch to avoid replay.
- Windows system trust comes from `std.sys.TlsRoots`. Set `NATS_CA_FILE` or the library's `ca_file` for an explicit PEM bundle. See the [trust settings](security.md#server-identity). Credential paths accept `~/`, `~\`, `$HOME/` and `$HOME\`. The home directory is `USERPROFILE` with a fallback to `HOME`.
- For large or binary payloads, use `-` to read stdin or a file where supported. Keep backup and credential files in a directory with restricted Windows permissions. The POSIX mode-bit assertions apply on Unix.
- **Reusing a stream name on a Windows server can expose old messages.** In a Windows 11 test with NATS Server 2.15.4, deleting a file-backed stream with an active durable consumer and recreating it under the same name sometimes restored earlier messages. This happened with raw NATS requests even after the server confirmed deletion and reported the stream missing. Use a fresh stream name when the new stream must start empty. Check the server OS regardless of where the client runs.
- The Wine fixture uses memory-backed streams for snapshot restore. Under Wine, NATS Server 2.15.4 intermittently returned a sharing violation renaming its own file-store directory. Native Windows and Linux jobs exercise file-backed restore. The Windows CLI also completed file-backed restores against a Linux broker.
- The test runner reports host-specific skips for POSIX pseudoterminals, Bash scripts, Unix devices, Linux socket diagnostics and signal-based broker reload. Validate a deployment on its actual Windows version before relying on it.

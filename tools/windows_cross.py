"""Build Blood's Windows IR with LLVM-MinGW on a Linux x86-64 host."""
import hashlib
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZipFile

TARGET = "x86_64-pc-windows-msvc"
LLVM = (
    "https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/"
    "llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64.tar.xz",
    "7f4e94c4c3a22644d55d161c15c3c0cb4aae2373a83af87e460bb8c0af7058be",
)
AWS_COMMIT = "99ba05918ab9a80159d7404f8aefc2c21fb668ed"
AWS_SOURCE = (
    f"https://codeload.github.com/aws/aws-lc/tar.gz/{AWS_COMMIT}",
    "7580d3eae309b7215d3b73ac91f305c18bb87d82d854ed5b0846ad8e757b3e6e",
)
# Used only to issue temporary certificates for the Windows test suite.
OPENSSL_CLI = (
    "https://repo.msys2.org/mingw/ucrt64/mingw-w64-ucrt-x86_64-openssl-4.1.1-3-any.pkg.tar.zst",
    "1359ca71bb15cabd8104a0421eaf88af72e3fbaec56c8789fcb28678908e9a12",
)
PYTHON = (
    "https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip",
    "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159",
)


def archive(cache, package):
    """Check both downloaded and pre-seeded files before extraction."""
    url, expected = package
    name = url.rsplit("/", 1)[1]
    target = cache / name
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        source = target
        if not target.exists():
            print(f"Downloading {name}", flush=True)
            source = Path(tmp) / name
            subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https", "--fail", "--location",
                            "--silent", "--show-error", "--retry", "3", "--connect-timeout", "20",
                            "--max-time", "600", "-o", source, url], check=True)
        with source.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"SHA-256 mismatch for {name} in {cache}")
        if source != target:
            source.replace(target)
    return target


def unpack(cache, work, aws, jobs):
    """Build the same AWS-LC revision for MinGW's C++ ABI with Blood's symbol prefixes."""
    metadata = json.loads((aws / "metadata.json").read_text())
    upstream = metadata["upstream"]["aws-lc"]
    if (metadata["target"] != "windows-x64" or upstream["commit"] != AWS_COMMIT
            or upstream["symbol_prefix"] != "anomaly_awslc"):
        raise ValueError("cross-build and Blood Windows AWS-LC versions disagree")
    toolchain = work / "llvm-mingw"
    toolchain.mkdir()
    subprocess.run(["tar", "--no-same-owner", "--strip-components=1", "-xJf", archive(cache, LLVM),
                    "-C", toolchain], check=True)
    source = work / "aws-lc"
    source.mkdir()
    subprocess.run(["tar", "--no-same-owner", "--strip-components=1", "-xzf", archive(cache, AWS_SOURCE),
                    "-C", source], check=True)
    build = work / "aws-build"
    prefix = toolchain / "bin/x86_64-w64-mingw32"
    flags = f'-march=x86-64 "-ffile-prefix-map={work}=."'
    env = dict(os.environ, PATH=f"{toolchain / 'bin'}{os.pathsep}{os.environ['PATH']}")
    subprocess.run([
        "cmake", "-S", source, "-B", build, "-G", "Ninja", "-DCMAKE_SYSTEM_NAME=Windows",
        "-DCMAKE_SYSTEM_PROCESSOR=x86_64", f"-DCMAKE_C_COMPILER={prefix}-clang",
        f"-DCMAKE_CXX_COMPILER={prefix}-clang++", f"-DCMAKE_RC_COMPILER={prefix}-windres",
        f"-DCMAKE_C_FLAGS={flags}", f"-DCMAKE_CXX_FLAGS={flags}", "-DCMAKE_BUILD_TYPE=Release",
        "-DBUILD_SHARED_LIBS=OFF", "-DBUILD_TESTING=OFF", "-DBUILD_TOOL=OFF", "-DBUILD_LIBSSL=ON",
        "-DDISABLE_CPU_JITTER_ENTROPY=ON", "-DDISABLE_GO=ON", "-DBORINGSSL_PREFIX=anomaly_awslc",
        f"-DBORINGSSL_PREFIX_HEADERS={aws / 'include'}",
    ], env=env, check=True)
    subprocess.run(["cmake", "--build", build, "--target", "ssl", "--parallel", str(jobs)],
                   env=env, check=True)
    return toolchain, build


def client_sources(ir):
    """Only the matching NATS adapters have known compiler flags and libraries."""
    expected = Path(__file__).resolve().parents[1] / "lib/native"
    native = sorted((ir / "native").rglob("*.c"))
    if [p.name for p in native] != ["address.c", "sign.c", "tls.c"]:
        raise ValueError("expected only the three NATS native sources")
    if any(p.read_bytes() != (expected / p.name).read_bytes() for p in native):
        raise ValueError("use tools/windows.py from the same revision as the NATS dependency")
    return native


def client_headers(ir):
    """Blood numbers native include directories across all packages in the app."""
    prefixes = list((ir / "native").glob("inc-*/openssl/boringssl_prefix_symbols.h"))
    if len(prefixes) != 1 or not prefixes[0].with_name("ssl.h").is_file():
        raise ValueError("expected one prefixed AWS-LC include directory in the Windows IR")
    return prefixes[0].parents[1]


def build(toolchain, aws_build, entry, output, jobs):
    """Compile independent IR shards in parallel. Only Blood creates the Windows IR."""
    cc = toolchain / "bin/x86_64-w64-mingw32-clang"
    with tempfile.TemporaryDirectory() as temp:
        ir = Path(temp) / "ir"
        subprocess.run(["blood", "build", "--frozen", "--release", "--target", TARGET,
                        "--emit-ir", entry, "-o", ir], check=True)
        manifest = (ir / "MANIFEST.txt").read_text().splitlines()
        if manifest[:3] != ["schema: b2.seed.ir.v1", f"entry: {entry}", f"target: {TARGET}"]:
            raise ValueError("unexpected Blood IR format or target")
        # The MinGW driver selects the UCRT and Windows x64 calling convention.
        # Leave the Windows code in the IR intact and compile C with the same driver.
        shards = sorted(ir.glob("*.ll"))
        native = client_sources(ir)
        headers = client_headers(ir)
        if not shards:
            raise ValueError("missing Windows IR")

        def compile_source(source):
            obj = source.with_suffix(".obj")
            flags = (["-Wno-override-module", "-ffp-contract=off"] if source.suffix == ".ll" else
                     ["-std=c11", "-fno-strict-aliasing", "-D_WIN32_WINNT=0x0A00", "-I", headers,
                      "-Wall", "-Wextra", "-Wpedantic", "-Werror"])
            subprocess.run([cc, "-O2", "-march=x86-64", "-ffunction-sections", "-fdata-sections",
                            "-mno-incremental-linker-compatible", *flags, "-c", source, "-o", obj], check=True)
            return obj

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            objects = list(pool.map(compile_source, shards + native))
        # The MSVC prefix list includes the SDK's inline gai_strerrorA.
        # MinGW supplies this Winsock function out of line in libws2_32.
        subprocess.run([cc, "-fuse-ld=lld", "-o", output, *objects, ir / "blood0.res",
                        "-Wl,--stack,8388608,--gc-sections,--no-insert-timestamp",
                        "-Wl,--Xlink=/alternatename:anomaly_awslc_gai_strerrorA=gai_strerrorA",
                        aws_build / "ssl/libssl.a", aws_build / "crypto/libcrypto.a", "-static", "-lc++",
                        "-lsynchronization", "-lws2_32", "-ladvapi32", "-lbcrypt", "-luser32"], check=True)


@contextmanager
def wine_runner(cache, work):
    """Run Windows Python, Go peers and client in an isolated Wine prefix."""
    python = work / "python"
    subprocess.run(["tar", "--no-same-owner", "-xf", archive(cache, OPENSSL_CLI), "-C", work, "ucrt64"],
                   check=True)
    openssl = work / "ucrt64"
    with ZipFile(archive(cache, PYTHON)) as package:
        package.extractall(python)
    # The embeddable interpreter otherwise ignores the repository on PYTHONPATH.
    (python / "python314._pth").unlink()
    home = work / "home"
    home.mkdir()
    env = dict(os.environ, WINEPREFIX=str(work / "prefix"), WINEARCH="win64", WINEDEBUG="-all", BENCH_WINE="1",
               LIBGL_ALWAYS_SOFTWARE="1",
               WINEDLLOVERRIDES="winemenubuilder.exe=d;mscoree,mshtml=d", HOME=str(home),
               XDG_CONFIG_HOME=str(home / ".config"), XDG_CACHE_HOME=str(home / ".cache"),
               XDG_DATA_HOME=str(home / ".local/share"))
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "PYTHONHOME", "WINEPATH"):
        env.pop(key, None)

    def winpath(path):
        return subprocess.check_output(["winepath", "-w", path], env=env, text=True).strip()

    try:
        subprocess.run(["wine", "cmd", "/c", "ver"], check=True, env=env)
        # Only the temporary certificate generator needs the OpenSSL tools.
        env["BENCH_OPENSSL"] = winpath(openssl / "bin/openssl.exe")
        env["BENCH_OPENSSL_CONF"] = winpath(openssl / "etc/ssl/openssl.cnf")
        yield ["wine", python / "python.exe"], env
    finally:
        subprocess.run(["wineserver", "-k"], env=env, check=False)
        subprocess.run(["wineserver", "-w"], env=env, check=True)

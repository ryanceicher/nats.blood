"""Build and optionally exercise the Windows x64 client on Windows or Linux."""
import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__:
    from . import awslc, windows_cross
else:
    import awslc
    import windows_cross

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bench/bin"
NATIVE = os.name == "nt"


def command(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def build_peers(work):
    """Use the same Go programs and broker release as make test."""
    env = dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
    if NATIVE:
        env["GOBIN"] = str(BIN)
    else:
        # Cross-target go install requires an unset GOBIN and creates a subdirectory.
        env.pop("GOBIN", None)
        env["GOMODCACHE"] = subprocess.check_output(["go", "env", "GOMODCACHE"], text=True).strip()
        env["GOPATH"] = str(work / "go")
    command("go", "install", "github.com/nats-io/nats-server/v2@v2.15.4", env=env)
    if not NATIVE:
        shutil.copy2(work / "go/bin/windows_amd64/nats-server.exe", BIN)
    for module, target, name in [("bench", ".", "go-nats"), ("bench", "./interop", "interop"),
                                 ("tests/authfixture", ".", "authfixture")]:
        command("go", "build", "-buildvcs=false", "-o", BIN / f"{name}.exe", target, cwd=ROOT / module, env=env)


def exercise(python, env):
    env = dict(env, PYTHONPATH=".", PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    command(*python, "tests/examples.py", "bench/bin/sample.exe", env=env)
    command(*python, "bench/run.py", "test", "--interop-only", env=env)
    command(*python, "-m", "unittest", "discover", "-s", "tests", "-v", env=env)
    if NATIVE:
        command(*python, "tests/downstream.py", env=env)


def windows_archive(work):
    """pkg fetch targets the host. Ask Blood to stage Windows headers on Linux too."""
    if NATIVE:
        command("blood", "pkg", "fetch")
    try:
        return awslc.installed("windows-x64")
    except FileNotFoundError:
        if NATIVE:
            raise
    # Only the repository's own entry point can fetch the target archive.
    # All subsequent builds, especially a consuming application, stay frozen.
    command("blood", "build", "--dev", "--target", windows_cross.TARGET, "--emit-ir",
            "natscli.main", "-o", work / "prefetch", cwd=ROOT)
    return awslc.installed("windows-x64")


def copy_notice(source, destination):
    """Replace a previous build's notice without inheriting a read-only source mode."""
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / destination.name
        shutil.copyfile(source, staged)
        # Windows refuses to replace files marked read-only by earlier builds.
        if os.name == "nt" and not destination.is_symlink() and destination.is_file():
            if not os.access(destination, os.W_OK) and destination.stat().st_nlink == 1:
                destination.chmod(0o644)
        staged.replace(destination)


def copy_notices(aws, output, *, app=False):
    nats = output / "licenses/nats" if app else output
    nats.mkdir(parents=True, exist_ok=True)
    for name in ("LICENSE", "NOTICE"):
        copy_notice(ROOT / "lib" / name, nats / name)
    folder = output / "licenses/AWS-LC"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("LICENSE.aws-lc", "NOTICE.aws-lc"):
        copy_notice(aws / "licenses" / name, folder / name)
    # The Windows release puts blood.exe in bin/. The Linux archive is flat.
    release = Path(shutil.which("blood")).resolve().parent
    if NATIVE:
        release = release.parent
    notices = ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt")
    if all((release / name).is_file() for name in notices):
        folder = output / "licenses/Blood"
        folder.mkdir(parents=True, exist_ok=True)
        for name in notices:
            copy_notice(release / name, folder / name)
    else:
        print("Blood notices unavailable. Include the three license files from the toolchain archive before sharing.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.set_defaults(app=None)
    parser.add_argument("--test", action="store_true", help="also build and run the Windows integration suite")
    if not NATIVE:
        cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        parser.add_argument("--cache", type=Path, default=cache / "nats-blood/windows", help="verified archive cache")
        parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 6), help="parallel Clang workers")
        parser.add_argument("--app", metavar="NAME.main", help="build a locked application in the current directory")
    args = parser.parse_args()
    if platform.machine().lower() not in {"amd64", "x86_64"} or (not NATIVE and sys.platform != "linux"):
        parser.error("build on x86-64 Windows or Linux")
    if not NATIVE and args.jobs < 1:
        parser.error("--jobs must be positive")
    if not NATIVE:
        for tool in ("cmake", "ninja", "nasm", "perl", "tar", "curl"):
            if not shutil.which(tool):
                parser.error(f"the Linux cross-build requires {tool} on PATH")
    if args.app is not None:
        if args.test or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*\.main", args.app):
            parser.error("use --app NAME.main without --test")
        if not Path("package.lock").is_file():
            parser.error("run --app in the application directory after blood pkg lock and blood pkg fetch")
    else:
        os.chdir(ROOT)
    if args.test:
        for tool in (["go", "openssl", "git"] if NATIVE else ["go", "wine", "winepath", "wineserver"]):
            if not shutil.which(tool):
                parser.error(f"--test requires {tool} on PATH")

    os.environ["BLOOD_CPU"] = "x86-64"
    command("blood", "--version")
    output = Path.cwd() / "dist/windows-x86_64"
    output.mkdir(parents=True, exist_ok=True)
    name = args.app.removesuffix(".main") if args.app else "nats"
    programs = [(args.app or "natscli.main", output / f"{name}.exe")]
    if args.test:
        BIN.mkdir(parents=True, exist_ok=True)
        programs.extend([("verify.main", BIN / "verify.exe"), ("sample.main", BIN / "sample.exe")])

    with tempfile.TemporaryDirectory(prefix="nats-windows-") as tmp:
        work = Path(tmp)
        aws = windows_archive(work)
        if NATIVE:
            if args.test:
                command(sys.executable, "-W", "error", "-m", "tools.checks")
            for entry, path in programs:
                command("blood", "build", "--frozen", "--release", "--opt", "2", entry, "-o", path)
        else:
            toolchain, aws_build = windows_cross.unpack(args.cache, work, aws, args.jobs)
            for entry, path in programs:
                windows_cross.build(toolchain, aws_build, entry, path, args.jobs)
            copy_notice(toolchain / "LICENSE.TXT", output / "LICENSE-LLVM-MinGW.txt")
        copy_notices(aws, output, app=bool(args.app))
        print(f"Built {programs[0][1]}", flush=True)
        if args.test:
            build_peers(work)
            if NATIVE:
                exercise([sys.executable], os.environ)
            else:
                with windows_cross.wine_runner(args.cache, work) as (python, env):
                    exercise(python, env)


if __name__ == "__main__":
    main()

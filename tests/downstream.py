"""Build the README and examples as external users of the Git package."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from bench.run import EXE, server
from tools import awslc
from tools.starter import ROOT, metadata, package_files

CAPABILITIES = ("Clock", "Env", "Fs", "Net", "Random", "Scheduler")
PACKAGE_OPTIONS = ("--path", "lib", "--name", "nats", "--allow-ffi", "--caps", ",".join(CAPABILITIES))


def toolchain():
    workspace = (ROOT / "workspace.blood").read_text()
    pins = re.findall(r'^\s*toolchain:\s*"([^"]+)"\s*$', workspace, re.M)
    if len(pins) != 1:
        raise ValueError("expected one Blood toolchain pin in workspace.blood")
    pin = pins[0]
    if f"version={pin}" not in (ROOT / "tools/install-blood.sh").read_text().splitlines():
        raise ValueError("workspace and CI toolchain versions disagree")
    return pin


def documented_app(pin, version):
    revision = '"$NATS_REPO" --rev "$NATS_REV"'
    installs = {
        "README.md": revision,
        "lib/README.md": revision,
        "docs/windows.md": '"$env:NATS_REPO" --rev "$env:NATS_REV"',
        "docs/README.md": '"$NATS_REPO" --tag "$NATS_TAG"',
        "docs/releasing.md": f"github:ryanceicher/nats.blood@v{version}",
    }
    for name, ref in installs.items():
        path = ROOT / name
        text = path.read_text().replace("\\\n", " ")
        add = f'blood pkg add {ref} {" ".join(PACKAGE_OPTIONS)}'
        if f"blood toolchain use {pin} {add} blood pkg lock blood pkg fetch" not in " ".join(text.split()):
            raise ValueError(f"Review the installation command in {path}")
    blocks = re.findall(r"^```blood\n(namespace hello\n.*?)^```$", (ROOT / "README.md").read_text(), re.M | re.S)
    if len(blocks) != 1:
        raise ValueError("expected one standalone hello application in README.md")
    return blocks[0]


def fixture(repo, version):
    """A throwaway repository includes current local edits. Never tag the checkout."""
    repo.mkdir()
    # A commit hook may pass GIT_DIR or GIT_INDEX_FILE for the original worktree.
    local_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    local_env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    # Exercise --path lib in the presence of the root CLI and sibling packages.
    # Copy only source files so this works in an extracted release as well.
    for name in ("workspace.blood", "package.blood", "main.blood", "README.md", "LICENSE", "NOTICE"):
        shutil.copyfile(ROOT / name, repo / name)
    for directory in ("lib", "cli", "examples", "integration", "tests/probe"):
        for name, data in package_files(directory):
            dest = repo / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(data)

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", "-c", "tag.gpgSign=false",
             *args], cwd=repo, env=local_env, text=True,
        ).strip()

    git("init", "--quiet", "-b", "main")
    git("add", "--force", ".")
    git("commit", "--quiet", "-m", "Package fixture")
    git("tag", "v" + version)
    return git("rev-parse", "HEAD")


def check_contents(app, package):
    expected = {name.removeprefix("lib/"): data for name, data in package_files("lib")}
    if not {"LICENSE", "NOTICE", "README.md", "package.blood"} <= expected.keys():
        raise ValueError("library sources must include the license, notices, README and manifest")
    actual = {p.relative_to(package).as_posix(): p for p in package.rglob("*") if p.is_file()}
    if actual.keys() != expected.keys():
        missing = sorted(expected.keys() - actual.keys())
        extra = sorted(actual.keys() - expected.keys())
        raise ValueError(f"installed files differ from lib/ (missing {missing}, extra {extra})")
    for name, data in expected.items():
        if actual[name].read_bytes() != data:
            raise ValueError(f"installed file differs from lib/{name}")
    print(f"Verified all {len(expected)} library files in {app.name}", flush=True)


def install(app, repo, revision, version, pin, *, tag=False):
    # Give each consumer a cold cache outside its checkout. Never reuse
    # an existing Git package to satisfy an installation or offline check.
    cache = app.with_name(app.name + "-packages")
    env = dict(os.environ, BLOOD_PKG_CACHE=str(cache))

    def blood(*args, capture=False):
        return subprocess.run(["blood", *args], cwd=app, env=env, check=True, text=True,
                              stdout=subprocess.PIPE if capture else None).stdout

    blood("toolchain", "use", pin)
    actual = blood("--version", capture=True)
    if actual.split()[:2] != ["blood", pin]:
        raise ValueError(f"expected Blood {pin} in {app.name}, got {actual.strip()}")
    ref = ["--tag", "v" + version] if tag else ["--rev", revision]
    blood("pkg", "add", repo.as_uri(), *ref, *PACKAGE_OPTIONS)
    blood("pkg", "lock")
    lock = (app / "package.lock").read_text()
    for expected in [f'commit: "{revision}"', f'version: "{version}"', 'hash: "blake3:', 'path: "lib"']:
        if expected not in lock:
            raise ValueError(f"missing {expected} from {app.name}/package.lock")
    target = awslc.host()
    digest = awslc.digest(target)
    cold = subprocess.run(["blood", "pkg", "fetch", "--offline"], cwd=app, env=env, text=True, capture_output=True)
    if cold.returncode != 1 or digest not in cold.stderr or "not cached" not in cold.stderr:
        raise ValueError(f"expected an offline refusal for uncached {target} AWS-LC, got {cold}")
    # Reuse just the compiler-verified archive when running without network
    # access. A cold machine takes the regular download path.
    try:
        native = awslc.installed(target)
    except FileNotFoundError:
        pass
    else:
        shutil.copytree(native, cache / "native" / digest)
    blood("pkg", "fetch")
    blood("pkg", "fetch", "--offline")
    info = json.loads(blood("pkg", "info", "nats", "--json", capture=True))
    if info["deps"] or lock.count("LockedDep {") != 1:
        raise ValueError(f"expected nats as the only dependency of {app.name}")
    if not info["allow_ffi"] or set(info["caps"]) != set(CAPABILITIES):
        raise ValueError(f"unexpected native or capability grants for {app.name}")
    package = Path(info["cache_path"])
    if not info["cached"] or not package.resolve().is_relative_to(cache.resolve()):
        raise ValueError(f"expected nats in the isolated package cache for {app.name}")
    if f'hash: "{info["source"]["hash"]}"' not in lock:
        raise ValueError(f"installed package hash differs from {app.name}/package.lock")
    check_contents(app, package)
    blood("check", "--frozen")
    if lock != (app / "package.lock").read_text():
        raise ValueError("offline verification changed the lockfile")
    return str(cache)


def main():
    prefix, _ = metadata()
    version = prefix.removeprefix("blood-nats-")
    pin = toolchain()
    source = documented_app(pin, version)
    with tempfile.TemporaryDirectory(prefix="blood-consumer-") as temp:
        work = Path(temp)
        repo = work / "upstream"
        revision = fixture(repo, version)

        subprocess.run(["blood", "new", "hello"], cwd=work, check=True)
        hello = work / "hello"
        (hello / "main.blood").write_text(source)
        cache = install(hello, repo, revision, version, pin)
        with server() as env:
            env["BLOOD_PKG_CACHE"] = cache
            output = subprocess.check_output(["blood", "run", "--frozen"], cwd=hello, env=env, text=True, timeout=180)
            if output.strip() != "Hello from Blood!":
                raise ValueError(f"unexpected README output {output!r}")
        print("README round trip passed using a Git revision", flush=True)

        samples = work / "sample"
        samples.mkdir()
        for path in (ROOT / "examples").glob("*.blood"):
            if path.name != "package.blood":
                shutil.copyfile(path, samples / path.name)
        (samples / "package.blood").write_text('Package {\n    name: "sample"\n    entry: "sample.main"\n}\n')
        cache = install(samples, repo, revision, version, pin, tag=True)
        binary = samples / f"sample{EXE}"
        subprocess.run(["blood", "build", "--dev", "--frozen", "-o", binary], cwd=samples,
                       env=dict(os.environ, BLOOD_PKG_CACHE=cache), check=True)
        subprocess.run([sys.executable, "tests/examples.py", binary], cwd=ROOT, check=True)
        print("All sample modes passed using a Git tag")


if __name__ == "__main__":
    main()

"""Stage local source distributions from Git HEAD. Never tag, sign or upload."""
import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from .repo import check, git
from .starter import ROOT, archive_bytes, version_of


def snapshot(data):
    """Remove Git and host-specific tar metadata. Preserve file contents and executable bits."""
    files = {}
    executables = set()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for entry in archive:
            if entry.isdir():
                continue
            if not entry.isfile() or entry.name in files:
                raise ValueError(f"expected a unique regular file at {entry.name!r}")
            files[entry.name] = archive.extractfile(entry).read()
            if entry.mode & 0o111:
                executables.add(entry.name)
    return files, executables


def source_archive(revision):
    check(revision)
    raw = git("-c", "tar.umask=0022", "archive", "--format=tar", revision)
    files, executable = snapshot(raw)
    tracked = git("ls-tree", "-rz", "--name-only", revision).decode().split("\0")[:-1]
    if set(tracked) != files.keys():
        raise ValueError("the source archive must include exactly the tracked files")
    version = version_of(files["lib/package.blood"].decode())
    prefix = f"blood-nats-{version}-source"
    return version, prefix, archive_bytes(prefix, files.items(), executable)


def distributions(revision, check):
    version, prefix, source = source_archive(revision)
    with tempfile.TemporaryDirectory(prefix="blood-release-") as temp:
        with tarfile.open(fileobj=io.BytesIO(source), mode="r:gz") as archive:
            archive.extractall(temp, filter="data")
        tree = Path(temp) / prefix
        # No Git state, package store, prior fixtures or untracked files from the checkout.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "NATS_", "BENCH_"))}
        if check:
            env["BLOOD_NO_VERDICT_CACHE"] = "1"
            subprocess.run(["make", "test", "demo", "docs-check", "conformance-check",
                            "starter-check", "package-check"], cwd=tree, env=env, check=True)
        else:
            subprocess.run([sys.executable, "tools/starter.py"], cwd=tree, env=env, check=True)
        starter = tree / "dist" / f"blood-nats-{version}.tar.gz"
        manifest = {
            "name": "blood-nats",
            "version": version,
            "revision": revision,
            "license": "Apache-2.0",
            "blood": re.search(r'toolchain:\s*"([^"]+)"', (tree / "workspace.blood").read_text())[1],
            "source": prefix + ".tar.gz",
            "starter": starter.name,
        }
        artifacts = {
            prefix + ".tar.gz": source,
            starter.name: starter.read_bytes(),
            starter.name + ".sha256": starter.with_name(starter.name + ".sha256").read_bytes(),
            "source.json": (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(),
        }
    artifacts["SHA256SUMS"] = checksums(artifacts)
    return artifacts


def checksums(files):
    return "".join(f"{hashlib.sha256(files[name]).hexdigest()}  {name}\n" for name in sorted(files)).encode()


def stage(artifacts, directory):
    """Do not overwrite a modified or previously signed release directory."""
    directory.parent.mkdir(parents=True, exist_ok=True)
    if directory.exists():
        for name, data in artifacts.items():
            target = directory / name
            if target.is_symlink() or not target.is_file() or target.read_bytes() != data:
                raise ValueError(f"existing distribution differs at {target}")
        return
    with tempfile.TemporaryDirectory(dir=directory.parent) as temp:
        output = Path(temp) / "artifacts"
        output.mkdir()
        for name, data in artifacts.items():
            (output / name).write_bytes(data)
        output.rename(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="test the extracted sources and the starter package")
    args = parser.parse_args()
    revision = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    print(f"Using commit {revision}. Local edits are excluded.", flush=True)
    artifacts = distributions(revision, args.check)
    if args.check and artifacts != distributions(revision, False):
        raise ValueError("the distributions changed between clean builds")
    directory = ROOT / "dist" / "releases" / revision
    stage(artifacts, directory)
    print(artifacts["SHA256SUMS"].decode(), end="")
    print(f"Staged in {directory.relative_to(ROOT)}")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        sys.exit(str(exc))

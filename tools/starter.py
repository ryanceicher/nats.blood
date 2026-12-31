"""Package the Blood client and validate a clean, downstream workspace."""
import argparse
import gzip
import hashlib
import io
import ntpath
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]


def version_of(manifest):
    match = re.search(r'^\s*version:\s*"([0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?)"\s*$', manifest, re.M)
    if not match:
        raise ValueError("expected a package version in lib/package.blood")
    return match[1]


def metadata():
    version = version_of((ROOT / "lib/package.blood").read_text())
    if f'pub const VERSION: str = "{version}"' not in (ROOT / "lib/core/options.blood").read_text():
        raise ValueError("package and client versions disagree")
    if f'version: "{version}"' not in (ROOT / "package.blood").read_text():
        raise ValueError("CLI and package versions disagree")
    if (ROOT / "LICENSE").read_bytes() != (ROOT / "lib/LICENSE").read_bytes():
        raise ValueError("client license differs from the repository license")
    manifest = (ROOT / "workspace.blood").read_text()
    text, count = re.subn(r"members: \[[^\]]+\]", 'members: ["lib", "examples"]', manifest)
    if count != 1:
        raise ValueError("inspect workspace members before packaging")
    return f"blood-nats-{version}", text


def package_files(directory):
    for source in sorted((ROOT / directory).rglob("*")):
        if ".blood" in source.parts or source.is_dir():
            continue
        if source.suffix not in (".blood", ".c") and source.name not in ("LICENSE", "NOTICE", "README.md"):
            continue
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"expected a regular file at {source}")
        yield source.relative_to(ROOT).as_posix(), source.read_bytes()


def sources(workspace):
    yield "workspace.blood", workspace.encode()
    # The starter has only local members. Its empty lock allows pkg fetch
    # to prepare the native archive before the first offline build.
    yield "package.lock", (ROOT / "package.lock").read_bytes()
    for name in ("LICENSE", "NOTICE"):
        yield name, (ROOT / "lib" / name).read_bytes()
    # Move the guide up one directory in the archive.
    guide = (ROOT / "docs/starter.md").read_text().replace("](../", "](")
    yield "README.md", guide.encode()
    # Keep the generated signatures and source links. Omit the section
    # about repository-specific Make targets and search tools.
    reference = (ROOT / "docs/api.md").read_text().split("\n\n", maxsplit=2)[2]
    yield "docs/api.md", ("# Public API\n\n" + reference).encode()
    yield "docs/types.md", (ROOT / "docs/types.md").read_bytes()
    for directory in ("lib", "examples"):
        yield from package_files(directory)


def windows_reserved(part):
    # Check every directory as well as the filename, including on Linux CI.
    if ":" in part:  # ntpath can interpret a single-letter prefix as a drive.
        return True
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(part)
    # Python 3.11 and 3.12 only check device names in pathlib.
    return (PureWindowsPath(part).is_reserved() or part.endswith((" ", "."))
            or any(c in '<>"|?*' for c in part))


def check_member(name, seen):
    path = PurePosixPath(name)
    if (path.is_absolute() or not path.parts or str(path) != name or ".." in path.parts
            or "\\" in name or any(ord(ch) < 32 for ch in name)
            or any(windows_reserved(part) for part in path.parts)):
        raise ValueError(f"invalid archive member {name!r}")
    # On a case-insensitive checkout, directories must have one spelling and
    # a regular file cannot double as a directory.
    for parent in path.parents:
        directory = parent.as_posix()
        if seen.setdefault(directory.casefold(), directory + "/") != directory + "/":
            raise ValueError(f"conflicting archive directory {directory!r}")
    key = name.casefold()
    if key in seen:
        raise ValueError(f"conflicting archive paths {name!r} and {seen[key]!r}")
    seen[key] = name


def archive_bytes(prefix, files, executable=()):
    """Write only regular files, with stable names, permissions and timestamps."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", prefix) or windows_reserved(prefix):
        raise ValueError(f"invalid archive prefix {prefix!r}")
    buffer = io.BytesIO()
    seen = {}
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w") as archive:
            for name, data in sorted(files, key=lambda row: row[0]):
                check_member(name, seen)
                entry = tarfile.TarInfo(f"{prefix}/{name}")
                entry.size = len(data)
                entry.mode = 0o755 if name in executable else 0o644
                archive.addfile(entry, io.BytesIO(data))
    return buffer.getvalue()


def package(prefix, workspace):
    return archive_bytes(prefix, sources(workspace))


def verify(path, prefix):
    with tempfile.TemporaryDirectory(prefix="blood-starter-") as temp:
        with tarfile.open(path, "r:gz") as archive:
            archive.extractall(temp, filter="data")
        work = Path(temp) / prefix
        subprocess.run([sys.executable, "tools/docs.py", "--starter", "--root", work], cwd=ROOT, check=True)
        build = ["build", "--frozen", "--release", "--opt", "3", "--lto", "full", "sample.main", "-o", "sample"]
        for args in (["pkg", "fetch"], ["pkg", "fetch", "--offline"], ["test", "--frozen"],
                     ["check", "--frozen"], ["lint", "--frozen"], build):
            subprocess.run(["blood", *args], cwd=work, check=True)
        subprocess.run([sys.executable, "tests/examples.py", work / "sample"], cwd=ROOT,
                       env={**os.environ, "PYTHONPATH": str(ROOT)}, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="unpack, build and run the samples")
    args = parser.parse_args()
    prefix, workspace = metadata()
    data = package(prefix, workspace)
    out = ROOT / "dist" / (prefix + ".tar.gz")
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(data)
    checksum = hashlib.sha256(data).hexdigest()
    out.with_name(out.name + ".sha256").write_text(f"{checksum}  {out.name}\n")
    print(f"{checksum}  {out.relative_to(ROOT)}", flush=True)
    if args.check:
        if package(prefix, workspace) != out.read_bytes():
            raise ValueError("the source package is not reproducible")
        verify(out, prefix)


if __name__ == "__main__":
    main()

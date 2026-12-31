"""Locate Blood's verified AWS-LC headers and notices using the library manifest."""
import os
import platform
import re
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[1] / "lib/package.blood"


def host():
    system = {"Darwin": "macos", "Linux": "linux", "Windows": "windows"}[platform.system()]
    cpu = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}[platform.machine().lower()]
    return f"{system}-{cpu}"


def digest(target):
    pattern = r'Archive\s*\{\s*target:\s*"([^"]+)"\s*url:\s*"([^"]+)"\s*sha256:\s*"([a-f0-9]{64})"\s*\}'
    matches = [(url, sha) for name, url, sha in re.findall(pattern, MANIFEST.read_text()) if name == target]
    if len(matches) != 1:
        raise ValueError(f"expected one AWS-LC archive in {MANIFEST} for {target}")
    url, sha = matches[0]
    if not url.startswith(f"https://anoma.ly/release/awslc/files/{sha}/awslc-"):
        raise ValueError(f"unexpected AWS-LC archive URL for {target}")
    return sha


def package_cache():
    if os.environ.get("BLOOD_PKG_CACHE"):
        return Path(os.environ["BLOOD_PKG_CACHE"])
    if os.environ.get("BLOOD_CACHE_DIR"):
        root = Path(os.environ["BLOOD_CACHE_DIR"])
    elif os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        root = Path(os.environ["LOCALAPPDATA"]) / "blood/cache"
    else:
        xdg = Path(os.environ.get("XDG_CACHE_HOME", ""))
        root = (xdg if os.name != "nt" and xdg.is_absolute() else Path.home() / ".cache") / "blood"
    return root / "v1/pkgs"


def installed(target):
    """Blood downloads and checks the archive. Only use its completed cache entry."""
    sha = digest(target)
    path = package_cache() / "native" / sha
    stamp = path / ".archive-sha256"
    if not stamp.is_file() or stamp.read_text().strip() != sha:
        raise FileNotFoundError(f"missing verified AWS-LC archive for {target} at {path}")
    return path


if __name__ == "__main__":
    print(installed(host()) / "include")

#!/usr/bin/env bash
# Install exactly the toolchain used by CI without changing the user's default.
set -euo pipefail

version=0.0.30

if [[ $# != 1 || -z ${1:-} ]]; then
    echo "Usage: $0 NEW_DIRECTORY" >&2
    exit 2
fi
case "$(uname -sm)" in
    'Linux x86_64')
        arch=x86_64
        sha256=634709a5df3dcea0b6922ad6d48c426cfe92987f1457c4a13e678ab4915cf1ab
        ;;
    'Linux aarch64')
        arch=arm64
        sha256=db755c912a1de54152ba1cb7bebcc0cf7266356416df4f29e650df3bae96a387
        ;;
    *)
        echo 'This installer supports Linux x86-64 and ARM64.' >&2
        exit 2
        ;;
esac
name="blood-$version-linux-$arch.tar.gz"
if [[ -e $1 || -L $1 ]]; then
    echo "Choose a new directory. $1 already exists." >&2
    exit 2
fi

dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
if [[ -n ${BLOOD_ARCHIVE:-} ]]; then
    cp -- "$BLOOD_ARCHIVE" "$dir/$name"
else
    curl --proto '=https' --fail --silent --show-error --location --retry 3 \
        --connect-timeout 15 --max-time 180 \
        "https://github.com/anomalyco/blood/releases/download/v$version/$name" -o "$dir/$name"
fi
(cd "$dir" && printf '%s  %s\n' "$sha256" "$name" | sha256sum --check)
mkdir -- "$1"
tar --no-same-owner -xzf "$dir/$name" -C "$1"
BLOOD_TOOLCHAIN=local "$1/blood" --version

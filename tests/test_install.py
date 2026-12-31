"""Exercise the pinned installer without downloading or installing a toolchain."""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from downstream import toolchain
from tools import awslc, windows, windows_cross
from tools.starter import ROOT


class InstallBlood(unittest.TestCase):
    def test_installers_match_workspace(self):
        version = toolchain()  # Also checks the Linux installer.
        self.assertIn(f"$version = '{version}'", (ROOT / "tools/install-blood.ps1").read_text().splitlines())

    def test_native_symbol_list_matches_the_adapter(self):
        manifest = awslc.MANIFEST.read_text()
        allowed = manifest.split("symbols: [", 1)[1].split("]", 1)[0]
        native = (ROOT / "lib/security/native.blood").read_text()
        self.assertCountEqual(re.findall(r'"(\w+)"', allowed), re.findall(r'= "(\w+)";', native))

    def test_aws_lc_cache_requires_the_selected_archive(self):
        targets = ["linux-x64", "linux-arm64", "macos-x64", "macos-arm64", "windows-x64"]
        self.assertEqual(len({awslc.digest(target) for target in targets}), len(targets))
        with self.assertRaisesRegex(ValueError, "expected one"):
            awslc.digest("windows-arm64")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BLOOD_PKG_CACHE=tmp):
            sha = awslc.digest("windows-x64")
            entry = Path(tmp) / "native" / sha
            entry.mkdir(parents=True)
            stamp = entry / ".archive-sha256"
            with self.assertRaises(FileNotFoundError):
                awslc.installed("windows-x64")
            stamp.write_text(awslc.digest("linux-x64"))
            with self.assertRaises(FileNotFoundError):
                awslc.installed("windows-x64")
            stamp.write_text(sha + "\n")
            self.assertEqual(awslc.installed("windows-x64"), entry)

    def test_windows_cross_build_locates_only_one_aws_lc_include(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            headers = work / "native/inc-0002/openssl"
            headers.mkdir(parents=True)
            (headers / "ssl.h").touch()
            with self.assertRaisesRegex(ValueError, "prefixed AWS-LC"):
                windows_cross.client_headers(work)
            (headers / "boringssl_prefix_symbols.h").touch()
            self.assertEqual(windows_cross.client_headers(work), headers.parent)
            shutil.copytree(headers, work / "native/inc-0001/openssl")
            with self.assertRaisesRegex(ValueError, "prefixed AWS-LC"):
                windows_cross.client_headers(work)

    def test_windows_cross_build_requires_matching_nats_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            native = work / "native/p0000/native"
            shutil.copytree(ROOT / "lib/native", native)
            self.assertEqual(len(windows_cross.client_sources(work)), 3)
            extra = native / "extra.c"
            extra.touch()
            with self.assertRaisesRegex(ValueError, "only the three"):
                windows_cross.client_sources(work)
            extra.unlink()
            (native / "sign.c").write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "same revision"):
                windows_cross.client_sources(work)

    def test_windows_cross_cache_is_verified_before_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            source = cache / "tools.tar.xz"
            source.write_bytes(b"test archive")
            package = ("https://example.invalid/tools.tar.xz", hashlib.sha256(source.read_bytes()).hexdigest())
            self.assertEqual(windows_cross.archive(cache, package), source)
            source.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                windows_cross.archive(cache, package)
            self.assertEqual(source.read_bytes(), b"modified")

    def test_windows_rebuild_replaces_read_only_notices(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            destination = Path(tmp) / "LICENSE"
            source.write_bytes(b"current\r\n")
            source.chmod(0o444)
            destination.write_bytes(b"previous")
            destination.chmod(0o444)
            for _ in range(2):
                windows.copy_notice(source, destination)
                self.assertEqual(destination.read_bytes(), b"current\r\n")
                self.assertTrue(destination.stat().st_mode & 0o200)
                self.assertFalse(source.stat().st_mode & 0o200)


@unittest.skipUnless(os.name == "posix", "installer uses Bash")
class LinuxInstaller(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.dest = self.work / "new toolchain"
        self.archive = self.work / "local copy.tar.gz"
        self.archive.write_bytes(b"not the pinned compiler")
        for name, command in (("uname", 'echo "$SYSTEM_UNDER_TEST"'), ("curl", "exit 90")):
            stub = self.work / name
            stub.write_text(f"#!/bin/sh\n{command}\n")
            stub.chmod(0o755)

    def install(self, system):
        env = dict(os.environ, PATH=f"{self.work}:{os.environ['PATH']}", SYSTEM_UNDER_TEST=system,
                   BLOOD_ARCHIVE=str(self.archive), TMPDIR=str(self.work), LC_ALL="C")
        return subprocess.run([ROOT / "tools/install-blood.sh", self.dest], env=env, capture_output=True,
                              text=True, timeout=5)

    def test_checks_matching_archive_before_creating_destination(self):
        for machine, archive in (("x86_64", "x86_64"), ("aarch64", "arm64")):
            with self.subTest(machine=machine):
                before = set(self.work.iterdir())
                result = self.install(f"Linux {machine}")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(f"blood-{toolchain()}-linux-{archive}.tar.gz: FAILED", result.stdout)
                self.assertEqual(set(self.work.iterdir()), before)

    def test_refuses_an_unknown_platform_before_extraction(self):
        result = self.install("Linux riscv64")
        self.assertEqual(result.returncode, 2)
        self.assertIn("installer supports", result.stderr)
        self.assertFalse(self.dest.exists())

    def test_keeps_existing_installation_and_dangling_link(self):
        self.dest.mkdir()
        existing = self.dest / "blood"
        existing.write_bytes(b"keep")
        self.assertEqual(self.install("Linux x86_64").returncode, 2)
        self.assertEqual(existing.read_bytes(), b"keep")
        self.dest = self.work / "dangling"
        self.dest.symlink_to(self.work / "absent", target_is_directory=True)
        self.assertEqual(self.install("Linux aarch64").returncode, 2)
        self.assertTrue(self.dest.is_symlink())
        self.assertFalse(self.dest.exists())

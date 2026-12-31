"""Archive invariants independent of the compiler and the Git checkout."""
import hashlib
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from tools.release import checksums, snapshot, stage
from tools.starter import archive_bytes, version_of


class SourceDistribution(unittest.TestCase):
    def test_filenames_and_executable_bits_survive_a_clean_build(self):
        sources = [("lib/module.blood", b"namespace demo\n"), ("tools/setup", b"#!/bin/sh\n")]
        first = archive_bytes("client", sources, {"tools/setup"})
        second = archive_bytes("client", reversed(sources), {"tools/setup"})
        self.assertEqual(first, second)
        with tarfile.open(fileobj=io.BytesIO(first), mode="r:gz") as archive:
            self.assertEqual([item.name for item in archive], ["client/" + path for path, _ in sources])
            self.assertEqual(archive.getmember("client/tools/setup").mode, 0o755)
            self.assertEqual(archive.getmember("client/lib/module.blood").mode, 0o644)
            for item in archive:
                self.assertEqual((item.uid, item.gid, item.mtime), (0, 0, 0))

    def test_no_duplicate_members_or_paths_outside_the_archive(self):
        for name in ("", "/absolute", "../parent", "dir/../file", "./file", "dir//file", "a\\b", "x\n"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                archive_bytes("client", [(name, b"")])
        with self.assertRaises(ValueError):
            archive_bytes("client", [("same", b"one"), ("same", b"two")])
        with self.assertRaises(ValueError):
            archive_bytes("../unsafe", [("ok", b"")])

    def test_git_archive_may_not_supply_a_link(self):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w") as archive:
            link = tarfile.TarInfo("name")
            link.type = tarfile.SYMTYPE
            link.linkname = "other"
            archive.addfile(link)
        with self.assertRaises(ValueError):
            snapshot(data.getvalue())

    def test_windows_checkout_paths(self):
        for name in ("cases/aux/map.blood", "examples/NUL.txt", "dir/COM1", "dir/lpt2.log",
                     "doc/a:b", "a?/b", "file.", "dir /file"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                archive_bytes("client", [(name, b"")])
        for pair in (("a", "A"), ("lib/b", "LIB/c"), ("folder", "Folder/file")):
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                archive_bytes("client", [(name, b"") for name in pair])
        archive_bytes("client", [("lib/auxiliary.blood", b""), ("lib/connections.blood", b"")])

    def test_version_must_fit_a_filename(self):
        self.assertEqual(version_of('    version: "0.2.0-rc.1"'), "0.2.0-rc.1")
        for value in ("", "dev", "0.1", "../file", "0.1.3/extra"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                version_of(f'version: "{value}"')

    def test_restaging_checks_bytes_and_preserves_existing_files(self):
        files = {"pkg": b"data"}
        expected = hashlib.sha256(b"data").hexdigest().encode() + b"  pkg\n"
        self.assertEqual(checksums(files), expected)
        files["SHA256SUMS"] = expected
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "revision"
            stage(files, directory)
            (directory / "signature").write_bytes(b"detached")
            stage(files, directory)
            self.assertEqual((directory / "signature").read_bytes(), b"detached")
            (directory / "pkg").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                stage(files, directory)
            self.assertEqual((directory / "pkg").read_bytes(), b"changed")

"""Streaming snapshots on throwaway brokers and private files."""
import base64
import hashlib
import json
import os
import random
import tempfile
import unittest
from pathlib import Path

from support import VERIFY, execute, server

# Under Wine, nats-server 2.15.4 intermittently cannot rename its own open
# file store. Native Windows and Linux still exercise file-backed restore.
STORAGE = "memory" if os.name == "nt" and os.environ.get("BENCH_WINE") == "1" else "file"


def create_stream(env, name, subject):
    config = dict(name=name, subjects=[subject], storage=STORAGE)
    execute(env, "js", "stream", "config", "create", json.dumps(config))


class Backup(unittest.TestCase):
    def test_client_restore(self):
        for mode in ("js-backup", "shared-backup"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict", NATS_TEST_BACKUP_STORAGE=STORAGE)

    def test_restore_to_fresh_server(self):
        # More than the 8 MiB server flow-control window, with binary data
        # that compresses poorly, and a durable positioned after message 1.
        generator = random.Random(3395)
        data = [generator.randbytes(750003) for _ in range(13)]
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "events"
            sidecar = Path(temp) / "events.json"
            with server(js=True) as src:
                create_stream(src, "EVENTS", "events.*")
                execute(src, "js", "consumer", "create", "EVENTS", "devices")
                for i, block in enumerate(data):
                    execute(src, "js", "pub", f"events.{i}", "-", data=block)
                p = execute(src, "js", "fetch", "EVENTS", "devices", 1, "--ack", NATS_RAW="1")
                self.assertEqual(data[0], p.stdout)
                result = execute(src, "js", "stream", "backup", "EVENTS", archive)
                meta = json.loads(sidecar.read_bytes())
                self.assertEqual(meta, json.loads(result.stdout))
                self.assertEqual(meta["manifest"]["state"]["messages"], len(data))
                self.assertEqual(meta["bytes"], archive.stat().st_size)
                self.assertGreater(meta["bytes"], 8 * 1024 * 1024)
                digest = base64.urlsafe_b64encode(hashlib.sha256(archive.read_bytes()).digest()).decode()
                self.assertEqual(meta["digest"], "SHA-256=" + digest)
                if os.name == "posix":
                    self.assertEqual(archive.stat().st_mode & 0o077, 0)
                    self.assertEqual(sidecar.stat().st_mode & 0o077, 0)
                execute(src, "js", "stream", "restore", archive, error=b"Conflict")
                execute(src, "js", "stream", "backup", "EVENTS", archive, error=b"exists")
            with server(js=True) as dst:
                restored = execute(dst, "js", "stream", "restore", archive)
                self.assertEqual(json.loads(restored.stdout)["config"]["storage"], STORAGE)
                self.assertEqual(json.loads(restored.stdout)["state"]["last_seq"], len(data))
                p = execute(dst, "js", "fetch", "EVENTS", "devices", 1, "--ack", NATS_RAW="1")
                self.assertEqual(data[1], p.stdout)
                for seq, block in enumerate(data, 1):
                    read = execute(dst, "js", "get", "EVENTS", seq, NATS_RAW="1")
                    self.assertEqual(len(read.stdout), len(block))
                    self.assertEqual(hashlib.sha256(read.stdout).digest(), hashlib.sha256(block).digest())

    def test_invalid_archives_and_file_collisions(self):
        with tempfile.TemporaryDirectory() as temp, server(js=True) as env:
            archive = Path(temp) / "saved"
            manifest = Path(temp) / "saved.json"
            archive.write_bytes(b"previous archive")
            execute(env, "js", "stream", "backup", "MISSING", archive, error=b"exists")
            self.assertEqual(archive.read_bytes(), b"previous archive")
            self.assertFalse(manifest.exists())
            archive.unlink()
            execute(env, "js", "stream", "backup", "MISSING", archive, error=b"NotFound")
            self.assertEqual(list(Path(temp).iterdir()), [])
            create_stream(env, "SAVE", "save")
            execute(env, "js", "pub", "save", "hello")
            execute(env, "js", "stream", "backup", "SAVE", archive, "--no-consumers")
            execute(env, "js", "stream", "delete", "SAVE")
            body = archive.read_bytes()
            for bad in (body[:-1], body + b"!", bytes([body[0] ^ 1]) + body[1:]):
                archive.write_bytes(bad)
                execute(env, "js", "stream", "restore", archive, error=b"DigestMismatch")
                self.assertEqual(json.loads(execute(env, "js", "stream", "list").stdout), [])
            archive.write_bytes(body)
            execute(env, "js", "stream", "restore", archive)
            self.assertEqual(execute(env, "js", "get", "SAVE", 1, NATS_RAW="1").stdout, b"hello")


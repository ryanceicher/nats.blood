import sys
import tempfile
import unittest
from pathlib import Path

from bench.certs import certificates
from bench.soak import soak
from support import VERIFY, execute, handshake, scripted, server


class TransportBuffers(unittest.TestCase):
    def test_connection_memory_budget(self):
        with server() as env:
            execute(env, "memory-budget", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_waiting_readers_under_pending_limits(self):
        for mode in ("retained", "single", "batch", "global", "bytes", "legacy"):
            with self.subTest(mode=mode), server() as env:
                execute(env, f"shared-pressure-{mode}", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_batch_reader_respects_remaining_connection_memory(self):
        self._batch_pressure("shared-pressure-burst", 512, b"")

    def test_header_costs_cannot_silently_drop_messages_during_batch(self):
        headers = b"NATS/1.0\r\n" + b"X: a\r\n" * 16 + b"\r\n"
        self._batch_pressure("shared-pressure-burst-headers", 128, headers)

    def _batch_pressure(self, mode, limit, headers):
        with scripted(mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict") as (_, conn, reader):
            handshake(conn, reader, b'{"max_payload":%d,"proto":1,"headers":true}' % limit)
            command, subject, sid = reader.readline().split()
            self.assertEqual((command, subject), (b"SUB", b"burst"))
            self.assertEqual(reader.readline().split()[:2], [b"SUB", b"ready"])
            if headers:
                frame = b"HMSG burst %s %d %d\r\n" % (sid, len(headers), len(headers) + 1)
                count = 1
            else:
                frame = b"MSG burst %s %d\r\n" % (sid, limit)
                count = limit
            conn.sendall(b"".join(frame + headers + byte * count + b"\r\n" for byte in (b"a", b"b")))
            while line := reader.readline():
                self.assertEqual(line, b"PING\r\n")
                conn.sendall(b"PONG\r\n")

    def test_header_burst_releases_excess_capacity(self):
        with server() as env:
            execute(env, "header-burst", binary=VERIFY)

    def test_large_delivery_does_not_pin_wire_buffers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            certificates(root)
            for mode, transport in [("direct", "tcp"), ("direct", "tls"), ("shared", "ws"),
                                    ("shared", "wss"), ("direct", "ws-deflate")]:
                with self.subTest(mode=mode, transport=transport):
                    trial = soak(VERIFY, mode, transport, root, rounds=2, size=2097153, count=8,
                                 memory=sys.platform == "linux")
                    for sample in trial["samples"][1:]:
                        self.assertLessEqual(sample["buffers"], 1048576)
                    self.assertEqual(trial["samples"][-1]["messages"], 26)

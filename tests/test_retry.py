"""Reconnect decisions and non-fatal server errors on local test brokers."""
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

from support import VERIFY, backoff_peer, execute, handshake, local_env, scripted, server, worker


class Retry(unittest.TestCase):
    def test_heartbeat_during_short_flushes(self):
        for driver in ("direct", "shared"):
            for scenario in ("silent", "delayed"):
                mode = f"heartbeat-{driver}-{scenario}"
                with self.subTest(mode=mode), server() as target, scripted(
                    mode, binary=VERIFY, one_shot=True, NATS_NEXT=target["NATS_ADDR"],
                    BLOOD_RT_LOCKDEP="strict",
                ) as (_, conn, reader):
                    handshake(conn, reader)
                    self.assertEqual(reader.readline(), b"SUB ready 1\r\n")
                    seen = 0
                    while line := reader.readline():
                        self.assertEqual(line, b"PING\r\n")
                        seen += 1
                        if scenario == "delayed" and seen >= 5:
                            # Three short flushes, a longer flush, then one
                            # periodic probe. Release the outstanding PONGs.
                            conn.sendall(b"PONG\r\n" * (5 if seen == 5 else 1))
                    self.assertGreaterEqual(seen, 5)

    def test_interrupt_retry(self):
        for mode in ("stop-startup", "stop-readiness", "cancel-startup", "cancel-publish"):
            with self.subTest(mode=mode):
                execute(local_env("127.0.0.1:1"), mode, binary=VERIFY, timeout=3, BLOOD_RT_LOCKDEP="strict")

    def test_startup_retries_backup_after_protocol_error(self):
        with socket.create_server(("127.0.0.1", 0)) as backup:
            backup.settimeout(4)
            address = "127.0.0.1:%d" % backup.getsockname()[1]
            with scripted("startup-retry", binary=VERIFY, NATS_NEXT=address,
                          BLOOD_RT_LOCKDEP="strict") as (_, seed, _):
                seed.sendall(b"INFO {bad}\r\n")
                # Only the backup can retry. Withhold its first greeting.
                silent, _ = backup.accept()
                with silent:
                    silent.settimeout(3)
                    self.assertEqual(silent.recv(1), b"")
                retry, _ = backup.accept()
                with retry, retry.makefile("rb") as reader:
                    retry.settimeout(3)
                    handshake(retry, reader)
                    for _ in range(2):  # Subscription restore and the scope's final flush.
                        self.assertEqual(reader.readline(), b"PING\r\n")
                        retry.sendall(b"PONG\r\n")

    def test_startup_preserves_error_when_retries_run_out(self):
        # Removing the malformed seed during backoff also retires its diagnostic.
        for mode, expected in (("startup-retry", b"invalid server INFO JSON"),
                               ("startup-replace", b"ErrorKind.Timeout")):
            with self.subTest(mode=mode), socket.create_server(("127.0.0.1", 0)) as backup:
                backup.settimeout(4)
                address = "127.0.0.1:%d" % backup.getsockname()[1]
                with scripted(mode, binary=VERIFY, NATS_NEXT=address, expected_exit=1,
                              BLOOD_RT_LOCKDEP="strict") as (proc, seed, _):
                    seed.sendall(b"INFO {bad}\r\n")
                    for _ in range(2):  # Initial attempt and the one allowed retry.
                        silent, _ = backup.accept()
                        with silent:
                            silent.settimeout(3)
                            self.assertEqual(silent.recv(1), b"")
                    _, error = proc.communicate(timeout=2)
                    self.assertIn(expected, error)
                backup.setblocking(False)
                with self.assertRaises(BlockingIOError):
                    backup.accept()[0].close()

    @unittest.skipUnless(sys.platform == "linux" and Path("/proc/net/tcp").is_file(), "uses the Linux TCP state table")
    def test_stop_interrupts_pending_connect(self):
        # Fill a local listen queue without accepting. A second TCP handshake
        # stays pending. Signal stop only once the client is in SYN_SENT.
        with server() as seed, tempfile.TemporaryDirectory() as temp:
            for mode in ("stop-handshake", "stop-reconnect"):
                gate = Path(temp) / mode
                with self.subTest(mode=mode), socket.create_server(("127.0.0.1", 0), backlog=0) as listener:
                    port = listener.getsockname()[1]
                    target = f"0100007F:{port:04X}"
                    with socket.create_connection(listener.getsockname(), timeout=1), worker(
                        local_env(f"127.0.0.1:{port}"), mode, binary=VERIFY, ready=None,
                        NATS_FIRST=seed["NATS_ADDR"], NATS_STOP_FILE=str(gate), BLOOD_RT_LOCKDEP="strict",
                    ) as proc:
                        end = time.monotonic() + 2
                        while time.monotonic() < end:
                            rows = Path("/proc/net/tcp").read_text().splitlines()[1:]
                            if any(row.split()[2:4] == [target, "02"] for row in rows):
                                break
                            time.sleep(0.005)
                        else:
                            self.fail("client did not reach the pending TCP connection")
                        gate.touch()
                        proc.communicate(timeout=2)

    def test_stop_interrupts_stalled_handshake(self):
        # A 30 s connect timeout must not delay a user-requested stop.
        with server() as seed, tempfile.TemporaryDirectory() as temp:
            for stage in ("info", "pong", "tls", "ws", "reconnect", "restore"):
                mode = "stop-reconnect" if stage in ("reconnect", "restore") else "stop-handshake"
                gate = Path(temp) / stage
                with self.subTest(stage=stage), scripted(
                    mode, binary=VERIFY, NATS_FIRST=seed["NATS_ADDR"], NATS_STOP_FILE=str(gate),
                    NATS_STOP_WS="1" if stage == "ws" else "0", BLOOD_RT_LOCKDEP="strict",
                ) as (p, conn, reader):
                    if stage == "tls":
                        conn.sendall(b'INFO {"max_payload":1024,"tls_required":true}\r\n')
                        self.assertEqual(reader.read(1), b"\x16")  # TLS ClientHello
                    elif stage == "ws":
                        self.assertTrue(reader.readline().startswith(b"GET / HTTP/"))
                        while reader.readline() not in (b"\r\n", b""):
                            pass
                    elif stage == "pong":
                        conn.sendall(b'INFO {"max_payload":1024}\r\n')
                        self.assertTrue(reader.readline().startswith(b"CONNECT "))
                        self.assertEqual(reader.readline(), b"PING\r\n")
                    elif stage == "restore":
                        handshake(conn, reader)
                        self.assertEqual(reader.readline(), b"PING\r\n")
                    gate.touch()
                    p.communicate(timeout=2)
                    if stage != "tls":
                        self.assertEqual(reader.read(1), b"")

    def test_drain_interrupts_stalled_reconnect(self):
        with server() as seed, tempfile.TemporaryDirectory() as temp:
            for stage in ("info", "restore"):
                gate = Path(temp) / stage
                with self.subTest(stage=stage), scripted(
                    "drain-reconnect", binary=VERIFY, NATS_FIRST=seed["NATS_ADDR"],
                    NATS_STOP_FILE=str(gate), BLOOD_RT_LOCKDEP="strict",
                ) as (p, conn, reader):
                    if stage == "restore":
                        handshake(conn, reader)
                        self.assertEqual(reader.readline(), b"PING\r\n")
                    gate.touch()
                    p.communicate(timeout=2)
                    self.assertEqual(reader.read(1), b"")

    def test_drain_interrupts_second_reconnect(self):
        with (server() as seed, tempfile.TemporaryDirectory() as temp,
              socket.create_server(("127.0.0.1", 0)) as first,
              socket.create_server(("127.0.0.1", 0)) as second):
            first.settimeout(4)
            second.settimeout(4)
            gate = Path(temp) / "stop"
            targets = ",".join("127.0.0.1:%d" % s.getsockname()[1] for s in (first, second))
            with worker(local_env(targets), "drain-reconnect", binary=VERIFY, ready=None,
                        NATS_FIRST=seed["NATS_ADDR"], NATS_STOP_FILE=str(gate), BLOOD_RT_LOCKDEP="strict") as proc:
                # Lose the first session during restore, then stall the next dial before INFO.
                conn, _ = first.accept()
                with conn, conn.makefile("rb") as reader:
                    conn.settimeout(4)
                    handshake(conn, reader)
                    self.assertEqual(reader.readline(), b"PING\r\n")
                    conn.shutdown(socket.SHUT_RDWR)
                stalled, _ = second.accept()
                with stalled:
                    stalled.settimeout(4)
                    gate.touch()
                    proc.communicate(timeout=2)
                    self.assertEqual(stalled.recv(1), b"")

    def test_stop_still_sends_admitted_work_on_a_writable_socket(self):
        with scripted("stop-tail", binary=VERIFY, BLOOD_RT_LOCKDEP="strict") as (_, conn, reader):
            handshake(conn, reader)
            self.assertEqual(reader.read(), b"PUB tail 4\r\nlast\r\n")

    def test_stop_interrupts_blocked_write(self):
        for mode in ("stop-write", "stop-post"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                gate = Path(temp) / "stop"
                with scripted(mode, binary=VERIFY, NATS_STOP_FILE=str(gate),
                              BLOOD_RT_LOCKDEP="strict") as (proc, conn, reader):
                    conn.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
                    handshake(conn, reader, b'{"max_payload":8388608,"proto":1,"headers":true}')
                    self.assertEqual(reader.readline(), b"PUB blocked 8388608\r\n")
                    self.assertEqual(reader.read(1), b"\0")
                    gate.touch()
                    proc.communicate(timeout=2)

    def test_offline_publications_at_restore_boundaries(self):
        with server() as good, socket.create_server(("127.0.0.1", 0)) as retry:
            retry.settimeout(4)
            retry.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            info = b'{"max_payload":8388608,"headers":true,"proto":1}'
            address = "127.0.0.1:%d" % retry.getsockname()[1]
            for stage, update in (
                ("deadline", b"MSG events.marker 1 0\r\n\r\n"),
                ("limit", b'INFO {"max_payload":1}\r\n'),
                ("headers", b'INFO {"headers":false}\r\n'),
                ("partial", b""),
            ):
                with self.subTest(stage=stage), scripted(
                    "offline-" + stage, binary=VERIFY, NATS_RETRY=address, NATS_NEXT=good["NATS_ADDR"],
                ) as (_, conn, reader):
                    handshake(conn, reader, info)
                    self.assertEqual(reader.readline(), b"SUB events.* 1\r\n")
                    self.assertEqual(reader.readline(), b"PING\r\n")
                    conn.shutdown(socket.SHUT_RDWR)
                    peer, _ = retry.accept()
                    with peer, peer.makefile("rb") as stream:
                        peer.settimeout(4)
                        handshake(peer, stream, info)
                        self.assertEqual(stream.readline(), b"SUB events.* 1\r\n")
                        self.assertEqual(stream.readline(), b"PING\r\n")
                        peer.sendall(update + b"PONG\r\n")
                        if stage == "partial":
                            self.assertEqual(stream.readline(), b"PUB events.order 6291456\r\n")
                            self.assertEqual(stream.read(4), b"qqqq")
                            peer.shutdown(socket.SHUT_RDWR)
                        else:
                            self.assertEqual(stream.read(1), b"", "wrote a PUB during an incomplete restore")

    def test_reconnect_policy(self):
        with server() as a, server() as b, server(flags=["--auth", "fixture"]) as c:
            urls = ",".join([a["NATS_ADDR"], b["NATS_ADDR"], "nats://fixture@" + c["NATS_ADDR"]])
            for kind in ("choose", "delay", "stop", "invalid"):
                with self.subTest(kind=kind):
                    execute(a, "retry-" + kind, binary=VERIFY, NATS_ADDR=urls,
                            NATS_NEXT=c["NATS_ADDR"], timeout=3)

    def test_expired_credentials(self):
        with server(flags=["--auth", "first"]) as a, server(flags=["--auth", "updated"]) as b:
            for kind in ("abort", "rotate"):
                with self.subTest(kind=kind):
                    execute(a, "retry-auth-" + kind, binary=VERIFY, NATS_NEXT=b["NATS_ADDR"])

    def test_max_subscriptions(self):
        with server(config="max_subscriptions: 1") as env:
            execute(env, "max-subscriptions", binary=VERIFY)

    def test_replace_during_backoff(self):
        with server() as alternate, backoff_peer(
                "shared-replace", timeout=3, NATS_NEXT=alternate["NATS_ADDR"]) as (conn, reader):
            self.assertEqual(reader.readline(), b"SUB restored 1\r\n")
            self.assertEqual(reader.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\n")


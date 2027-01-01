import ctypes
import json
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import GO, ROOT, VERIFY, execute, handshake, local_env, scripted, server, worker


class Core(unittest.TestCase):
    def test_expired_operations_preserve_buffered_data(self):
        with server() as env:
            for mode in ("flush", "request", "finish", "read", "poll", "queued",
                         "stage", "tail", "gather", "fetch", "service", "legacy"):
                with self.subTest(mode=mode):
                    execute(env, "zero-" + mode, binary=VERIFY)

    def test_shared_publish_deadline_releases_driver(self):
        for mode in ("write-single", "write-batch", "write-async"):
            with self.subTest(mode=mode), server() as live, scripted(
                    mode, binary=VERIFY, NATS_NEXT=live["NATS_ADDR"], BLOOD_RT_LOCKDEP="strict") as (proc, conn, reader):
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
                handshake(conn, reader, b'{"max_payload":8388608,"headers":true,"proto":1}')
                self.assertEqual(reader.readline(), b"SUB deadline.* 1\r\n")
                self.assertEqual(reader.readline(), b"PING\r\n")
                conn.sendall(b"PONG\r\n")
                if mode == "write-async":
                    inbox = reader.readline().split()
                    self.assertEqual((inbox[0], inbox[1][-2:], inbox[2]), (b"SUB", b".*", b"2"))
                    reply = inbox[1][:-1] + b"1"
                    self.assertEqual(reader.readline(), b"PUB deadline.expired " + reply + b" 8388608\r\n")
                else:
                    self.assertEqual(reader.readline(), b"PUB deadline.expired 8388608\r\n")
                self.assertEqual(reader.read(1), b"\0")
                proc.communicate(timeout=3)

    def test_partial_write_retires_the_session(self):
        with scripted("zero-partial", binary=VERIFY) as (_, conn, reader):
            handshake(conn, reader)
            self.assertTrue(reader.readline().startswith(b"SUB "))
            self.assertTrue(reader.readline().startswith(b"PUB partial "))
            payload = reader.read()
            self.assertGreater(len(payload), 0)
            self.assertLess(len(payload), 131072)
            self.assertEqual(payload, b"a" * len(payload))

    def test_large_plaintext_publications_preserve_frame_boundaries(self):
        # Cross the Winsock send limit in both the buffered prefix and
        # the direct payload. The client checks every byte in order.
        with server() as env:
            result = execute(env, "traffic", "varying", 257, 196608, 5, NATS_WRITE_BUFFER="131072")
            self.assertEqual(result.stdout.split()[0], b"257")

    def test_cli_connection_limits(self):
        with server() as env:
            execute(env, "demo", NATS_READ_BUFFER="13", NATS_WRITE_BUFFER="0",
                    NATS_PEDANTIC="true", NATS_VERBOSE="1", NATS_IGNORE_DISCOVERED="1")
            execute(env, "pub", "limit", "abc", NATS_MAX_PAYLOAD="3")
            execute(env, "pub", "limit", "abcd", NATS_MAX_PAYLOAD="3", error=b"MaxPayload")
            execute(env, "info", NATS_READ_BUFFER="0", error=b"buffer limit")
            execute(env, "info", NATS_MAX_PINGS="0", error=b"invalid ping")
            execute(env, "info", NATS_WRITE_TIMEOUT_MS="0", error=b"timeouts")
            execute(env, "info", NATS_PENDING_BYTES="-1", error=b"NATS_PENDING_BYTES")
            execute(env, "js", "info", NATS_JS_PUBLISH_RETRIES="abc", error=b"NATS_JS_PUBLISH_RETRIES")

    def test_boolean_configuration_is_validated_before_connect(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            env = local_env("127.0.0.1:%d" % listener.getsockname()[1])
            # A typo in a TLS setting must never select a plaintext connection.
            env["NATS_CONNECT_TIMEOUT_MS"] = "50"
            for key in ("NATS_TLS", "NATS_TLS_FIRST", "NATS_TLS_13", "NATS_WS_COMPRESSION",
                        "NATS_IGNORE_DISCOVERED", "NATS_RAW", "NATS_SHOW_HEADERS", "NATS_MPTCP"):
                with self.subTest(key=key):
                    p = execute(env, "info", error=key.encode(), **{key: "mistyped-value"})
                    self.assertNotIn(b"mistyped-value", p.stderr)
            listener.setblocking(False)
            with self.assertRaises(BlockingIOError):
                listener.accept()

    def test_boolean_configuration_is_case_insensitive(self):
        with server() as env:
            p = execute(env, "demo", NATS_RAW="True", NATS_TLS="False")
            self.assertEqual(p.stdout, b"Hello from Blood!")
            execute(env, "info", NATS_TLS="TRUE", error=b"asks for TLS")
            execute(env, "info", NATS_TLS="", error=b"NATS_TLS")

    def test_expired_login_never_sends_connect(self):
        with scripted("auth-expired", binary=VERIFY) as (_, conn, reader):
            conn.sendall(b'INFO {"max_payload":1024}\r\n')
            self.assertEqual(reader.read(1), b"", "an expired login sent bytes to the server")

    def test_expired_header_provider_never_sends_upgrade(self):
        with scripted("auth-expired-ws", binary=VERIFY) as (_, _, reader):
            self.assertEqual(reader.read(1), b"", "an expired callback sent HTTP headers")

    def test_cli_retry_first_connection(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(5)
            env = local_env("127.0.0.1:%d" % listener.getsockname()[1])
            with worker(env, "info", ready=None, NATS_MAX_RECONNECT="1",
                        NATS_RETRY_ON_FAILED_CONNECT="1", NATS_RECONNECT_WAIT_MS="1",
                        NATS_RECONNECT_JITTER_MS="0") as p:
                first, _ = listener.accept()
                first.close()
                retry, _ = listener.accept()
                with retry, retry.makefile("rb") as reader:
                    retry.settimeout(3)
                    handshake(retry, reader)
                    out, _ = p.communicate(timeout=3)
                    self.assertIn(b"max_payload=1048576", out)

    def test_subscription_scopes(self):
        with server() as env:
            execute(env, "scope-subs", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_scoped_connections(self):
        with server() as env:
            execute(env, "scopes", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_multipath_tcp_fallback(self):
        with server() as env:
            execute(env, "demo", NATS_MPTCP="1")
            self.assertNotIn(b"mptcp=true", execute(env, "info").stdout)
        with scripted("info", NATS_MPTCP="1") as (p, conn, reader):
            handshake(conn, reader)
            out, _ = p.communicate(timeout=3)
            self.assertRegex(out, rb"mptcp=(false|unknown)")

    @unittest.skipUnless(sys.platform == "linux", "Linux multipath socket adapter")
    def test_multipath_before_connect(self):
        # Transport setup reapplies O_NONBLOCK after connect. Check the
        # descriptor earlier, when a blocking connect would stall the dialer.
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as owned:
            path = Path(tmp) / "address.so"
            compiler = shlex.split(os.environ.get("CC", "cc"))
            subprocess.run([*compiler, "-shared", "-fPIC", ROOT / "lib/native/address.c", "-o", path], check=True)
            replace = ctypes.CDLL(str(path)).bn_mptcp_socket
            fd = owned.fileno()
            self.assertEqual(replace(fd, -1), 0)
            self.assertEqual(owned.getsockopt(socket.SOL_SOCKET, socket.SO_PROTOCOL), socket.IPPROTO_TCP)
            protocol = getattr(socket, "IPPROTO_MPTCP", 262)
            try:
                socket.socket(socket.AF_INET, socket.SOCK_STREAM, protocol).close()
            except OSError as e:
                self.skipTest(f"multipath socket unavailable: {e}")
            self.assertEqual(replace(fd, socket.AF_INET), 1)
            self.assertEqual(owned.getsockopt(socket.SOL_SOCKET, socket.SO_PROTOCOL), protocol)
            self.assertFalse(os.get_blocking(fd))
            self.assertFalse(os.get_inheritable(fd))

    @unittest.skipUnless(sys.platform == "linux" and Path("/proc/self/fdinfo").is_dir(), "uses Linux fdinfo")
    def test_multipath_socket_ownership(self):
        # Inspect the live subscription before shutdown can hide a leaked
        # descriptor or a missing close-on-exec flag on the replacement.
        with server() as env, worker(env, "sub", "probe", 1, NATS_MPTCP="1") as proc:
            root = Path("/proc", str(proc.pid))
            sockets = [fd.name for fd in (root / "fd").iterdir() if int(fd.name) > 2 and fd.is_socket()]
            self.assertEqual(len(sockets), 1)
            info = (root / "fdinfo" / sockets[0]).read_text().splitlines()
            flags = next(int(line.split()[1], 8) for line in info if line.startswith("flags:"))
            self.assertTrue(flags & os.O_CLOEXEC)
            self.assertTrue(flags & os.O_NONBLOCK)
            execute(env, "pub", "probe", "ok")
            self.assertEqual(proc.communicate(timeout=3)[0], b"probe: ok\n")

    def test_multipath_tcp_negotiation(self):
        # Linux UAPI IPPROTO_MPTCP and TCP_IS_MPTCP. Older Linux kernels
        # can negotiate the transport but cannot report it via getsockopt.
        if not hasattr(socket, "IPPROTO_MPTCP"):
            self.skipTest("no IPPROTO_MPTCP")
        try:
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_MPTCP)
        except OSError as e:
            self.skipTest(f"multipath socket unavailable: {e}")
        with listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            listener.settimeout(5)
            env = local_env("127.0.0.1:%d" % listener.getsockname()[1])
            with worker(env, "info", ready=None, NATS_MPTCP="1") as p:
                conn, _ = listener.accept()
                with conn, conn.makefile("rb") as reader:
                    conn.settimeout(3)
                    handshake(conn, reader)
                    out, _ = p.communicate(timeout=3)
                    try:
                        negotiated = conn.getsockopt(socket.IPPROTO_TCP, 43)
                    except OSError as e:
                        self.skipTest(f"no TCP_IS_MPTCP: {e}")
                    self.assertTrue(negotiated)
                    self.assertIn(b"mptcp=true", out)

    def test_graceful_shutdown_flushes_final_responses(self):
        for mode in ("graceful", "shared-graceful"):
            with self.subTest(mode=mode), server() as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_publish_batch(self):
        with server() as env:
            execute(env, "batch", binary=VERIFY)

    def test_buffered_requests(self):
        with server() as env:
            execute(env, "buffered-requests", binary=VERIFY)

    def test_channel_subscriptions(self):
        for mode in ("channels", "shared-channels"):
            with self.subTest(mode=mode), server() as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_custom_dialer_and_local_address(self):
        with server() as env:
            execute(env, "dialer", binary=VERIFY)

    def test_ipv4_mapped_ipv6_endpoints(self):
        with server() as env:
            port = env["NATS_ADDR"].rsplit(":", 1)[1]
            for host in ("::ffff:127.0.0.1", "::ffff:7f00:1"):
                address = f"[{host}]:{port}"
                with self.subTest(host=host, client="direct"):
                    execute(env, "demo", NATS_ADDR=address)
                with self.subTest(host=host, client="shared"):
                    execute(env, "shared", binary=VERIFY, NATS_ADDR=address)

    def test_local_address_matches_peer(self):
        for family, ip in [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")]:
            with self.subTest(ip=ip):
                try:
                    listener = socket.create_server((ip, 0), family=family)
                except OSError:
                    if family == socket.AF_INET6:
                        self.skipTest("IPv6 loopback unavailable")
                    raise
                with listener:
                    listener.settimeout(5)
                    host = f"[{ip}]" if family == socket.AF_INET6 else ip
                    env = local_env(f"{host}:{listener.getsockname()[1]}")
                    with worker(env, "endpoint", binary=VERIFY, ready=None) as proc:
                        conn, peer = listener.accept()
                        with conn, conn.makefile("rb") as reader:
                            conn.settimeout(5)
                            handshake(conn, reader)
                            out, _ = proc.communicate(timeout=5)
                            self.assertEqual(out, f"{host}:{peer[1]}".encode())

    def test_independent_event_listeners(self):
        with server() as env:
            execute(env, "events", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_public_api(self):
        with server() as env:
            execute(env, binary=VERIFY)

    def test_blood_request_go_reply(self):
        with server() as env, worker(env, "serve", binary=GO, ready=b"ready"):
            data = bytes(range(256)) * 1900 + b"\r\n"
            p = execute(env, "req", "interop.echo", "-", "Trace:a", "Trace:b",
                        data=data, NATS_RAW="1", NATS_SHOW_HEADERS="1")
            self.assertEqual(p.stdout, data)
            self.assertIn(b"From: go", p.stderr)

    def test_go_request_blood_reply(self):
        with server() as env, worker(env, "reply", "interop.echo", "--echo", 1, "workers"):
            execute(env, "request", binary=GO)

    def test_cancel_direct_read(self):
        with server() as env:
            execute(env, "cancel-read", binary=VERIFY, timeout=3)

    def test_no_responders(self):
        with server() as env:
            execute(env, "req", "nobody", "", error=b"NoResponders")

    def test_server_pool_and_no_echo(self):
        with server() as env:
            addr = "127.0.0.1:0"  # invalid syntax must fail before dialing any node
            execute(env, "info", NATS_ADDR=addr, error=b"invalid server port")
            target = "127.0.0.1:1,nats://localhost:" + env["NATS_ADDR"].split(":")[-1]
            p = execute(env, "info", NATS_ADDR=target, NATS_NO_RANDOMIZE="1", NATS_NO_ECHO="1")
            self.assertIn(b"headers=true", p.stdout)

    def test_userpass(self):
        with server(flags=["--user", "sam", "--pass", "a@b"]) as env:
            execute(env, "demo", NATS_USER="sam", NATS_PASSWORD="a@b")
            p = execute(env, "info", NATS_ADDR="nats://sam:a%40b@" + env["NATS_ADDR"])
            self.assertNotIn(b"sam", p.stdout)
            self.assertNotIn(b"a@b", p.stdout)
            p = execute(env, "info", NATS_USER="sam", NATS_PASSWORD="wrong", error=b"Authentication")
            self.assertNotIn(b"wrong", p.stderr)

    def test_token(self):
        with server(flags=["--auth", "temporary-token"]) as env:
            execute(env, "demo", NATS_TOKEN="temporary-token")
            execute(env, "demo", error=b"Authentication")

    def test_queue_permissions(self):
        config = """authorization { users: [
          {user: local, password: local, permissions: {subscribe: {allow: ["events allowed"]}}}
        ] }"""
        with server(config=config) as env, server() as alt:
            target = "nats://local:local@" + env["NATS_ADDR"]
            execute(env, "sub", "events", "1", "bad", NATS_ADDR=target, error=b"Permission")
            execute(env, "shared-permissions", binary=VERIFY, NATS_ADDR=target)
            execute(env, "permissions-default", binary=VERIFY, NATS_ADDR=target)
            execute(env, "permissions", binary=VERIFY, NATS_ADDR=target + "," + alt["NATS_ADDR"])

    def test_server_payload_limit(self):
        with server(config="max_payload: 100") as env:
            execute(env, "pub", "a", "x" * 100)
            execute(env, "pub", "a", "x" * 101, error=b"MaxPayload")
            execute(env, "pub", "a", "x" * 96, "K:v", error=b"MaxPayload")

    def test_heartbeat_and_dynamic_info(self):
        with scripted("sub", "topic", NATS_PING_INTERVAL_MS="30") as (proc, conn, reader):
            connect = handshake(conn, reader)
            self.assertTrue(json.loads(connect[8:])["headers"])
            self.assertEqual(reader.readline(), b"SUB topic 1\r\n")
            self.assertEqual(reader.readline(), b"UNSUB 1 1\r\n")
            self.assertEqual(reader.readline(), b"PING\r\n")
            conn.sendall(b'INFO {"ldm":true}\r\nPONG\r\n')
            self.assertEqual(reader.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\nPING\r\nMSG topic 1 2\r\nok\r\n")
            self.assertEqual(reader.readline(), b"PONG\r\n")
            self.assertEqual(reader.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\n")
            self.assertEqual(proc.communicate(timeout=2)[0], b"topic: ok\n")

    def test_injection(self):
        with server() as env:
            for bad in ["a\r\nPING", "bad.*", ">", "a..a"]:
                execute(env, "pub", bad, "data", error=b"Invalid")
            execute(env, "pub", "ok", "data", "X:foo\r\nEvil:a", error=b"Invalid")

    def test_forced_failover(self):
        with server() as env, server() as alt:
            execute(env, "force", binary=VERIFY,
                    NATS_ADDR=env["NATS_ADDR"] + "," + alt["NATS_ADDR"])

    def test_partial_info_and_explicit_empty_topology(self):
        with scripted("topology", binary=VERIFY) as (_, conn, reader):
            info = {"max_payload": 1024, "connect_urls": ["127.0.0.1:9812"], "remote_account": "service"}
            handshake(conn, reader, json.dumps(info).encode())
            for update in [{"ldm": True}, {"connect_urls": ["127.0.0.1:9813", "127.0.0.1:9814"], "ldm": True},
                           {"connect_urls": []}]:
                self.assertEqual(reader.readline(), b"PING\r\n")
                conn.sendall(b"INFO " + json.dumps(update).encode() + b"\r\nPONG\r\n")

    def test_malformed_info_disconnects_without_applying_update(self):
        for raw in [b'{"max_payload":0}', b'{"max_payload":4096,"ldm":false} trailing']:
            with self.subTest(raw=raw), scripted("broken-info", binary=VERIFY) as (_, conn, reader):
                handshake(conn, reader)
                self.assertEqual(reader.readline(), b"PING\r\n")
                conn.sendall(b"INFO " + raw + b"\r\nPONG\r\n")

    def test_discovered_failover(self):
        for mode in ["buffer", "automatic", "discover-auth"]:
            flags = ["--auth", "temporary-token"] if mode == "discover-auth" else []
            with self.subTest(mode=mode), server(flags=flags) as alt, scripted(mode, binary=VERIFY) as (_, conn, reader):
                info = {"max_payload": 1048576, "proto": 1, "headers": True,
                        "connect_urls": ["untrusted@" + alt["NATS_ADDR"], alt["NATS_ADDR"]]}
                fields = handshake(conn, reader, json.dumps(info).encode())
                if mode == "discover-auth":
                    self.assertEqual(json.loads(fields[8:])["auth_token"], "temporary-token")
                self.assertEqual(reader.readline(), b"SUB events.* verify 1\r\n")
                self.assertEqual(reader.readline(), b"UNSUB 1 3\r\n")
                self.assertEqual(reader.readline(), b"PUB events.order 1\r\n")
                self.assertEqual(reader.readline(), b"a\r\n")
                conn.sendall(b"MSG events.order 1 1\r\na\r\n")
                if mode == "buffer":
                    self.assertEqual(reader.readline(), b"PING\r\n")

    def test_legacy_inboxes(self):
        with server() as env:
            execute(env, binary=VERIFY, NATS_LEGACY_REQUESTS="1")

    def test_reply_multiplexing_on_wire(self):
        with scripted("mux", binary=VERIFY) as (_, conn, r):
            handshake(conn, r)
            cmd, wildcard, sid = r.readline().split()
            self.assertEqual(cmd, b"SUB")
            self.assertRegex(wildcard, rb"^_INBOX\.[a-zA-Z0-9_-]{22}r\.\*$")

            def request():
                command, subject, reply, size = r.readline().split()
                self.assertEqual((command, subject), (b"PUB", b"rpc"))
                self.assertTrue(reply.startswith(wildcard[:-1]))
                self.assertEqual(len(reply.split(b'.')[-1]), 8)
                r.read(int(size) + 2)
                return reply

            a, b = request(), request()
            self.assertNotEqual(a, b)

            def reply(subject, value):
                return b"MSG " + subject + b" " + sid + b" 1\r\n" + value + b"\r\n"

            conn.sendall(reply(b, b"2") + reply(b, b"3") + reply(b"wrong." + a, b"4") +
                         reply(wildcard[:-1] + b"bad", b"5") + reply(a, b"1"))
            self.assertEqual(r.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\n")

    def test_collect_replies(self):
        with server() as env:
            with worker(env, "reply", "everyone", "A"), worker(env, "reply", "everyone", "B"):
                p = execute(env, "many", "everyone", "?", NATS_RAW="1", NATS_REPLY_LIMIT="2")
                self.assertEqual(sorted(p.stdout), [65, 66])
            with worker(env, "reply", "one", "answer"):
                p = execute(env, "many", "one", "?", NATS_RAW="1", NATS_REPLY_IDLE_MS="10")
                self.assertEqual(p.stdout, b"answer")
            with worker(env, "reply", "empty", ""):
                p = execute(env, "many", "empty", "?", NATS_REPLY_END_EMPTY="1")
                self.assertEqual(p.stdout, b"")
            with worker(env, "reply", "limited", "toolong"):
                execute(env, "many", "limited", "?", NATS_REPLY_BYTES="2", error=b"MaxPayload")
            execute(env, "many", "none", "?", error=b"NoResponders")

    def test_replace_pool_preserves_active_session(self):
        with server() as primary, server(flags=["--auth", "temporary-token"]) as alt:
            execute(primary, "pool", binary=VERIFY, NATS_NEXT=alt["NATS_ADDR"])

    def test_partial_header_message_timeout_and_resume(self):
        data = (bytes(range(251)) * 1045)[:262144]
        header = b"NATS/1.0\r\nTrace: ok\r\n\r\n"
        with scripted("partial", binary=VERIFY) as (_, conn, reader):
            handshake(conn, reader)
            self.assertEqual(reader.readline(), b"SUB large 1\r\n")
            line = f"HMSG large 1 reply {len(header)} {len(data)+len(header)}\r\n"
            conn.sendall(line.encode() + header + data[:131072])
            self.assertEqual(reader.readline(), b"PUB resume 0\r\n")
            self.assertEqual(reader.readline(), b"\r\n")
            conn.sendall(data[131072:] + b"\r\nMSG large 1 4\r\ntail\r\n")

    def test_reusable_read_path(self):
        with server() as env:
            for count, size, batch in [
                    (7777, 128, 128), (81, 65535, 8), (81, 65536, 8), (81, 65537, 8),
                    (160, 131072, 4), (12, 1048576, 1)]:
                result = execute(env, "bench-into", count, size, batch)
                self.assertEqual(int(result.stdout.split()[0]), count)

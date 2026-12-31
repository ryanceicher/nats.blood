"""The packaged CLI should be useful without a server or credentials."""
import re
import socket
import subprocess
import unittest

from support import CLI, ROOT, execute, handshake, local_env, scripted, server, worker


class OfflineCLI(unittest.TestCase):
    def setUp(self):
        self.env = local_env("unsupported://unreachable")
        self.env.update(NATS_TLS="invalid", NATS_TOKEN_FILE="/missing/file")

    def test_no_arguments_print_help(self):
        p = execute(self.env)
        self.assertIn(b"Usage: nats ", p.stdout)
        self.assertNotIn(b"Hello from Blood!", p.stdout)
        self.assertEqual(p.stderr, b"")

    def test_help_uses_stdout(self):
        for args in [("--help",), ("-h",), ("js",), ("js", "-h"), ("obj", "--help"),
                     ("kv",), ("bench", "--help"), ("sub", "--help"), ("req", "-h"),
                     ("reply", "--help"), ("pub", "--help"), ("micro", "--help"),
                     ("js", "consumer", "--help"), ("js", "stream", "-h"),
                     ("js", "stream", "purge", "--help"), ("kv", "drop", "-h"),
                     ("obj", "drop", "--help")]:
            with self.subTest(args=args):
                p = execute(self.env, *args)
                self.assertIn(b"Usage: nats ", p.stdout)
                self.assertEqual(p.stderr, b"")

    def test_version_is_scriptable(self):
        manifest = (ROOT / "lib/package.blood").read_text()
        version = re.search(r'version: "(.+?)"', manifest)[1].encode()
        p = execute(self.env, "--version")
        self.assertEqual(p.stdout, b"blood-nats " + version + b"\n")
        self.assertEqual(p.stderr, b"")

    def test_usage_errors_precede_configuration(self):
        for args in [("unknown",), ("pub", "topic"), ("match",), ("info", "extra"),
                     ("demo", "extra"), ("rtt", "extra"), ("--version", "extra")]:
            with self.subTest(args=args):
                p = execute(self.env, *args, error=b"Usage: nats ")
                self.assertEqual(p.stdout, b"")
                self.assertNotIn(b"NATS_TLS", p.stderr)

    def test_match_is_offline(self):
        self.assertEqual(execute(self.env, "match", "work.>", "work.echo").stdout, b"true\n")

    def test_nested_usage_errors_precede_configuration(self):
        for args in [
            ("js", "unknown"), ("js", "stream", "unknown", "NAME"),
            ("js", "stream", "backup", "NAME", "file", "--misspelled"),
            ("js", "consumer", "delete", "STREAM"), ("js", "fetch", "STREAM"),
            ("js", "fetch", "S", "C", "1", "--ack", "--ack"),
            ("js", "fetch", "S", "C", "--no-wait", "3"),
            ("js", "fetch", "S", "C", "--no-wait", "--no-wait"),
            ("kv", "foo", "BUCKET"), ("kv", "delete", "BUCKET"),
            ("kv", "config", "typo", "{}"), ("obj", "ls", "BUCKET", "--wrong"),
            ("obj", "get", "BUCKET", "key"), ("micro", "bad-action"),
        ]:
            with self.subTest(args=args):
                p = execute(self.env, *args, error=b"Usage: nats ")
                self.assertEqual(p.stdout, b"")
                self.assertNotIn(b"NATS_TLS", p.stderr)

    def test_local_errors_do_not_dial_or_consume_input(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            env = local_env("127.0.0.1:%d" % listener.getsockname()[1])
            env["NATS_CONNECT_TIMEOUT_MS"] = "40"
            for args, error in [
                (("sub", "work", "zero"), b"unsigned integer"),
                (("reply", "work", "--echo", "0"), b"COUNT"),
                (("pub", "orders.*", "-"), b"publication subject"),
                (("sub", "invalid..pattern"), b"subscription subject"),
                (("pub", "orders", "-", "missing-colon"), b"Name:Value"),
                (("req", "orders", "-", "Bad Name:oops"), b"header name"),
                (("js", "get", "STREAM", "-5"), b"unsigned integer"),
                (("js", "fetch", "STREAM", "C", "bad"), b"unsigned integer"),
                (("js", "counter", "count", "bad"), b"signed increment"),
                (("kv", "update", "BUCKET", "key", "bad", "-"), b"unsigned integer"),
                (("bench", "1", "bad", "1"), b"unsigned integer"),
                (("traffic", "unknown", "10", "128", "2"), b"Usage: nats"),
                (("traffic", "fanout", "10", "131072", "3"), b"Usage: nats"),
                (("traffic", "pipeline", "10", "8", "1025"), b"Usage: nats"),
                (("rpcbench", "10", "128", "2"), b"batch size one"),
                (("jsbench", "bad", "10", "128", "1"), b"Usage: nats"),
                (("jsbench", "pub", "10", "128", "99999"), b"width"),
                (("sharedbench", "bad", "10", "128", "1"), b"Usage: nats"),
            ]:
                with self.subTest(args=args):
                    # Keep stdin open. Reading even one byte would block.
                    with subprocess.Popen([CLI, *args], stdin=subprocess.PIPE, env=env,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                        try:
                            self.assertEqual(process.wait(timeout=2), 1)
                        finally:
                            if process.poll() is None:
                                process.kill()
                        stdout, stderr = process.communicate(timeout=2)
                    self.assertEqual(stdout, b"")
                    self.assertIn(error, stderr)
            execute(env, "js", "info", NATS_JS_PUBLISH_RETRIES="bad", error=b"NATS_JS_PUBLISH_RETRIES")
            for command, action in (("kv", "get"), ("obj", "stat")):
                execute(env, command, action, "DATA", "item", NATS_LEADER_READS="bad", error=b"NATS_LEADER_READS")
            execute(env, "many", "work", "-", NATS_REPLY_END_EMPTY="bad", error=b"NATS_REPLY_END_EMPTY")
            for name, value in (("NATS_REPLY_LIMIT", "0"), ("NATS_REPLY_LIMIT", "1000001"),
                                ("NATS_REPLY_BYTES", "0"), ("NATS_REPLY_IDLE_MS", "86400001")):
                with self.subTest(option=name, value=value):
                    execute(env, "many", "work", "-", error=b"invalid multiple reply limits", **{name: value})
            execute(env, "js", "pub", "work", "-", NATS_JS_RETRY_WAIT_MS="86400001",
                    error=b"invalid asynchronous publish limits")
            listener.setblocking(False)
            with self.assertRaises(BlockingIOError):
                listener.accept()

    def test_subscription_startup_overflow(self):
        # Each command creates just one subscription. Deliveries can precede
        # the PONG, including enough to exhaust the server-side auto limit.
        for args in [("sub", "early", "2"), ("reply", "early", "--echo", "2")]:
            for limits, lost in [({"NATS_PENDING_MESSAGES": "1"}, 1), ({"NATS_MAX_PENDING_MEMORY": "1"}, 2)]:
                with self.subTest(args=args, limits=limits), scripted(
                        *args, expected_exit=1, **limits) as (proc, conn, reader):
                    handshake(conn, reader)
                    self.assertEqual(reader.readline(), b"SUB early 1\r\n")
                    self.assertEqual(reader.readline(), b"UNSUB 1 2\r\n")
                    self.assertEqual(reader.readline(), b"PING\r\n")
                    conn.sendall(2 * b"MSG early 1 response 2\r\nok\r\n" + b"PONG\r\n")
                    stdout, stderr = proc.communicate(timeout=3)
                    self.assertIn(b"SlowConsumer", stderr)
                    self.assertIn(f"dropped {lost}".encode(), stderr)
                    self.assertNotIn(b"Subscribed", stderr)
                    self.assertEqual(stdout, b"")
                    self.assertEqual(reader.read(), b"")

    def test_help_in_payload_position_is_literal(self):
        with server() as env, worker(env, "reply", "echo", "--echo") as responder:
            p = execute(env, "req", "echo", "--help", NATS_RAW="1")
            self.assertEqual(p.stdout, b"--help")
            responder.wait(timeout=3)

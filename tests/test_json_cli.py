"""JSON Lines keeps message boundaries and arbitrary bytes intact for scripts."""
import base64
import json
import os
import subprocess
import unittest
from pathlib import Path

from support import CLI, execute, handshake, local_env, scripted, server, worker


class JsonCLI(unittest.TestCase):
    def test_format_configuration_before_connect(self):
        env = local_env("unsupported://unreachable")
        execute(env, "info", NATS_JSON="maybe", error=b"NATS_JSON")
        execute(env, "sub", "orders", NATS_JSON="1", NATS_RAW="true", error=b"NATS_RAW")

    def test_structured_failure_codes(self):
        with server(js=True) as env:
            for args, kind, code, js_code in [
                (("req", "nobody", "query"), "NoResponders", 503, 0),
                (("js", "stream", "info", "MISSING"), "NotFound", 404, 10059),
                (("pub", "a..b", "ignored"), "Invalid", 0, 0),
            ]:
                with self.subTest(kind=kind):
                    result = execute(env, *args, NATS_JSON="true", error=kind.encode())
                    self.assertEqual(result.stdout, b"")
                    record = json.loads(result.stderr)["error"]
                    self.assertEqual((record["source"], record["kind"], record["code"], record["err_code"]),
                                     ("nats", kind, code, js_code))
                    self.assertFalse(record["truncated"])
                    self.assertEqual(record["sid"], 0)
                    self.assertTrue(record["message"])

    def test_bounded_error_description(self):
        error = dict(code=500, err_code=10000, description='failure "\n\x1b[31m\u202e' + "雪" * 3000)
        with server() as env, worker(env, "reply", "custom.INFO", json.dumps({"error": error})):
            result = execute(env, "js", "api", "INFO", NATS_JSON="1", NATS_JS_PREFIX="custom", error=b"failure")
        self.assertEqual(result.stderr.count(b"\n"), 1)
        self.assertNotIn(b"\x1b", result.stderr)
        self.assertNotIn("\u202e".encode(), result.stderr)
        record = json.loads(result.stderr)["error"]
        self.assertTrue(record["truncated"])
        self.assertEqual((record["code"], record["err_code"]), (500, 10000))
        self.assertTrue(record["message"].endswith("雪..."))

    def test_failure_after_delivery(self):
        with scripted("sub", "orders", "2", NATS_JSON="1", expected_exit=1) as (proc, conn, reader):
            handshake(conn, reader)
            self.assertEqual(reader.readline(), b"SUB orders 1\r\n")
            self.assertEqual(reader.readline(), b"UNSUB 1 2\r\n")
            self.assertEqual(reader.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\nMSG orders 1 2\r\nok\r\n-ERR 'server lost'\r\n")
            out, err = proc.communicate(timeout=3)
        self.assertEqual(base64.b64decode(json.loads(out)["data_base64"]), b"ok")
        self.assertIn(b"Subscribed to orders", err)
        self.assertEqual(json.loads(err.splitlines()[-1])["error"]["kind"], "Server")

    @unittest.skipUnless(os.name == "posix" and Path("/dev/full").is_char_device(), "needs the full device")
    def test_io_error(self):
        with open("/dev/full", "wb") as device:
            env = dict(local_env("unused://offline"), NATS_JSON="1")
            result = subprocess.run([CLI, "--version"], stdout=device, stderr=subprocess.PIPE, env=env, timeout=5)
        self.assertEqual(result.returncode, 1)
        record = json.loads(result.stderr)["error"]
        self.assertEqual((record["source"], record["kind"]), ("io", "Other"))

    def test_binary_frames_and_repeated_headers(self):
        messages = [b"", b"row 1\r\nrow 2\n\x00\xff"]
        binary = bytes(range(256)) * 769
        for size in (49151, 49152, 49153, 49154, 49155, len(binary)):
            messages.append(binary[:size])
        with server() as env, worker(env, "sub", "orders.*", len(messages), NATS_JSON="1") as proc:
            for i, data in enumerate(messages):
                execute(env, "pub", f"orders.{i}", "-", "Trace:first", 'Trace:"雪"', "trace:third", data=data)
            stdout, stderr = proc.communicate(timeout=5)
        self.assertEqual(stderr, b"")
        self.assertEqual(stdout.count(b"\n"), len(messages))
        for i, line in enumerate(stdout.splitlines()):
            row = json.loads(line)
            self.assertEqual(row["subject"], f"orders.{i}")
            self.assertEqual(row["reply"], "")
            self.assertEqual(row["status"], 0)
            self.assertEqual(row["description"], "")
            self.assertEqual(row["headers"], [{"name": "Trace", "value": "first"},
                                               {"name": "Trace", "value": '"雪"'},
                                               {"name": "trace", "value": "third"}])
            self.assertEqual(base64.b64decode(row["data_base64"], validate=True), messages[i])

    def test_status_empty_payload_and_escaping(self):
        with scripted("sub", "orders", "1", NATS_JSON="1") as (proc, conn, reader):
            handshake(conn, reader)
            self.assertEqual(reader.readline(), b"SUB orders 1\r\n")
            self.assertEqual(reader.readline(), b"UNSUB 1 1\r\n")
            self.assertEqual(reader.readline(), b"PING\r\n")
            header = b'NATS/1.0 503 "no responders"\r\nTrace: A\tB\r\n\r\n'
            command = f"HMSG orders 1 reply.here {len(header)} {len(header)}\r\n".encode()
            conn.sendall(b"PONG\r\n" + command + header + b"\r\n")
            self.assertEqual(reader.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\n")
            stdout, _ = proc.communicate(timeout=3)
        self.assertEqual(json.loads(stdout), {
            "subject": "orders", "reply": "reply.here", "status": 503, "description": '"no responders"',
            "headers": [{"name": "Trace", "value": "A\tB"}], "data_base64": "",
        })

    def test_message_boundaries_for_request_and_scatter_gather(self):
        with server() as env, worker(env, "reply", "echo", "--echo", "2") as proc:
            for command in ("req", "many"):
                p = execute(env, command, "echo", "a\nb", "Trace:a", NATS_JSON="true",
                            NATS_SHOW_HEADERS="1", NATS_REPLY_LIMIT="1")
                self.assertEqual(p.stdout.count(b"\n"), 1)
                self.assertEqual(base64.b64decode(json.loads(p.stdout)["data_base64"]), b"a\nb")
                self.assertIn(b"Trace: a", p.stderr)
            proc.wait(timeout=4)

    def test_broker_metadata_is_redacted_and_typed(self):
        with server(flags=("--auth", "local-test-token"), js=True) as env:
            addr = env["NATS_ADDR"]
            p = execute(env, "info", NATS_JSON="1", NATS_ADDR=f"nats://local-test-token@{addr}")
            self.assertNotIn(b"local-test-token", p.stdout + p.stderr)
            info = json.loads(p.stdout)
            self.assertEqual(info["url"], f"nats://{addr}")
            self.assertIs(info["jetstream"], True)
            self.assertGreater(info["max_payload"], 0)
            self.assertTrue(info["server_id"])
            rtt = execute(env, "rtt", NATS_JSON="1", NATS_TOKEN="local-test-token")
            self.assertGreaterEqual(json.loads(rtt.stdout)["rtt_ns"], 0)

    def test_stored_and_fetched_messages(self):
        data = b"\x00\xff\n\r"
        with server(js=True) as env:
            execute(env, "js", "stream", "create", "DATA", "a.b")
            execute(env, "js", "pub", "a.b", "-", "Trace:js", data=data)
            for method, selector in (("get", "1"), ("last", "a.b")):
                msg = json.loads(execute(env, "js", method, "DATA", selector, NATS_JSON="1").stdout)
                self.assertEqual(msg["seq"], 1)
                self.assertTrue(msg["time"])
                self.assertEqual(base64.b64decode(msg["data_base64"]), data)
                self.assertEqual(msg["headers"], [{"name": "Trace", "value": "js"}])
            execute(env, "js", "consumer", "create", "DATA", "worker")
            p = execute(env, "js", "fetch", "DATA", "worker", "1", "--ack", NATS_JSON="1")
            msg = json.loads(p.stdout)
            self.assertEqual(msg["subject"], "a.b")
            self.assertTrue(msg["reply"].startswith("$JS.ACK."))
            self.assertEqual(base64.b64decode(msg["data_base64"]), data)
            info = json.loads(execute(env, "js", "consumer", "info", "DATA", "worker").stdout)
            self.assertEqual(info["num_ack_pending"], 0)

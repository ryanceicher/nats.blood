"""Separate terminal display and diagnostics from byte-oriented output."""
import json
import os
import select
import subprocess
import unittest

from support import CLI, execute, handshake, scripted, server, worker

requires_pty = unittest.skipUnless(hasattr(os, "openpty"), "terminal display needs a POSIX pseudoterminal")


def terminal(env, *args, data=None, **options):
    import tty

    master, slave = os.openpty()
    try:
        tty.setraw(slave)
        result = subprocess.run([CLI, *args], env={**env, **options}, input=data, stdout=slave,
                                stderr=subprocess.PIPE, timeout=6)
        if result.returncode or not select.select([master], [], [], 1)[0]:
            raise AssertionError(f"CLI did not write to terminal: {result.stderr!r}")
        return os.read(master, 4096)
    finally:
        os.close(slave)
        os.close(master)


class TerminalOutput(unittest.TestCase):
    data = "雪\r\n\t\0\x1b\x7f\u0085\u2028\u202e🚚".encode() + b"\xff\xe0"
    display = "雪\\r\\n\\t\\x00\\x1b\\x7f\\u0085\\u2028\\u202e🚚".encode() + b"\\xff\\xe0"

    def test_payload_bytes_are_preserved_in_pipes_and_raw_mode(self):
        with server() as env, worker(env, "reply", "echo", "--echo", 2):
            request = ("req", "echo", "-")
            text = execute(env, *request, data=self.data).stdout
            self.assertTrue(text.endswith(b": " + self.data + b"\n"))
            self.assertEqual(execute(env, *request, data=self.data, NATS_RAW="1").stdout, self.data)

    @requires_pty
    def test_payload_terminal_display_and_raw_mode(self):
        with server() as env, worker(env, "reply", "echo", "--echo", 2):
            request = ("req", "echo", "-")
            raw = terminal(env, *request, data=self.data, NATS_RAW="1")
            self.assertEqual(raw, self.data)
            displayed = terminal(env, *request, data=self.data)
            self.assertEqual(displayed.split(b": ", 1)[1], self.display + b"\n")

    def test_info_single_line_and_json_roundtrip(self):
        name = "east\r\nwest\t\x1b雪"
        meta = json.dumps(dict(server_name=name, headers=True, max_payload=1048576, proto=1)).encode()
        for mode in ("1", "0"):
            with self.subTest(mode=mode), scripted("info", NATS_JSON=mode) as (proc, conn, reader):
                handshake(conn, reader, meta)
                out, _ = proc.communicate(timeout=3)
                if mode == "1":
                    self.assertEqual(json.loads(out)["server_name"], name)
                else:
                    self.assertEqual(out.count(b"\n"), 1)
                    self.assertIn("east\\r\\nwest\\t\\x1b雪".encode(), out)

    def test_header_diagnostics_do_not_change_json(self):
        with server() as env, worker(env, "reply", "echo", "--echo"):
            result = execute(env, "req", "echo", "body", "Trace:left\tright", NATS_SHOW_HEADERS="1", NATS_JSON="1")
            self.assertEqual(result.stderr, b"Trace: left\\tright\n")
            self.assertEqual(json.loads(result.stdout)["headers"][0]["value"], "left\tright")

    def test_server_error_is_one_bounded_line(self):
        error = dict(code=500, err_code=10000, description="failed\n\t雪" + "z" * 9000)
        with server() as env, worker(env, "reply", "custom.INFO", json.dumps({"error": error})):
            result = execute(env, "js", "api", "INFO", NATS_JS_PREFIX="custom", error=b"failed")
        self.assertEqual(result.stderr.count(b"\n"), 1)
        self.assertIn("failed\\n\\t雪".encode(), result.stderr)
        self.assertLess(len(result.stderr), 8300)
        self.assertTrue(result.stderr.endswith(b"...\n"))

    def stored_object(self):
        env = self.enterContext(server(js=True))
        execute(env, "obj", "create", "FILES")
        execute(env, "obj", "put", "FILES", "item", "-", data=self.data)
        return env, ("obj", "get", "FILES", "item", "-")

    def test_object_stream(self):
        env, args = self.stored_object()
        self.assertEqual(execute(env, *args).stdout, self.data)
        self.assertEqual(execute(env, *args, NATS_RAW="1").stdout, self.data)

    @requires_pty
    def test_object_terminal_display_and_raw_mode(self):
        env, args = self.stored_object()
        self.assertEqual(terminal(env, *args, NATS_RAW="1"), self.data)
        self.assertEqual(terminal(env, *args), self.display)

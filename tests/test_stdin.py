"""Prove oversized publications stop reading as soon as the negotiated limit is exceeded."""
import subprocess
import tempfile
import unittest

from support import CLI, execute, server


class BoundedInput(unittest.TestCase):
    def assert_consumed(self, env, args, count, **options):
        with tempfile.TemporaryFile() as data:
            data.truncate(4 * 1024 * 1024)
            result = subprocess.run([CLI, *args], stdin=data, capture_output=True, timeout=4, env={**env, **options})
            self.assertEqual(result.returncode, 1, result.stderr[:256])
            self.assertIn(b"MaxPayload", result.stderr)
            self.assertEqual(data.tell(), count)

    def test_publications_observe_broker_limit_and_encoded_headers(self):
        with server(config="max_payload: 100") as env:
            for prefix in (["pub"], ["req"], ["many"], ["js", "pub"]):
                with self.subTest(command=prefix):
                    args = [*prefix, "events", "-"]
                    self.assert_consumed(env, args, 101)
                    # The NATS header block includes its protocol line and final CRLF.
                    self.assert_consumed(env, [*args, "K:v", "K:雪"], 75)
                    self.assert_consumed(env, [*args, "K:v"], 0, NATS_MAX_PAYLOAD="17")
            self.assert_consumed(env, ["js", "api", "INFO", "-"], 101)

    def test_empty_body_and_exact_limit(self):
        with server(config="max_payload: 100") as env:
            execute(env, "pub", "events", "-", data=b"x" * 100)
            execute(env, "pub", "events", "-", "K:v", data=b"x" * 82)
            execute(env, "pub", "events", "-", "K:v", data=b"", NATS_MAX_PAYLOAD="18")
            execute(env, "pub", "events", "-", "K:v", data=b"x", NATS_MAX_PAYLOAD="18", error=b"MaxPayload")

    def test_kv_uses_bounded_reads(self):
        with server(js=True) as env:
            execute(env, "kv", "create", "INPUT")
            for op in (["put", "key"], ["add", "key"], ["update", "key", "1"]):
                with self.subTest(operation=op):
                    header = b"NATS/1.0\r\nNats-Expected-Last-Subject-Sequence: 1\r\n\r\n"
                    limit = 16384 if op[0] == "put" else 16384 - len(header)
                    self.assert_consumed(env, ["kv", op[0], "INPUT", *op[1:], "-"], limit + 1,
                                         NATS_MAX_PAYLOAD="16384")

    def test_pipe_does_not_require_eof_after_overflow(self):
        with server() as env, subprocess.Popen(
            [CLI, "pub", "events", "-"], stdin=subprocess.PIPE, stderr=subprocess.PIPE,
            env={**env, "NATS_MAX_PAYLOAD": "8"},
        ) as proc:
            try:
                proc.stdin.write(b"123456789")
                proc.stdin.flush()
                self.assertEqual(proc.wait(timeout=2), 1)
                self.assertIn(b"MaxPayload", proc.stderr.read())
            finally:
                if proc.poll() is None:
                    proc.kill()

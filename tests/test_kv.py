import json
import unittest

from support import GO, VERIFY, execute, server, worker


class KeyValue(unittest.TestCase):
    def test_cli_read_routes(self):
        with server(js=True) as env:
            execute(env, "kv", "create", "WORK")
            execute(env, "kv", "put", "WORK", "key", "one")
            for flag, route in (("0", b"DIRECT.GET.KV_WORK.$KV.WORK.key"), ("true", b"STREAM.MSG.GET.KV_WORK")):
                with self.subTest(flag=flag), worker(env, "sub", "$JS.API.>", 2) as trace:
                    result = execute(env, "kv", "get", "WORK", "key", NATS_LEADER_READS=flag, NATS_RAW="1")
                    self.assertEqual(result.stdout, b"one")
                    requests, _ = trace.communicate(timeout=5)
                    self.assertIn(b"$JS.API." + route + b": ", requests)

    def test_paged_snapshot(self):
        for mode in ("js-snapshot", "shared-snapshot"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_domain(self):
        with server(js=True, config="jetstream { domain: EDGE }") as env:
            execute(env, "js-domain", binary=VERIFY)

    def test_mirror_and_sources(self):
        with server(js=True) as env:
            execute(env, "js-kv-replication", binary=VERIFY)

    def test_streamed_filtered_keys(self):
        with server(js=True) as env:
            execute(env, "js-key-list", binary=VERIFY)

    def test_key_value(self):
        with server(js=True) as env:
            execute(env, "js-kv", binary=VERIFY)

    def test_watch_and_history(self):
        with server(js=True) as env:
            execute(env, "js-kv-watch", binary=VERIFY)

    def test_go_compatibility(self):
        with server(js=True) as env:
            execute(env, "kv-create", binary=GO)
            execute(env, "js-kv-interop", binary=VERIFY)
            execute(env, "kv-check", binary=GO)
            execute(env, "js-kv-verify", binary=VERIFY)

    def test_cli_key_value(self):
        with server(js=True) as env:
            def kv(*args, **kwargs):
                return execute(env, "kv", *args, **kwargs).stdout
            kv("create", "team", 3)
            self.assertEqual(json.loads(kv("list")), ["team"])
            rev = int(kv("add", "team", "west.a", "v1"))
            data = b"\x00\xfftest"
            self.assertEqual(int(kv("update", "team", "west.a", rev, "-", data=data)), rev + 1)
            kv("update", "team", "west.a", rev, "oops", error=b"Conflict")
            self.assertEqual(kv("get", "team", "west.a", NATS_RAW="1"), data)
            self.assertEqual(json.loads(kv("get", "team", "west.a", 1))["value"], "v1")
            self.assertEqual(json.loads(kv("watch", "team", "west.*", 1))["revision"], rev + 1)
            self.assertEqual(len(kv("history", "team", "west.a").splitlines()), 2)
            kv("purge", "team", "west.a", rev + 1)
            self.assertEqual(json.loads(kv("keys", "team")), [])
            kv("drop", "team")

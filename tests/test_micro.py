import json
import unittest

from support import GO, VERIFY, execute, server, worker


class Micro(unittest.TestCase):
    def test_drain_and_hooks(self):
        for mode in ("micro-drain", "shared-micro-drain"):
            with self.subTest(mode=mode), server() as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_blood_service_go_client(self):
        with server() as env, worker(env, "serve-micro", binary=VERIFY, ready=b"ready"):
            execute(env, "client-micro", binary=GO)

    def test_shared_service_go_client(self):
        with server() as env, worker(env, "shared-serve-go", binary=VERIFY, ready=b"ready",
                                     BLOOD_RT_LOCKDEP="strict"):
            execute(env, "client-micro", binary=GO)

    def test_concurrent_service_workers(self):
        with server() as env:
            execute(env, "shared-service-pool", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_two_services_on_one_connection(self):
        with server() as env:
            execute(env, "shared-service", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")
            execute(env, "shared-service-limits", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_denied_service_endpoint(self):
        config = """authorization { users: [
          {user: local, password: local, permissions: {subscribe: {deny: ["limited"]}}}
        ] }"""
        with server(config=config) as env:
            target = "nats://local:local@" + env["NATS_ADDR"]
            execute(env, "shared-service-denied", binary=VERIFY, NATS_ADDR=target, BLOOD_RT_LOCKDEP="strict")

    def test_go_service_blood_client(self):
        with server() as env, worker(env, "serve-micro", binary=GO, ready=b"ready"):
            execute(env, "client-micro", binary=VERIFY)

    def test_discover_every_service(self):
        with server() as env, worker(env, "serve-micro", binary=GO, ready=b"ready"), \
                worker(env, "serve-micro", binary=VERIFY, ready=b"ready"):
            for verb in ["ping", "info", "stats"]:
                data = execute(env, "micro", verb, NATS_REPLY_LIMIT="2").stdout
                replies = json.loads(data)
                self.assertEqual(sorted(r["name"] for r in replies), ["Echo", "GoEcho"])
                self.assertEqual(len({r["id"] for r in replies}), 2)
            execute(env, "req", "go.echo", "done")
            for _ in range(2):
                execute(env, "req", "api.v1.echo", "hey")
            execute(env, "req", "api.v1.reject", "bad")

import json
import time
import unittest

from support import GO, VERIFY, execute, handshake, scripted, server


def message(subject, sid, data):
    return b"MSG %s %s %d\r\n" % (subject, sid, len(data)) + data + b"\r\n"


def header_frame(subject, sid, headers, data=b""):
    size = len(headers)
    return b"HMSG %s %s %d %d\r\n" % (subject, sid, size, size + len(data)) + headers + data + b"\r\n"


def status(subject, sid, code):
    return header_frame(subject, sid, b"NATS/1.0 " + code + b"\r\n\r\n")


def expired(subject, sid, count):
    return status(subject, sid, b"408 Request Timeout\r\nNats-Pending-Messages: %d" % count)


def work(sid, number):
    return message(b"work", sid, str(number).encode())


def deliveries(sid, start, stop):
    return b"".join(work(sid, i) for i in range(start, stop))


class JetStream(unittest.TestCase):
    def test_push_channel_recovery_keeps_internal_sid_private(self):
        with server(js=True) as env:
            execute(env, "channel-pressure", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_priority_window_preserves_arrival_order(self):
        for mode in ("js-pair", "js-pair-drain", "shared-pair", "shared-pair-drain",
                     "js-pair-expire", "shared-pair-expire", "js-pair-pulse", "shared-pair-pulse"):
            interrupted = mode.endswith(("-expire", "-pulse"))
            with self.subTest(mode=mode), scripted(mode, binary=VERIFY) as (_, conn, r):
                handshake(conn, r)
                active = {}
                pulls = []

                while line := r.readline():
                    parts = line.split()
                    if parts[0] == b"PING":
                        conn.sendall(b"PONG\r\n")
                    elif parts[0] == b"SUB":
                        _, reply, sid = parts
                        active[sid] = reply
                    elif parts[0] == b"UNSUB":
                        active.pop(parts[1])
                    else:
                        cmd, subject, reply, size = parts
                        self.assertEqual((cmd, subject), (b"PUB", b"$JS.API.CONSUMER.MSG.NEXT.ORDERS.worker"))
                        self.assertEqual(active[sid], reply)
                        request = json.loads(r.read(int(size) + 2))
                        self.assertEqual((request["group"], request["priority"]), ("workers", 2))
                        expected = (6, 4, 3) if interrupted else (6, 4)
                        self.assertEqual(request["batch"], expected[len(pulls)])
                        pulls.append(sid)
                        if len(pulls) == 1:
                            conn.sendall(work(pulls[0], 0) + work(pulls[0], 1))
                            # Stagger the two absolute pull deadlines.
                            if mode.endswith("-expire"):
                                time.sleep(.2)
                            conn.sendall(work(pulls[0], 2))
                        elif interrupted and len(pulls) == 2:
                            # The newer pull delivers last. Only the first
                            # pull should be retired when its timer fires.
                            if mode.endswith("-pulse"):
                                time.sleep(.15)
                            conn.sendall(work(pulls[1], 3))
                        elif interrupted:
                            self.assertIn(pulls[1], active)
                            conn.sendall(b"".join(work(pulls[1 + i % 2], i) for i in range(4, 10)))
                        else:
                            pulse = b"NATS/1.0 100 Idle Heartbeat\r\n\r\n"
                            header = b"HMSG %s %s %d %d\r\n" % (reply, sid, len(pulse), len(pulse))
                            conn.sendall(header + pulse + b"\r\n" + b"".join(work(pulls[i % 2], i) for i in range(3, 10)))
                self.assertEqual(len(set(pulls)), 3 if interrupted else 2)
                self.assertFalse(active)

    def test_rolling_priority_restores_only_expired_credit(self):
        for mode in ("shared-priority", "shared-priority-bad"):
            with self.subTest(mode=mode), scripted(mode, binary=VERIFY) as (_, conn, r):
                handshake(conn, r)
                pulls = []
                active = {}
                bad = mode.endswith("-bad")
                expected = [6] if bad else [6, 2, 2, 1]

                while line := r.readline():
                    parts = line.split()
                    if parts[0] == b"PING":
                        conn.sendall(b"PONG\r\n")
                    elif parts[0] == b"SUB":
                        _, reply, sid = parts
                        self.assertFalse(active or pulls)
                        active[sid] = reply
                    elif parts[0] == b"UNSUB":
                        active.pop(parts[1])
                    else:
                        cmd, subject, reply, size = parts
                        self.assertEqual((cmd, subject), (b"PUB", b"$JS.API.CONSUMER.MSG.NEXT.ORDERS.worker"))
                        self.assertEqual(active[sid], reply)
                        request = json.loads(r.read(int(size) + 2))
                        self.assertEqual((request["group"], request["priority"]), ("workers", 2))
                        self.assertEqual(request["batch"], expected[len(pulls)])
                        pulls.append(request["batch"])
                        if bad:
                            conn.sendall(expired(reply, sid, 7))
                        elif len(pulls) == 1:
                            conn.sendall(deliveries(sid, 0, 2))
                        elif len(pulls) == 2:
                            conn.sendall(deliveries(sid, 2, 4))
                        elif len(pulls) == 3:
                            conn.sendall(deliveries(sid, 4, 5) + expired(reply, sid, 1))
                        else:
                            conn.sendall(deliveries(sid, 5, 10))
                self.assertEqual(pulls, expected)
                self.assertFalse(active)

    def test_first_managed_pull_waits_for_route_interest(self):
        for case, attempts in (("limit", 3), ("ok", 4), ("missing", 4), ("existing", 1),
                               ("nowait", 1), ("partial", 1), ("short", 1)):
            with self.subTest(case=case), scripted("js-initial-pull-" + case, binary=VERIFY) as (_, conn, r):
                handshake(conn, r)
                info = dict(stream_name="ORDERS", name="worker", created="2026-01-01T00:00:00Z",
                            config=dict(durable_name="worker"), cluster=dict(name="C", leader="remote"))
                absent = dict(error=dict(code=404, err_code=10014, description="consumer not found"))
                active, sends = {}, []

                while line := r.readline():
                    parts = line.split()
                    if parts[0] == b"PING":
                        conn.sendall(b"PONG\r\n")
                    elif parts[0] == b"SUB":
                        active[parts[2]] = parts[1]
                    elif parts[0] == b"UNSUB":
                        if len(parts) == 2:
                            active.pop(parts[1])
                    else:
                        cmd, subject, reply, size = parts
                        self.assertEqual(cmd, b"PUB")
                        data = r.read(int(size) + 2)[:-2]
                        sid, = [i for i, name in active.items()
                                if name == reply or (name.endswith(b".*") and reply.startswith(name[:-1]))]
                        if subject == b"$JS.API.CONSUMER.INFO.ORDERS.worker":
                            conn.sendall(message(reply, sid, json.dumps(info if case == "existing" else absent).encode()))
                        elif subject == b"$JS.API.CONSUMER.CREATE.ORDERS.worker":
                            self.assertNotEqual(case, "existing")
                            conn.sendall(message(reply, sid, json.dumps(info).encode()))
                        else:
                            self.assertEqual(subject, b"$JS.API.CONSUMER.MSG.NEXT.ORDERS.worker")
                            self.assertEqual(json.loads(data)["batch"], 2)
                            self.assertLess(len(sends), attempts)
                            self.assertFalse(any(old == reply for old, _ in sends))
                            sends.append((reply, time.monotonic()))
                            if case == "limit" and len(sends) == 3:
                                response = status(reply, sid, b"409 Exceeded MaxRequestBatch of 1")
                            elif case == "ok" and len(sends) == 3:
                                response = message(reply, sid, b"one") + message(reply, sid, b"two")
                            else:
                                response = (message(reply, sid, b"one") if case == "partial" else b"") + status(reply, sid, b"503")
                            conn.sendall(response)
                self.assertFalse([name for name in active.values() if not name.endswith(b".*")])
                if case != "short":
                    self.assertEqual(len(sends), attempts)
                if attempts > 1:
                    self.assertGreaterEqual(sends[2][1] - sends[0][1], 0.025)

    def test_retry_consumer_after_route_loss(self):
        # Five consecutive 503s exceed the original recovery budget. A
        # follow-up pull with retries disabled must fail immediately.
        for mode in ("js-retry-pull", "shared-retry-pull", "shared-retry-pull-stream"):
            with self.subTest(mode=mode), scripted(mode, binary=VERIFY) as (_, conn, r):
                handshake(conn, r)
                active = {}
                sends = []
                while line := r.readline():
                    if line == b"PING\r\n":
                        conn.sendall(b"PONG\r\n")
                        continue
                    parts = line.split()
                    if parts[0] == b"SUB":
                        _, reply, sid = parts
                        active[sid] = reply
                        continue
                    if parts[0] == b"UNSUB":
                        active.pop(parts[1])
                        continue
                    cmd, subject, reply, size = parts
                    self.assertEqual((cmd, subject), (b"PUB", b"$JS.API.CONSUMER.MSG.NEXT.ORDERS.worker"))
                    self.assertEqual(active[sid], reply)
                    self.assertGreater(json.loads(r.read(int(size) + 2))["batch"], 0)
                    sends.append(time.monotonic())
                    self.assertLessEqual(len(sends), 7)
                    if len(sends) == 6:
                        conn.sendall(b"MSG work %s 2\r\nok\r\n" % sid)
                    else:
                        header = b"NATS/1.0 503\r\n\r\n"
                        conn.sendall(b"HMSG %s %s %d %d\r\n" % (reply, sid, len(header), len(header)) + header + b"\r\n")
                self.assertEqual(len(sends), 7)
                self.assertGreaterEqual(sends[1] - sends[0], 0.09)
                self.assertFalse(active)

    def test_ordered_pull_with_no_status_or_delivery(self):
        for mode in ("js-lost-pull", "shared-lost-pull"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_lazy_multi_page_resource_lists(self):
        with server(js=True) as env:
            for mode in ("js-listing", "shared-listing"):
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict", timeout=30)

    def test_direct_protocol_failures(self):
        with scripted("js-direct-failures", binary=VERIFY) as (_, conn, r):
            handshake(conn, r)
            for case in ("old", "gap", "wrong-eob", "bad-count", "truncated"):
                cmd, inbox, sid = r.readline().split()
                self.assertEqual(cmd, b"SUB")
                self.assertEqual(r.readline(), b"UNSUB %s 4\r\n" % sid)
                cmd, subject, reply, size = r.readline().split()
                self.assertEqual((cmd, subject, reply), (b"PUB", b"$JS.API.DIRECT.GET.DIRECT", inbox))
                self.assertEqual(json.loads(r.read(int(size) + 2))["batch"], 3)

                headers = (b"NATS/1.0\r\nNats-Stream: DIRECT\r\nNats-Subject: item.a\r\n"
                           b"Nats-Sequence: 3\r\nNats-Time-Stamp: 2025-01-01T00:00:00Z\r\n")
                if case != "old":
                    headers += b"Nats-Num-Pending: %s\r\n" % (b"-1" if case == "bad-count" else b"0")
                    headers += b"Nats-Last-Sequence: %s\r\n" % (b"2" if case == "gap" else b"0")
                reply = header_frame(inbox, sid, headers + b"\r\n", b"x")
                if case == "wrong-eob":
                    reply += header_frame(inbox, sid, b"NATS/1.0 204 EOB\r\nNats-Last-Sequence: 4\r\nNats-Num-Pending: 0\r\n\r\n")
                conn.sendall(reply)
                self.assertEqual(r.readline(), b"UNSUB %s\r\n" % sid)
            self.assertEqual(r.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\n")

    def test_direct_batches_and_multi_last(self):
        for mode in ("js-direct", "shared-direct"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_shared_fetch_memory_budget(self):
        with server(js=True) as env:
            execute(env, "fetch-budget", binary=VERIFY)

    def test_streaming_fetch_and_prefetch(self):
        for mode in ("js-prefetch", "shared-prefetch"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_counter_and_scheduler(self):
        with server(js=True) as env:
            execute(env, "js-advanced", binary=VERIFY)

    def test_atomic_batches(self):
        with server(js=True) as env:
            execute(env, "js-atomic", binary=VERIFY)

    def test_api_trace(self):
        with server(js=True) as env:
            execute(env, "js-trace", binary=VERIFY)
            execute(env, "shared-trace", binary=VERIFY)

    def test_streams(self):
        with server(js=True) as env:
            execute(env, "js-stream", binary=VERIFY)

    def test_stream_consumer_handles(self):
        with server(js=True) as env:
            execute(env, "js-handles", binary=VERIFY)
            execute(env, "shared-handles", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_unavailable(self):
        with server() as env:
            execute(env, "js-disabled", binary=VERIFY)

    def test_publish_and_retrieval(self):
        with server(js=True) as env:
            execute(env, "js-publish", binary=VERIFY)

    def test_publish_window_and_retry(self):
        with server(js=True) as env:
            execute(env, "js-window", binary=VERIFY)

    def test_publish_receipts(self):
        for mode in ("js-receipts", "shared-receipts"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_publish_async(self):
        with server(js=True) as env:
            execute(env, "js-async", binary=VERIFY)

    def test_priority_groups(self):
        with server(js=True) as env:
            execute(env, "js-priority", binary=VERIFY)

    def test_pull_subscription_lifetimes(self):
        with server(js=True) as env:
            execute(env, "js-delivery-lifetimes", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_shared_push_ownership(self):
        with server(js=True) as env:
            execute(env, "shared-managed", binary=VERIFY, BLOOD_THREADS="6", BLOOD_RT_LOCKDEP="strict")

    def test_cancelled_handler_cleans_up_without_reconnecting(self):
        with server(js=True) as env:
            execute(env, "js-cancel-push", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_managed_push_ownership(self):
        with server(js=True) as env:
            execute(env, "js-managed", binary=VERIFY)

    def test_consumer_admin(self):
        with server(js=True) as env:
            execute(env, "js-consumers", binary=VERIFY)

    def test_pull_and_ack(self):
        with server(js=True) as env:
            execute(env, "js-pull", binary=VERIFY)

    def test_go_jetstream_roundtrip(self):
        with server(js=True) as env:
            execute(env, "js-create", binary=GO)
            execute(env, "js-interop", binary=VERIFY)
            execute(env, "js-check", binary=GO)

    def test_callbacks_and_drain(self):
        with server(js=True) as env:
            execute(env, "js-callbacks", binary=VERIFY)
            execute(env, "shared-callbacks", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_push(self):
        with server(js=True) as env:
            execute(env, "js-push", binary=VERIFY)

    def test_ordered_push_recovery(self):
        for mode in ("js-ordered-push", "shared-ordered-push"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_feed_prefetch(self):
        with server(js=True) as env:
            execute(env, "js-feed", binary=VERIFY)

    def test_ordered_fetch_cursor(self):
        for mode in ("js-cursor", "shared-cursor"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_feed_ordered(self):
        with server(js=True) as env:
            execute(env, "js-ordered", binary=VERIFY)

    def test_buffered_ack_window(self):
        with server(js=True) as env:
            execute(env, "js-ack-window", binary=VERIFY)

    def test_cli_jetstream(self):
        with server(js=True) as env:
            def js(*args, **kwargs):
                return execute(env, "js", *args, **kwargs).stdout
            self.assertEqual(json.loads(js("info"))["streams"], 0)
            js("stream", "create", "ORDERS", "orders.*")
            js("consumer", "create", "ORDERS", "worker", "orders.*")
            data = bytes(range(256)) * 500
            result = json.loads(js("pub", "orders.add", "-", "Trace:1", data=data))
            self.assertEqual(result["seq"], 1)
            self.assertEqual(js("last", "ORDERS", "orders.add", NATS_RAW="1"), data)
            self.assertEqual(js("fetch", "ORDERS", "worker", "2", "--ack", "--no-wait", NATS_RAW="1"), data)
            info = json.loads(js("consumer", "info", "ORDERS", "worker"))
            self.assertEqual(info["ack_floor"]["stream_seq"], 1)
            self.assertEqual(json.loads(js("api", "STREAM.NAMES"))["streams"], ["ORDERS"])
            js("consumer", "delete", "ORDERS", "worker")
            js("stream", "delete", "ORDERS")
            js("stream", "config", "create", "-", data=b'{"name":"S","storage":"memory"}')
            self.assertEqual(json.loads(js("stream", "list")), ["S"])

    def test_atomic_and_counter_commands(self):
        with server(js=True) as env:
            for stream, flag in [("BATCH", "allow_atomic"), ("COUNT", "allow_msg_counter")]:
                cfg = {"name": stream, "storage": "memory", "subjects": [stream + ".>"], flag: True}
                execute(env, "js", "stream", "config", "create", json.dumps(cfg))
            p = execute(env, "js", "counter", "COUNT.a", -5)
            self.assertEqual(json.loads(p.stdout)["val"], "-5")
            items = [{"subject": "BATCH.a", "data": "one", "headers": {"Key": "value"}},
                     {"subject": "BATCH.b", "base64": "AAH/"}]
            p = execute(env, "js", "atomic", "BATCH", "-", data=json.dumps(items).encode())
            self.assertEqual(json.loads(p.stdout)["count"], 2)
            p = execute(env, "js", "get", "BATCH", 2, NATS_RAW="1")
            self.assertEqual(p.stdout, b"\0\1\xff")
            items[1]["headers"] = {"Nats-Batch-Commit": "1"}
            execute(env, "js", "atomic", "BATCH", json.dumps(items), error=b"Invalid")

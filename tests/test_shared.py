import socket
import time
import unittest

from support import VERIFY, execute, handshake, read_line, scripted, server


class Shared(unittest.TestCase):
    def test_concurrent_queue_stats_before_startup_and_during_load(self):
        with server() as env:
            execute(env, "queue-stats", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_concurrent_stop_at_driver_startup(self):
        with server() as env:
            execute(env, "stop-at-startup", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_stale_publisher_during_suspended_reconnect(self):
        with server() as env:
            execute(env, "shared-suspended-publish", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_publish_queue_byte_limits(self):
        with server(js=True) as env:
            execute(env, "shared-pubqueue-tiny", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_multi_producer_publish_queue(self):
        with server(js=True) as env:
            execute(env, "shared-pubqueue", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_publish_and_receive_batches(self):
        for mode in ("shared-batch", "shared-js-batch"):
            with self.subTest(mode=mode), server(js="js" in mode) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_async_request_handles(self):
        for mode in ("shared-futures", "shared-futures-legacy"):
            with self.subTest(mode=mode), server() as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_callback_barrier(self):
        with server() as env:
            execute(env, "shared-barrier", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_parallel_echo_and_timeout(self):
        for mode in ("shared", "shared-legacy"):
            with self.subTest(mode=mode), server() as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_interrupt_pending_requests(self):
        for mode in ("shared-request-drain", "shared-request-reconnect"):
            with self.subTest(mode=mode), server() as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_indexed_requests(self):
        with scripted("shared-index", binary=VERIFY, BLOOD_RT_LOCKDEP="strict") as (proc, conn, reader):
            handshake(conn, reader)
            cmd, wildcard, sid = reader.readline().split()
            self.assertEqual(cmd, b"SUB")
            self.assertRegex(wildcard, rb"^_INBOX\.[a-zA-Z0-9_-]{22}r\.\*$")
            inboxes = {}
            for _ in range(5):
                cmd, subject, reply, size = reader.readline().split()
                self.assertEqual((cmd, subject), (b"PUB", b"rpc"))
                self.assertTrue(reply.startswith(wildcard[:-1]))
                self.assertEqual(len(reply.split(b'.')[-1]), 8)
                inboxes[reader.read(int(size) + 2)[:-2]] = reply
            self.assertEqual(len(set(inboxes.values())), 5)

            def frame(inbox, body):
                return b"MSG %s %s %d\r\n%s\r\n" % (inbox, sid, len(body), body)

            a, b, c = (inboxes[k] for k in (b"A", b"B", b"C"))
            conn.sendall(
                frame(inboxes[b"late"], b"late") + frame(b, b"B") + frame(b, b"duplicate")
                + frame(b"other." + a, b"wrong") + frame(wildcard[:-1] + b"not-a-token", b"bad")
                + frame(wildcard[:-1] + b"0" + c.split(b".")[-1], b"noncanonical")
                + frame(inboxes[b"last"], b"last") + frame(c, b"C") + frame(a, b"A")
            )
            self.assertEqual(reader.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\n")
            _, err = proc.communicate(timeout=4)
            self.assertEqual(proc.returncode, 0, err)

    def test_queued_messages_and_backpressure(self):
        with server() as env:
            execute(env, "shared-slow", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_cancel_and_reconnect(self):
        with server() as a, server() as b:
            execute(a, "shared-reconnect", binary=VERIFY,
                    NATS_ADDR=a["NATS_ADDR"] + "," + b["NATS_ADDR"], BLOOD_RT_LOCKDEP="strict")
            execute(a, "shared-cancel", binary=VERIFY, timeout=3)

    def test_remaining_readers_keep_fifo_order_on_unsubscribe(self):
        with server() as env:
            execute(env, "shared-waiters", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_cancel_individual_waiters(self):
        with server(js=True) as env:
            execute(env, "shared-cancellation", binary=VERIFY, timeout=5, BLOOD_RT_LOCKDEP="strict")

    def test_delivery_during_cancellation(self):
        with server() as env:
            execute(env, "shared-race", binary=VERIFY, timeout=8, BLOOD_RT_LOCKDEP="strict")

    def test_shared_atomic_and_counters(self):
        with server(js=True) as env:
            execute(env, "shared-atomic", binary=VERIFY, timeout=6, BLOOD_RT_LOCKDEP="strict")

    def test_concurrent_publish_windows(self):
        with server(js=True) as env:
            execute(env, "shared-window", binary=VERIFY, timeout=6, BLOOD_RT_LOCKDEP="strict")

    def test_shared_push(self):
        with server(js=True) as env:
            execute(env, "shared-push", binary=VERIFY, timeout=6, BLOOD_RT_LOCKDEP="strict")

    def test_shared_gather(self):
        with server() as env:
            execute(env, "shared-gather", binary=VERIFY, timeout=4, BLOOD_RT_LOCKDEP="strict")

    def test_idle_heartbeats(self):
        with scripted("shared-idle", binary=VERIFY) as (_, conn, r):
            handshake(conn, r)
            count = 0
            while (cmd := r.readline()):
                self.assertEqual(cmd, b"PING\r\n")
                count += 1
                conn.sendall(b"PONG\r\n")
            self.assertGreaterEqual(count, 4)

    def test_interrupt_backoff(self):
        with scripted("shared-backoff", binary=VERIFY, one_shot=True) as (p, conn, r):
            handshake(conn, r)
            self.assertEqual(r.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\n")
            # Close the only connection. Subsequent dials get connection refused.
            conn.shutdown(2)
            p.communicate(timeout=2)


    def test_shared_drain_preserves_arrival_order(self):
        with server() as env:
            execute(env, "shared-drain", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_startup_auth_error_propagation(self):
        with server(flags=["--auth", "require-token"]) as env:
            execute(env, "shared-auth", binary=VERIFY, BLOOD_RT_LOCKDEP="strict", timeout=4)

    def test_messaging_service_across_tasks(self):
        with server() as env:
            execute(env, "shared-layer", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_shared_kv_cas(self):
        with server(js=True) as env:
            execute(env, "shared-kv", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_shared_kv_watch(self):
        with server(js=True) as env:
            execute(env, "shared-watch", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_shared_ordered_iterators(self):
        with server(js=True) as env:
            execute(env, "shared-feeds", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_shared_jetstream(self):
        with server(js=True) as env:
            execute(env, "shared-js", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_receiver_backpressure_cancellation_and_poll(self):
        with server(js=True) as env:
            execute(env, "shared-receiver", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_shared_pulls_do_not_block_publishers(self):
        with server(js=True) as env:
            execute(env, "shared-pull", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_shared_fetch_outlives_submission_timeout(self):
        self.check_delayed_delivery("shared-long-fetch")

    def test_prefetch_outlives_a_short_read(self):
        self.check_delayed_delivery("shared-long-prefetch")

    def check_delayed_delivery(self, mode):
        with scripted(mode, binary=VERIFY) as (proc, conn, reader):
            handshake(conn, reader)
            command, inbox, sid = reader.readline().split()
            self.assertEqual(command, b"SUB")
            command, subject, reply, size = reader.readline().split()
            self.assertEqual((command, subject, reply), (b"PUB", b"$JS.API.CONSUMER.MSG.NEXT.TASKS.worker", inbox))
            self.assertIn(b'"expires":2000000000', reader.read(int(size) + 2))
            if mode == "shared-long-prefetch":
                self.assertEqual(read_line(proc.stdout), b"waiting\n")
            else:
                time.sleep(.3)
            conn.sendall(b"MSG jobs " + sid + b" 5\r\nlater\r\n")
            self.assertEqual(reader.readline(), b"UNSUB " + sid + b"\r\n")
            self.assertEqual(reader.readline(), b"PING\r\n")
            conn.sendall(b"PONG\r\n")

    def test_interleaved_fetches_with_one_pending_slot(self):
        with scripted("fetch-interleaved", binary=VERIFY, BLOOD_RT_LOCKDEP="strict") as (_, conn, reader):
            handshake(conn, reader)
            cmd, subject, core = reader.readline().split()
            self.assertEqual((cmd, subject), (b"SUB", b"progress"))
            sids = {}
            for _ in range(2):
                cmd, inbox, sid = reader.readline().split()
                self.assertEqual(cmd, b"SUB")
                cmd, subject, reply, size = reader.readline().split()
                self.assertEqual((cmd, reply), (b"PUB", inbox))
                self.assertIn(b'"batch":48', reader.read(int(size) + 2))
                sids[subject.rsplit(b".", 1)[-1]] = sid

            def data(worker, index):
                return b"MSG jobs %s 2\r\n%02d\r\n" % (sids[worker], index)

            def status(worker, line):
                headers = b"NATS/1.0 " + line + b"\r\n\r\n"
                return b"HMSG jobs %s %d %d\r\n" % (sids[worker], len(headers), len(headers)) + headers + b"\r\n"

            frames = []
            for i in range(48):
                if i == 4:
                    frames.append(status(b"full", b"100 Idle Heartbeat"))
                if i == 9:
                    frames.append(b"MSG progress " + core + b" 2\r\nok\r\n")
                if i == 21:
                    frames.append(status(b"short", b"409 Consumer Deleted"))
                # One frame for a retired SID is allowed in flight.
                if i < 22:
                    frames.append(data(b"short", i))
                frames.append(data(b"full", i))
            conn.sendall(b"".join(frames))
            retired = set()
            while line := reader.readline():
                if line == b"PING\r\n":
                    conn.sendall(b"PONG\r\n")
                    continue
                self.assertTrue(line.startswith(b"UNSUB "), line)
                retired.add(line.split()[1])
            self.assertTrue(set(sids.values()).issubset(retired))

    def test_fetch_prefix_on_stop_and_stalled_driver(self):
        for mode in ("fetch-stopped", "fetch-stalled"):
            with self.subTest(mode=mode), scripted(mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict") as (proc, conn, reader):
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
                handshake(conn, reader, b'{"max_payload":8388608,"headers":true,"proto":1}')
                command, inbox, sid = reader.readline().split()
                self.assertEqual(command, b"SUB")
                command, subject, reply, size = reader.readline().split()
                self.assertEqual((command, subject, reply), (b"PUB", b"$JS.API.CONSUMER.MSG.NEXT.TASKS.worker", inbox))
                self.assertIn(b'"batch":4', reader.read(int(size) + 2))
                hdr = b"NATS/1.0\r\nNats-Pin-Id: owner\r\n\r\n"
                conn.sendall(b"HMSG jobs %s %d %d\r\n" % (sid, len(hdr), len(hdr) + 3) + hdr + b"one\r\n")
                if mode == "fetch-stalled":
                    self.assertEqual(reader.readline(), b"PUB blocked 8388608\r\n")
                    self.assertEqual(reader.read(1), b"\0")
                proc.communicate(timeout=3)

    def test_receiver_poll_reads_data_before_terminal_heartbeat_failure(self):
        self._partial_pull("shared-receiver-hb")

    def test_shared_pull_partial_heartbeat_failure(self):
        self._partial_pull("shared-hb")

    def test_shared_pull_partial_disconnect(self):
        self._partial_pull("shared-lost")

    def _partial_pull(self, mode):
        with scripted(mode, binary=VERIFY) as (_, conn, reader):
            handshake(conn, reader)
            command, inbox, sid = reader.readline().split()
            self.assertEqual(command, b"SUB")
            command, subject, reply, size = reader.readline().split()
            self.assertEqual((command, subject, reply), (b"PUB", b"$JS.API.CONSUMER.MSG.NEXT.TASKS.worker", inbox))
            self.assertIn(b'"idle_heartbeat":35000000', reader.read(int(size) + 2))
            conn.sendall(b"MSG jobs " + sid + b" 3\r\none\r\n")
            if mode == "shared-lost":
                conn.shutdown(2)
                return
            while (line := reader.readline()) == b"PING\r\n":
                conn.sendall(b"PONG\r\n")
            self.assertEqual(line, b"UNSUB " + sid + b"\r\n")
            # Wait for client shutdown. Closing immediately after UNSUB can
            # race the final state check and inadvertently test reconnect.
            while (line := reader.readline()):
                self.assertEqual(line, b"PING\r\n")
                conn.sendall(b"PONG\r\n")

    def test_shared_handover(self):
        with server() as target:
            for mode in ("shared-handover", "shared-abort-handover"):
                with self.subTest(mode=mode), scripted(
                    mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict", NATS_NEXT=target["NATS_ADDR"]
                ) as (proc, conn, reader):
                    handshake(conn, reader)
                    self.assertEqual(reader.readline(), b"PING\r\n")
                    if mode == "shared-handover":
                        self.assertEqual(reader.readline(), b"PUB marker 7\r\n")
                        self.assertEqual(reader.readline(), b"waiting\r\n")
                        conn.sendall(b"PONG\r\n")
                    else:
                        self.assertEqual(reader.readline(), b"PING\r\n")
                        conn.sendall(b"PONG\r\nPONG\r\n")
                    _, err = proc.communicate(timeout=4)
                    self.assertEqual(proc.returncode, 0, err)

    def test_late_drain_barrier(self):
        for mode in ("late-drain", "shared-late-drain", "shared-global-late-drain"):
            with self.subTest(mode=mode), scripted(mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict") as (proc, conn, reader):
                handshake(conn, reader)
                self.assertEqual(reader.readline(), b"SUB jobs 1\r\n")
                self.assertEqual(reader.readline(), b"UNSUB 1\r\n")
                self.assertEqual(reader.readline(), b"PING\r\n")
                if mode.startswith("shared"):
                    self.assertEqual(reader.readline(), b"PUB marker 3\r\n")
                    self.assertEqual(reader.readline(), b"one\r\n")
                    conn.sendall(b"MSG jobs 1 4\r\nlate\r\n")
                self.assertEqual(reader.readline(), b"PUB marker 3\r\n")
                self.assertEqual(reader.readline(), b"two\r\n")
                self.assertEqual(reader.readline(), b"PING\r\n")
                conn.sendall(b"MSG jobs 1 4\r\nlast\r\nPONG\r\nPONG\r\n")
                if "global" in mode:
                    self.assertEqual(reader.readline(), b"PING\r\n")
                    conn.sendall(b"PONG\r\n")
                # Keep the socket open until the background reader has stopped.
                _, err = proc.communicate(timeout=4)
                self.assertEqual(proc.returncode, 0, err)

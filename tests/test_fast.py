import json
import unittest

from support import VERIFY, execute, handshake, scripted, server


class FastPublish(unittest.TestCase):
    def test_direct_and_shared(self):
        for mode in ("js-fast", "shared-fast", "shared-fast-tiny", "shared-atomic-tiny"):
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_lost_ack_and_changing_flow(self):
        for mode in ("js-fast-wire", "shared-fast-wire"):
            with self.subTest(mode=mode):
                self.check_flow(mode)

    def check_flow(self, mode):
        with scripted(mode, binary=VERIFY) as (_, conn, reader):
            handshake(conn, reader)

            def send(subject, sid, **msg):
                data = json.dumps(msg).encode()
                conn.sendall(b"MSG %s %s %d\r\n%s\r\n" % (subject, sid, len(data), data))

            def operation():
                # The shared connection can send its own keepalive while
                # we withhold the JetStream flow acknowledgment.
                while line := reader.readline():
                    if line != b"PING\r\n":
                        return line.split()
                    conn.sendall(b"PONG\r\n")
                self.fail("connection closed before the next flow operation")

            def read(subject, expect):
                op, actual, reply, n = operation()
                self.assertEqual((op, actual), (b"PUB", subject))
                self.assertEqual(reader.read(int(n) + 2), expect + b"\r\n")
                return reply

            op, mux, sid = operation()
            self.assertEqual((op, mux[-2:]), (b"SUB", b".*"))
            resp = read(b"$JS.API.STREAM.INFO.FAST", b"")
            send(resp, sid, created="", state={},
                 config=dict(name="FAST", subjects=["fast.*"], allow_batched=True))
            op, inbox, sid = operation()
            self.assertEqual((op, inbox[-2:]), (b"SUB", b".>"))
            batch = inbox.split(b".")[-2].decode()
            prefix = inbox[:-1] + b"4.fail."

            def data(seq):
                reply = read(b"fast.t", str(seq - 1).encode())
                self.assertEqual(reply, prefix + b"%d.%d.$FI" % (seq, int(seq != 1)))
                return reply

            send(data(1), sid, type="ack", seq=0, msgs=2)
            for n in range(2, 5):
                data(n)
            # No flow replies for two intervals. The next frame must be a
            # ping at sequence 4, without re-sending or advancing the data.
            ping = read(b"fast.t", b"")
            self.assertEqual(ping, prefix + b"4.4.$FI")
            send(ping, sid, type="ack", seq=4, msgs=1)
            data(5)
            r6 = data(6)
            send(r6, sid, type="ack", seq=6, msgs=3)
            # Stale cumulative replies cannot move the window backwards.
            send(r6, sid, type="ack", seq=5, msgs=1)
            for n in range(7, 13):
                data(n)
            if mode == "shared-fast-wire":
                # The final data message needs space in the reduced window.
                send(prefix + b"12.1.$FI", sid, type="ack", seq=12, msgs=3)
                end = read(b"fast.t", b"12")
                self.assertEqual(end, prefix + b"13.2.$FI")
                send(end, sid, stream="FAST", seq=16, count=13, batch=batch)
            else:
                end = read(b"fast.t", b"")
                self.assertEqual(end, prefix + b"13.3.$FI")
                send(end, sid, stream="FAST", seq=15, count=12, batch=batch)
            # Keep the transport open until the client has consumed the
            # commit. EOF immediately after send can race the shared driver.
            while line := reader.readline():
                if line == b"PING\r\n":
                    conn.sendall(b"PONG\r\n")
                else:
                    self.assertTrue(line.startswith(b"UNSUB "), line)

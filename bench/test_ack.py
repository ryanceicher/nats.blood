"""A late consumer ACK must pass after confirmation. A missing one must fail."""
import socket
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress

from run import server
from suite import OFFICIAL_COMPARISON, PROGRAMS

# Warmup uses six deliveries at this size and width. The timed loop has
# three, including a partial final batch. Run each with a fresh broker.
COUNT, SIZE, BATCH = 3, 262144, 2
EXPECTED = COUNT + (1048576 // SIZE // BATCH + 1) * BATCH


def send_replies(broker, client):
    try:
        while data := broker.recv(65536):
            client.sendall(data)
    except (BrokenPipeError, ConnectionResetError):
        pass  # The process can exit immediately after its final request.


def relay(client, broker, drop):
    """Forward everything except the final ACK. Never invent an INFO reply."""
    held = None
    acks = inspections = 0
    with client.makefile("rb") as reader:
        while True:
            try:
                line = reader.readline()
            except ConnectionResetError:
                break  # Clients may reset on exit with unread broker data.
            if not line:
                break
            op, *fields = line.split()
            if op in (b"PUB", b"HPUB"):
                line += reader.read(int(fields[-1]) + 2)
                if fields[0].startswith(b"$JS.ACK."):
                    acks += 1
                    if acks == EXPECTED:
                        held = line
                        continue
                elif acks >= EXPECTED and fields[0].startswith(b"$JS.API.CONSUMER.INFO."):
                    inspections += 1
                    if inspections == 2 and not drop:
                        broker.sendall(held)
            broker.sendall(line)
    return acks, inspections


def exercise(program, drop):
    with server(js=True) as env, socket.create_server(("127.0.0.1", 0)) as listener:
        addr = env["NATS_ADDR"].split(":")
        env["NATS_ADDR"] = "127.0.0.1:%d" % listener.getsockname()[1]
        listener.settimeout(5)
        args = [program, "jsbench", "round", str(COUNT), str(SIZE), str(BATCH)]
        with subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            try:
                client, _ = listener.accept()
                listener.close()
                with client, socket.create_connection((addr[0], int(addr[1])), timeout=5) as broker:
                    client.settimeout(5)
                    for sock in (client, broker):
                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        reply = pool.submit(send_replies, broker, client)
                        try:
                            counts = relay(client, broker, drop)
                        finally:
                            with suppress(OSError):
                                broker.shutdown(socket.SHUT_RDWR)
                        reply.result()
                out, err = proc.communicate(timeout=5)
                return proc.returncode, out, err, counts
            finally:
                if proc.poll() is None:
                    proc.kill()


class ConsumerAck(unittest.TestCase):
    def test_acknowledgment_floor(self):
        for name in OFFICIAL_COMPARISON:
            for drop in (False, True):
                with self.subTest(client=name, drop=drop):
                    status, out, err, (acks, inspections) = exercise(PROGRAMS[name], drop)
                    self.assertEqual(acks, EXPECTED, err)
                    self.assertGreaterEqual(inspections, 2, err)
                    if drop:
                        self.assertNotEqual(status, 0)
                        self.assertIn(b"consumer acknowledgment mismatch", err)
                        self.assertEqual(out, b"")
                    else:
                        self.assertEqual(status, 0, err)
                        self.assertEqual(int(out.split()[0]), COUNT)


if __name__ == "__main__":
    unittest.main()

"""Lose a request, lose its receipt or deliver it during the next request."""
import json
import socket
import unittest

from support import VERIFY, scripted, server


class LostReceipt(unittest.TestCase):
    def test_uncertain_publish_reuses_stable_id(self):
        self._exercise("pub")

    def test_uncertain_consumer_ack_observes_actual_redelivery(self):
        self._exercise("ack")

    def _exercise(self, operation):
        for driver in ("direct", "shared"):
            for boundary in ("before", "after", "late"):
                mode = f"loss-{driver}-{operation}-{boundary}"
                with self.subTest(mode=mode), server(js=True) as env:
                    addr = env["NATS_ADDR"]
                    host, port = addr.split(":")
                    self.assertEqual(host, "127.0.0.1")
                    with scripted(mode, binary=VERIFY, one_shot=True, NATS_NEXT=addr,
                                  BLOOD_RT_LOCKDEP="strict") as (_, client, requests):
                        with socket.create_connection((host, int(port)), timeout=3) as broker, broker.makefile("rb") as replies:
                            self._relay(client, requests, broker, replies, operation, boundary)
                            if boundary != "late":
                                client.shutdown(socket.SHUT_RDWR)

    def _relay(self, client, requests, broker, replies, operation, boundary):
        info = replies.readline()
        self.assertTrue(info.startswith(b"INFO "))
        client.sendall(info)

        def read_reply():
            line = replies.readline()
            while line.startswith(b"INFO "):
                client.sendall(line)
                line = replies.readline()
            return line

        def read_message():
            header = read_reply()
            self.assertTrue(header.startswith((b"MSG ", b"HMSG ")), header)
            payload = replies.read(int(header.split()[-1]) + 2)
            return header, payload

        delayed = None
        delivered = False
        while True:
            line = requests.readline()
            if not line and delivered:
                return
            self.assertTrue(line, "client closed before the test operation")
            command, *args = line.split()
            if command in (b"SUB", b"UNSUB", b"CONNECT", b"PING", b"PONG"):
                broker.sendall(line)
                if command == b"PING":
                    reply = read_reply()
                    self.assertEqual(reply, b"PONG\r\n")
                    client.sendall(reply)
                continue

            self.assertIn(command, (b"PUB", b"HPUB"))
            subject = args[0]
            body = requests.read(int(args[-1]) + 2)
            pulling = subject == b"$JS.API.CONSUMER.MSG.NEXT.LOSS.worker"
            if delayed:
                # The next command is already in flight when the client
                # sees the stale receipt, followed by its own answer.
                expected = b"jobs.loss" if operation == "pub" else b"$JS.API.CONSUMER.INFO.LOSS.worker"
                self.assertEqual(subject, expected)
                broker.sendall(line + body)
                header, payload = read_message()
                self.assertNotEqual(delayed.split()[1], header.split()[1])
                client.sendall(delayed + header + payload)
                delayed = None
                delivered = True
                continue
            self.assertFalse(delivered, "unexpected publication after recovery")
            if pulling:
                self.assertEqual(operation, "ack")
            elif operation == "pub":
                self.assertEqual(subject, b"jobs.loss")
                self.assertIn(b"Nats-Msg-Id: job-42\r\n", body)
                self.assertTrue(body.endswith(b"\r\n\r\none\r\n"))
            else:
                self.assertTrue(subject.startswith(b"$JS.ACK.LOSS.worker."), subject)
                self.assertEqual(body, b"+ACK\r\n")
            if not pulling and boundary == "before":
                return

            broker.sendall(line + body)
            header, payload = read_message()
            if pulling:
                self.assertEqual(payload, b"one\r\n")
                client.sendall(header + payload)
                continue

            # The real broker accepted the command. Now lose or delay its receipt.
            if operation == "pub":
                self.assertEqual(json.loads(payload)["seq"], 1)
            else:
                self.assertEqual(payload, b"\r\n")
            if boundary == "late":
                delayed = header + payload
                continue
            return

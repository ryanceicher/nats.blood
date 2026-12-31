import base64
import hashlib
import json
import socket
import struct
import subprocess
import tempfile
import unittest
import zlib
from contextlib import ExitStack, contextmanager
from pathlib import Path

from bench.certs import certificates, tls_config
from support import CLI, VERIFY, execute, local_env, server, worker


@contextmanager
def ws_peer(*args, binary=CLI, error=None, data=None, **opts):
    """Minimal server with full control over frame splitting and ordering."""
    with socket.create_server(("127.0.0.1", 0)) as listener, ExitStack() as stack:
        listener.settimeout(5)
        env = local_env(f"ws://127.0.0.1:{listener.getsockname()[1]}/original?client=1")
        stdin = None
        if data is not None:
            stdin = stack.enter_context(tempfile.TemporaryFile())
            stdin.write(data)
            stdin.seek(0)
        with subprocess.Popen([binary, *args], env={**env, **opts}, stdin=stdin,
                              stderr=subprocess.PIPE, stdout=subprocess.PIPE) as p:
            try:
                conn, _ = listener.accept()
                with conn, conn.makefile("rb") as r:
                    conn.settimeout(3)
                    request = r.readline()
                    headers = {}
                    while (line := r.readline()) not in (b"\r\n", b""):
                        k, v = line.split(b":", 1)
                        headers[k.lower()] = v.strip()
                    key = headers[b"sec-websocket-key"]
                    magic = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
                    accept = base64.b64encode(hashlib.sha1(key + magic).digest())
                    response = (b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: WebSocket\r\n"
                                b"Connection: keep-alive, upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n")
                    yield request, headers, response, conn, r, p
                    out, err = p.communicate(timeout=3)
                    if p.returncode != (1 if error else 0) or error and error not in err:
                        raise AssertionError((p.returncode, out, err))
            finally:
                if p.poll() is None:
                    p.kill()


def read_frame(reader):
    code, size = reader.read(2)
    if not code & 128 or not size & 128:
        raise AssertionError("expected a masked final client frame")
    size &= 127
    if size == 126:
        size = struct.unpack("!H", reader.read(2))[0]
    elif size == 127:
        size = struct.unpack("!Q", reader.read(8))[0]
    mask = reader.read(4)
    data = reader.read(size)
    if len(data) != size:
        raise EOFError("truncated frame")
    return code & 127, bytes(b ^ mask[i % 4] for i, b in enumerate(data))


def packet(data, kind=130):
    if len(data) > 65535:
        return bytes([kind, 127]) + struct.pack("!Q", len(data)) + data
    if len(data) > 125:
        return bytes([kind, 126]) + struct.pack("!H", len(data)) + data
    return bytes([kind, len(data)]) + data


class WebSocket(unittest.TestCase):
    def test_stop_interrupts_blocked_frame(self):
        with tempfile.TemporaryDirectory() as temp:
            gate = Path(temp) / "stop"
            with ws_peer("stop-write", binary=VERIFY, NATS_STOP_FILE=str(gate)) as (_, _, response, conn, reader, p):
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
                conn.sendall(response + b"\r\n" + packet(b'INFO {"max_payload":8388608,"proto":1}\r\n'))
                self.assertTrue(read_frame(reader)[1].startswith(b"CONNECT "))
                conn.sendall(packet(b"PONG\r\n"))
                self.assertEqual(read_frame(reader), (2, b"PUB blocked 8388608\r\n"))
                self.assertEqual(reader.read(1), b"\x82")
                gate.touch()
                p.communicate(timeout=2)

    def test_expired_control_write_resumes_once(self):
        for mode in ("ws-pong-read", "ws-pong-write"):
            with self.subTest(mode=mode), ws_peer(mode, binary=VERIFY) as (_, _, response, conn, reader, _):
                conn.sendall(response + b"\r\n" + packet(b'INFO {"max_payload":1024}\r\n'))
                self.assertTrue(read_frame(reader)[1].startswith(b"CONNECT "))
                conn.sendall(packet(b"PONG\r\n"))
                self.assertEqual(read_frame(reader), (2, b"SUB ready 1\r\n"))
                conn.sendall(packet(b"control", 137))
                self.assertEqual(read_frame(reader), (10, b"control"))
                if mode == "ws-pong-write":
                    self.assertEqual(read_frame(reader), (2, b"PUB resume 0\r\n\r\n"))
                conn.sendall(packet(b"MSG ready 1 2\r\nok\r\n"))
                self.assertEqual(read_frame(reader), (8, b"\x03\xe8"))

    def test_partial_delivery_survives_timeout_and_ping(self):
        data = (bytes(range(251)) * 1045)[:262144]
        headers = b"NATS/1.0\r\nTrace: ok\r\n\r\n"
        line = f"HMSG large 1 reply {len(headers)} {len(data) + len(headers)}\r\n"
        with ws_peer("partial", binary=VERIFY) as (_, _, response, conn, reader, _):
            conn.sendall(response + b"\r\n" + packet(b'INFO {"max_payload":1048576,"headers":true}\r\n'))
            self.assertTrue(read_frame(reader)[1].startswith(b"CONNECT "))
            conn.sendall(packet(b"PONG\r\n"))
            self.assertEqual(read_frame(reader), (2, b"SUB large 1\r\n"))
            conn.sendall(packet(line.encode() + headers + data[:131072], 2))
            self.assertEqual(read_frame(reader), (2, b"PUB resume 0\r\n\r\n"))
            conn.sendall(packet(b"ping", 137) + packet(data[131072:] + b"\r\nMSG large 1 4\r\ntail\r\n", 128))
            self.assertEqual(read_frame(reader), (10, b"ping"))
            self.assertEqual(read_frame(reader), (8, b"\x03\xe8"))

    def test_echo_and_compression_negotiation(self):
        for client, broker in [(False, True), (True, False), (True, True)]:
            with self.subTest(client=client, broker=broker):
                cfg = f'websocket {{ host: "127.0.0.1", port: -1, no_tls: true, compression: {str(broker).lower()} }}'
                with server(config=cfg, transport="websocket") as env:
                    env.update(NATS_WS_COMPRESSION=str(int(client)), NATS_RAW="1")
                    p = execute(env, "info")
                    self.assertIn(b"compression=true" if broker and client else b"compression=false", p.stdout)
                    with worker(env, "reply", "echo", "--echo"):
                        data = bytes(range(256)) * 3900 + b"\r\n"
                        out = execute(env, "req", "echo", "-", "From:ws", data=data)
                        self.assertEqual(out.stdout, data)

    def test_wss_jetstream(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            certificates(root)
            cfg = f'websocket {{ host: "127.0.0.1", port: -1, compression: true, {tls_config(root)} }}'
            with server(config=cfg, js=True, transport="websocket") as env:
                self.assertTrue(env["NATS_ADDR"].startswith("wss://"))
                execute(env, "demo", error=b"verification failed")
                env.update(NATS_CA_FILE=str(root / "ca.crt"), NATS_WS_COMPRESSION="1")
                execute(env, "js", "stream", "create", "WS", "events")
                out = execute(env, "js", "pub", "events", "-", data=b"ws" * 400000)
                self.assertEqual(json.loads(out.stdout)["seq"], 1)
                execute(env, "demo", NATS_TLS_NAME="unknown.invalid", error=b"verification failed")

    def test_fragmentation_control_frames_and_proxy(self):
        opts = {"NATS_WS_PATH": "proxy", "NATS_WS_HEADERS": '{"X-Example":"opaque"}'}
        with ws_peer("info", **opts) as (request, headers, response, conn, r, p):
            self.assertEqual(request, b"GET /proxy?client=1 HTTP/1.1\r\n")
            self.assertEqual(headers[b"x-example"], b"opaque")
            self.assertEqual(headers[b"sec-websocket-version"], b"13")
            # Coalesce upgrade and beginning of fragmented INFO. Interleave
            # a WebSocket ping, then finish INFO in another binary message.
            conn.sendall(response + b"\r\n" + packet(b'INFO {"max_', 2) + packet(b"hey", 137))
            self.assertEqual(read_frame(r), (10, b"hey"))
            conn.sendall(packet(b'payload":10', 128) + packet(b"24}\r\n"))
            code, data = read_frame(r)
            self.assertEqual(code, 2)
            self.assertTrue(data.startswith(b"CONNECT ") and data.endswith(b"PING\r\n"))
            conn.sendall(packet(b"PING\r\nPONG\r\n"))
            self.assertEqual(read_frame(r), (2, b"PONG\r\n"))
            self.assertEqual(read_frame(r), (8, b"\x03\xe8"))
            self.assertIn(b"ws=true", p.communicate(timeout=3)[0])

    def test_control_batch_survives_fragmentation_and_close(self):
        # Enough PONGs to force a bounded batch to flush before the next
        # socket read. A peer may wait for every reply before continuing.
        bodies = [bytes([i]) * 125 for i in range(80)]
        with ws_peer("info") as (_, _, response, conn, reader, _):
            conn.sendall(response + b"\r\n" + packet(b'INFO {"max_', 2) +
                         b"".join(packet(body, 137) for body in bodies))
            for body in bodies:
                self.assertEqual(read_frame(reader), (10, body))
            conn.sendall(packet(b'payload":1024}\r\n', 128))
            self.assertTrue(read_frame(reader)[1].startswith(b"CONNECT "))
            conn.sendall(packet(b"one", 137) + packet(b"two", 137) + packet(b"PONG\r\n"))
            self.assertEqual(read_frame(reader), (10, b"one"))
            self.assertEqual(read_frame(reader), (10, b"two"))
            self.assertEqual(read_frame(reader), (8, b"\x03\xe8"))

    def test_deflate_continuation_and_data_mask(self):
        with ws_peer("pub", "test", "-", data=b"hello" * 8192, NATS_WS_COMPRESSION="1") as (_, h, response, conn, r, _):
            conn.sendall(response + b"Sec-WebSocket-Extensions: " + h[b"sec-websocket-extensions"] + b"\r\n\r\n")
            compressor = zlib.compressobj(wbits=-15)
            data = compressor.compress(b'INFO {"max_payload":1048576}\r\n')
            data += compressor.flush(zlib.Z_SYNC_FLUSH)[:-4]
            conn.sendall(packet(data[:10], 66) + packet(b"!" * 125, 137) + packet(data[10:], 128))
            self.assertEqual(read_frame(r), (10, b"!" * 125))
            self.assertIn(b"CONNECT ", read_frame(r)[1])
            conn.sendall(packet(b"PONG\r\n"))
            op, data = read_frame(r)
            self.assertEqual(op, 66)
            decoded = zlib.decompressobj(-15).decompress(data + b"\x00\x00\xff\xff")
            self.assertEqual(decoded, b"PUB test 40960\r\n" + b"hello" * 8192 + b"\r\n")
            self.assertEqual(read_frame(r), (2, b"PING\r\n"))
            conn.sendall(packet(b"PONG\r\n"))
            self.assertEqual(read_frame(r)[0], 8)

    def test_reject_invalid_frames_and_headers(self):
        for raw, error in [(b"\x82\x80", b"frame flags"), (b"\x80\x00", b"continuation"),
                           (b"\x82\x7f" + b"\xff" * 8, b"MaxPayload"),
                           (b"\xc2\x00", b"compressed frame received without negotiated permessage-deflate"), (b"\x09\x00", b"control frame")]:
            with self.subTest(raw=raw), ws_peer("info", error=error) as (_, _, response, conn, _, _):
                conn.sendall(response + b"\r\n" + raw)
        with ws_peer("info", error=b"accept key") as (_, _, response, conn, _, _):
            conn.sendall(response[:-3] + b"!\r\n\r\n")
        env = local_env("ws://127.0.0.1:1")
        for h in [{"Host": "x"}, {"sec-websocket-key": "x"}, {"X": "val\r\nX:y"}, {"X X": "v"}]:
            execute(env, "info", NATS_WS_HEADERS=json.dumps(h), error=b"Invalid")
        execute(env, "info", NATS_WS_PATH="/\r\n", error=b"Invalid")
        execute(env, "info", NATS_ADDR="ws://localhost,nats://localhost", error=b"Invalid")


    def test_application_header_provider(self):
        with ws_peer("auth-ws", binary=VERIFY) as (_, h, response, conn, r, _):
            self.assertEqual(h[b"authorization"], b"Bearer fixture")
            self.assertRegex(h[b"x-server"], rb"^ws://127\.0\.0\.1:\d+$")
            conn.sendall(response + b"\r\n" + packet(b'INFO {"max_payload":1024}\r\n'))
            self.assertTrue(read_frame(r)[1].startswith(b"CONNECT "))
            conn.sendall(packet(b"PONG\r\n"))
            self.assertEqual(read_frame(r), (8, b"\x03\xe8"))

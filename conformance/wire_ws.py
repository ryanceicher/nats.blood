"""HTTP upgrade and raw frame fixtures for nats.go's WebSocket tests."""
import base64
import hashlib
import time
from contextlib import contextmanager
from http.client import parse_headers

from test_websocket import packet, read_frame
from wire import WireMismatch, script
from wire_core import info_line
from wire_tls import setup_tls


@script("ws-sink")
def consume(listener, env, tmp):
    with listener.accept()[0] as conn:
        conn.settimeout(3)
        while conn.recv(1024):
            pass


@script("ws-errors")
def close_matrix(listener, env, tmp):
    """Check all 14 responses, once immediate and once after flushing."""
    with listener.accept()[0] as conn, conn.makefile("rb") as reader:
        conn.settimeout(3)
        for code in [1, 999, 1004, 1005, 1006, 1015, 1016, 2999, 5000, 1006, 2, 1000, 3000, 4999]:
            if code in (1000, 3000, 4999):
                want = code.to_bytes(2, "big") + (b"custom" if code == 3000 else b"")
            else:
                reason = {
                    1: "close frame payload cannot be 1 byte",
                    2: "compressed frame received without negotiated permessage-deflate",
                }.get(code, f"invalid close status code {code}")
                want = (1002).to_bytes(2, "big") + reason.encode()
            for pending in (False, True):
                got = read_frame(reader)
                if got != (8, want):
                    raise WireMismatch(f"close {code} pending={pending} got {got!r}, expected {want!r}")
        if reader.read(1):
            raise WireMismatch("unexpected extra close reply")


@script("ws-reader")
def reader(listener, env, tmp):
    with listener.accept()[0] as conn:
        conn.settimeout(3)
        for tail in (b"CDE" + packet(b"FG"), b"CD" + packet(b"EF"), b""):
            if conn.recv(1) != b"+":
                raise AssertionError("missing reader signal")
            time.sleep(0.02)
            conn.sendall(tail)


@script("ws-close")
def status_free_close(listener, env, tmp):
    with listener.accept()[0] as conn, conn.makefile("rb") as r:
        conn.settimeout(3)
        if read_frame(r) != (8, b""):
            raise AssertionError("expected empty masked close reply")


@script("ws-pong")
def buffered_pong(listener, env, tmp):
    with listener.accept()[0] as conn, conn.makefile("rb") as r:
        conn.settimeout(3)
        if read_frame(r) != (10, b"ping"):
            raise AssertionError("PONG payload changed")


@contextmanager
def http_request(listener, ctx=None):
    with listener.accept()[0] as sock:
        sock.settimeout(3)
        with (sock if ctx is None else ctx.wrap_socket(sock, server_side=True)) as conn, conn.makefile("rb") as r:
            line = r.readline()
            if not line.startswith(b"GET ") or not line.endswith(b" HTTP/1.1\r\n"):
                raise AssertionError(f"expected HTTP GET, got {line[:80]!r}")
            yield line.split(b" ")[1].decode(), parse_headers(r), conn, r


def catch(listener, path="/", token=None, values=None):
    with http_request(listener) as (uri, headers, conn, _):
        if uri != path:
            raise WireMismatch(f"expected {path}, got {uri}")
        if token and (headers.get("Authorization") != token or headers.get_all("X-Multi") != values):
            raise WireMismatch("expected bearer token and two separate X-Multi values")
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")


@script("ws-proxy")
def proxy(listener, env, tmp):
    for _ in range(2):
        catch(listener, "/proxy1")


@script("ws-path")
def paths(listener, env, tmp):
    for path in ["/mypath", "/my/nested/path", "/mypath?token=abc&foo=bar", "/?token=abc",
                 "/mypath?msg=hello%20world", "/mypath/?key=val", "/override", "/proxy?token=secret"]:
        catch(listener, path)


@script("ws-static")
def static(listener, env, tmp):
    catch(listener, token="Bearer Random Token", values=["v1", "v2"])


@script("ws-provider")
def provider(listener, env, tmp):
    catch(listener, token="Bearer FromHandler", values=["h1", "h2"])


@script("ws-tls", setup=setup_tls)
def websocket_tls(listener, env, tmp, context):
    with http_request(listener, context) as (_, headers, conn, r):
        key = headers["Sec-WebSocket-Key"].encode()
        accept = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
        reply = (b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                 b"Connection: Upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")
        hello = info_line(max_payload=1048576, proto=1, headers=True, tls_required=True,
                          connect_urls=["1.2.3.4:443"])
        conn.sendall(reply + packet(hello))
        code, data = read_frame(r)
        if code != 2 or not data.startswith(b"CONNECT ") or not data.endswith(b"PING\r\n"):
            raise WireMismatch("missing CONNECT over already secure WebSocket")
        conn.sendall(packet(b"PONG\r\n"))
        if read_frame(r)[0] != 8:
            raise AssertionError("missing close frame")


@script("ws-eof")
def eof(listener, env, tmp):
    with listener.accept()[0]:
        pass

"""Scripted NATS peers for protocol assertions and fault injection."""
import json
import socket
import threading
from contextlib import ExitStack, contextmanager

from bench.run import local_env

SCRIPTS = {}


class WireMismatch(AssertionError):
    """An independent wire observation that matters even on client failure."""


def script(name, *, setup=None):
    def register(fn):
        if name in SCRIPTS:
            raise ValueError(name)
        SCRIPTS[name] = fn, setup
        return fn
    return register


def listen(stack):
    listener = stack.enter_context(socket.create_server(("127.0.0.1", 0)))
    listener.settimeout(2)
    return listener


def address(listener):
    return "127.0.0.1:%d" % listener.getsockname()[1]


def run_script(name, run, tmp):
    with ExitStack() as stack:
        listener = listen(stack)
        env = local_env(address(listener))
        errors = []
        handler, setup = SCRIPTS[name]
        extra = () if setup is None else (setup(stack, env, tmp),)

        def serve():
            try:
                handler(listener, env, tmp, *extra)
            except Exception as e:
                errors.append(e)

        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        try:
            p = run(env)
        finally:
            worker.join(timeout=0.1)
            listener.close()
            worker.join(timeout=6)
        if worker.is_alive():
            raise TimeoutError(f"script {name} didn't finish")
        if errors and (p.returncode == 0 or isinstance(errors[0], WireMismatch)):
            raise errors[0]
        return p


@contextmanager
def session(listener, *, info=None, response=b"PONG\r\n", timeout=4):
    """Accept one client, check its handshake and yield the raw stream."""
    conn, _ = listener.accept()
    with conn, conn.makefile("rb") as reader:
        conn.settimeout(timeout)
        hello = {"proto": 1, "headers": True, "max_payload": 1048576}
        if info is not None:
            hello.update(info)
        conn.sendall(b"INFO " + json.dumps(hello).encode() + b"\r\n")
        line = reader.readline()
        if not line.startswith(b"CONNECT ") or reader.readline() != b"PING\r\n":
            raise AssertionError("invalid CONNECT/PING")
        if response:
            conn.sendall(response)
        yield conn, reader, json.loads(line[8:])


def expect_line(reader, line):
    got = reader.readline()
    if got != line + b"\r\n":
        raise AssertionError(f"wanted {line!r}, received {got[:120]!r}")

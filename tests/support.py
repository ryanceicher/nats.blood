"""Shared test helpers. All brokers and sockets are bound to loopback."""
import os
import socket
import subprocess
from contextlib import contextmanager
from pathlib import Path

from bench.run import CLIENTS, EXE, local_env
from bench.run import read_line as read_line
from bench.run import server as server

ROOT = Path(__file__).resolve().parents[1]
CLI = CLIENTS["Blood"]
VERIFY = ROOT / f"bench/bin/verify{EXE}"
GO = ROOT / f"bench/bin/interop{EXE}"

_instrumentation = os.environ.get("BLOOD_NATS_SANITIZER")
if _instrumentation in {"asan", "ubsan", "tsan"}:
    CLI = ROOT / f"bench/bin/cli-{_instrumentation}"
    VERIFY = ROOT / f"bench/bin/verify-{_instrumentation}"


def execute(env, *args, binary=CLI, data=None, error=None, timeout=10, **options):
    p = subprocess.run([binary, *map(str, args)], input=data, capture_output=True,
                       env={**env, **options}, timeout=timeout)
    if error is None:
        if p.returncode:
            raise AssertionError(f"{binary.name} exited {p.returncode}: {p.stderr!r} {p.stdout[:256]!r}")
    elif p.returncode != 1 or error not in p.stderr:
        raise AssertionError(f"expected {error!r}, got {p.returncode} {p.stderr!r} {p.stdout[:256]!r}")
    return p


@contextmanager
def worker(env, *args, binary=CLI, ready=b"Subscribed to", expected_exit=0, **options):
    with subprocess.Popen([binary, *map(str, args)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env={**env, **options}) as proc:
        try:
            if ready:
                status = read_line(proc.stderr if binary == CLI else proc.stdout)
                if not status.startswith(ready):
                    raise RuntimeError(f"{binary.name} failed to start: {status!r}")
            yield proc
            out, err = proc.communicate(timeout=8)
            if proc.returncode != expected_exit:
                raise AssertionError(f"{binary.name}: expected exit {expected_exit}, got {proc.returncode} {out[:256]!r} {err!r}")
        finally:
            if proc.poll() is None:
                proc.kill()


@contextmanager
def _scripted_peer(*args, binary, **options):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(5)
        env = local_env("127.0.0.1:%d" % listener.getsockname()[1])
        with worker(env, *args, binary=binary, ready=None, **options) as p:
            conn, _ = listener.accept()
            with conn, conn.makefile("rb") as reader:
                conn.settimeout(4)
                yield p, conn, reader, listener


@contextmanager
def scripted(*args, binary=CLI, one_shot=False, **options):
    """Script server frames or withhold a reply deterministically."""
    with _scripted_peer(*args, binary=binary, **options) as (p, conn, reader, listener):
        if one_shot:
            listener.close()
        yield p, conn, reader


@contextmanager
def backoff_peer(mode, timeout, **options):
    """Fail one reconnect before INFO, then bound the time to interrupt backoff."""
    with _scripted_peer(mode, binary=VERIFY, **options) as (p, conn, reader, listener):
        handshake(conn, reader)
        yield conn, reader
        conn.shutdown(socket.SHUT_RDWR)
        # A closed listening port can take seconds to refuse on Windows.
        retry, _ = listener.accept()
        retry.close()
        p.communicate(timeout=timeout)


def handshake(conn, reader, info=b'{"max_payload":1048576,"proto":1,"headers":true}'):
    conn.sendall(b"INFO " + info + b"\r\n")
    connect = reader.readline()
    if not connect.startswith(b"CONNECT ") or reader.readline() != b"PING\r\n":
        raise AssertionError("invalid handshake")
    conn.sendall(b"PONG\r\n")
    return connect

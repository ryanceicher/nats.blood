"""Protocol peers for the connection, discovery and reconnect cases."""
import json
import select
import socket
import time
from contextlib import ExitStack

from wire import address, expect_line, listen, script, session


@script("timeout-writer")
def timeout_writer(listener, env, tmp):
    with session(listener) as (_, reader, _):
        if reader.read() != b"quuxquuz":
            raise AssertionError("late or missing data after two timeouts")


@script("ldm")
def lame_duck(listener, env, tmp):
    for extra in ("", ',"connect_urls":["127.0.0.1:1234"]'):
        with session(listener) as (conn, reader, _):
            expect_line(reader, b"PING")
            conn.sendall(('INFO {"ldm":true' + extra + '}\r\nPONG\r\n').encode())


@script("shrinking-pool")
def shrinking_pool(listener, env, tmp):
    with ExitStack() as stack:
        listeners = [listener, listen(stack), listen(stack)]
        urls = list(map(address, listeners))
        for i in range(3):
            # Rejections depend on the number of attempts, not dial order.
            ready, _, _ = select.select(listeners, [], [], 2)
            if not ready:
                raise AssertionError("expected three dials including discovered peers")
            peer = ready[0]
            info = {"connect_urls": urls if i < 2 else [urls[0], urls[2]]}
            response = b"-ERR 'Authorization Violation'\r\n" if i < 2 else b"PONG\r\n"
            with session(peer, info=info, response=response):
                pass


@script("expired-auth")
def expired_auth(listener, env, tmp):
    for ignore in (False, True):
        for reason in ("user authentication expired", "user authentication revoked",
                       "account authentication expired"):
            with session(listener, info={"nonce": "anonce"}) as (conn, reader, _):
                expect_line(reader, b"PING")
                conn.sendall(b"PONG\r\n")
                time.sleep(0.3)
                conn.sendall(("-ERR '%s'\r\n" % reason).encode())
            for _ in range(3 if ignore else 2):
                with session(listener, response=b"-ERR 'authorization violation'\r\n"):
                    pass


@script("max-payload")
def max_payload(listener, env, tmp):
    with session(listener, info={"max_payload": 10}) as (conn, reader, _):
        expect_line(reader, b"PUB hello 1")
        expect_line(reader, b"a")
        expect_line(reader, b"PING")
        conn.sendall(b"PONG\r\n")


def pong(conn, reader):
    expect_line(reader, b"PING")
    conn.sendall(b"PONG\r\n")


def info_line(**fields):
    return b"INFO " + json.dumps(fields).encode() + b"\r\n"


@script("bad-intro")
def bad_intro(listener, env, tmp):
    with listener.accept()[0] as conn:
        conn.sendall(b"INFOZ \r\n")


@script("bad-handshake")
def bad_handshake(listener, env, tmp):
    with listener.accept()[0] as conn:
        conn.sendall(b"INFO")
    with listener.accept()[0] as conn:
        conn.settimeout(1)
        conn.sendall(b"INFO\r\n")
        conn.recv(1024)
    for extra in (b"", b"XXX\r\n"):
        with session(listener, response=b"+OK\r\n" + extra) as (conn, _, connect):
            if not connect.get("verbose"):
                raise AssertionError("expected verbose CONNECT")
            conn.recv(1024)
    with listener.accept()[0] as conn:
        conn.sendall(b"INFO {'x'}\r\n")


@script("no-flush")
def no_flush(listener, env, tmp):
    with session(listener) as (conn, reader, _):
        pong(conn, reader)
        expect_line(reader, b"PING")
        expect_line(reader, b"PING")
        reader.read()


@script("no-heartbeat")
def no_heartbeat(listener, env, tmp):
    with session(listener) as (conn, reader, _):
        pong(conn, reader)
        expect_line(reader, b"PING")
        expect_line(reader, b"PING")
        reader.read()


@script("bad-delivery")
def bad_delivery(listener, env, tmp):
    with session(listener) as (conn, reader, _):
        pong(conn, reader)
        expect_line(reader, b"SUB foo 1")
        conn.sendall(b"Ivan")
        reader.read()


@script("stale")
def stale(listener, env, tmp):
    with session(listener) as (conn, reader, _):
        pong(conn, reader)
        expect_line(reader, b"PING")
        conn.sendall(b"-ERR 'Stale Connection'\r\n")
    with session(listener) as (conn, reader, _):
        pong(conn, reader)
        reader.read()


@script("server-error")
def server_error(listener, env, tmp):
    with session(listener) as (conn, reader, _):
        pong(conn, reader)
        expect_line(reader, b"PING")
        conn.sendall(b"-ERR 'Any Error'\r\n")
        reader.read()


@script("pong-info")
def pong_info(listener, env, tmp):
    response = b"PONG\r\n" + info_line(connect_urls=[address(listener), "me:1"])
    with session(listener, response=response) as (conn, reader, _):
        pong(conn, reader)


@script("no-connect-urls")
def no_connect_urls(listener, env, tmp):
    with ExitStack() as stack:
        another = listen(stack)
        held = stack.enter_context(socket.socket())
        held.bind(("127.0.0.1", 0))
        urls = [address(listener), address(another), address(held)]
        updated = info_line(server_id="server1", connect_urls=urls)
        with session(listener, info={"server_id": "server1"}, response=b"PONG\r\n"+updated) as (conn, reader, _):
            pong(conn, reader)
        response = b"PONG\r\n" + info_line(server_id="server2")
        with session(another, info={"server_id": "server2"}, response=response) as (conn, reader, _):
            pong(conn, reader)
            pong(conn, reader)


@script("failed-plain")
def failed_plain(listener, env, tmp):
    # Complete INFO but consistently fail before the handshake's PONG.
    for _ in range(6):
        with listener.accept()[0] as conn:
            conn.sendall(info_line(server_id="FAKE", max_payload=1048576, headers=True, proto=1))


@script("userinfo-budget")
def userinfo_budget(listener, env, tmp):
    with ExitStack() as stack:
        follower = listen(stack)
        params = {"connect_urls": ["tok@" + address(follower)]}
        with session(listener, info=params) as (conn, reader, _):
            pong(conn, reader)
        listener.close()
        follower.settimeout(0.45)
        for _ in range(4):
            try:
                with session(follower, info=params, response=b"-ERR 'Authorization Violation'\r\n"):
                    pass
            except TimeoutError:
                return
        raise AssertionError("exceeded three attempts for one advertised server")


def ping_pair(stack, env, tmp):
    second = listen(stack)
    env["PORT_PING_NEGATIVE"] = address(second)
    return second


@script("ping-cycles", setup=ping_pair)
def ping_cycles(listener, env, tmp, second):
    with ExitStack() as stack:
        for _ in range(4):
            conn, reader, _ = stack.enter_context(session(listener))
            pong(conn, reader)
            expect_line(reader, b"PING")
        # Keep sockets open until all four heartbeat deadlines have fired.
        reader.read()
    # Negative MaxPingsOut retires every generation at the first timer
    # tick, even after a successful barrier. No unanswered ping is needed.
    with ExitStack() as stack:
        readers = []
        for _ in range(4):
            conn, reader, _ = stack.enter_context(session(second))
            pong(conn, reader)
            readers.append(reader)
        # The old socket can stay open until the next handshake succeeds.
        for reader in readers:
            if reader.readline():
                raise AssertionError("unexpected heartbeat with negative ping threshold")


@script("advertised-creds")
def advertised_credentials(listener, env, tmp):
    # Each case supplies a fresh reporting peer and a fresh destination.
    prefixes = ["bob:pw@", "bob:pw@", "other@", "bob:pw@", "", "", "@", "%zz@",
                "other@", "other@", "bob:pw@"]
    for i, prefix in enumerate(prefixes):
        with ExitStack() as stack:
            follower = listen(stack)
            info = {"nonce": "fixture", "connect_urls": [prefix + address(follower)]}
            with session(listener, info=info) as (conn, reader, _):
                if i == 10:
                    conn.sendall(info_line(connect_urls=[address(follower)]))
                pong(conn, reader)
            # The client can reject a URL entirely. In that case the Blood
            # test records a mismatch and continues to the next variant.
            import select
            ready, _, _ = select.select([listener, follower], [], [], 1)
            if follower not in ready:
                continue
            with session(follower, info={"nonce": "fixture"}) as (conn, reader, connect):
                expected = ("", "", "")
                if i in (0, 1, 4, 6, 7, 10):
                    expected = ("alice", "secret", "")
                elif i in (2, 5, 8):
                    expected = ("", "", "tok")
                if tuple(connect.get(k, "") for k in ("user", "pass", "auth_token")) != expected:
                    raise AssertionError(f"wrong inherited credentials for variant {i}")
                if i == 9 and (connect.get("jwt") != "jwt" or not connect.get("sig")):
                    raise AssertionError("missing JWT proof after discovery")
                pong(conn, reader)

@script("split-body")
def split_body(listener, env, tmp):
    # 4 KiB upstream scratch and 64 KiB Blood fragment threshold are both
    # exercised. The first four frames are fed straight to the decoder.
    with session(listener) as (conn, reader, _):
        pong(conn, reader)
        expect_line(reader, b"PUB begin 0")
        expect_line(reader, b"")
        n = 65536 + 100
        conn.sendall(b"MSG a 1 b %d\r\nfoo" % (n + 3))
        expect_line(reader, b"PUB more 0")
        expect_line(reader, b"")
        conn.sendall((b"abcdefghijklmnopqrstuvwxyz" * (n // 26 + 1))[:n])
        expect_line(reader, b"PUB trailer 0")
        expect_line(reader, b"")
        conn.sendall(b"\r\n")

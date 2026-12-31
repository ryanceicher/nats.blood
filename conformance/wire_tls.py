"""Short-lived certificate authorities and scripted TLS peers."""
import json
import shutil
import socket
import ssl
import struct
import subprocess
import time
from contextlib import ExitStack, contextmanager

from bench.certs import certificates, tls_config
from bench.run import server
from servers import managed
from wire import WireMismatch, address, expect_line, listen, script, session
from wire_core import info_line, pong


def dns_certificates(tmp):
    """Reissue the temporary leaf with only localhost in its SANs."""
    certificates(tmp)
    (tmp / "dns.ext").write_text("basicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n"
                                 "subjectAltName=DNS:localhost\n")
    subprocess.run(["openssl", "x509", "-req", "-days", "2", "-in", "server.csr",
                    "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial",
                    "-out", "server.crt", "-extfile", "dns.ext"], cwd=tmp,
                   check=True, capture_output=True)


AUTH = "\nauthorization {user: derek, password: porkchop}"


def stranger(tmp):
    other = tmp / "stranger"
    other.mkdir()
    certificates(other)
    return other


@contextmanager
def tls_fixture(name, tmp):
    if name == "dns":
        dns_certificates(tmp)
    else:
        certificates(tmp)
    with ExitStack() as stack:
        if name in ("login", "dns", "first"):
            env = stack.enter_context(server(config=tls_config(tmp) + AUTH))
            if name == "login":
                plain = stack.enter_context(server())
                env["PORT_PLAIN"] = plain["NATS_ADDR"]
                stranger(tmp)
            if name == "first":
                first = stack.enter_context(server(config=tls_config(tmp, "handshake_first: true") + AUTH))
                env["PORT_FIRST"] = first["NATS_ADDR"]
            yield env
        elif name == "mtls":
            yield stack.enter_context(server(config=tls_config(tmp, "verify: true")))
        elif name == "reject":
            stranger(tmp)
            yield stack.enter_context(server(config=tls_config(tmp, "verify: true, handshake_first: true")))
        elif name == "both":
            env = stack.enter_context(server(config=tls_config(tmp)))
            plain = stack.enter_context(server())
            yield dict(env, PORT_PLAIN=plain["NATS_ADDR"])
        elif name == "rotate":
            other = stranger(tmp)
            for ext in ("crt", "key"):
                shutil.copyfile(tmp / f"client.{ext}", tmp / f"active.{ext}")

            def rotate(command, nodes):
                if command in ("untrusted", "trusted"):
                    source = other if command == "untrusted" else tmp
                    for ext in ("crt", "key"):
                        shutil.copyfile(source / f"client.{ext}", tmp / f"active.{ext}")
                    return True
            yield stack.enter_context(managed(tmp, extra=tls_config(tmp, "verify: true"), on_control=rotate))
        elif name == "verification":
            stranger(tmp)
            yield stack.enter_context(server(config=tls_config(tmp)))
        elif name == "short":
            def normal(command, nodes):
                if command == "relax":
                    nodes[0].reload(tls_config(tmp, "timeout: 2"))
                    return True
            yield stack.enter_context(managed(tmp, extra=tls_config(tmp, "timeout: 0.0001"), on_control=normal))
        else:
            raise ValueError(name)


def tls_context(tmp):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp / "server.crt", tmp / "server.key")
    return context


def setup_tls(stack, env, tmp):
    certificates(tmp)
    return tls_context(tmp)


def setup_dns(stack, env, tmp):
    dns_certificates(tmp)
    return tls_context(tmp)


@script("sni", setup=setup_dns)
def preserved_sni(listener, env, tmp, context):
    names = []
    context.set_servername_callback(lambda sock, name, ctx: names.append(name))
    with listener.accept()[0] as raw:
        raw.settimeout(2)
        with context.wrap_socket(raw, server_side=True):
            pass
    if names != ["localhost"]:
        raise AssertionError(f"expected localhost in ClientHello, got {names!r}")
    with listener.accept()[0] as raw:
        raw.settimeout(2)
        try:
            with context.wrap_socket(raw, server_side=True):
                raise AssertionError("client connected without a verified name")
        except ssl.SSLError:
            pass


def closed_tls(listener, context, first=False, reset=False):
    with listener.accept()[0] as raw:
        raw.settimeout(2)
        if not first:
            raw.sendall(info_line(tls_required=True, max_payload=1048576))
        with context.wrap_socket(raw, server_side=True) as conn:
            if reset:
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            elif not first:
                # Consume the CONNECT so this path sees graceful EOF.
                conn.recv(4096)


@script("tls-eof-first", setup=setup_tls)
def first_eof(listener, env, tmp, context):
    closed_tls(listener, context, first=True)


@script("tls-eof", setup=setup_tls)
def ordinary_eof(listener, env, tmp, context):
    closed_tls(listener, context)


@script("tls-rst", setup=setup_tls)
def reset_after_tls(listener, env, tmp, context):
    closed_tls(listener, context, reset=True)


@contextmanager
def tls_session(listener, context, info, *, first=False, after=b""):
    """A real TLS handshake with the INFO on the selected side of it."""
    with listener.accept()[0] as conn:
        conn.settimeout(3)
        data = info_line(proto=1, headers=True, max_payload=1048576, tls_required=True, **info)
        if not first:
            conn.sendall(data)
        with context.wrap_socket(conn, server_side=True) as tls, tls.makefile("rb") as reader:
            if first:
                tls.sendall(data)
            line = reader.readline()
            if not line.startswith(b"CONNECT "):
                raise AssertionError("missing encrypted CONNECT")
            expect_line(reader, b"PING")
            tls.sendall(b"PONG\r\n"+after)
            yield tls, reader, json.loads(line[8:])


def mixed_peers(stack, env, tmp):
    plain = listen(stack)
    env["PORT_PLAIN"] = address(plain)
    return setup_tls(stack, env, tmp), plain


def reject_plaintext(plain, redial):
    for i in range(2 if redial else 1):
        if i:
            plain.settimeout(0.5)
        try:
            with plain.accept()[0] as conn:
                conn.settimeout(2)
                conn.sendall(info_line(proto=1, max_payload=1048576, headers=True))
                try:
                    attempt = b""
                    while len(attempt) < 8:
                        part = conn.recv(4096)
                        if not part:
                            break
                        attempt += part
                except ConnectionResetError:
                    pass
                if b"CONNECT " in attempt:
                    raise WireMismatch("sent plaintext CONNECT to TLS-only endpoint")
        except TimeoutError as exc:
            if i:
                raise WireMismatch("no plaintext CONNECT on first dial, missing second dial") from exc
            raise WireMismatch("expected failed dial to plaintext peer") from exc


def tls_offered_setup(stack, env, tmp):
    certificates(tmp)
    offered = stack.enter_context(server(config=tls_config(tmp) + "\nallow_non_tls: true"))
    env["PORT_PLAIN"] = env["NATS_ADDR"]
    env["NATS_ADDR"] = offered["NATS_ADDR"]


@script("tls-settings", setup=tls_offered_setup)
def tls_settings(listener, env, tmp, _setup):
    for _ in range(10):
        reject_plaintext(listener, False)


@script("tls-fallback", setup=mixed_peers)
def tls_fallback(listener, env, tmp, peers):
    context, plain = peers
    with tls_session(listener, context, {}) as (conn, reader, _):
        pong(conn, reader)
    listener.close()
    reject_plaintext(plain, False)


@script("tls-gossip", setup=mixed_peers)
def tls_gossip(listener, env, tmp, peers):
    context, plain = peers
    after = info_line(connect_urls=[address(plain)], tls_required=True)
    with tls_session(listener, context, {"version": "2.12.0"}, after=after) as (conn, reader, _):
        pong(conn, reader)
    listener.close()
    reject_plaintext(plain, True)


@script("set-tls", setup=mixed_peers)
def new_tls_pool(listener, env, tmp, peers):
    _, plain = peers
    with session(listener) as (conn, reader, _):
        pong(conn, reader)
    reject_plaintext(plain, True)


def three_peers(stack, env, tmp):
    context = setup_tls(stack, env, tmp)
    servers = [listen(stack) for _ in range(2)]
    env.update({f"PORT_EXTRA_{i+1}": address(peer) for i, peer in enumerate(servers)})
    return context, servers


@script("failed-info", setup=three_peers)
def failed_info(listener, env, tmp, data):
    context, peers = data
    errors = []
    for i, peer in enumerate([listener, *peers]):
        def good(peer=peer, i=i):
            hello = {"server_name": "good"}
            return session(peer, info=hello) if i == 2 else tls_session(peer, context, hello)
        with good():
            pass
        with peer.accept()[0] as conn:
            conn.settimeout(2)
            conn.sendall(info_line(proto=1, headers=True, max_payload=1048576, tls_required=True,
                                   server_name="bad", ldm=True))
            if i == 1:
                with context.wrap_socket(conn, server_side=True) as tls:
                    tls.recv(4096)
        try:
            peer.settimeout(0.5)
            with good() as (conn, reader, _):
                pong(conn, reader)
        except TimeoutError:
            errors.append(i)
    if errors:
        raise AssertionError(f"did not recover after failed INFO in variants {errors}")


def discovery_setup(stack, env, tmp):
    context = setup_tls(stack, env, tmp)
    fallback = listen(stack)
    target = listen(stack)
    env["PORT_FALLBACK"] = address(fallback)
    env["PORT_TARGET"] = address(target)
    cluster, _ = stack.enter_context(managed(tmp, 2, clustered=True, extra=tls_config(tmp)))
    env.update(PORT_SEED=cluster["PORT_ADDR_0"], PORT_PEER=cluster["PORT_ADDR_1"])
    return context, fallback, target


@script("tls-discovery", setup=discovery_setup)
def discovery_matrix(listener, env, tmp, setup):
    import select
    context, fallback, target = setup
    x, y = "127.0.0.1:11222", "127.0.0.1:11223"
    old = {"version": "2.11.0", "connect_urls": [x]}
    new = {"version": "2.12.0", "connect_urls": [x]}
    post = info_line(connect_urls=[y])
    with session(listener, info={"connect_urls": [x]}):
        pass
    with listener.accept()[0] as raw:
        raw.sendall(info_line(proto=1, headers=True, max_payload=1048576, connect_urls=[address(fallback)]))
    ready, _, _ = select.select([listener, fallback], [], [], 2)
    if fallback in ready:
        with session(fallback):
            pass
    with tls_session(listener, context, old):
        pass
    with tls_session(listener, context, new, after=post):
        pass
    with tls_session(listener, context, new) as (tls, _, _):
        time.sleep(0.35)
        try:
            tls.sendall(post)
        except OSError:
            pass  # whether the late update was accepted is checked by Blood
    with tls_session(listener, context, new, after=b"PING\r\n"+post) as (_, reader, _):
        expect_line(reader, b"PONG")
    for first in (True, False, True):
        with tls_session(listener, context, old, first=first):
            pass
    with listener.accept()[0] as raw:
        raw.sendall(info_line(proto=1, headers=True, max_payload=1048576, tls_required=True, **old))
    with tls_session(fallback, context, {"version": "2.11.0"}):
        pass
    try:
        with tls_session(listener, context, {"version": "2.11.0", "connect_urls": [address(target)]}):
            raise AssertionError("unexpected success with untrusted root")
    except ssl.SSLError:
        pass
    if select.select([target], [], [], 0.1)[0]:
        raise AssertionError("dialed server learned from unverified plaintext INFO")
    with tls_session(listener, context, new):
        pass

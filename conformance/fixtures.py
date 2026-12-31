"""Loopback-only fixtures. Each process and broker belongs to one test."""
import json
import shutil
import socket
import subprocess
import threading
from contextlib import ExitStack, contextmanager
from functools import cache
from http.client import HTTPConnection, parse_headers
from pathlib import Path

# Import both script registries before dispatching a scripted peer.
import wire_core as wire_core
import wire_ws as wire_ws
from accounts import ACCOUNT_CASES
from bench.certs import certificates, tls_config
from bench.run import SERVER, local_env, server
from compat import BENCH, GO, drive
from js_fixtures import KV_ACCOUNTS, account_limits, jetstream_cluster, leaf_pair
from servers import ACCOUNTS, account, controlled, managed
from wire import address, listen, run_script, session
from wire_tls import dns_certificates, tls_fixture

WS = 'websocket { host: "127.0.0.1", port: -1, no_tls: true }'


@cache
def go_source():
    path = subprocess.check_output(
        [*GO, "list", "-m", "-f", "{{.Dir}}", "github.com/nats-io/nats.go"],
        cwd=BENCH, text=True, timeout=30).strip()
    if not path or not Path(path).is_absolute():
        raise FileNotFoundError("nats.go module not in the Go cache. Run make conformance-inventory")
    return Path(path)


def ws_config(tls, compression):
    return ('websocket { host: "127.0.0.1", port: -1, compression: '
            + str(compression).lower() + ', ' + tls + ' }')


def through_http(run):
    """Bridge an actual HTTP request and response around the two NATS hops."""
    with server() as env, socket.create_server(("127.0.0.1", 0)) as listener:
        client = HTTPConnection(*listener.getsockname(), timeout=3)
        listener.settimeout(3)
        try:
            client.request("GET", "/", headers={"User-Agent": "Go-http-client/1.1", "Accept-Encoding": "gzip"})
            with listener.accept()[0] as conn, conn.makefile("rb") as reader:
                conn.settimeout(3)
                if reader.readline() != b"GET / HTTP/1.1\r\n":
                    raise ValueError("bad HTTP fixture request")
                # http.Request.Host is separate from http.Request.Header in Go.
                fields = "".join(f"{k}: {v}\r\n" for k, v in parse_headers(reader).items() if k.lower() != "host")
                result = run(dict(env, PORT_HTTP_FIELDS=fields))
                if result.returncode:
                    return result
                response, _, _ = result.stdout.partition(b"\nPORT_OK ")
                conn.sendall(response)
                conn.shutdown(socket.SHUT_WR)
                with client.getresponse() as reply:
                    if reply.status != 200 or reply.read() != b"OK!":
                        raise AssertionError("bad HTTP response after two NATS service calls")
                    if reply.getheader("X-Result-A") != "A" or reply.getheader("X-Result-B") != "B":
                        raise AssertionError("HTTP client did not receive both result headers")
                return result
        finally:
            client.close()


@contextmanager
def fixture(name, tmp):
    if name == "unit":
        yield local_env("")
    elif name == "closed-port":
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            yield local_env(address(sock))
    elif name in ("dead-pool", "fallback", "missing-creds"):
        with ExitStack() as stack:
            dead = []
            for _ in range(7):
                sock = stack.enter_context(socket.socket())
                sock.bind(("127.0.0.1", 0))
                dead.append(address(sock))
            env, control = stack.enter_context(managed(tmp, 2 if name == "fallback" else 1))
            yield dict(env, PORT_DEAD=",".join(dead), PORT_REFUSED=dead[0]), control
    elif name == "auth-pair":
        with managed(tmp, 2, extra="authorization {user: derek, password: foo, timeout: 1}") as suite:
            yield suite
    elif name.startswith("secure-"):
        with tls_fixture(name[7:], tmp) as suite:
            yield suite
    elif name == "tls-mismatch":
        certificates(tmp)
        with managed(tmp, 2, configs=["", tls_config(tmp, "verify: true")]) as suite:
            yield suite
    elif name == "callback-pair":
        certificates(tmp)
        secure = tls_config(tmp) + "\nauthorization {user: derek, password: foo}"
        with managed(tmp, 2, configs=[secure, ""]) as suite:
            yield suite
    elif name == "pair-down":
        with managed(tmp, 2, clustered=True, initial=1) as suite:
            yield suite
    elif name == "cluster-down":
        with managed(tmp, 3, clustered=True, initial=1) as suite:
            yield suite
    elif name == "join-third":
        with managed(tmp, 3, clustered=True, initial=2) as suite:
            yield suite
    elif name == "cid":
        with managed(tmp, 2, clustered=True, initial=1) as (env, control), ExitStack() as stack:
            peer = listen(stack)
            peer.settimeout(10)
            def no_id_peer():
                try:
                    with session(peer):
                        pass
                except OSError:
                    pass  # client failed before trying this peer
            worker = threading.Thread(target=no_id_peer, daemon=True)
            worker.start()
            try:
                yield dict(env, PORT_NO_CID=address(peer)), control
            finally:
                peer.close()
                worker.join(timeout=0.1)
    elif name in ACCOUNT_CASES:
        with server(js=True, config=ACCOUNT_CASES[name]) as env:
            yield env
    elif name == "js-pending-limit":
        with server(js=True, config="jetstream {limits {max_ack_pending: 123}}") as env:
            yield env
    elif name == "js-management":
        cfg = 'accounts { A: {users: [{user: foo}], jetstream: {max_mem: 64MB, max_file: 64MB}} }'
        with server(js=True, config=cfg) as env:
            yield env
    elif name == "js-limits":
        with account_limits() as env:
            yield env
    elif name == "js-hub":
        with server(js=True, config='jetstream {domain: "HUB"}') as env:
            yield env
    elif name == "js-accounts":
        with server(js=True, config=KV_ACCOUNTS) as env:
            yield env
    elif name == "js-subscription-cases":
        # One empty broker or cluster per row, as in Go's withClusterAndStream.
        with ExitStack() as stack:
            singles = [stack.enter_context(server(js=True))["NATS_ADDR"] for _ in range(3)]
            cluster, control = stack.enter_context(jetstream_cluster(tmp, resettable=True))
            cluster.update({f"PORT_SINGLE_{i}": addr for i, addr in enumerate(singles)})
            yield cluster, control
    elif name == "js-one-cluster":
        with server(js=True) as single, jetstream_cluster(tmp) as (cluster, _):
            yield dict(cluster, PORT_SINGLE=single["NATS_ADDR"])
    elif name in ("js-cluster", "js-cluster-cases"):
        with jetstream_cluster(tmp, resettable=name == "js-cluster-cases") as suite:
            yield suite
    elif name == "js-publish":
        with managed(tmp, js=True) as (env, control), server(js=True, config='jetstream {domain: "test-domain"}') as domain:
            yield dict(env, PORT_PUB_DOMAIN=domain["NATS_ADDR"]), control
    elif name == "js-control":
        with managed(tmp, js=True) as suite:
            yield suite
    elif name == "js-prefix":
        config = """
        accounts {
          JS: {
            jetstream: enabled
            users: [{user: main, password: foo}]
            exports: [{service: "$JS.API.>"}, {service: "foo"}]
          }
          U: {
            users: [{user: test_user, password: bar}]
            imports: [
              {service: {subject: "$JS.API.>", account: JS}, to: "main.>"}
              {service: {subject: "foo", account: JS}}
            ]
          }
        }
        no_auth_user: test_user
        """
        with server(js=True, config=config) as env:
            yield env
    elif name == "js-availability":
        config = """
        accounts { JS: {jetstream: disabled, users: [{user: foo, password: bar}]} }
        no_auth_user: foo
        """
        with server(js=True) as env, server() as core, server(js=True, config=config) as disabled:
            yield dict(env, PORT_CORE=core["NATS_ADDR"], PORT_DISABLED=disabled["NATS_ADDR"])
    elif name == "js-leaf":
        with leaf_pair() as suite:
            yield suite
    elif name in ("core", "js"):
        with server(js=name == "js") as env:
            yield env
    elif name in ("object-files", "legacy-object-files"):
        # TestObjectMulti uses its own Go package's source files as binary
        # payloads. Keep all I/O (including overwrites) inside the sandbox.
        folder = go_source() / ("test" if name.startswith("legacy") else "jetstream/test")
        files = sorted(p for p in folder.glob("*.go") if not p.name.startswith((".", "#")))
        if "object_test.go" not in {p.name for p in files}:
            raise FileNotFoundError(f"missing nats.go source fixtures in {folder}")
        for path in files:
            shutil.copyfile(path, tmp / path.name)
        with server(js=True) as env:
            yield dict(env, PORT_FILES=",".join(p.name for p in files))
    elif name in ("digest-files", "legacy-digest-files"):
        folder = go_source() / ("test" if name.startswith("legacy") else "jetstream/test")
        yield dict(local_env(""), PORT_DIGEST_FILES=str(folder / "testdata"))
    elif name == "object-denied":
        config = """
        accounts { JS: { jetstream: enabled, users: [
          {user: guest, password: "", permissions: {publish: {deny: "$O.>"}}}
        ] } }
        no_auth_user: guest
        """
        with server(js=True, config=config) as env:
            yield env
    elif name == "vectors":
        vectors = json.loads((Path(__file__).parent / "vectors" / "samples.json").read_text())
        with server() as env:
            yield dict(env, **{f"PORT_VECTOR_{key}": data for key, data in vectors.items()})
    elif name == "core-ws":
        ports = {}
        with server(config=WS, published_ports=ports) as env:
            yield dict(env, PORT_WS=ports["websocket"][0])
    elif name in ("ws-restart", "ws-cluster"):
        cluster = name == "ws-cluster"
        with managed(tmp, 2 if cluster else 1, clustered=cluster, extra=WS) as suite:
            yield suite
    elif name in ("ws-plain", "ws-secure"):
        tls = "no_tls: true"
        if name == "ws-secure":
            certificates(tmp)
            tls = tls_config(tmp)
        with server(config=ws_config(tls, False), transport="websocket") as env, \
             server(config=ws_config(tls, True), transport="websocket") as compressed:
            yield dict(env, PORT_COMPRESSED=compressed["NATS_ADDR"])
    elif name == "ws-auth":
        cfg = WS + "\nauthorization {user: user, password: pwd, timeout: 1}"
        with server(config=cfg, transport="websocket") as env:
            yield env
    elif name == "stalled-writer":
        with server() as env, ExitStack() as stack:
            stalled = listen(stack)
            stalled.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
            done = threading.Event()
            errors = []
            def stall():
                try:
                    with session(stalled):
                        done.wait(8)
                except Exception as exc:
                    errors.append(exc)
            worker = threading.Thread(target=stall, daemon=True)
            worker.start()
            try:
                yield dict(env, PORT_STALLED=address(stalled))
            finally:
                done.set()
                worker.join(timeout=3)
            if errors:
                raise errors[0]
    elif name == "sub-permissions":
        config = "authorization {users: [{user: test, password: test, permissions: {subscribe: {deny: foo}}}]}"
        with server(config=config) as denied, server() as env:
            yield dict(env, PORT_DENIED=denied["NATS_ADDR"])
    elif name == "sub-limit":
        with server(config="max_subscriptions: 5") as env:
            yield env
    elif name == "no-headers":
        with server(config="no_header_support: true") as env:
            yield env
    elif name == "two":
        with managed(tmp, 2) as suite:
            yield suite
    elif name == "open-auth":
        with managed(tmp, 2, configs=["", "authorization {user: ivan, password: pwd}"]) as suite:
            yield suite
    elif name == "auth":
        with server(config="authorization {user: derek, password: foo}") as env:
            yield env
    elif name == "token":
        with server(config='authorization {token: "S3Cr3T0k3n!"}') as env:
            yield env
    elif name == "permissions":
        config = """authorization {users: [{user: ivan, password: pwd,
                    permissions: {publish: {allow: ["Foo"]}, subscribe: {allow: ["Bar"]}}}]}"""
        with server(config=config) as env:
            yield env
    elif name == "auth-three":
        with managed(tmp, 3, configs=["", "authorization {user: ivan, password: foo}", ""]) as suite:
            yield suite
    elif name == "open-token":
        with managed(tmp, 2, configs=["", 'authorization {token: "S3Cr3T0k3n!"}']) as suite:
            yield suite
    elif name == "change-login":
        def change(cmd, nodes):
            if cmd == "new-login":
                nodes[0].reload("accounts {A: {users: [{user: dd, password: bar}]}}")
                return True
        with managed(tmp, extra="accounts {A: {users: [{user: pp, password: foo}]}}", on_control=change) as suite:
            yield suite
    elif name in ("jwt", "nkey", "tls-jwt", "expiring"):
        args = ["-expiring"] if name == "expiring" else []
        subprocess.run([SERVER.parent / "authfixture", *args], cwd=tmp, check=True)
        (tmp / "bad.creds").write_text("invalid content")
        (tmp / "not-seed").write_text("\n# No seed\nTHIS_NOT_A_NKEY_SEED\n")
        (tmp / "bad-seed").write_text("\n# Invalid seed\n  SUBADSEED\n")
        config = (tmp / "jwt.conf").read_text()
        if name == "nkey":
            config = "authorization {users: [{nkey: %s}]}" % (tmp / "one.pub").read_text()
        if name == "tls-jwt":
            dns_certificates(tmp)
            config += tls_config(tmp)
        def replace(cmd, nodes):
            if cmd == "remove-creds":
                (tmp / "one.creds").unlink()
                return True
            if cmd == "break-seed":
                (tmp / "one.nk").write_text("xxxxx")
                return True
        with managed(tmp, 2 if name == "tls-jwt" else 1, clustered=name == "tls-jwt",
                     extra=config, on_control=replace) as suite:
            yield suite
    elif name == "max-cluster":
        def limit(cmd, nodes):
            if cmd == "lower":
                nodes[0].reload("max_connections: 1")
                return True
        with managed(tmp, 2, clustered=True, extra="max_connections: 2", on_control=limit) as suite:
            yield suite
    elif name in ("max-global", "max-account"):
        def max_conn(n):
            if name == "max-global":
                return f"max_connections: {n}"
            return """accounts {
                ACCT1: {users: [{user: user1, password: pass1}], limits: {max_conn: %d}}
                ACCT2: {users: [{user: user2, password: pass2}], limits: {max_conn: 2}}
            }""" % n
        def limits(cmd, nodes):
            if cmd in ("lower", "raise"):
                nodes[0].reload(max_conn(1 if cmd == "lower" else 10))
                return True
        with managed(tmp, extra=max_conn(1 if name == "max-account" else 2), on_control=limits) as suite:
            yield suite
    elif name == "three":
        with managed(tmp, 3) as suite:
            yield suite
    elif name == "pair":
        with managed(tmp, 2, clustered=True) as suite:
            yield suite
    elif name == "accounts":
        with server(config=ACCOUNTS) as env, server() as global_env:
            yield dict(env, PORT_GLOBAL=global_env["NATS_ADDR"])
    elif name == "domain":
        with server(js=True, config='jetstream {domain: ABC}') as env, server(js=True) as other:
            yield dict(env, PORT_GLOBAL=other["NATS_ADDR"])
    elif name == "restart":
        with managed(tmp) as suite:
            yield suite
    elif name == "cluster":
        with managed(tmp, 3, clustered=True) as suite:
            yield suite
    elif name == "account-cluster":
        with managed(tmp, 2, clustered=True, extra=ACCOUNTS, initial=1) as suite:
            yield suite
    elif name == "account-switch":
        def change(cmd, nodes):
            if cmd == "rebind":
                node = nodes[0]
                node.stop()
                node.extra = account("APP2")
                node.start()
                return True
        with managed(tmp, extra=account("APP1"), on_control=change) as suite:
            yield suite
    elif name == "home":
        (tmp / "fizz").write_bytes(b"test-key")
        yield dict(local_env(""), HOME=str(tmp))
    else:
        raise ValueError(f"unknown fixture {name}")


def run_case(binary, key, name, tmp, timeout):
    name = name.removeprefix("reject-")
    def run(env):
        threads = {
            "test/ws.TestWSConcurrentConns": "50",
            "test/ws.TestWSStress": "10",
            "jetstream/test/consumer.TestConsumerInfoCacheConcurrent": "16",
            "micro/test/service.TestAddEndpoint_Concurrency": "12",
            "jetstream/test/pull.TestPullConsumerFetchRace": "6",
            # Ten callers start together on one ordered consumer.
            "jetstream/test/ordered.TestOrderedConsumerFetch": "12",
            "test/js.TestPullConsumerFetchRace": "6",
            # Twelve callers race twelve delivery tasks plus the driver.
            "test/js_internal.TestJetStreamOrderedConsumerSIDRace": "32",
            "jetstream/test/publish.TestPublishAsyncConcurrentPendingRecovery": "24",
        }.get(key, "4")
        return subprocess.run([binary, key], cwd=tmp, env=dict(env, BLOOD_THREADS=threads),
                              capture_output=True, timeout=timeout)
    if name.startswith("wire."):
        return run_script(name[5:], run, tmp)
    if name == "http-headers":
        return through_http(run)
    if name.startswith("compat-"):
        return drive(binary, key, name[7:], tmp, timeout)
    if name == "js-million":
        # The upstream loop uses unacknowledged Core publishes. Preserve
        # the broker's own evidence if its stream ingest queue overflows.
        with server(js=True, store_parent=tmp) as env:
            result = run(env)
            if result.returncode == 1:
                for log in tmp.glob("*/server.log"):
                    for line in log.read_bytes().splitlines():
                        if b"Dropping messages due to excessive stream ingest rate" in line:
                            result.stderr += b"broker: " + line.partition(b"[WRN] ")[2] + b"\n"
                            break
            return result
    with fixture(name, tmp) as env:
        if isinstance(env, tuple):
            return controlled(binary, key, tmp, timeout, *env)
        return run(env)

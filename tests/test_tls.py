"""Self-contained transport tests. No user keychain or external service."""
import hashlib
import json
import signal
import socket
import ssl
import subprocess
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path

from bench.certs import certificates, tls_config
from broker import Broker, reserve_port
from support import CLI, VERIFY, execute, local_env, scripted, server, worker


class TLS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        certificates(cls.root)
        cls.ca = str(cls.root / "ca.crt")
        cls.key = str(cls.root / "client.key")
        cls.cert = str(cls.root / "client.crt")

    def test_replace_secure_pool_before_first_connection(self):
        # No TLS settings on the client. Only the initial URL requests TLS.
        # Bind without listening so the driver enters its first retry delay.
        with socket.socket() as offline:
            offline.bind(("127.0.0.1", 0))
            address = "127.0.0.1:%d" % offline.getsockname()[1]
            for transport in ("nats", "websocket"):
                ws = transport == "websocket"
                config = "allow_non_tls: true\n" + tls_config(self.root)
                if ws:
                    config = f'websocket {{ host: "127.0.0.1", port: -1, {tls_config(self.root)} }}'
                with self.subTest(transport=transport), server(config=config, transport=transport) as env:
                    target = env["NATS_ADDR"].replace("wss://", "ws://")
                    execute(env, "startup-pool", binary=VERIFY, TEST_CA=self.ca,
                            NATS_ADDR=("wss://" if ws else "tls://") + address, NATS_NEXT=target)

    def test_ipv4_mapped_address_preserves_tls_identity(self):
        # The certificate covers 127.0.0.1 and localhost. Changing the socket
        # family must not silently change the address used for verification.
        with server(config=tls_config(self.root)) as env:
            port = env["NATS_ADDR"].rsplit(":", 1)[1]
            env.update(NATS_ADDR=f"tls://[::ffff:127.0.0.1]:{port}", NATS_CA_FILE=self.ca)
            execute(env, "info", error=b"verification failed: IP address mismatch")
            execute(env, "demo", NATS_TLS_NAME="localhost")

    def test_required_and_peer_identity(self):
        with server(config=tls_config(self.root)) as env:
            # A server requiring TLS triggers the upgrade even on nats://.
            execute(env, "info", error=b"verification failed")
            env["NATS_CA_FILE"] = self.ca
            info = execute(env, "info", NATS_ADDR="tls://" + env["NATS_ADDR"])
            self.assertIn(b"tls=TLSv1.", info.stdout)
            der = ssl.PEM_cert_to_DER_cert((self.root / "server.crt").read_text())
            self.assertIn(b"peer_sha256=" + hashlib.sha256(der).hexdigest().encode(), info.stdout)
            self.assertRegex(info.stdout, rb" cipher=[^ ]+ ")
            execute(env, "demo", NATS_TLS_NAME="localhost")
            execute(env, "info", NATS_TLS_NAME="unrelated.invalid", error=b"verification failed: hostname mismatch")
            execute(env, "info", NATS_TLS_NAME="127.0.0.2", error=b"verification failed: IP address mismatch")
            execute(env, "info", NATS_CA_FILE=str(self.root / "missing"), error=b"initialize TLS")
            execute(env, "info", NATS_KEY_FILE=self.key, error=b"configured together")

    def test_system_root_policy(self):
        with tempfile.TemporaryDirectory() as temp, server(config=tls_config(self.root)) as env:
            def der(name):
                path = Path(temp) / name
                path.write_bytes(ssl.PEM_cert_to_DER_cert((self.root / f"{name}.crt").read_text()))
                return str(path)

            ca, leaf = der("ca"), der("server")
            execute(env, "tls-roots", binary=VERIFY, TEST_CA=ca)
            # A native store can contain both CA certificates and end-entity certificates.
            execute(env, "tls-roots", binary=VERIFY, TEST_CA=leaf, error=b"no usable system trust roots")
            for denied in (leaf, ca):
                with self.subTest(denied=denied):
                    execute(env, "tls-roots", binary=VERIFY, TEST_CA=ca, TEST_DENIED=denied,
                            error=b"verification failed")
            malformed = Path(temp) / "broken"
            malformed.write_bytes(b"bad certificate")
            execute(env, "tls-roots", binary=VERIFY, TEST_CA=ca, TEST_DENIED=str(malformed),
                    error=b"cannot apply system distrust")
            # Explicit trust is independent of the native system store.
            execute(env, "tls-roots", binary=VERIFY, TEST_CA=str(malformed), NATS_CA_FILE=self.ca)
            execute(env, "info", SSL_CERT_FILE=self.ca, error=b"verification failed")

    def test_ca_certificate_cannot_act_as_server(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            certificates(root, server_ca=True)
            with server(config=tls_config(root)) as env:
                execute(env, "info", NATS_CA_FILE=str(root / "ca.crt"), error=b"verification failed")

    def test_dns_identity_requires_subject_alternative_name(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            certificates(root, server_san=None)  # The subject CN is "server".
            with server(config=tls_config(root)) as env:
                execute(env, "info", NATS_TLS_NAME="server", NATS_CA_FILE=str(root / "ca.crt"),
                        error=b"verification failed")

    def test_dns_reference_is_a_single_name(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            certificates(root, server_san="DNS:nats.example.test,DNS:*.cluster.example.test")
            with server(config=tls_config(root)) as env:
                env["NATS_CA_FILE"] = str(root / "ca.crt")
                execute(env, "demo", NATS_TLS_NAME="nats.example.test")
                execute(env, "demo", NATS_TLS_NAME="a.cluster.example.test")
                execute(env, "info", NATS_TLS_NAME="a.b.cluster.example.test", error=b"verification failed")
                for name in (".example.test", "*.cluster.example.test", "nats..example.test", "https://nats.example.test"):
                    with self.subTest(name=name):
                        execute(env, "info", NATS_TLS_NAME=name, error=b"invalid TLS server name")
                execute(env, "demo", NATS_TLS_NAME="nats.example.test.")

    def test_mutual_authentication(self):
        with server(config=tls_config(self.root, "verify: true")) as env:
            env["NATS_CA_FILE"] = self.ca
            execute(env, "info", error=b"Tls")
            execute(env, "demo", NATS_CERT_FILE=self.cert, NATS_KEY_FILE=self.key)
            execute(env, "info", NATS_CERT_FILE=self.cert, NATS_KEY_FILE=str(self.root / "ca.key"),
                    error=b"initialize TLS")

    def test_handshake_first_and_jetstream(self):
        cfg = tls_config(self.root, "handshake_first: true")
        with server(config=cfg, js=True) as env:
            env.update(NATS_CA_FILE=self.ca, NATS_TLS_FIRST="1")
            execute(env, "js", "stream", "create", "TEST", "events")
            p = execute(env, "js", "pub", "events", "-", data=bytes(range(256)) * 2048)
            self.assertEqual(json.loads(p.stdout)["seq"], 1)

    def test_binary_multi_record_round_trip(self):
        with server(config=tls_config(self.root)) as env:
            env.update(NATS_CA_FILE=self.ca, NATS_RAW="1")
            with worker(env, "reply", "tls.echo", "--echo"):
                data = bytes(range(256)) * 4000
                p = execute(env, "req", "tls.echo", "-", data=data)
                self.assertEqual(data, p.stdout)

    def test_adjacent_buffered_and_direct_publications(self):
        # Mix tiny frames, a prefix containing queued messages, full TLS
        # blocks and partial final blocks. The client checks every byte.
        with server(config=tls_config(self.root)) as env:
            result = execute(env, "traffic", "varying", 257, 196608, 5, NATS_CA_FILE=self.ca)
            self.assertEqual(result.stdout.split()[0], b"257")

    def test_stop_interrupts_blocked_tls_write(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.root / "server.crt", self.root / "server.key")
        with tempfile.TemporaryDirectory() as temp:
            gate = Path(temp) / "stop"
            with scripted("stop-write", binary=VERIFY, NATS_CA_FILE=self.ca,
                          NATS_STOP_FILE=str(gate)) as (proc, raw, _):
                raw.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
                raw.sendall(b'INFO {"max_payload":8388608,"proto":1,"tls_required":true}\r\n')
                with context.wrap_socket(raw, server_side=True) as conn, conn.makefile("rb") as reader:
                    self.assertTrue(reader.readline().startswith(b"CONNECT "))
                    self.assertEqual(reader.readline(), b"PING\r\n")
                    conn.sendall(b"PONG\r\n")
                    self.assertEqual(reader.readline(), b"PUB blocked 8388608\r\n")
                    self.assertEqual(reader.read(1), b"\0")
                    gate.touch()
                    proc.communicate(timeout=2)

    def test_partial_record_across_deadline(self):
        # Split a real TLS record inside its authentication tag. The reader
        # must time out, write a command and resume without losing any bytes.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.root / "server.crt", self.root / "server.key")
        for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
            with self.subTest(version=version), scripted("partial", binary=VERIFY, NATS_CA_FILE=self.ca) as (_, conn, _):
                context.maximum_version = version
                self._partial_record(context, conn)

    def test_tls13_requirement_rejects_tls12_only_server(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.root / "server.crt", self.root / "server.key")
        context.maximum_version = ssl.TLSVersion.TLSv1_2
        with scripted("info", NATS_CA_FILE=self.ca, NATS_TLS_13="1", expected_exit=1) as (proc, raw, _):
            raw.sendall(b'INFO {"max_payload":1048576,"tls_required":true}\r\n')
            with self.assertRaises(ssl.SSLError):
                context.wrap_socket(raw, server_side=True)
            _, err = proc.communicate(timeout=5)
            self.assertIn(b"ErrorKind.Tls", err)

    def test_sni_uses_dns_name_and_omits_ip_addresses(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.root / "server.crt", self.root / "server.key")
        names = []
        context.sni_callback = lambda _socket, name, _context: names.append(name)
        for name in ("localhost", "127.0.0.1"):
            with self.subTest(name=name), scripted("info", NATS_CA_FILE=self.ca, NATS_TLS_NAME=name) as (proc, raw, _):
                raw.sendall(b'INFO {"max_payload":1048576,"tls_required":true}\r\n')
                with context.wrap_socket(raw, server_side=True) as conn, conn.makefile("rb") as reader:
                    self.assertTrue(reader.readline().startswith(b"CONNECT "))
                    self.assertEqual(reader.readline(), b"PING\r\n")
                    conn.sendall(b"PONG\r\n")
                    proc.communicate(timeout=5)
        self.assertEqual(names, ["localhost", None])

    def test_buffered_acks_before_incomplete_record(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.root / "server.crt", self.root / "server.key")
        for version in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
            with self.subTest(version=version), scripted("ack-fragment", binary=VERIFY, NATS_CA_FILE=self.ca) as (_, conn, _):
                context.maximum_version = version
                self._partial_record(context, conn, acks=True)

    def _partial_record(self, context, conn, acks=False):
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        peer = context.wrap_bio(incoming, outgoing, server_side=True)

        def exchange(operation):
            while True:
                try:
                    return operation()
                except ssl.SSLWantReadError:
                    conn.sendall(outgoing.read())
                    data = conn.recv(65536)
                    self.assertTrue(data, "closed during TLS exchange")
                    incoming.write(data)

        def receive(terminator):
            data = b""
            while not data.endswith(terminator):
                data += exchange(peer.read)
            return data

        conn.sendall(b'INFO {"max_payload":1048576,"headers":true,"tls_required":true}\r\n')
        exchange(peer.do_handshake)
        conn.sendall(outgoing.read())
        self.assertTrue(receive(b"PING\r\n").startswith(b"CONNECT "))
        peer.write(b"PONG\r\n")
        conn.sendall(outgoing.read())
        self.assertEqual(receive(b"\r\n"), b"SUB large 1\r\n")
        if acks:
            # Two complete TLS records and a third missing its final bytes.
            # The final delivery depends on seeing both earlier ACKs.
            for i in range(1, 4):
                peer.write(f"MSG large 1 $JS.ACK.test.{i} 1\r\n{i}\r\n".encode())
            records = outgoing.read()
            conn.sendall(records[:-5])

            def ack(i):
                return f"PUB $JS.ACK.test.{i} 4\r\n+ACK\r\n".encode()

            self.assertEqual(receive(ack(2)), ack(1) + ack(2))
            conn.sendall(records[-5:])
            self.assertEqual(receive(ack(3)), ack(3))
            return
        body = (bytes(range(251)) * 1045)[:262144]
        header = b"NATS/1.0\r\nTrace: ok\r\n\r\n"
        line = f"HMSG large 1 reply {len(header)} {len(body)+len(header)}\r\n"
        peer.write(line.encode() + header + body[:131072])
        partial = outgoing.read()
        conn.sendall(partial[:-5])
        self.assertEqual(receive(b"\r\n\r\n"), b"PUB resume 0\r\n\r\n")
        peer.write(body[131072:] + b"\r\nMSG large 1 4\r\ntail\r\n")
        conn.sendall(partial[-5:] + outgoing.read())

    def test_no_downgrade_or_secret_sent(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(5)
            env = local_env(f"tls://127.0.0.1:{listener.getsockname()[1]}")
            env["NATS_TOKEN"] = "never-plaintext"
            with subprocess.Popen([CLI, "info"], stderr=subprocess.PIPE, env=env) as proc:
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(2)
                    conn.sendall(b'INFO {"max_payload":1024}\r\n')
                    self.assertEqual(conn.recv(1024), b"")
                _, err = proc.communicate(timeout=2)
                self.assertEqual(proc.returncode, 1)
                self.assertIn(b"asks for TLS and 127.0.0.1:", err)
                self.assertIn(b"does not offer it", err)
                self.assertNotIn(b"never-plaintext", err)


    def test_only_trust_authenticated_server_list(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.root / "server.crt", self.root / "server.key")
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(5)
            env = local_env(f"127.0.0.1:{listener.getsockname()[1]}")
            with worker(env, "info", ready=None, NATS_CA_FILE=self.ca) as p:
                raw, _ = listener.accept()
                with raw:
                    raw.settimeout(2)
                    raw.sendall(b'INFO {"max_payload":1024,"version":"2.12.1","tls_required":true,'
                                b'"connect_urls":["unknown.invalid:4222","other.invalid:4222"]}\r\n')
                    with context.wrap_socket(raw, server_side=True) as conn, conn.makefile("rb") as r:
                        self.assertTrue(r.readline().startswith(b"CONNECT "))
                        self.assertEqual(r.readline(), b"PING\r\n")
                        conn.sendall(b'PONG\r\nINFO {"connect_info":true,"remote_account":"example",'
                                     b'"connect_urls":["127.0.0.1:4223","127.0.0.1:4223"]}\r\n')
                        output, err = p.communicate(timeout=2)
                        self.assertEqual(p.returncode, 0, err)
                        self.assertIn(b"account=example servers=2", output)

    @unittest.skipUnless(hasattr(signal, "SIGHUP"), "live broker reload uses SIGHUP")
    def test_live_mutual_tls_rotation(self):
        # Keep the endpoint and client paths fixed. Only trust the current
        # root on each side, so reusing a cached key or CA fails the dial.
        def fingerprint(directory):
            der = ssl.PEM_cert_to_DER_cert((directory / "server.crt").read_text())
            return hashlib.sha256(der).hexdigest()

        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            root = Path(temp)
            second = root / "new"
            second.mkdir()
            certificates(second)
            active = root / "active"
            active.symlink_to(self.root, target_is_directory=True)
            broker = Broker(root, 0, reserve_port(stack), extra=tls_config(self.root, "verify: true"))
            stack.callback(broker.stop)
            broker.start()
            env = local_env(f"tls://{broker.addr}")
            with worker(env, "tls-file-rotation", binary=VERIFY, ready=b"ready",
                        ACTIVE_TLS=str(active), OLD_PEER=fingerprint(self.root), NEW_PEER=fingerprint(second)) as proc:
                broker.reload(tls_config(second, "verify: true"))
                # A new socket cannot use either the old CA or the old client certificate.
                execute(env, "info", NATS_CA_FILE=self.ca, NATS_CERT_FILE=self.cert, NATS_KEY_FILE=self.key,
                        error=b"verification failed")
                execute(env, "info", NATS_CA_FILE=str(second / "ca.crt"), NATS_CERT_FILE=self.cert,
                        NATS_KEY_FILE=self.key, error=b"Tls")
                staged = root / "staged"
                staged.symlink_to(second, target_is_directory=True)
                staged.replace(active)
                execute(env, "pub", "verify.tls.rotation", "rotate", NATS_CA_FILE=str(active / "ca.crt"),
                        NATS_CERT_FILE=str(active / "client.crt"), NATS_KEY_FILE=str(active / "client.key"))
                proc.wait(timeout=6)

    def test_memory_material_and_rotation(self):
        with tempfile.TemporaryDirectory() as temp:
            second = Path(temp)
            certificates(second)
            with server(config=tls_config(self.root, "verify: true")) as a, \
                 server(config=tls_config(second, "verify: true")) as b:
                execute(a, "tls-memory", binary=VERIFY, FIRST=str(self.root))
                host = b["NATS_ADDR"].replace("127.0.0.1", "localhost")
                execute(a, "tls-rotate", binary=VERIFY, FIRST=str(self.root), SECOND=temp,
                        NATS_ADDR=a["NATS_ADDR"] + "," + host)
                # A client from the first CA does not work on the second broker.
                execute(b, "demo", NATS_CA_FILE=str(second / "ca.crt"),
                        NATS_CERT_FILE=self.cert, NATS_KEY_FILE=self.key, error=b"Tls")

    def test_multiple_trust_roots_and_client_chain(self):
        with tempfile.TemporaryDirectory() as temp:
            second = Path(temp)
            certificates(second)
            chain = second / "chain.pem"
            chain.write_bytes(Path(self.cert).read_bytes() + Path(self.ca).read_bytes())
            other = str(second / "ca.crt")
            with server(config=tls_config(self.root, "verify: true")) as env:
                env.update(NATS_CERT_FILE=str(chain), NATS_KEY_FILE=self.key)
                execute(env, "demo", NATS_CA_FILE=other, error=b"verification failed")
                execute(env, "demo", NATS_CA_FILE=other, NATS_CA_FILES=json.dumps([self.ca]))
                execute(env, "demo", NATS_CA_FILES=json.dumps([self.ca, other]), NATS_TLS_13="1")
                for bad in ["", "not a CA", "-----BEGIN CERTIFICATE-----\nmalformed\n"]:
                    path = second / "invalid.pem"
                    path.write_text(bad)
                    execute(env, "demo", NATS_CA_FILE=self.ca, NATS_CA_FILES=json.dumps([str(path)]),
                            error=b"initialize TLS")

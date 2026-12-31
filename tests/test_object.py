import base64
import hashlib
import json
import tempfile
import unittest
from itertools import product
from pathlib import Path

from support import GO, VERIFY, execute, handshake, scripted, server, worker

RENAME_CASES = tuple(
    f"rename-{driver}-{changed}-{storage}"
    for driver, changed, storage in product(("direct", "shared"), ("source", "both"), ("memory", "file"))
)


class ObjectStore(unittest.TestCase):
    def test_cli_link_read_routes(self):
        with server(js=True) as env:
            for bucket in ("DATA", "REFS"):
                execute(env, "obj", "create", bucket)
            # An empty target needs only the two bucket and two metadata lookups.
            execute(env, "obj", "put", "DATA", "key", "-", data=b"")
            execute(env, "obj", "link", "REFS", "alias", "DATA", "key")
            config = json.loads(execute(env, "js", "stream", "info", "OBJ_REFS").stdout)["config"]
            config["allow_direct"] = False
            execute(env, "js", "stream", "config", "update", json.dumps(config))
            # Only an explicit preference carries across to the other bucket.
            for options, route in (({}, b"DIRECT.GET.OBJ_DATA"), ({"NATS_LEADER_READS": "1"}, b"STREAM.MSG.GET.OBJ_DATA")):
                with self.subTest(options=options), worker(env, "sub", "$JS.API.>", 4) as trace:
                    self.assertEqual(execute(env, "obj", "get", "REFS", "alias", "-", **options).stdout, b"")
                    requests, _ = trace.communicate(timeout=5)
                    self.assertIn(b"$JS.API.STREAM.MSG.GET.OBJ_REFS: ", requests)
                    self.assertIn(b"$JS.API." + route, requests)

    def test_rename_racing_an_overwrite(self):
        for mode in RENAME_CASES:
            with self.subTest(mode=mode), server(js=True) as env:
                execute(env, mode, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_single_chunk_with_one_subscription(self):
        for mode in ("js-object-one", "shared-object-one"):
            with self.subTest(mode=mode), server(js=True, config="max_subscriptions: 1") as env:
                execute(env, mode, binary=VERIFY)

    def test_single_chunk_commit_boundaries(self):
        for mode in ("js-object-wire", "shared-object-wire"):
            with self.subTest(mode=mode):
                self._single_chunk_failures(mode)

    def _single_chunk_failures(self, mode):
        with scripted(mode, binary=VERIFY) as (_, conn, reader):
            handshake(conn, reader)
            op, mux, sid = reader.readline().split()
            self.assertEqual((op, mux[-2:]), (b"SUB", b".*"))

            def read():
                line = reader.readline()
                # The shared driver continues heartbeats during both lost
                # replies. Only the application response is withheld.
                while line == b"PING\r\n":
                    conn.sendall(b"PONG\r\n")
                    line = reader.readline()
                op, subject, reply, *sizes = line.split()
                self.assertTrue(reply.startswith(mux[:-1]))
                self.assertEqual(op, b"HPUB" if len(sizes) == 2 else b"PUB")
                data = reader.read(int(sizes[-1]))
                self.assertEqual(reader.read(2), b"\r\n")
                head = int(sizes[0]) if len(sizes) == 2 else 0
                return subject, reply, data[:head], data[head:]

            def respond(reply, **result):
                data = json.dumps(result).encode()
                conn.sendall(b"MSG %s %s %d\r\n%s\r\n" % (reply, sid, len(data), data))

            subject, reply, _, _ = read()
            self.assertEqual(subject, b"$JS.API.STREAM.INFO.OBJ_ONE")
            respond(reply, config=dict(name="OBJ_ONE"), created="", state={})
            for issue in ("wrong-stream", "duplicate", "zero", "lost-chunk", "conflict", "bad-meta", "lost-meta"):
                with self.subTest(issue=issue):
                    subject, reply, _, request = read()
                    self.assertEqual(subject, b"$JS.API.STREAM.MSG.GET.OBJ_ONE")
                    self.assertEqual(json.loads(request)["last_by_subj"], "$O.ONE.M.aw==")
                    respond(reply, error=dict(code=404, err_code=10037))
                    chunk, reply, _, data = read()
                    self.assertTrue(chunk.startswith(b"$O.ONE.C."))
                    self.assertEqual(data, b"abc")
                    if issue != "lost-chunk":
                        respond(reply, stream="bad" if issue == "wrong-stream" else "OBJ_ONE",
                                seq=0 if issue == "zero" else 1, duplicate=issue == "duplicate")
                    if issue in ("conflict", "bad-meta", "lost-meta"):
                        subject, reply, headers, data = read()
                        self.assertEqual(subject, b"$O.ONE.M.aw==")
                        self.assertIn(b"Nats-Expected-Last-Subject-Sequence: 0\r\n", headers)
                        self.assertIn(b"Nats-Rollup: sub\r\n", headers)
                        manifest = json.loads(data)
                        self.assertEqual(manifest["nuid"], chunk.split(b".")[-1].decode())
                        self.assertEqual((manifest["size"], manifest["chunks"]), (3, 1))
                        digest = base64.urlsafe_b64encode(hashlib.sha256(b"abc").digest()).decode()
                        self.assertEqual(manifest["digest"], "SHA-256=" + digest)
                        # The server could have committed the manifest even
                        # when the reply is malformed or never arrives.
                        if issue == "lost-meta":
                            continue
                        if issue == "bad-meta":
                            respond(reply, stream="OBJ_ONE", seq=0)
                            continue
                        respond(reply, error=dict(code=400, err_code=10071))
                    subject, reply, _, request = read()
                    self.assertEqual(subject, b"$JS.API.STREAM.PURGE.OBJ_ONE")
                    self.assertEqual(json.loads(request)["filter"], chunk.decode())
                    respond(reply, success=True, purged=1)
            # There may also be a heartbeat before the final flush. No
            # purge is permitted after either ambiguous metadata outcome.
            while line := reader.readline():
                self.assertEqual(line, b"PING\r\n")
                conn.sendall(b"PONG\r\n")

    def test_object_store(self):
        with server(js=True) as env:
            execute(env, "js-objects", binary=VERIFY)

    def test_go_interop(self):
        with server(js=True) as env:
            execute(env, "obj-create", binary=GO)
            execute(env, "js-obj-interop", binary=VERIFY)
            execute(env, "obj-check", binary=GO)
            execute(env, "js-obj-verify", binary=VERIFY)

    def test_shared_store(self):
        with server(js=True) as env:
            execute(env, "shared-objects", binary=VERIFY, BLOOD_RT_LOCKDEP="strict")

    def test_atomic_file_download(self):
        self._atomic_file_download("obj-files")

    def test_shared_atomic_file_download(self):
        self._atomic_file_download("shared-files")

    def _atomic_file_download(self, mode):
        with tempfile.TemporaryDirectory() as tmp, server(js=True) as env:
            source, target, keep = [Path(tmp) / name for name in ("input", "output", "output.keep")]
            source.write_bytes(bytes(range(256)) * 10001 + b"tail")
            keep.write_bytes(b"keep")
            execute(env, mode, binary=VERIFY, TEST_SOURCE=str(source), TEST_TARGET=str(target),
                    BLOOD_RT_LOCKDEP="strict")
            self.assertEqual(source.read_bytes(), target.read_bytes())
            self.assertEqual(keep.read_bytes(), b"keep")
            self.assertEqual(set(Path(tmp).iterdir()), {source, target, keep})

    def test_cli_object(self):
        with tempfile.TemporaryDirectory() as tmp, server(js=True) as env:
            def obj(*args, **kwargs):
                return execute(env, "obj", *args, **kwargs).stdout
            obj("create", "files")
            data = bytes(range(256)) * 2501 + b"last"
            info = json.loads(obj("put", "files", "binary.dat", "-", data=data))
            self.assertEqual(info["size"], len(data))
            self.assertEqual(info["chunks"], 10)
            obj("rename", "files", "binary.dat", "photo")
            obj("link", "files", "link", "files", "photo")
            self.assertEqual(obj("get", "files", "link", "-"), data)
            target = Path(tmp) / "saved"
            obj("get", "files", "photo", target)
            self.assertEqual(target.read_bytes(), data)
            obj("delete", "files", "photo")
            self.assertEqual(len(json.loads(obj("ls", "files"))), 1)
            self.assertEqual(len(json.loads(obj("ls", "files", "--deleted"))), 2)
            obj("drop", "files")

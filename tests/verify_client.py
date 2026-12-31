#!/usr/bin/env python3
"""Drive real NATS clients against disposable loopback brokers. Run with PYTHONPATH=."""
import argparse
import hashlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout

from bench.run import CLIENTS, SERVER, check_outputs, interop
from support import CLI, GO, ROOT, VERIFY, execute, server, worker
from test_quickstart import quickstart
from tools.starter import version_of

BUILD = "make build verify bench/bin/nats-server bench/bin/go-nats bench/bin/interop"
EVIDENCE = ROOT / "dist/verification"


def cases(*names):
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    print(log.getvalue().strip())
    if not result.wasSuccessful() or result.skipped or result.testsRun != len(names):
        raise RuntimeError("A required live case failed or was skipped. Review the transcript and rerun doctor.")


def drive(feature, env):
    if feature == "core":
        with worker(env, "sub", "orders.*", 1) as subscriber:
            execute(env, "pub", "orders.created", "42")
            body, _ = subscriber.communicate(timeout=5)
            print("sub orders.* <- pub orders.created 42", repr(body))
            if body != b"orders.created: 42\n":
                raise RuntimeError("Wildcard subscriber did not receive the published order.")
        with worker(env, "reply", "work.echo", "--echo", 1, "workers"):
            reply = execute(env, "req", "work.echo", "hello", NATS_RAW="1")
            print("reply work.echo --echo 1 workers <- req work.echo hello", repr(reply.stdout))
            if reply.stdout != b"hello":
                raise RuntimeError("Echo reply differed from the request.")
        cases("test_core.Core.test_public_api")
    elif feature == "stores":
        print("tests/quickstart.sh with consumer acknowledgment readback")
        print(quickstart())
    elif feature == "interop":
        interop(env, interop_only=True)
        cases("test_core.Core.test_blood_request_go_reply", "test_core.Core.test_go_request_blood_reply")
    elif feature == "access":
        failure = execute(env, "req", "nobody", "query", NATS_JSON="1", error=b"NoResponders")
        error = json.loads(failure.stderr.splitlines()[-1])["error"]
        print("req nobody query", failure.returncode, error["kind"], error["code"])
        if (error["kind"], error["code"]) != ("NoResponders", 503):
            raise RuntimeError("Expected NoResponders with status 503.")
        cases("test_core.Core.test_userpass", "test_tls.TLS.test_required_and_peer_identity",
              "test_tls.TLS.test_mutual_authentication")


def verify(feature):
    for path in (CLI, SERVER, VERIFY, GO, CLIENTS["Go"]):
        if not path.is_file() or not os.access(path, os.X_OK):
            raise RuntimeError(f"Missing executable {path.name}. Run {BUILD}")
    version = version_of((ROOT / "lib/package.blood").read_text())
    if subprocess.check_output([CLI, "--version"], text=True, timeout=5).strip() != f"blood-nats {version}":
        raise RuntimeError(f"CLI version differs from the library. Run {BUILD}")
    with server(js=True) as env:
        info = json.loads(execute(env, "info", NATS_JSON="1").stdout)
        if not isinstance(info, dict) or not {"url", "version", "jetstream"} <= info.keys():
            raise RuntimeError("Expected nats info to return JSON with url, version and jetstream.")
        if info["jetstream"] is not True or info["url"] != "nats://" + env["NATS_ADDR"]:
            raise RuntimeError("Expected the private JetStream broker. Run doctor again.")
        print(f"blood-nats {version} connected to {info['url']} with JetStream on server {info['version']}")
        drive(feature, env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feature", choices=("doctor", "core", "stores", "interop", "access"))
    parser.add_argument("--json", action="store_true", help="print the full evidence record")
    args = parser.parse_args()
    check_outputs(parser, EVIDENCE)
    if CLI != CLIENTS["Blood"]:
        parser.error("Unset BLOOD_NATS_SANITIZER and build the normal release client.")
    log = io.StringIO()
    record = {"command": f"PYTHONPATH=. tests/verify_client.py {args.feature}", "ok": False}
    if (ROOT / ".git").exists():
        record["revision"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        record["dirty"] = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT))
    try:
        if CLI.is_file():
            record["cli_sha256"] = hashlib.sha256(CLI.read_bytes()).hexdigest()
        with redirect_stdout(log):
            verify(args.feature)
        record["ok"] = True
    except (RuntimeError, AssertionError, OSError, subprocess.SubprocessError, ValueError, TypeError, LookupError) as exc:
        print(f"{type(exc).__name__} {exc}\nCheck the prerequisites and rerun doctor.", file=log)
    record["transcript"] = log.getvalue()
    if args.feature != "doctor":
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=EVIDENCE, prefix=args.feature + "-", suffix=".json",
                                         delete=False, encoding="utf-8") as out:
            record["evidence"] = out.name
            json.dump(record, out, indent=2)
            out.write("\n")
    if args.json:
        print(json.dumps(record))
    else:
        print(record["transcript"], end="")
        if "evidence" in record:
            print(f"Evidence in {record['evidence']}")
    return int(not record["ok"])


if __name__ == "__main__":
    raise SystemExit(main())

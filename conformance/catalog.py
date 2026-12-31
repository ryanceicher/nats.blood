"""Join every pinned Go test ID to its Blood source and fixture."""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORK = ROOT / "bench" / "bin" / "go-suite"
SOURCES = HERE / "cases"
UPSTREAM = "github.com/nats-io/nats.go@v1.56.0"
STRESS = (
    "test/js.TestJetStreamPublishAsyncPerf",
    "test/norace.TestNoRaceJetStreamConsumerSlowConsumer",
    "test/ws.TestWSStress",
)
STRESS_ROWS = {"test/ws.TestWSStress": ["no_compression", "with_compression"]}


@dataclass(frozen=True)
class Port:
    file: str
    line: int
    function: str
    fixture: str = "unit"
    partial: str = ""


def inventory():
    with (HERE / "upstream.tsv").open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    tests = {row["id"]: row for row in rows}
    if len(tests) != 818 or len(rows) != len(tests):
        raise ValueError("expected 818 distinct tests")
    return tests


def discover(tests):
    ports = {}
    for path in sorted(SOURCES.rglob("*.blood")):
        pending = []
        for lineno, line in enumerate(path.read_text().splitlines(), 1):
            if line.startswith("// @go "):
                fields = line[7:].split(maxsplit=2)
                key = fields[0]
                if key not in tests or key in ports:
                    raise ValueError(f"{path}:{lineno} unknown or duplicated test {key}")
                pending.append(fields)
            elif pending:
                match = re.match(r'priv fn (\w+)\(\)', line)
                if not match:
                    raise ValueError(f"{path}:{lineno} missing annotated function")
                for key, *opts in pending:
                    if key in ports:
                        raise ValueError(f"{path}:{lineno} duplicate test {key}")
                    ports[key] = Port(path.relative_to(HERE).as_posix(), lineno, match[1], *opts)
                pending.clear()
        if pending:
            raise ValueError(f"{path} missing annotated function")
    return ports


def inventory_hash():
    return sha256((HERE / "upstream.tsv").read_bytes()).hexdigest()


def subtest_hash():
    ordered = json.dumps(subtests(True), sort_keys=True, separators=(",", ":"))
    return sha256(ordered.encode()).hexdigest()


def digest(files):
    """Fingerprint relative names as well as contents. Ignore caches and outputs."""
    result = sha256()
    for path in sorted(files):
        if path.is_file():
            result.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
            result.update(sha256(path.read_bytes()).digest())
    return result.hexdigest()


def source_hashes():
    client = [ROOT / "workspace.blood", *(ROOT / "lib").rglob("*")]
    fixture = [
        *SOURCES.rglob("*.blood"), HERE / "rejections.blood.in", HERE / "subtests.json", HERE / "results.py",
        *[HERE / name for name in ("catalog.py", "run.py", "focus.py", "fixtures.py", "wire.py", "wire_core.py",
                                   "wire_tls.py", "wire_ws.py", "accounts.py", "servers.py",
                                   "js_fixtures.py", "compat.py", "peer/main.go", "vectors/samples.json")],
        *[ROOT / name for name in ("bench/run.py", "bench/certs.py", "bench/go.mod", "bench/go.sum",
                                   "tests/broker.py", "tests/authfixture/main.go", "tests/authfixture/go.mod",
                                   "tests/authfixture/go.sum", "tests/support.py", "tests/test_websocket.py")],
    ]
    return dict(client_sha256=digest(client), ports_sha256=digest(fixture), inventory_sha256=inventory_hash(),
                subtests_sha256=subtest_hash())


@cache
def subtests(stress=False):
    """Names are in observed Go completion order, including named parent rows."""
    names = json.loads((HERE / "subtests.json").read_text())
    if len(names) != 204 or sum(map(len, names.values())) != 1209:
        raise ValueError("expected 1,209 named subtests across 204 top-level tests")
    if set(names) - inventory().keys() or any(not rows or not all(isinstance(n, str) and n for n in rows)
                                              for rows in names.values()):
        raise ValueError("unknown test or invalid subtest name")
    if any(len(set(rows)) != len(rows) for rows in names.values()):
        raise ValueError("duplicate subtest name within an upstream function")
    return {**names, **STRESS_ROWS} if stress else names

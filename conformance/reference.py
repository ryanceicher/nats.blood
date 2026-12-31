"""Run the pinned Go tests independently and reconcile their IDs with the Blood inventory."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from catalog import ROOT, STRESS, STRESS_ROWS, UPSTREAM, WORK, inventory, inventory_hash, subtests

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from bench.run import SERVER, check_outputs
from compat import GO, verify_go
from fixtures import go_source
from focus import FOCUS, go_selection, read_focus
from results import write_json

MODULE = UPSTREAM.split("@")[0]


def go_ids(tests):
    """go test reports the package and function, without a source filename."""
    ids = {}
    for key in tests:
        file, name = key.rsplit(".", 1)
        package = (MODULE + "/" + file.rpartition("/")[0]).rstrip("/")
        if (package, name) in ids:
            raise ValueError(f"ambiguous Go name {package}.{name}")
        ids[package, name] = key
    return ids


def read_results(events, tests):
    ids = go_ids(tests)
    results = {}
    running = set()
    timed_out = set()
    errors = {}
    for line in events:
        row = json.loads(line)
        action = row["Action"]
        package = row["Package"]
        if action == "output" and row.get("Output", "").startswith("panic: test timed out after "):
            # A Go test binary can exit without printing a final FAIL for
            # the running test. Do not guess when several tests are active.
            active = {name for pkg, name in running if pkg == package}
            roots = {n.partition("/")[0] for n in active}
            if len(roots) == 1:
                timed_out.update((package, name) for name in active)
        if not row.get("Test"):
            continue
        name, _, subtest = row["Test"].partition("/")
        key = ids[package, name]
        identity = package, row["Test"]
        if action == "run":
            if identity in running:
                raise ValueError(f"duplicate Go start {key}/{subtest}")
            running.add(identity)
        if action == "output" and row.get("OutputType") == "error":
            errors.setdefault(key, []).append(row["Output"].strip())
        if action not in ("pass", "fail", "skip"):
            continue
        if identity not in running:
            raise ValueError(f"Go result without a start {key}/{subtest}")
        running.remove(identity)
        if identity in timed_out:
            action = "timeout"
        entry = results.setdefault(key, {"subtests": {}})
        if subtest:
            if subtest in entry["subtests"]:
                raise ValueError(f"duplicate Go result {key}/{subtest}")
            entry["subtests"][subtest] = action
        else:
            if "status" in entry:
                raise ValueError(f"duplicate Go result {key}")
            entry["status"] = action
    if running - timed_out:
        raise ValueError(f"missing Go result for {sorted(running - timed_out)[:3]}")
    for package, test in timed_out & running:
        name, _, subtest = test.partition("/")
        entry = results.setdefault(ids[package, name], {"subtests": {}})
        if subtest:
            entry["subtests"][subtest] = "timeout"
        else:
            entry["status"] = "timeout"
    for key, entry in results.items():
        if entry.get("status") == "timeout":
            entry["detail"] = "Go test binary reached its package timeout"
        elif entry.get("status") == "fail" and key in errors:
            entry["detail"] = "\n".join(errors[key])[:1000]
    return results


def enable_skipped_stress_tests(root, tests):
    """Opt-in experiment only. Remove one skip per test in the disposable copy."""
    for key in STRESS:
        info = tests[key]
        path = root / info["file"]
        lines = path.read_bytes().splitlines(keepends=True)
        a, b = int(info["line"]) - 1, int(info["end"])
        body = b"".join(lines[a:b]).rstrip(b"\n")
        if sha256(body).hexdigest() != info["sha256"] or body.count(b"t.SkipNow()") != 1:
            raise ValueError(f"unexpected upstream body {key}")
        lines[a:b] = [body.replace(b"t.SkipNow()", b"// stress run enabled") + b"\n"]
        path.write_bytes(b"".join(lines))


def prepare(root, match_server):
    # Download/build dependencies before disabling access to external networks.
    # The module cache itself stays read-only throughout the experiment.
    shutil.copytree(go_source(), root, copy_function=shutil.copyfile)
    for path in (root, *root.rglob("*")):
        if path.is_dir():
            path.chmod(0o700)
    mod = "-modfile=go_test.mod"
    if match_server:
        installed = subprocess.check_output([SERVER, "-v"], text=True).strip()
        version = re.fullmatch(r"nats-server: (v\d+\.\d+\.\d+)", installed)[1]
        target = f"github.com/nats-io/nats-server/v2@{version}"
        subprocess.run([*GO, "mod", "edit", mod, "-require=" + target], cwd=root, check=True)
    mode = "mod" if match_server else "readonly"
    subprocess.run([*GO, "list", mod, "-mod=" + mode, "-deps", "-test", "-tags=internal_testing", "./..."],
                   cwd=root, check=True, stdout=subprocess.DEVNULL)
    return re.search(r"github.com/nats-io/nats-server/v2 (v[\d.]+)", (root / "go_test.mod").read_text())[1]


def run_go(work, raw_path, tests, match_server, stress_only, focus=None, repeat=1):
    root = work / "upstream"
    version = prepare(root, match_server)
    info = json.loads(subprocess.check_output(
        [*GO, "env", "-json", "GOROOT", "GOPATH", "GOMODCACHE", "GOCACHE", "GOVERSION"], cwd=root))
    go = Path(info["GOROOT"]) / "bin" / "go"
    home = work / "home"
    home.mkdir()
    env = dict(os.environ, GOPATH=info["GOPATH"], GOMODCACHE=info["GOMODCACHE"], GOCACHE=info["GOCACHE"],
               HOME=str(home), TESTER_NATS_URL="", GOPROXY="off")
    if not stress_only:
        env.setdefault("GOMAXPROCS", "5")
    pattern, packages = "^Test", ["./..."]
    if stress_only:
        enable_skipped_stress_tests(root, tests)
        pattern = "^(" + "|".join(k.rsplit(".", 1)[1] for k in STRESS) + ")$"
        packages = ["./test"]
    elif focus:
        pattern, packages = go_selection(focus)
    # The Go framework can bind wildcard addresses. Give it only loopback.
    # Resolve the toolchain before unshare so it doesn't need mise or a home directory.
    cmd = ["unshare", "--user", "--map-root-user", "--net", "sh", "-c",
           'ip link set lo up && exec "$@"', "reference", go, "test", "-modfile=go_test.mod",
           "-tags=internal_testing", "-run", pattern, "-timeout=8m" if stress_only else "-timeout=45m",
           "-vet=off", "-p=1", f"-count={repeat}",
           "-json", *packages]
    print(f"Running {info['GOVERSION']} on loopback with nats-server {version}. Events in {raw_path}", flush=True)
    with raw_path.open("wb") as events:
        code = subprocess.run(cmd, cwd=root, env=env, stdout=events).returncode
    with raw_path.open("rb") as events:
        results = read_focus(events, go_ids(tests), focus, repeat) if focus else read_results(events, tests)
    return code, version, info["GOVERSION"], results


def verify_subtests(results, stress_only=False):
    expected = STRESS_ROWS if stress_only else subtests()
    for key in expected.keys() | results.keys():
        observed = set(results.get(key, {}).get("subtests", {}))
        difference = observed.symmetric_difference(expected.get(key, ()))
        if difference:
            raise ValueError(f"unexpected or missing Go subtests in {key}: {sorted(difference)}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--match-server", action="store_true",
                     help="locally upgrade the reference server dependency to the installed broker version")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--focus", choices=FOCUS, help="run a selected group of control tests")
    cli.add_argument("--repeat", type=int, default=1, help="Go -count, available with --focus")
    mode.add_argument("--stress-only", action="store_true",
                     help="run just the three upstream stress workloads with their skips removed in a temporary copy")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.repeat < 1 or (args.repeat != 1 and not args.focus):
        cli.error("--repeat requires --focus and a positive count")
    if not shutil.which("unshare") or not shutil.which("ip"):
        cli.error("the Go control needs Linux unshare, ip and permission to create a private network namespace")
    tests = inventory()
    label = "go-reference" + ("-matched" if args.match_server else "") + ("-stress" if args.stress_only else "")
    if args.focus:
        label += "-" + args.focus
    dest = args.output or WORK / (label + ".json")
    raw = dest.with_suffix(".events.jsonl")
    check_outputs(cli, dest, raw)
    dest.parent.mkdir(exist_ok=True, parents=True)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    with TemporaryDirectory(prefix="blood-nats-reference-") as name:
        code, server, go, results = run_go(Path(name), raw, tests, args.match_server,
                                           args.stress_only, args.focus, args.repeat)
    if args.focus:
        control = dict(upstream=UPSTREAM, started=started, go=go, server=server, matched_server=args.match_server,
                       inventory_sha256=inventory_hash(), focus=args.focus, repetitions=args.repeat, tests=results)
        write_json(dest, control)
        failures = 0
        for key, result in results.items():
            print(key, dict(result["counts"]))
            for counts in [result["counts"], *result["subtests"].values()]:
                failures += sum(n for status, n in counts.items() if status != "pass")
        print(f"Go control details in {dest}")
        return code or int(bool(failures))
    if not args.stress_only:
        for key in verify_go():
            if key in results:
                raise ValueError(f"unexpected duplicate compatibility test {key}")
            results[key] = dict(status="pass", subtests={}, controller="local")
    expected = set(STRESS if args.stress_only else tests)
    finished = {key for key, row in results.items() if "status" in row}
    if finished != expected:
        diff = sorted(expected.symmetric_difference(finished))
        raise SystemExit(f"Go run incomplete, {len(diff)} unexpected or absent results including {diff[:5]}. Inspect {raw}")
    counts = Counter(r["status"] for r in results.values())
    nested = Counter(s for r in results.values() for s in r["subtests"].values())
    report = dict(upstream=UPSTREAM, started=started, go=go, server=server,
                  matched_server=args.match_server, stress_only=args.stress_only,
                  inventory_sha256=inventory_hash(),
                  counts=counts, nested=nested, tests={k: results[k] for k in tests if k in results})
    write_json(dest, report)
    # Compare by name. Parallel Go subtests can finish in different orders.
    if not code and not (counts["fail"] or counts["timeout"]):
        verify_subtests(results, args.stress_only)
    print(f"Go top level {dict(counts)}, nested {dict(nested)}. Results in {dest}")
    for key, r in results.items():
        if r["status"] in ("fail", "timeout"):
            print(r["status"], key, r.get("detail", ""))
    return code or int(bool(counts["fail"] + counts["timeout"]))


if __name__ == "__main__":
    sys.exit(main())

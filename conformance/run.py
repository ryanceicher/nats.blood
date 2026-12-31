"""Build and exercise the Blood ports of the pinned Go test inventory."""
from __future__ import annotations

import argparse
import fcntl
import fnmatch
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from catalog import HERE, ROOT, SOURCES, UPSTREAM, WORK, discover, inventory, source_hashes, subtests
from focus import FOCUS
from results import check_report, interpret, load_report, regressions, row_results, summarize, write_json

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from bench.run import SERVER, check_outputs
from compat import build_peer
from fixtures import run_case

BINARY = WORK / "ports"


def dispatch(ports):
    # Bound match size so the full inventory doesn't create a huge function.
    code = ["namespace nats", ""]
    groups = []
    for start in range(0, len(ports), 32):
        name = f"port_group_{start}"
        groups.append(name)
        code.append(f"priv fn {name}(id: str) -> bool needs {{ TestHost }} fails {{ Error }} {{")
        code.append("    match id {")
        for key, port in list(ports.items())[start:start+32]:
            code.append(f'        "{key}" => {port.function}()?,')
        code += ["        _ => { return false },", "    }", "    true", "}", ""]
    code.append("priv fn run_port(id: str) needs { TestHost } fails { Error } {")
    for name in groups:
        code.append(f"    if {name}(id)? {{ return }}")
    code += ['    fail invalid("unknown port $id")', "}", ""]
    return "\n".join(code)


def stage(ports):
    # Keep the client and its package manifest unchanged. As in upstream's
    # package-internal tests, the white-box cases can inspect private state.
    WORK.mkdir(parents=True, exist_ok=True)
    target = WORK / "lib"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / "lib", target)
    shutil.copytree(SOURCES, target / "ports")
    (target / "dispatch.blood").write_text(dispatch(ports))
    pin = re.search(r'toolchain:\s*"([^"]+)"', (ROOT / "workspace.blood").read_text())[1]
    (WORK / "workspace.blood").write_text(f'Workspace {{ toolchain: "{pin}", members: ["lib"] }}\n')


def compile_rejections():
    """Require the intended type error in each invalid Blood function.

    Other errors (including unrelated parse errors) never qualify. Compile
    only the staged copy and remove the negative example before building.
    """
    negative = WORK / "lib" / "negative.blood"
    shutil.copyfile(HERE / "rejections.blood.in", negative)
    try:
        proc = subprocess.run(["blood", "check", "--json", "--all-errors", "lib/negative.blood"],
                              cwd=WORK, capture_output=True, text=True, timeout=60)
        report = json.loads(proc.stdout)
    finally:
        negative.unlink(missing_ok=True)
    rejected = set()
    if proc.returncode == 1 and report.get("ok") is False:
        for error in report["diagnostics"]:
            m = re.match(r"\[(?:check|access)\] rejected "
                         r"(type_argument|type_mismatch|argument_arity_mismatch|use_after_move|worker_violation|extra_struct_field|service_wiring): "
                         r".*\((?:nats:)?nats\.reject_(\w+)\) at lib/negative\.blood:", error)
            if m:
                kind, name = m.groups()
                rejected.add(f"{name}={kind}")
    os.environ["BLOOD_PORT_REJECTIONS"] = "," + ",".join(sorted(rejected)) + ","
    return sorted(rejected)


def build(ports, selected, args):
    stage(ports)
    rejected = []
    os.environ.pop("BLOOD_PORT_REJECTIONS", None)
    if any(port.fixture.startswith("compat-") for port in selected):
        build_peer(WORK)
    if any(port.fixture.startswith("reject-") for port in selected):
        rejected = compile_rejections()
    if args.sanitizer:
        os.environ["DEBUGINFOD_URLS"] = ""
        if args.sanitizer == "asan":
            os.environ["ASAN_OPTIONS"] = "detect_leaks=1:halt_on_error=1"
            os.environ["LSAN_OPTIONS"] = ""
            os.environ["BLOOD_RT_NOCACHE"] = "1"
        elif args.sanitizer == "tsan":
            os.environ["TSAN_OPTIONS"] = "halt_on_error=1"
        else:
            os.environ["UBSAN_OPTIONS"] = "halt_on_error=1:print_stacktrace=1"
    if args.verify:
        for op in ("test", "check", "lint"):
            subprocess.run(["blood", op] + (["lib/ports"] if op == "lint" else []), cwd=WORK, check=True)
    # On clang 23.1.5, per-object -O3 and ThinLTO hit an assertion in
    # Reaching Definitions Analysis on this large combined test program.
    flags = ["--release", "--opt", "3", "--lto", "full"] if args.release else ["--dev"]
    if args.sanitizer:
        flags += ["--" + args.sanitizer, "--symbols"]
    subprocess.run(["blood", "build", *flags, "nats.main", "-o", BINARY], cwd=WORK, check=True)
    compiler = subprocess.check_output(["blood", "--version"], cwd=WORK, text=True).strip()
    server = subprocess.check_output([SERVER, "-v"], text=True).strip() if SERVER.exists() else None
    return dict(compiler=compiler, server=server, flags=flags, rejections=rejected)


def measure(key, port, timeout):
    start = time.monotonic()
    details = ""
    names = subtests(os.environ.get("BLOOD_CONFORMANCE_STRESS") == "1").get(key, ())
    rows = row_results(b"", names)
    try:
        with TemporaryDirectory(prefix="blood-port-") as tmp:
            p = run_case(BINARY, key, port.fixture, Path(tmp), timeout)
        status, details, rows = interpret(key, p, bool(port.partial), names)
    except subprocess.TimeoutExpired as exc:
        status, details = "timeout", f"exceeded {timeout:g}s"
        # Keep completed rows even if a later one timed out. The last
        # stderr line can be incomplete when the process is terminated.
        if exc.stderr:
            try:
                rows = row_results(exc.stderr.rpartition(b"\n")[0], names)
            except ValueError as err:
                details += f", invalid subtest output: {err}"
    except AssertionError as exc:
        status, details = "fail", f"wire assertion: {exc}"
    except Exception as exc:
        status, details = "error", f"{type(exc).__name__}: {exc}"
    result = dict(status=status, detail=details.strip(), elapsed=round(time.monotonic() - start, 4))
    if rows:
        result["subtests"] = rows
    return result


def matches(key, patterns):
    return not patterns or any(fnmatch.fnmatchcase(key, p) if any(c in p for c in "*?[")
                               else p in key for p in patterns)


def execute(selection, runnable, args):
    # Keep every outcome. A fast repeat must never overlap a slow attempt
    # at the same test or get counted as one more upstream function.
    attempts = {key: [] for key in runnable}
    totals = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for index in range(args.repeat):
            started = time.monotonic()
            futures = {key: pool.submit(measure, key, port, args.timeout) for key, port in runnable.items()}
            for key, future in futures.items():
                result = future.result()
                attempts[key].append(result)
                if args.verbose or (index == 0 and result["status"] not in ("pass", "partial")):
                    print(result["status"], key, result["detail"], flush=True)
                elif index > 0 and result["status"] != attempts[key][-2]["status"]:
                    print("changed", index+1, result["status"], key, result["detail"], flush=True)
            counts = Counter(rows[-1]["status"] for rows in attempts.values())
            elapsed = round(time.monotonic() - started, 3)
            totals.append(dict(counts=counts, elapsed=elapsed))
            if args.repeat > 1:
                print(f"round {index+1}/{args.repeat} in {elapsed:.2f}s", dict(counts), flush=True)
    results = {}
    for key in selection:
        if key in attempts:
            results[key] = dict(**summarize(attempts[key]), port=asdict(runnable[key]))
        else:
            results[key] = dict(status="missing", detail="unregistered upstream test")
    return results, totals


def repeat_plan(options, output):
    """Keep each focused series separate from the main run and from every other series."""
    profiles = {}
    for value in options:
        name, _, count = value.partition("=")
        if name not in FOCUS or not count.isascii() or not count.isdecimal() or int(count) <= 0:
            raise ValueError(f"expected NAME=COUNT with a positive count, got {value!r}")
        if name in profiles:
            raise ValueError(f"duplicate focus {name}")
        path = output.with_name(f"{output.stem}-{name}{output.suffix}")
        profiles[name] = (int(count), path)
    return profiles


def measure_selection(selection, runnable, args, hashes, meta, path, previous):
    start = datetime.now(UTC).isoformat(timespec="seconds")
    results, rounds = execute(selection, runnable, args)
    if hashes != source_hashes():
        raise ValueError("client or fixtures changed during execution")
    counts = Counter(r["status"] for r in results.values())
    elapsed = sum(r["elapsed"] for r in rounds)
    nested = Counter(r["status"] for entry in results.values() for r in entry.get("subtests", {}).values())
    if nested:
        print("Named subtests", dict(nested))
    print(f"{len(results)} selected of {len(inventory())} upstream, {len(runnable)} run × {args.repeat} in {elapsed:.2f}s",
          dict(counts))
    report = dict(upstream=UPSTREAM, started=start, **hashes, **meta, jobs=args.jobs, timeout=args.timeout,
                  stress=args.stress, rounds=rounds, counts=counts, nested=nested, tests=results)
    check_report(report)
    write_json(path, report)
    print(f"Results in {path}")
    if previous is not None:
        problems = list(regressions(previous["tests"], results))
        for key, old, new in problems:
            print(f"regression {key} {old} -> {new}")
        print(f"{len(problems)} regressions against {args.compare}")
        return int(bool(problems))
    return int(counts["pass"] != len(selection))


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("filters", nargs="*", help="test ID substring or shell glob")
    arg.add_argument("--exact", action="store_true", help="require complete IDs without glob expansion")
    arg.add_argument("--focus", choices=FOCUS,
                     help="run the complete Blood functions for a focused Go comparison")
    arg.add_argument("--repeat-focus", action="append", default=[], metavar="NAME=COUNT",
                     help="after a full run, repeat a focus on the same build and save a separate report. Repeatable")
    arg.add_argument("-j", "--jobs", type=int, default=4)
    arg.add_argument("--timeout", type=float, help="seconds per run (120, or 1200 with --stress)")
    arg.add_argument("--repeat", type=int, default=1, help="run the selection this many times and retain every result")
    mode = arg.add_mutually_exclusive_group()
    mode.add_argument("--release", action="store_true", help="compile at -O3 with full link-time optimization")
    mode.add_argument("--sanitizer", choices=["asan", "ubsan", "tsan"], help="instrument the dev build with a sanitizer")
    arg.add_argument("--stress", action="store_true", help="include all three disabled million-message workloads")
    arg.add_argument("--verify", action="store_true", help="also test, check and lint the staged package")
    arg.add_argument("--list", action="store_true")
    arg.add_argument("--missing", action="store_true", help="show unregistered tests and exit nonzero if any are missing")
    arg.add_argument("--output", type=Path)
    arg.add_argument("--compare", type=Path, metavar="BASELINE", help="check for regressions against a saved Blood run")
    arg.add_argument("-v", "--verbose", action="store_true")
    args = arg.parse_args()
    if args.timeout is None:
        args.timeout = 1200 if args.stress else 120
    if min(args.jobs, args.repeat, args.timeout) <= 0 or not math.isfinite(args.timeout):
        arg.error("jobs, repeat and timeout must be positive and finite")
    os.environ["BLOOD_CONFORMANCE_STRESS"] = "1" if args.stress else "0"
    if args.repeat_focus and (args.filters or args.focus or args.exact or args.stress or args.list or args.missing):
        arg.error("--repeat-focus requires the full ordinary suite")
    tests = inventory()
    ports = discover(tests)
    if args.focus:
        if args.filters or args.exact:
            arg.error("use --focus by itself or supply a list of test IDs")
        selection = list(FOCUS[args.focus])
    elif args.exact:
        if not args.filters or not set(args.filters) <= tests.keys():
            arg.error("--exact requires one or more known upstream test IDs")
        selection = [key for key in tests if key in args.filters]
    else:
        selection = [key for key in tests if matches(key, args.filters)]
    if not selection:
        arg.error("no matching upstream test")
    if args.list or args.missing:
        for key in selection:
            if key not in ports:
                print(key, "missing")
            elif not args.missing:
                port = ports[key]
                print(key, f"{port.file}:{port.line}", port.fixture, port.partial)
        return int(bool(set(selection) - ports.keys()))
    runnable = {key: ports[key] for key in selection if key in ports}
    if not runnable:
        arg.error("no runnable ports matched")
    name = "selection" if args.filters or args.focus else "results"
    if args.focus:
        name += "-" + args.focus
    if args.sanitizer:
        name += "-" + args.sanitizer
    path = args.output or WORK / (name + ("-stress" if args.stress else "") + ".json")
    try:
        plan = repeat_plan(args.repeat_focus, path)
    except ValueError as exc:
        arg.error(str(exc))
    outputs = [path, *[target for _, target in plan.values()]]
    if len({p.resolve() for p in outputs}) != len(outputs):
        arg.error("each selection needs a distinct output path")
    protected = {HERE / "baseline.json", HERE / "current.json"}
    if args.compare:
        protected.add(args.compare.resolve())
    if any(p.resolve() in protected for p in outputs):
        arg.error("choose a different --output to avoid overwriting a saved comparison")
    check_outputs(arg, *outputs)
    try:
        previous = load_report(args.compare) if args.compare else None
    except (OSError, ValueError) as exc:
        arg.error(str(exc))
    WORK.mkdir(exist_ok=True, parents=True)
    with (WORK / "build.lock").open("a") as lock:
        # Another invocation may replace the staged package or the binary.
        fcntl.flock(lock, fcntl.LOCK_EX)
        hashes = source_hashes()
        try:
            meta = build(ports, runnable.values(), args)
        except subprocess.CalledProcessError as exc:
            return exc.returncode
        if hashes != source_hashes():
            arg.error("client or fixtures changed during the build")
        rc = measure_selection(selection, runnable, args, hashes, meta, path, previous)
        for name, (count, target) in plan.items():
            if hashes != source_hashes():
                arg.error("client or fixtures changed between selections")
            print(f"Repeating {name} × {count}", flush=True)
            opts = argparse.Namespace(**dict(vars(args), repeat=count))
            selected = {k: ports[k] for k in FOCUS[name] if k in ports}
            rc |= measure_selection(FOCUS[name], selected, opts, hashes, meta, target, previous)
        return rc


if __name__ == "__main__":
    sys.exit(main())

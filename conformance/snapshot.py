"""Create a compact baseline from full runs and optional focused repeats.

The unit of the score is an upstream test ID. Additional executions can
disqualify a pass. They can never increase the number of passing tests.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from catalog import UPSTREAM, inventory, inventory_hash, subtests
from focus import expected_names
from results import INFRA, check_report, load_report, summarize, write_json

IDENTITY = ("upstream", "inventory_sha256", "subtests_sha256", "client_sha256",
            "ports_sha256", "compiler", "server", "stress")


def group(key):
    """Partition by upstream source. Keep utilities out of client totals."""
    source, name = key.rsplit(".", 1)
    if source in {"bench/benchlib", "internal/syncx/map", "timer"}:
        return "Test utilities"
    if source == "test/compat":
        return "Compatibility"
    if source in {"test/ws", "ws"}:
        return "WebSockets"
    if source in {"test/enc", "test/netchan", "test/gob", "test/json", "test/protobuf"}:
        return "Codecs and channels"
    if source.startswith("micro/"):
        return "Services"
    if source.endswith("/kv"):
        return "Key-value store"
    if source.endswith("/object") or name.startswith("TestNoRaceObject"):
        return "Object store"
    if source.startswith("jetstream/") or source == "internal/parser/parse":
        return "JetStream"
    if source in {"test/js", "test/js_internal", "js", "test/norace"}:
        return "Legacy JetStream"
    return "Core NATS"


def compact(attempts):
    # Drop raw timings and the repeated output. Keep a diagnostic and the
    # complete outcome distribution for each parent and each named child.
    def reduce(result):
        out = {"status": result["status"]}
        for field in ("detail", "counts"):
            if result.get(field):
                out[field] = result[field]
        if result.get("subtests"):
            out["subtests"] = {name: reduce(row) for name, row in result["subtests"].items()}
        return out

    return reduce(summarize(attempts))


def raw_attempts(report):
    rounds = report.get("rounds")
    if not rounds or "runs" in report:
        raise ValueError("use raw run.py results, not a previous snapshot")
    observed = [Counter() for _ in rounds]
    for key, row in report["tests"].items():
        attempts = row.get("attempts", [row])
        if len(attempts) != len(rounds):
            raise ValueError(f"missing raw repetitions for {key}")
        names = row.get("subtests", {}).keys()
        for tally, attempt in zip(observed, attempts, strict=True):
            status = attempt["status"]
            if status in INFRA:
                raise ValueError(f"incomplete result for {key}: {status}")
            children = attempt.get("subtests", {})
            if names != children.keys() or any(r["status"] == "unreached" for r in children.values()):
                raise ValueError(f"incomplete subtest evidence for {key}")
            if status == "pass" and any(r["status"] != "pass" for r in children.values()):
                raise ValueError(f"non-passing child of {key}")
            tally[status] += 1
        if compact(attempts) != compact([row]):
            raise ValueError(f"repetitions disagree with the summary for {key}")
        yield key, attempts
    if any(tally != round_["counts"] for tally, round_ in zip(observed, rounds, strict=True)):
        raise ValueError("per-round totals disagree with raw results")


def breakdown(row, sources):
    """Retain the build and selection behind a mixed outcome, even inside a failing parent."""
    if row["status"] == "unstable":
        row["by_run"] = {str(i): entry.get("counts", {entry["status"]: 1}) for i, entry in sources}
    for name, child in row.get("subtests", {}).items():
        breakdown(child, [(i, entry["subtests"][name]) for i, entry in sources])


def assemble(reports):
    if not reports:
        raise ValueError("expected one or more Blood runs")
    catalog = inventory()
    if reports[0]["tests"].keys() != catalog.keys():
        raise ValueError("the first result must cover the entire inventory")
    meta = {k: reports[0][k] for k in IDENTITY}
    runs, seen, ports, attempts = [], set(), {}, defaultdict(list)
    rejected = set()
    for report in reports:
        check_report(report)
        for field, value in meta.items():
            if report[field] != value:
                raise ValueError(f"incompatible {field} in {report['started']}")
        selection = sorted(report["tests"]) if len(report["tests"]) != len(catalog) else []
        identity = report["started"], tuple(report["flags"]), tuple(selection)
        if identity in seen:
            raise ValueError("duplicate run")
        seen.add(identity)
        for key, group_ in raw_attempts(report):
            port = report["tests"][key]["port"]
            if port != ports.setdefault(key, port):
                raise ValueError(f"incompatible port mappings for {key}")
            attempts[key].extend(group_)
        rejected.update(report["rejections"])
        runs.append(dict(started=report["started"], flags=report["flags"], jobs=report["jobs"],
                         timeout=report["timeout"], repetitions=len(report["rounds"]),
                         selection=selection or "all",
                         elapsed=round(sum(r["elapsed"] for r in report["rounds"]), 3)))
    tests = {key: dict(**compact(attempts[key]), port=ports[key]) for key in catalog}
    for key, row in tests.items():
        breakdown(row, [(i, r["tests"][key]) for i, r in enumerate(reports) if key in r["tests"]])
    nested = Counter(r["status"] for row in tests.values() for r in row.get("subtests", {}).values())
    output = dict(**meta, runs=runs, rejections=sorted(rejected),
                  counts=Counter(row["status"] for row in tests.values()), nested=nested, tests=tests)
    check_report(output)
    return output


def go_control(ref, blood):
    """Keep failures as evidence, but never fill in a missing result as a pass."""
    if (ref["upstream"] != UPSTREAM or ref["inventory_sha256"] != inventory_hash()
            or ref["stress_only"] or blood["stress"]):
        raise ValueError("the reference must use the same ordinary upstream inventory")
    if ref["tests"].keys() != blood["tests"].keys():
        raise ValueError("Go and Blood selections differ")
    names = subtests()
    totals, nested = Counter(), Counter()
    skipped, compat = [], []
    failed = {}
    for key, row in ref["tests"].items():
        if row["status"] == "skip":
            skipped.append(key)
        elif row["status"] == "fail":
            failed[key] = dict(detail=row.get("detail", ""),
                               subtests=[n for n, s in row["subtests"].items() if s == "fail"])
        elif row["status"] != "pass":
            raise ValueError(f"Go reference did not complete for {key}")
        if row.get("controller") == "local":
            compat.append(key)
        allowed = {"pass", "fail"} if row["status"] == "fail" else {"pass"}
        if row["subtests"].keys() != set(names.get(key, [])) or not set(row["subtests"].values()) <= allowed:
            raise ValueError(f"Go subtest evidence differs for {key}")
        totals[row["status"]] += 1
        nested.update(row["subtests"].values())
    if totals != ref["counts"] or nested != ref["nested"]:
        raise ValueError("inconsistent Go totals")
    summary = {k: ref[k] for k in ("go", "server", "matched_server", "counts", "nested")}
    return dict(**summary, started=ref.get("started"), skipped=skipped, failed=failed, local_compatibility=compat)


def focused_control(ref, blood):
    if (ref["upstream"] != UPSTREAM or ref["inventory_sha256"] != inventory_hash()
            or blood["stress"]):
        raise ValueError("different upstream inventory for focused Go results")
    names = expected_names(ref["focus"])
    n = ref["repetitions"]
    if type(n) is not int or n < 1 or names.keys() != ref["tests"].keys():
        raise ValueError("incomplete Go focus selection")
    failures = {}
    for key, rows in names.items():
        entry = ref["tests"][key]
        if rows != entry["subtests"].keys() or key not in blood["tests"]:
            raise ValueError(f"subtests differ for focused Go test {key}")
        for counts in [entry["counts"], *entry["subtests"].values()]:
            if (not counts.keys() <= {"pass", "fail"} or sum(counts.values()) != n or
                    any(type(c) is not int or c < 1 for c in counts.values()) or
                    counts.get("fail", 0) > entry["counts"].get("fail", 0)):
                raise ValueError(f"inconsistent Go repetitions for {key}")
        if "fail" in entry["counts"]:
            failures[key] = entry
    # The profile may run a subset of the children of each function.
    # Preserve the names so these results cannot imply a full repeat.
    return dict(focus=ref["focus"], started=ref["started"], server=ref["server"], go=ref["go"],
                repetitions=n, failed=failures, tests={k: sorted(v) for k, v in names.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path, help="full result, followed by other runs or selections")
    parser.add_argument("--reference", type=Path, action="append", default=[], help="verified ordinary or focused Go results")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() in {f.resolve() for f in args.reports + args.reference}:
        parser.error("choose a different output path to preserve the source reports")
    try:
        snapshot = assemble([load_report(p) for p in args.reports])
        for p in args.reference:
            reference = json.loads(p.read_text())
            if "focus" in reference:
                snapshot.setdefault("focused", []).append(focused_control(reference, snapshot))
            else:
                snapshot.setdefault("controls", []).append(go_control(reference, snapshot))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    write_json(args.output, snapshot)
    print(f"Saved {len(snapshot['tests'])} upstream tests to {args.output}")
    print(dict(snapshot["counts"]), dict(snapshot["nested"]))


if __name__ == "__main__":
    main()

"""Common result accounting for full suites, repeated cases, and baseline checks."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

from catalog import UPSTREAM, inventory, inventory_hash, subtest_hash, subtests

MEASURED = ("pass", "partial", "fail", "skip")
INFRA = ("missing", "error", "timeout")


def summarize(attempts):
    """Only count a full pass if every attempt fully passed."""
    if not attempts:
        raise ValueError("no attempts for a selected test")
    if len(attempts) == 1:
        return attempts[0].copy()
    counts = Counter(a["status"] for a in attempts)
    status = next((s for s in INFRA if s in counts), None)
    if status is None:
        status = next(iter(counts)) if len(counts) == 1 else "unstable"
    detail = next((a["detail"] for a in attempts if a["status"] == status),
                  next((a["detail"] for a in attempts if a["detail"]), ""))
    result = dict(status=status, detail=detail, counts=counts)
    if "elapsed" in attempts[0]:
        result["elapsed"] = round(sum(a["elapsed"] for a in attempts), 4)
        result["attempts"] = attempts
    if "subtests" in attempts[0]:
        result["subtests"] = {name: summarize([a["subtests"][name] for a in attempts])
                              for name in attempts[0]["subtests"]}
    return result


def write_json(path, report):
    path.parent.mkdir(exist_ok=True, parents=True)
    output = NamedTemporaryFile("w", dir=path.parent, delete=False)
    tmp = Path(output.name)
    try:
        with output:
            json.dump(report, output, indent=2, ensure_ascii=False)
            output.write("\n")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def validate_outcome(row, *, child=False):
    valid = set(MEASURED + (("unreached",) if child else INFRA))
    status = row["status"]
    counts = row.get("counts", {status: 1})
    if not counts or not counts.keys() <= valid or any(type(n) is not int or n < 1 for n in counts.values()):
        raise ValueError("unknown result or invalid attempt count")
    expected = next((s for s in INFRA if s in counts), None)
    if expected is None:
        expected = next(iter(counts)) if len(counts) == 1 else "unstable"
    if status != expected:
        raise ValueError("inconsistent attempt outcomes")
    return sum(counts.values())


def check_report(report):
    if report["upstream"] != UPSTREAM or report["inventory_sha256"] != inventory_hash():
        raise ValueError("different upstream test inventory")
    if report["subtests_sha256"] != subtest_hash():
        raise ValueError("different named subtest inventory")
    tests = report["tests"]
    if not tests or not tests.keys() <= inventory().keys():
        raise ValueError("unknown or empty test selection")
    names = subtests(report["stress"])
    nested = Counter()
    for key, row in tests.items():
        count = validate_outcome(row)
        children = row.get("subtests", {})
        if row["status"] != "missing" and children.keys() != set(names.get(key, ())):
            raise ValueError(f"missing or unknown named subtest in {key}")
        for name, child in children.items():
            if validate_outcome(child, child=True) != count:
                raise ValueError(f"inconsistent attempt count for {key}/{name}")
            nested[child["status"]] += 1
            if row["status"] == "pass" and child["status"] != "pass":
                raise ValueError(f"non-passing subtest for passing parent {key}/{name}")
        if row["status"] == "pass" and limited(row):
            raise ValueError(f"partial port counted as passing for {key}")
    if nested != report["nested"] or Counter(row["status"] for row in tests.values()) != report["counts"]:
        raise ValueError("inconsistent result totals")


def load_report(path):
    try:
        report = json.loads(path.read_text())
        check_report(report)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"invalid Blood results in {path}: {exc}") from exc
    return report


def limited(row):
    return bool(row.get("limited", row.get("port", {}).get("partial")))


def regression(last, row):
    """Permit improvements and previously observed outcomes, never infrastructure errors."""
    now = row["status"]
    if not last:
        return "no baseline", now
    before = last["status"]
    if now in INFRA or now == "unreached":
        return before, now
    if limited(row) and not limited(last):
        return before, "coverage reduced"
    actual = set(row.get("counts", {now: 1}))
    allowed = set(last.get("counts", {before: 1})) | {"pass"}
    if "fail" in allowed:
        allowed.add("partial")
    if not actual <= allowed or "unreached" in actual:
        return before, now
    return None


def regressions(previous, current):
    """Inspect children even if another assertion already failed in the parent."""
    for key, row in current.items():
        last = previous.get(key)
        if issue := regression(last, row):
            yield key, *issue
        if not last or row["status"] in INFRA:
            continue
        children = last.get("subtests", {})
        for name, child in row.get("subtests", {}).items():
            if issue := regression(children.get(name), child):
                yield f"{key}/{name}", *issue


def row_results(stderr, names):
    """Read explicit evidence from Blood. A parent pass never fabricates row results."""
    observed = {}
    for line in stderr.splitlines():
        if not line.startswith(b"PORT_ROW "):
            continue
        fields = line.decode().split(maxsplit=3)
        if len(fields) < 3:
            raise ValueError(f"truncated subtest result {line[:100]!r}")
        index = int(fields[1])
        outcome = fields[2]
        if index < 0 or index >= len(names) or names[index] in observed or outcome not in MEASURED:
            raise ValueError(f"unexpected subtest result {line[:100]!r}")
        detail = json.loads(fields[3]) if len(fields) == 4 else ""
        if not isinstance(detail, str):
            raise ValueError(f"expected a text diagnostic in {line[:100]!r}")
        observed[names[index]] = dict(status=outcome, detail=detail)
    return {name: observed.get(name, dict(status="unreached", detail="")) for name in names}


def interpret(key, proc, limited, names):
    """Reconcile a Blood process exit, its terminal marker and explicit child results."""
    rows = row_results(proc.stderr, names)
    status, details = "error", ""
    # ASan and UBSan can exit with code 1 even if the test already
    # printed a failure marker. Surface the memory error separately.
    for marker in (b"ERROR: AddressSanitizer:", b"ERROR: LeakSanitizer:",
                   b"SUMMARY: UndefinedBehaviorSanitizer:", b": runtime error: "):
        if marker in proc.stderr:
            offset = proc.stderr.find(marker)
            start = proc.stderr.rfind(b"\n", 0, offset) + 1
            return "error", proc.stderr[start:start + 3000].decode(errors="replace"), rows
    if proc.returncode == 0 and proc.stdout.splitlines()[-1:] == [f"PORT_OK {key}".encode()]:
        counts = Counter(r["status"] for r in rows.values())
        if counts["unreached"]:
            details = f"missing results for {counts['unreached']} named subtests"
        elif counts["fail"]:
            status, details = "fail", "one or more named subtests failed"
        elif limited or counts["partial"] or counts["skip"]:
            status = "partial"
        else:
            status = "pass"
    elif proc.returncode == 77 and b"PORT_SKIP " in proc.stderr:
        status = "skip"
        details = proc.stderr.decode(errors="replace").strip().split("PORT_SKIP ")[-1]
    elif proc.returncode == 1 and b"PORT_ERROR " in proc.stderr:
        status = "fail"
        details = proc.stderr.decode(errors="replace").strip().split("PORT_ERROR ")[-1]
    else:
        details = f"exit {proc.returncode} " + (proc.stderr or proc.stdout).decode(errors="replace")[-1000:]
    return status, details, rows


"""Validate benchmark samples and regenerate the comparison tables."""
import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from math import isclose, isfinite
from pathlib import Path
from statistics import median

import evidence
from compare import COMPARISONS
from explorer import render_html
from run import check_outputs
from suite import OFFICIAL_COMPARISON, order, workloads
from variants import CONFIGS, PAIRS

HERE = Path(__file__).resolve().parent
PROFILES = {"suite": "TCP with memory streams", "secure": "TLS with file streams"}
WIDTH = 0.05


@dataclass(frozen=True, order=True)
class Case:
    mode: str
    size: int
    batch: int

    def cells(self):
        return (f"`{self.mode}`", f"{self.size:,}", self.batch)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def expected(quick=False):
    return {Case(mode, size, batch): count
            for mode, size, batch, count in workloads(argparse.Namespace(quick=quick))}


def check_measurement(row, label):
    check(row["count"] > 0 and row["elapsed_ns"] > 0 and
          isclose(row["msg_s"], row["count"] * 1e9 / row["elapsed_ns"]),
          "inconsistent throughput " + label)
    cpu = (row["user_s"] + row["system_s"]) * 1e9 / row["count"]
    check(isfinite(cpu) and cpu > 0 and isclose(cpu, row["cpu_ns_per_msg"]) and row["rss_kib"] > 0,
          "inconsistent resource measurement " + label)
    if row["batch"] == 1 or row.get("mode") == "parallel":
        check(0 < row["p50_us"] <= row["p99_us"] and isfinite(row["p99_us"]), "bad latency " + label)


def checked_rows(document, clients, cases):
    """Reject truncated runs, mixed payloads, biased slot order and invalid timings."""
    grouped = defaultdict(lambda: defaultdict(dict))
    runs = document["runs"]
    check(runs > 0, "invalid run count")
    check(set(clients) == document["binaries_sha256"].keys(), "inconsistent client set")
    for row in document["results"]:
        name, run = row["program"], row["run"]
        case = Case(row["mode"], row["size"], row["batch"])
        label = f"{name} {case}, run {run}"
        check(name in clients and 1 <= run <= runs, "unexpected trial " + label)
        check(case in cases and row["count"] == cases[case], "unexpected workload " + label)
        check(row["slot"] == order(clients, run - 1).index(name) + 1, "unexpected order " + label)
        check(run not in grouped[case][name], "duplicate " + label)
        check_measurement(row, label)
        grouped[case][name][run] = row
    check(grouped.keys() == cases.keys(), f"incomplete case set, missing {cases.keys() - grouped.keys()}")
    for case, trials in grouped.items():
        check(all(len(trials[name]) == runs for name in clients), f"incomplete trial set {case}")
    return grouped


def middle(group, name, metric="msg_s"):
    return median(row[metric] for row in group[name].values())


def fastest(group):
    return max(OFFICIAL_COMPARISON[1:], key=lambda name: middle(group, name))


def ratio(group, other=None):
    return middle(group, "Blood") / middle(group, other or fastest(group))


def change_label(factor):
    change = f"{factor - 1:+.1%}"
    return "0.0%" if change in ("-0.0%", "+0.0%") else change


def paired_ratio(before, after):
    """Compare adjacent trials to limit the effect of changing host conditions."""
    check(before.keys() == after.keys() and before, "unmatched comparison runs")
    return median(after[run]["msg_s"] / row["msg_s"] for run, row in before.items())


def table(lines, columns, rows):
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| --- |" + " ---: |" * (len(columns) - 1))
    for row in rows:
        check(len(row) == len(columns), f"wrong number of columns {row!r}")
        lines.append("| " + " | ".join(map(str, row)) + " |")
    lines.append("")


def summary(lines, profiles):
    rows = []
    for title, groups in profiles.items():
        for other in (*OFFICIAL_COMPARISON[1:], None):
            ratios = [ratio(g, other) for g in groups.values()]
            ahead = sum(r > 1 + WIDTH for r in ratios)
            behind = sum(r < 1 - WIDTH for r in ratios)
            first = sum(r > 1 for r in ratios)
            rows.append([title, other or "Best of the three", first, ahead, len(groups) - ahead - behind, behind])
    lines.extend(["## Throughput across workloads", "",
                  "Each payload and batch or worker count gets one vote. Higher counts every positive "
                  "difference for Blood. The last three columns split the same cases into practical bands. "
                  "The 5% band describes effect size without testing significance. Best of the three uses "
                  "the fastest competing median separately in each row.", ""])
    table(lines, ["Profile", "Compared with", "Higher", ">5% ahead", "Within 5%", ">5% behind"], rows)
    lines.extend(["## Client resource use across workloads", "",
                  "Each column counts cases where Blood's median was strictly lower. "
                  "The last column compares with the lowest of all three competing medians for each case. "
                  "A small difference counts equally with a large one. CPU and RSS cover the full client "
                  "process, including setup and the pull workload's preload.", ""])
    rows = []
    others = OFFICIAL_COMPARISON[1:]
    for title, groups in profiles.items():
        for label, metric in (("CPU per operation", "cpu_ns_per_msg"), ("Peak RSS", "rss_kib")):
            lower = [[middle(group, "Blood", metric) < middle(group, name, metric) for name in others]
                     for group in groups.values()]
            rows.append([title, label, *map(sum, zip(*lower, strict=True)), sum(map(all, lower))])
    table(lines, ["Profile", "Measurement", *others, "All three"], rows)


def profile_tables(lines, title, groups, runs):
    lines.extend([f"## {title}", "", "### Operations per second", "",
                  f"Change is Blood relative to the fastest competing median. Pairs counts the {runs} "
                  "run numbers where Blood beat that same competitor. They ran in separate processes. "
                  "Payload sizes are bytes. Width is workers for parallel RPC and batch size otherwise.", ""])
    rows = []
    for case, group in groups.items():
        other = fastest(group)
        paired = sum(row["msg_s"] > group[other][i]["msg_s"] for i, row in group["Blood"].items())
        rates = [f"{middle(group, n):,.0f}" for n in OFFICIAL_COMPARISON]
        rows.append([*case.cells(), *rates, other, change_label(ratio(group)), f"{paired}/{runs}"])
    table(lines, ["Workload", "Bytes", "Width", *OFFICIAL_COMPARISON, "Best other", "Change", "Pairs"], rows)
    lines.extend(["### Client cost", "", "Each cell gives CPU nanoseconds per operation / peak RSS in MiB. "
                  "Both cover the whole client process. See the setup and preload caveats in the "
                  "[methodology](benchmarks.md).", ""])
    rows = []
    for case, group in groups.items():
        values = [f"{middle(group, n, 'cpu_ns_per_msg'):,.0f} / {middle(group, n, 'rss_kib') / 1024:.1f}"
                  for n in OFFICIAL_COMPARISON]
        rows.append([*case.cells(), *values])
    table(lines, ["Workload", "Bytes", "Width", *OFFICIAL_COMPARISON], rows)
    lines.extend(["### Latency in microseconds", "", "Each cell gives p50 / p99. "
                  "Both are medians of per-process percentiles. No individual latency is inferred from a batch.", ""])
    rows = []
    for case, group in groups.items():
        if case.batch != 1 and case.mode != "parallel":
            continue
        values = [f"{middle(group, n, 'p50_us'):,.2f} / {middle(group, n, 'p99_us'):,.2f}"
                  for n in OFFICIAL_COMPARISON]
        rows.append([*case.cells(), *values])
    table(lines, ["Workload", "Bytes", "Width", *OFFICIAL_COMPARISON], rows)


def cross_cases():
    return {k: count for k, count in expected().items()
            if k.size in (128, 224731) and k.mode not in ("core", "rpc", "parallel")}


def cross_tables(lines, data, base, file_tls):
    lines.extend(["## Separating TLS from file storage", "",
                  "Selected cases run on all four combinations. Cells show operations per second. "
                  "Rows share the same client binary. Runs in different columns took place at different times.", ""])
    rows = []
    for case in cross_cases():
        for name in OFFICIAL_COMPARISON:
            rates = [f"{middle(group[case], name):,.0f}" for group in
                     (base, data["tcp-file"], data["tls-memory"], file_tls)]
            rows.append([*case.cells(), name, *rates])
    table(lines, ["Workload", "Bytes", "Width", "Client", "TCP memory", "TCP file", "TLS memory", "TLS file"], rows)


def replicated_tables(lines, doc):
    from replicated import CASES

    check(doc["nodes"] == doc["replicas"] == 3, "expected three replicas")
    cases = {Case("pub", size, batch): count for size, batch, count in CASES}
    rows = checked_rows(doc, OFFICIAL_COMPARISON, cases)
    lines.extend(["## Replicated JetStream publishing", "",
                  f"Three local servers share the server CPU set. Each of the {doc['runs']} runs per client "
                  "uses a fresh file stream with three replicas. The connection rotates across servers. "
                  "Leader and follower refer to the entry server's role at final inspection. Rates in the "
                  "last two columns include sample counts in parentheses. The broker selects placement, "
                  "so compare results within a route and treat small groups cautiously.", ""])
    results = []
    for case, group in rows.items():
        for name in OFFICIAL_COMPARISON:
            by_role = {True: [], False: []}
            for run, row in group[name].items():
                check(row["entry_node"] == f"node{(run - 1) % 3}", "incorrect cluster entry point")
                check(row["leader"] in ("node0", "node1", "node2"), "unknown stream leader")
                by_role[row["entry_node"] == row["leader"]].append(row["msg_s"])
            rates = [f"{median(v):,.0f} ({len(v)})" if v else "—" for v in by_role.values()]
            latency = f"{middle(group, name, 'p99_us'):,.1f}" if case.batch == 1 else "—"
            results.append([f"{case.size:,}", case.batch, name, f"{middle(group, name):,.0f}",
                            latency, f"{middle(group, name, 'cpu_ns_per_msg'):,.0f}", *rates])
    table(lines, ["Bytes", "Batch", "Client", "All ops/s", "p99 µs", "CPU ns/op",
                  "Via leader", "Via follower"], results)
    return rows


def variant_tables(lines, reports, digest):
    lines.extend(["## Blood API choices", "",
                  "Read each pair or group on its own terms. Fast batch commits have different protocol "
                  "semantics from per-message acknowledgments. These comparisons use TCP and memory streams.", ""])
    for name, pairs in PAIRS.items():
        doc = reports[name]
        check(doc["binary_sha256"] == digest, f"unmatched binary for {name}")
        sequence = [(mode, size, batch, count, run + 1)
                    for size, batch, count in CONFIGS[name] for modes in pairs
                    for run in range(doc["runs"]) for mode in order(modes, run)]
        check(doc["runs"] > 0 and len(doc["results"]) == len(sequence), f"partial variant {name}")
        grouped = defaultdict(dict)
        for row, expected_row in zip(doc["results"], sequence, strict=True):
            key = (row["mode"], row["size"], row["batch"], row["count"])
            check((*key, row["run"]) == expected_row, f"incorrect order in {name}")
            check_measurement(row, name)
            check(row["run"] not in grouped[key], f"duplicate variant {key}")
            grouped[key][row["run"]] = row
        rows = []
        for size, batch, count in CONFIGS[name]:
            for modes in pairs:
                baseline = None
                for mode in modes:
                    samples = grouped.pop((mode, size, batch, count))
                    check(set(samples) == set(range(1, doc["runs"] + 1)), f"partial variant {mode}")
                    rate, cpu, rss = [median(s[column] for s in samples.values()) for column in
                                      ("msg_s", "cpu_ns_per_msg", "rss_kib")]
                    change = change_label(rate / baseline) if baseline else "baseline"
                    if baseline is None:
                        baseline = rate
                    rows.append([f"`{mode}`", f"{size:,}", batch, f"{rate:,.0f}", change,
                                 f"{cpu:,.0f}", f"{rss / 1024:.1f}"])
        check(not grouped, f"unknown variant {name}")
        lines.extend([f"### {name.title()}", "", doc["notes"], ""])
        table(lines, ["Mode", "Bytes", "Width", "Ops/s", "Change", "CPU ns/op", "Peak MiB"], rows)


def checked_memory(doc, row):
    count, rounds, samples = doc["count"], doc["rounds"], row["samples"]
    check(rounds > 0 and len(samples) == rounds + 1, "incomplete memory trial")
    for i, s in enumerate(samples):
        check(s["round"] == i and s["messages"] == (i + 1) * count + i, f"incorrect delivery count for {row['mode']}")
        check(s["bytes"] == i * doc["size"] + (i + 1) * count * 128, "unmatched byte count")
        check(0 < s["rss_kib"] <= s["peak_kib"] and s["buffers"] > 0, "invalid memory measurement")
    return samples


def soak_table(lines, doc, extended):
    count, rounds = doc["count"], doc["rounds"]
    n = max(1, rounds // 4)
    lines.extend(["## Resident memory after bursts", "",
                  f"One process and connection per row, {rounds} rounds. Each round sends one "
                  f"{doc['size']:,}-byte message and {count} messages of 128 bytes. "
                  f"After verifying the deliveries, the client pauses to sample RSS. First and last are "
                  f"medians of {n} checkpoints at each end, excluding startup. Peak includes payload "
                  "generation and temporary buffers. Scratch is the final retained client buffer capacity.", ""])
    rows = []
    labels = set()
    for row in doc["results"]:
        mode, transport = row["mode"], row["transport"]
        samples = checked_memory(doc, row)
        labels.add((mode, transport))
        first, last = (median(s["rss_kib"] for s in part) for part in (samples[1:n + 1], samples[-n:]))
        rows.append([mode, transport, f"{first:,.0f}", f"{last:,.0f}", f"{last - first:+,.0f}",
                     f"{samples[-1]['peak_kib']:,}", f"{samples[-1]['buffers'] / 1024:,.1f}"])
    expected_labels = {(mode, transport) for mode in ("direct", "shared")
                       for transport in ("tcp", "tls", "ws", "wss", "ws-deflate")}
    check(len(rows) == len(labels) and labels == expected_labels, "incomplete memory profiles")
    table(lines, ["Driver", "Transport", "First KiB", "Last KiB", "Change KiB", "Peak KiB", "Scratch KiB"], rows)
    check(all(doc[k] == extended[k] for k in ("binary_sha256", "size", "count")), "inconsistent extended trial")
    memory_quarters(lines, extended, 1024, "Extended compressed WebSocket run")


def memory_quarters(lines, extended, rounds, title):
    row, = extended["results"]
    check(row["mode"] == "shared" and row["transport"] == "ws-deflate", "wrong extended transport")
    trace = checked_memory(extended, row)[1:]
    check(len(trace) == rounds, f"expected {rounds} extended rounds")
    width = rounds // 4
    lines.extend([f"### {title}", "",
                  f"A fresh shared connection repeats the same bursts for {rounds:,} rounds. Each quarter contains "
                  f"{width:,} checkpoints after warmup. RSS includes allocator and runtime overhead. The client "
                  "reports its own retained wire buffer capacity separately.", ""])
    quarters = []
    for start in range(0, len(trace), width):
        samples = trace[start:start + width]
        rss = [s["rss_kib"] for s in samples]
        quarters.append([f"{start + 1}–{start + width}", f"{min(rss):,}", f"{median(rss):,.0f}", f"{max(rss):,}",
                         f"{max(s['buffers'] for s in samples) / 1024:,.1f}"])
    table(lines, ["Rounds", "Minimum KiB", "Median KiB", "Maximum KiB", "Max scratch KiB"], quarters)


def control_tables(lines, controls, threaded, baseline, names):
    lines.extend(["## Additional controls", "",
                  "### Core protocol loop", "",
                  "Operations per second. Rust-wire is a minimal blocking protocol loop without general "
                  "client features. Rust uses async-nats. Blood-reuse uses a caller-owned receive buffer.", ""])
    rows = [[f"{key.size:,}", key.batch, *[f"{middle(group, n):,.0f}" for n in names]]
            for key, group in controls.items()]
    table(lines, ["Bytes", "Batch", *names], rows)
    lines.extend(["### Async Rust scheduler", "",
                  "The main suite uses current-thread Tokio. This additional pass uses four Tokio workers "
                  "under the same CPU affinity. Trial counts differ, and the two sets ran separately. "
                  "Cells give operations per second / CPU nanoseconds per operation.", ""])
    rows = []
    for case, group in threaded.items():
        values = [f"{middle(g, name):,.0f} / {middle(g, name, 'cpu_ns_per_msg'):,.0f}"
                  for g, name in ((baseline[case], "Blood"), (baseline[case], "Rust"), (group, "Rust"))]
        rows.append([*case.cells(), *values])
    table(lines, ["Workload", "Bytes", "Width", "Blood", "Rust current thread", "Rust 4 workers"], rows)


def historical(lines, doc, title, description, after_sha, mode):
    before, after = doc["binaries_sha256"]
    check(doc["binaries_sha256"][after] == after_sha, "unmatched comparison binary")
    check(doc.get("mode", mode) == mode, "unexpected historical benchmark")
    sequence = [(name, count, size, batch, i + 1) for count, size, batch in COMPARISONS[mode]
                for i in range(doc["runs"]) for name in ((after, before) if i % 2 else (before, after))]
    check(doc["runs"] > 0 and len(doc["results"]) == len(sequence), "incomplete historical benchmark")
    cases = defaultdict(lambda: defaultdict(dict))
    for row, expected_row in zip(doc["results"], sequence, strict=True):
        case = row["size"], row["batch"]
        check((row["program"], row["count"], *case, row["run"]) == expected_row, "wrong historical trial order")
        check_measurement(row, title)
        trials = cases[case][row["program"]]
        check(row["run"] not in trials, "duplicate historical run")
        trials[row["run"]] = row
    lines.extend([f"### {title}", "", description, ""])
    rows = []
    for (size, batch), group in cases.items():
        check(all(set(group[name]) == set(range(1, doc["runs"] + 1)) for name in (before, after)),
              "missing historical measurement")
        left, right = (middle(group, name) for name in (before, after))
        values = [f"{middle(group, name, 'cpu_ns_per_msg'):,.0f} / {middle(group, name, 'rss_kib') / 1024:.1f}"
                  for name in (before, after)]
        paired = paired_ratio(group[before], group[after])
        rows.append([f"{size:,}", batch, f"{left:,.0f}", f"{right:,.0f}", change_label(right / left),
                     change_label(paired), *values])
    table(lines, ["Bytes", "Batch", "Before ops/s", "After ops/s", "Change", "Paired change",
                  "Before ns / MiB", "After ns / MiB"], rows)


def load(folder, name):
    return json.loads((folder / (name + ".json")).read_text())


def render(folder, output):
    from os.path import relpath

    from matrix import CONTROL, OPTIONAL
    from matrix import PROFILES as INPUTS

    extras = [name for name in OPTIONAL if evidence.result_path(folder, name).is_file()]
    record = evidence.verify(folder, [*INPUTS, *extras])
    reports = {name: load(folder, name) for name in INPUTS}
    suite = reports["suite"]
    runs = suite["runs"]
    check(runs % 4 == 0 and suite["tokio_workers"] == 0, "use balanced full repetitions")
    digest = suite["binaries_sha256"]["Blood"]
    if record:
        for name, actual in suite["binaries_sha256"].items():
            check(record["binaries_sha256"][name] == actual, f"unmatched input binary for {name}")
        for key in ("client_cpus", "server_cpus", "cpu"):
            check(record[key] == suite[key], f"recorded {key} does not match suite")
        for name in ("soak", "deflate-long", "deflate-endurance"):
            if name == "deflate-endurance" and name not in extras:
                continue
            memory = reports[name] if name in reports else load(folder, name)
            check(record["binaries_sha256"]["verify"] == memory["binary_sha256"], f"unmatched verifier for {name}")
    for name, doc in reports.items():
        if name in ("soak", "deflate-long"):
            continue
        for key in ("client_cpus", "server_cpus"):
            check(doc[key] == suite[key], f"{key} differs for {name}")
        if "binaries_sha256" not in doc:
            continue
        for key in ("versions", "cpu", "platform"):
            check(doc[key] == suite[key], f"{key} differs for {name}")
        check(not doc["quick"], f"short trials in {name}")
        for client, sha in doc["binaries_sha256"].items():
            if client == "Rust-wire":
                continue
            official = "Blood" if client == "Blood-reuse" else client
            check(sha == suite["binaries_sha256"][official], f"binary differs for {client} in {name}")
        check(doc["transport"] == ("tls" if name in ("secure", "tls-memory") else "tcp"),
              f"incorrect transport for {name}")
        check(doc["storage"] == ("file" if name in ("secure", "tcp-file", "replicated") else "memory"),
              f"incorrect storage for {name}")
        check(doc["tokio_workers"] == (4 if name == "tokio4" else 0), f"wrong runtime in {name}")
    check(reports["secure"]["runs"] == runs, "unequal main profile trial counts")
    cases = expected()
    groups = {key: checked_rows(reports[key], OFFICIAL_COMPARISON, cases) for key in PROFILES}
    cross = {key: checked_rows(reports[key], OFFICIAL_COMPARISON, cross_cases())
             for key in ("tcp-file", "tls-memory")}
    controls = checked_rows(reports["control"], CONTROL, {k: v for k, v in cases.items() if k.mode == "core"})
    threaded = checked_rows(reports["tokio4"], ("Rust",),
                            {k: v for k, v in cases.items() if k.mode in ("core", "rpc", "parallel")})
    method = Path(relpath(HERE.parent / "docs/benchmarks.md", output.parent)).as_posix()
    cpus = ", ".join(str(n) for n in suite["client_cpus"] or ()) or "unrestricted"
    server = ", ".join(str(n) for n in suite["server_cpus"] or ()) or "unrestricted"
    lines = ["# Client measurements", "",
             f"Generated by `bench/report.py`. Each main entry is a median of {runs} trials. "
             f"The two main profiles span {len(cases)} cases per client, "
             f"{2 * len(cases) * runs * len(OFFICIAL_COMPARISON):,} separate client processes in total. "
             f"Use the [interactive comparison]({output.with_suffix('.html').name}) to see trial ranges. "
             f"See [workloads and limitations](benchmarks.md) before interpreting these results.", "",
             f"Host — {suite['cpu']}, {suite['platform']}. Client CPUs — {cpus}. "
             f"Server CPUs — {server}. File store — {reports['secure']['storage_filesystem']}. "
             f"First main trial — {suite['utc'][:19]} UTC.", "",
             "[Resource use](#client-resource-use-across-workloads) · [TCP](#tcp-with-memory-streams) · [TLS](#tls-with-file-streams) · "
             "[Transport and storage](#separating-tls-from-file-storage) · [Replication](#replicated-jetstream-publishing) · "
             "[Controls](#additional-controls) · "
             "[Blood APIs](#blood-api-choices) · [Memory](#resident-memory-after-bursts) · [Data](#raw-data)", ""]
    if record:
        path = Path(relpath(folder / evidence.RECORD, output.parent)).as_posix()
        source = record["source"]
        revision = "Source archive"
        if source:
            revision = f"Commit `{source['commit']}`" + (" with local edits" if source["dirty"] else "")
        lines.extend([f"{revision}. [Build settings, binary and result hashes]({path}).", ""])
    summary(lines, {PROFILES[k]: g for k, g in groups.items()})
    for key, title in PROFILES.items():
        profile_tables(lines, title, groups[key], runs)
    cross_tables(lines, cross, groups["suite"], groups["secure"])
    replicated = replicated_tables(lines, reports["replicated"])
    control_tables(lines, controls, threaded, groups["suite"], CONTROL)
    variant_tables(lines, reports, digest)
    soak_table(lines, reports["soak"], reports["deflate-long"])
    if (folder / "deflate-endurance.json").is_file():
        extra = reports["deflate-endurance"] = load(folder, "deflate-endurance")
        check(all(extra[key] == reports["soak"][key] for key in ("size", "count")), "changed burst sizes")
        memory_quarters(lines, extra, 4096, "Compressed WebSocket endurance")
        if extra["binary_sha256"] != reports["soak"]["binary_sha256"]:
            lines.extend(["The verification program was rebuilt between these trials. The executable "
                          "hashes are in the raw data. Compare quarters within the same process.", ""])
    archive = {
        "before-after": ("Core client comparison",
                         "Both builds run the same publish and subscribe workload on loopback."),
        "single-upload": ("One-chunk upload",
                          "Object sizes span the 128 KiB chunk boundary. The 224,731-byte transfer uses two chunks."),
    }
    history = [name for name in archive if (folder / (name + ".json")).exists()]
    if history:
        lines.extend(["## Archived builds", "",
                      "These local comparisons require their historical binaries. CPU is in ns/op, "
                      "and peak RSS is in MiB. Runs alternate the order of the two builds. "
                      "Change compares the two medians. Paired change is the median of the percentage "
                      "changes within each pair of adjacent trials. A large difference between these "
                      "estimates warrants checking the individual samples.", ""])
        for name in history:
            reports[name] = load(folder, name)
            for key in ("client_cpus", "server_cpus"):
                check(reports[name][key] == suite[key], f"{key} differs for {name}")
            if record:
                check(record["archives_sha256"].get(name) == reports[name]["binaries_sha256"]["before"],
                      f"unmatched archived binary for {name}")
            historical(lines, reports[name], *archive[name], digest,
                       "core" if name == "before-after" else "obj-put")
    lines.extend(["## Raw data", ""])
    for name, doc in reports.items():
        path = Path(relpath(folder / (name + ".json"), output.parent)).as_posix()
        amount = f"{doc['rounds']} rounds per profile" if "rounds" in doc else f"{len(doc['results']):,} trials"
        lines.append(f"- [{name}]({path}) — {amount}, started {doc['utc'][:19]} UTC")
    markdown = ("\n".join(lines) + "\n").replace("](benchmarks.md)", f"]({method})")
    return markdown, render_html(groups, cross, replicated)


def report_args(description, folder, filename, target):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--input", type=Path, default=folder, help=f"completed matrix (default {folder})")
    parser.add_argument("--output", type=Path, help=f"Markdown path (default {filename} in the input directory)")
    parser.add_argument("--check", action="store_true", help="verify both generated files without writing")
    args = parser.parse_args()
    if args.output is None:
        args.output = args.input / filename
    if args.output.suffix.lower() != ".md":
        parser.error("--output needs a Markdown path ending in .md")
    if not args.check:
        check_outputs(parser, args.output, args.output.with_suffix(".html"))
    if not args.input.is_dir():
        parser.error(f"no matrix at {args.input}. Run make {target} or pass --input DIR")
    return args


def main():
    args = report_args(__doc__, HERE / "bin/matrix", "results.md", "matrix")
    markdown, html = render(args.input, args.output)
    outputs = {args.output: markdown, args.output.with_suffix(".html"): html}
    if args.check:
        for path, content in outputs.items():
            if not path.is_file() or path.read_text() != content:
                raise SystemExit(f"Missing or outdated {path}. Run make report with the same paths.")
        print("Benchmark samples, tables and interactive comparison agree.")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        for path, content in outputs.items():
            path.write_text(content)
            print(f"Wrote {path}")


if __name__ == "__main__":
    main()

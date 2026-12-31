"""Validate all paired async-nats trials and generate the offline report."""
import argparse
import json
import re
import tomllib
from dataclasses import dataclass
from datetime import datetime
from os.path import relpath
from pathlib import Path
from statistics import median

import allocations
import rust_compare
from evidence import digest
from report import check, middle, report_args, table
from run import HERE
from rust_matrix import PROFILES
from rust_repeat import BAND, PRIMARY, chosen, signals
from suite import order

TEMPLATE = Path(__file__).with_name("rust_explorer.html.in")
DOCS = HERE.parent / "docs"
METRICS = ("msg_s", "cpu_ns_per_msg", "rss_kib", "p50_us", "p99_us")
FAMILIES = {
    "Core loopback": ("core", "varying", "immutable", "topics", "headers", "fanout"),
    "One-way transfers": ("publisher", "subscriber"),
    "Direct requests": ("rpc", "pipeline"),
    "Shared requests": ("parallel",),
    "JetStream": ("pub", "pull", "round"),
    "Key/value and objects": ("kv-put", "kv-cas", "kv-get", "obj-put", "obj-get"),
}


@dataclass
class Experiment:
    groups: dict
    inputs: dict
    sha256: str
    started: str
    finished: str
    resumes: int

    @property
    def samples(self):
        return len(self.groups) * self.inputs["runs"] * len(self.inputs["programs"])


def checked_experiment(name, raw, sha256, original=None, *, sustained=False):
    profile = PROFILES[name]
    groups = rust_compare.validate(raw)
    config = raw["inputs"]
    expected = profile.settings()
    if sustained:
        expected["group"] = "sustained"
    if original:
        expected["runs"] *= 2
        check(config == dict(original.inputs, runs=expected["runs"]), f"{name} repeat inputs changed")
        check(datetime.fromisoformat(raw["utc"]) >= datetime.fromisoformat(original.finished),
              f"{name} repeat preceded primary measurement")
    for key in ("runs", "quick", "group", "rust_profile", "tokio_workers", "blood_threads", "storage"):
        check(config[key] == expected[key], f"{name} unexpected {key}")
    check(config["transport"] == ("tls" if profile.tls else "tcp"), f"{name} unexpected transport")
    clients = ["Blood", "Rust", "Before"] if profile.primary else ["Blood", "Rust"]
    check(config["programs"] == clients, f"{name} unexpected clients")
    cases = chosen(profile, original.groups) if original else rust_compare.choose(argparse.Namespace(**expected))
    check(raw["cases"] == [list(case) for case in cases], f"{name} workloads changed")
    check(config["client_cpus"] and config["server_cpus"], f"{name} CPU assignment missing")
    check(set(config["client_cpus"] + config["server_cpus"]) <= set(config["affinity"]),
          f"{name} CPU sets exceed process affinity")
    source = config["source"]
    check(source and not source["dirty"] and re.fullmatch("[a-f0-9]{40}", source["commit"]),
          f"{name} requires a clean, identified checkout")
    for hashes in (config["files_sha256"], config["binaries_sha256"]):
        check(hashes and all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes.values()), f"{name} invalid digest")
    check("async-rust/Cargo.lock" in config["files_sha256"], f"{name} missing lockfile")
    started = datetime.fromisoformat(raw["utc"])
    finished = datetime.fromisoformat(raw["finished"])
    check(started < finished, f"{name} invalid times")
    previous = 0
    for resume in raw.get("resumes", []):
        time = datetime.fromisoformat(resume["utc"])
        count = resume["completed_cases"]
        check(started <= time <= finished and previous <= count <= len(groups), f"{name} inconsistent checkpoint")
        started, previous = time, count
    # Validation in rust_compare checks all runs and slots. Preserve their
    # physical order and the distinction between zero and measured latency.
    width = len(clients) * config["runs"]
    for index, row in enumerate(raw["results"]):
        case, offset = divmod(index, width)
        mode, size, batch, _ = raw["cases"][case]
        check((row["mode"], row["size"], row["batch"]) == (mode, size, batch) and
              (row["run"] - 1, row["slot"] - 1) == divmod(offset, len(clients)), f"{name} trials reordered")
        if batch != 1 and mode != "parallel":
            check(row["p50_us"] == row["p99_us"] == 0, f"{name} unexpected group latency")
    return Experiment(groups, config, sha256, raw["utc"], raw["finished"], len(raw.get("resumes", [])))


def check_consistency(experiments):
    check(experiments.keys() == PROFILES.keys(), "incomplete profile set")
    reference = experiments["tcp"].inputs
    hashes = {}
    for name, run in experiments.items():
        for key in ("source", "platform", "cpu", "affinity", "client_cpus", "server_cpus", "files_sha256", "versions"):
            check(run.inputs[key] == reference[key], f"{name} inconsistent {key}")
        if run.inputs["storage"] == "file":
            fs = run.inputs["storage_filesystem"]
            check(fs and fs == experiments["tls"].inputs["storage_filesystem"], f"{name} file store changed")
        for program, sha in run.inputs["binaries_sha256"].items():
            key = run.inputs["rust_profile"] if program == "Rust" else program
            check(hashes.setdefault(key, sha) == sha, f"{name} changed executable for {key}")
    check(hashes["Blood"] != hashes["Before"], "identical Blood builds")
    check(hashes["stock"] != hashes["full-lto"], "identical Rust builds")


def load_experiments(folder):
    experiments = {}
    for name in PROFILES:
        path = folder / f"{name}.json"
        experiments[name] = checked_experiment(name, json.loads(path.read_text()), digest(path))
    check_consistency(experiments)
    return experiments


def relative(group, other="Rust", metric="msg_s"):
    return middle(group, "Blood", metric) / middle(group, other, metric) - 1


def faster_pairs(group, other):
    return sum(row["msg_s"] > group[other][n]["msg_s"] for n, row in group["Blood"].items())


def band_counts(groups, other="Rust", metric="msg_s"):
    ratios = [middle(g, "Blood", metric) / middle(g, other, metric) for g in groups]
    above = sum(value > 1 + BAND for value in ratios)
    below = sum(value < 1 - BAND for value in ratios)
    return above, len(ratios) - above - below, below


def span(group, client, metric):
    values = [r[metric] for r in group[client].values()]
    # Classify on unrounded medians in both the report and the explorer.
    return [round(min(values), 4), median(values), round(max(values), 4)]


def observation(row):
    # Retain the integer precision reported by the client and wait4.
    return [row["slot"], row["elapsed_ns"], round(row["user_s"] * 1e6) + round(row["system_s"] * 1e6),
            row["rss_kib"], round(row["p50_us"] * 1000), round(row["p99_us"] * 1000)]


def explorer_data(experiments):
    profiles = {}
    for key, experiment in experiments.items():
        rows = []
        for case, group in experiment.groups.items():
            row = dict(mode=case.mode, size=case.size, width=case.batch, count=group["Blood"][1]["count"])
            row["spans"] = {name: [span(group, name, m) for m in METRICS] for name in experiment.inputs["programs"]}
            row["wins"] = {name: faster_pairs(group, name) for name in group if name != "Blood"}
            row["trials"] = {name: [observation(runs[n]) for n in sorted(runs)] for name, runs in group.items()}
            rows.append(row)
        profiles[key] = dict(rows=rows, runs=experiment.inputs["runs"])
    return dict(profiles=profiles, families=FAMILIES)


def render_html(experiments):
    data = json.dumps(dict(explorer_data(experiments), band=BAND), separators=(",", ":"), allow_nan=False)
    template = TEMPLATE.read_text()
    check(template.count("__MEASUREMENTS__") == 1, "missing data placeholder")
    return template.replace("__MEASUREMENTS__", data.replace("<", "\\u003c"))


def lower_count(groups, metric, other):
    rows = [group for group in groups if middle(group, other, metric) > 0]
    lower = sum(middle(group, "Blood", metric) < middle(group, other, metric) for group in rows)
    return f"{lower}/{len(rows)}"


def comparisons(lines, experiments, other):
    rows = []
    for key in (PRIMARY if other == "Before" else experiments):
        run = experiments[key]
        groups = run.groups.values()
        config = run.inputs
        label = "TCP" if config["transport"] == "tcp" else "TLS"
        if other == "Rust":
            flavor = "Full LTO" if config["rust_profile"] == "full-lto" else "Stock"
            workers = "4 workers" if config["tokio_workers"] else "current thread"
            label = f"{label} / {config['storage']} · {flavor}, {workers}"
        rows.append([label, *band_counts(groups, other),
                     *(lower_count(groups, m, other) for m in ("cpu_ns_per_msg", "rss_kib", "p99_us"))])
    table(lines, ["Profile", "Faster", "Within 5%", "Slower", "Less CPU", "Less RSS", "Lower p99"], rows)


def group_tables(lines, experiments):
    for key in PRIMARY:
        groups = experiments[key].groups
        storage = experiments[key].inputs["storage"]
        lines.extend([f"### {key.upper()} with {storage} streams", ""])
        rows = []
        controls = [run for name, run in experiments.items() if name.startswith(key) and not PROFILES[name].cross]
        for family, modes in FAMILIES.items():
            cases = [case for case in groups if case.mode in modes]
            subset = [groups[case] for case in cases]
            counts = [band_counts(run.groups[case] for run in controls) for case in cases]
            all_faster = sum(above == len(controls) for above, _, _ in counts)
            all_slower = sum(below == len(controls) for _, _, below in counts)
            rows.append([family, *band_counts(subset), all_faster, all_slower, *band_counts(subset, "Before")])
        table(lines, ["Workload", "Faster vs Rust", "Within 5%", "Slower", "Ahead in all 4", "Behind in all 4",
                      "Faster vs prior", "Within 5%", "Slower"], rows)


def resource_table(lines, experiments):
    rows = []
    for key in PRIMARY:
        groups = experiments[key].groups.values()
        for other in ("Rust", "Before"):
            changes = []
            for metric in METRICS:
                difference = median(relative(g, other, metric) for g in groups if middle(g, other, metric))
                changes.append(f"{difference:+.1%}")
            label = "Rust" if other == "Rust" else "prior Blood"
            rows.append([f"{key.upper()} vs {label}", *changes])
    table(lines, ["Profile", "Throughput", "CPU per op", "Peak RSS", "p50", "p99"], rows)


def delta(group, other, metric="msg_s"):
    return f"{relative(group, other, metric):+.1%}"


def repeat_table(lines, experiments, folder, output):
    if not any((folder / f"repeat-{name}.json").exists() for name in PRIMARY):
        return
    labels = {"msg_s": "Rate", "cpu_ns_per_msg": "CPU", "rss_kib": "RSS", "p99_us": "p99"}
    rows, sources = [], []
    total = 0
    for name in PRIMARY:
        original = experiments[name]
        path = folder / f"repeat-{name}.json"
        if not chosen(PROFILES[name], original.groups):
            check(not path.exists(), f"unexpected {name} repeat data")
            continue
        repeat = checked_experiment(name, json.loads(path.read_text()), digest(path), original)
        link = Path(relpath(path, output.parent)).as_posix()
        sources.append(f"- [{name.upper()} repeat]({link}) · {repeat.samples:,} trials · SHA-256 `{repeat.sha256}`")
        total += repeat.samples
        for case, group in sorted(repeat.groups.items()):
            initial = original.groups[case]
            for metric in signals(initial):
                first = relative(initial, "Before", metric)
                same = sum((row[metric] > group["Before"][i][metric] if first > 0 else
                            row[metric] < group["Before"][i][metric]) for i, row in group["Blood"].items())
                rows.append([name.upper(), *case.cells(), labels[metric], delta(initial, "Before", metric),
                             delta(group, "Before", metric), f"{same}/{repeat.inputs['runs']}"])
    lines.extend(["## Follow-up measurements", "",
                  f"We ran {total:,} additional client processes to check the differences from the earlier Blood "
                  "library. We repeated every case with an absolute throughput or p99 change above 5%, or an "
                  "increase in CPU or peak RSS above 5%. Selection used unrounded values. We reversed case order "
                  "and doubled the runs to 24 per client. These runs are separate from the main tables and charts.", "",
                  "Both changes use the earlier Blood build in the corresponding experiment as the denominator. "
                  "Pairs counts repeat trials in which the change went in the same direction as the first result. "
                  "A lower p99 or resource cost is better. A higher rate is better.", ""])
    table(lines, ["Transport", "Mode", "Bytes", "Width", "Metric", "Initial", "Repeat", "Pairs"], rows)
    lines.extend([*sources, ""])


def sustained_table(lines, experiments, folder, output):
    if not any((folder / f"sustained-{name}.json").exists() for name in PRIMARY):
        return
    lines.extend(["## Longer trials", "",
                  "These cases use 8 to 48 times as many measured operations with the same warmup, clients, "
                  "peers and broker settings. Longer trials reduce the share of process CPU spent on startup. "
                  "A pull still includes its full preload in the CPU measurement. The parallel cases retain "
                  "one latency sample per request, so longer trials also need more memory for samples.", "",
                  "Each case ran 12 times per client, separately from the main counts and charts. Seconds "
                  "and operations per second are Blood medians. Rate, CPU per operation and p99 are percentage "
                  "differences from each named client in the longer trials.", ""])
    revision = None
    for name in PRIMARY:
        path = folder / f"sustained-{name}.json"
        run = checked_experiment(name, json.loads(path.read_text()), digest(path), sustained=True)
        # The selection code can come from a later revision. All measured
        # executables, settings and other harness files must still match.
        main = experiments[name].inputs
        script = "rust_compare.py"
        identity = (run.inputs["source"], run.inputs["files_sha256"][script])
        if revision is None:
            revision = identity
        check(identity == revision, "sustained profiles used different code")
        files = {**main["files_sha256"], script: identity[1]}
        check(run.inputs == dict(main, source=identity[0], files_sha256=files, group="sustained"),
              f"{name} sustained inputs changed")
        link = Path(relpath(path, output.parent)).as_posix()
        lines.extend([f"### Longer {name.upper()} trials", "",
                      f"[{run.samples:,} trials]({link}) at `{identity[0]['commit']}` · SHA-256 `{run.sha256}`.", ""])
        rows = []
        for case, group in sorted(run.groups.items()):
            duration = middle(group, "Blood", "elapsed_ns") / 1e9
            row = [*case.cells(), f"{group['Blood'][1]['count']:,}", f"{duration:.2f}", f"{middle(group, 'Blood'):,.0f}"]
            for client in ("Rust", "Before"):
                row.extend([delta(group, client), delta(group, client, "cpu_ns_per_msg"),
                            delta(group, client, "p99_us") if middle(group, client, "p99_us") else "–"])
            rows.append(row)
        table(lines, ["Mode", "Bytes", "Width", "Ops", "Seconds", "Blood/s", "Rate vs Rust", "CPU vs Rust",
                      "p99 vs Rust", "Rate vs prior", "CPU vs prior", "p99 vs prior"], rows)


def workload_table(lines, run):
    rows = []
    for case, group in sorted(run.groups.items()):
        pairs = faster_pairs(group, "Rust")
        p99 = delta(group, "Rust", "p99_us") if middle(group, "Rust", "p99_us") else "–"
        rates = [f"{middle(group, client):,.0f}" for client in ("Blood", "Rust", "Before")]
        rows.append([*case.cells(), *rates, delta(group, "Rust"), f"{pairs}/{run.inputs['runs']}",
                     delta(group, "Before"), delta(group, "Rust", "cpu_ns_per_msg"), p99])
    table(lines, ["Mode", "Bytes", "Width", "Blood/s", "Rust/s", "Prior/s", "vs Rust", "Pairs", "vs prior",
                  "CPU vs Rust", "p99 vs Rust"], rows)


def allocation_table(lines, folder, output, reference):
    path = folder / "allocations.json"
    if not path.exists():
        return
    raw = json.loads(path.read_text())
    settings = raw["inputs"]
    check(raw["schema"] == 1 and raw["runs"] == allocations.RUNS and
          (raw["count"], raw["size"], raw["batch"]) == (allocations.COUNT, allocations.SIZE, allocations.WIDTH),
          "unexpected allocation workload")
    check(settings["blood"] == reference["versions"]["blood"] and
          re.fullmatch("[a-f0-9]{64}", settings["script_sha256"]), "unexpected allocation toolchain")
    for key in ("source", "client_cpus", "server_cpus"):
        check(settings[key] == reference[key], f"allocation inputs differ for {key}")
    hashes = reference["binaries_sha256"]
    check(settings["binaries_sha256"] == {k: hashes[k] for k in ("Blood", "Before", "server", "responder")},
          "allocation profiles used different binaries")
    expected = [(m, i+1, slot+1, client) for m in allocations.MODES for i in range(raw["runs"])
                for slot, client in enumerate(order(allocations.CLIENTS, i))]
    actual = [(r["mode"], r["run"], r["slot"], r["program"]) for r in raw["results"]]
    check(expected == actual, "unexpected allocation profile order")
    for sample in raw["results"]:
        check(0 < sample["heap_allocs"] <= sample["heap_bytes"], "bad allocator counters")
    link = Path(relpath(path, output.parent)).as_posix()
    lines.extend(["## Allocations in Blood", "",
                  f"A separate [allocator experiment]({link}) profiled {raw['runs']} processes per build and case. "
                  f"Each did {raw['count']:,} measured operations with {raw['size']}-byte payloads at width "
                  f"{raw['batch']}. Counts include setup, warmup and pull preload. The values below are "
                  "median totals for the entire process. Allocated bytes can be reused or freed. "
                  "The Rust client was outside this experiment.", "",
                  f"Allocator data SHA-256 `{digest(path)}`.", ""])
    rows = []
    for mode in allocations.MODES:
        values = []
        for counter in ("heap_allocs", "heap_bytes"):
            old, new = [median(r[counter] for r in raw["results"] if r["program"] == name and r["mode"] == mode)
                        for name in ("Before", "Blood")]
            values.extend([f"{old:,.0f}", f"{new:,.0f}", f"{new / old - 1:+.1%}"])
        rows.append([f"`{mode}`", *values])
    table(lines, ["Mode", "Prior count", "Blood count", "Change", "Prior bytes", "Blood bytes", "Change"], rows)


def render_markdown(experiments, folder, output):
    config = experiments["tcp"].inputs
    versions = config["versions"]
    crate = tomllib.loads(versions["rust_manifest"])["dependencies"]["async-nats"].lstrip("=")
    reference = config["source"]["commit"]
    amount = sum(run.samples for run in experiments.values())
    cases = experiments["tcp"].groups
    modes = set(case.mode for case in cases)
    check(modes == {mode for family in FAMILIES.values() for mode in family}, "unclassified workload")
    shared = sum(case.mode == "parallel" for case in cases)
    method = Path(relpath(DOCS / "benchmarks.md", output.parent)).as_posix()
    lines = [
        f"# Blood and async-nats {crate}", "",
        f"[Explore the measurements offline]({output.with_suffix('.html').name}) · "
        f"[Workloads and reproduction]({method}#compare-blood-with-async-nats) · [Raw trials](#raw-trials)", "",
        f"We ran {len(cases)} cases across {len(modes)} workloads on a single loopback host. "
        f"The ten profiles used {amount:,} timed client processes. The two main profiles compare Blood, "
        f"the official Rust client and the earlier Blood library in {config['runs']} trials apiece per case. "
        "Both languages used full link-time optimization (LTO). Rust used Tokio’s current-thread runtime.", "",
        "## How often did Blood lead?", "",
        "Faster and slower count cases where Blood’s median throughput differed by more than 5% from the "
        "comparison client. The middle column includes both endpoints. Resource and latency columns count "
        "strictly lower medians, including small differences. Each case has equal weight. "
        "These are descriptive counts. The 5% band is a practical threshold, and trial noise can exceed it.", "",
        "### Compared with Rust", "",
        "The first two rows are the main measurements. Six-run controls vary the Rust build and runtime. "
        "Stock reproduces Cargo’s ordinary release settings. The final two rows change only the stream "
        "storage for the JetStream, KV and Object Store cases.", "",
    ]
    comparisons(lines, experiments, "Rust")
    lines.extend(["### Compared with the earlier Blood library", "",
                  "The clients ran the same benchmark code with the same optimization flags. "
                  "This comparison measures the combined effect of the library changes.", ""])
    comparisons(lines, experiments, "Before")
    sampled = sum(case.batch == 1 or case.mode == "parallel" for case in cases)
    lines.extend(["## Size of the differences", "",
                  "For each case, we divided Blood’s median by the other client’s median and subtracted one. "
                  "Each cell below is the median of those percentage differences. A positive throughput change "
                  "favors Blood. For CPU, memory and latency, a negative change favors Blood. "
                  f"Latency includes the {sampled} cases with per-operation samples. These figures describe this "
                  "particular mix of workloads.", ""])
    resource_table(lines, experiments)
    lines.extend(["## Throughput by workload", "",
                  "The first three columns compare with full-LTO Rust on Tokio’s current thread. "
                  "The next two count cases where the same client led by more than 5% across both Rust builds "
                  "and both runtimes. The last three compare with the prior Blood library. "
                  f"Direct requests include single and pipelined calls. The {shared} shared cases use "
                  "independently scheduled callers on one connection.", ""])
    group_tables(lines, experiments)
    repeat_table(lines, experiments, folder, output)
    sustained_table(lines, experiments, folder, output)
    allocation_table(lines, folder, output, config)
    lines.extend(["## Reading the measurements", "",
                  "- Throughput counts complete logical operations. Fan-out requires four deliveries. "
                  "The publisher and subscriber tests include the other process checking or supplying a group. "
                  "In the varying-size test, bytes gives the largest payload.",
                  "- Width is the number of independent callers for parallel requests and group size elsewhere. "
                  "A pipeline is one producer issuing several requests before collecting the results.",
                  "- Each client starts with a new broker. The order rotates within each case. Pairs counts runs "
                  "where Blood finished at a higher rate than Rust in the same rotation, in separate processes.",
                  "- The clock excludes warmup and pull preload. Client CPU covers user and system time for the "
                  "whole client process, including setup and any preload. Peak RSS is the process high-water mark. "
                  "Both exclude the broker and peer.",
                  "- The p99 column compares median trial p99s. Only single-operation and parallel request loops "
                  "recorded latency. A dash means unmeasured. These closed loops do not simulate a fixed arrival rate.",
                  "- The case mix, tuning and measurements all came from one machine. Broker limits, network distance, "
                  "TLS implementation, CPU placement, payload ownership and scheduling can change the result. "
                  "A lead here does not predict a production deployment.", "",
                  "## Per-case throughput", "",
                  "Rates are medians. Percentage changes use unrounded medians with the named comparison client "
                  "as the denominator. Positive throughput changes and negative CPU or p99 changes favor Blood.", ""])
    for key in PRIMARY:
        lines.extend([f"### {key.upper()} with {experiments[key].inputs['storage']} streams by case", ""])
        workload_table(lines, experiments[key])
    cpus = ", ".join(map(str, config["client_cpus"]))
    server = ", ".join(map(str, config["server_cpus"]))
    lines.extend(["## Raw trials", "",
                  f"Measured revision `{reference}` on {config['cpu']} with {config['platform']}. "
                  f"Client CPUs were {cpus}. The server and Go peer used {server}. "
                  f"File streams used {experiments['tls'].inputs['storage_filesystem']}.", "",
                  f"Toolchain versions were `{versions['blood']}`, `{versions['rustc']}` and `{versions['server']}`. "
                  "Each file also records executable and source digests, the Cargo manifest and the ordered samples.", ""])
    rows = []
    for key, run in experiments.items():
        path = Path(relpath(folder / f"{key}.json", output.parent)).as_posix()
        rows.append([f"[{key}]({path})", run.started[:19].replace("T", " "), run.finished[:19].replace("T", " "),
                     run.resumes, f"{run.samples:,}", f"`{run.sha256}`"])
    table(lines, ["Profile", "Started UTC", "Finished UTC", "Resumes", "Trials", "SHA-256"], rows)
    return "\n".join(lines)


def main():
    args = report_args(__doc__, HERE.parent / "dist/rust-runs", "comparison.md", "rust-matrix")
    runs = load_experiments(args.input)
    outputs = {args.output: render_markdown(runs, args.input, args.output),
               args.output.with_suffix(".html"): render_html(runs)}
    for file, content in outputs.items():
        if args.check:
            if not file.is_file() or file.read_text() != content:
                raise SystemExit(f"Missing or outdated {file}. Run make rust-report with the same paths.")
        else:
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_text(content)
            print(f"Wrote {file}")
    if args.check:
        print(f"Validated {sum(run.samples for run in runs.values()):,} matrix trials and checked the generated tables and charts.")


if __name__ == "__main__":
    main()

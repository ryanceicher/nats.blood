"""Interleave two local Blood builds, measuring child CPU and peak RSS on Linux."""
import argparse
import datetime
import hashlib
import json
import os
import subprocess
from pathlib import Path
from statistics import median

from run import CLIENTS, HERE, SERVER, check_outputs, cpu_list, server

# Counts precede byte sizes and batch widths. The Core prototype predates
# the 1 MiB case and has no JetStream support.
COMPARISONS = {
    "core": [(30000, 128, 1), (750000, 128, 128), (500000, 1024, 128),
             (30000, 16384, 32), (4096, 131072, 4)],
    "obj-put": [(1200, 128, 1), (1600, 16384, 1), (350, 131072, 1), (250, 224731, 1)],
}


def trial(env, program, count, size, batch, mode=None, *, cpus=None, command=None):
    if command is None:
        command = ["bench"] if mode is None else ["jsbench", mode]
    prefix = ["taskset", "--cpu-list", ",".join(map(str, cpus))] if cpus else []
    raw = subprocess.check_output([*prefix, HERE / "bin/measure", program, *command, str(count),
                                   str(size), str(batch)], env=env, timeout=125, text=True)
    fields = raw.split()
    extra = {}
    if env.get("BENCH_REPLICAS") == "3":
        if not fields or fields[0] not in ("node0", "node1", "node2"):
            raise ValueError("missing cluster leader in benchmark output")
        extra["leader"] = fields.pop(0)
    done, ns, p50, p99, rss_kib, user_us, system_us = map(int, fields)
    if done != count or ns <= 0:
        raise ValueError("invalid benchmark output")
    return dict(count=count, size=size, batch=batch, msg_s=count * 1e9 / ns, elapsed_ns=ns,
                p50_us=p50 / 1000, p99_us=p99 / 1000, rss_kib=rss_kib,
                user_s=user_us / 1e6, system_s=system_us / 1e6,
                cpu_ns_per_msg=(user_us + system_us) * 1e3 / count, **extra)


def trial_medians(rows):
    """Summarize a single workload and client, with one value per run."""
    metrics = ("msg_s", "rss_kib", "cpu_ns_per_msg", "p50_us", "p99_us")
    return {key: median(row[key] for row in rows) for key in metrics}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path, nargs="?", default=CLIENTS["Blood"])
    parser.add_argument("--mode", choices=COMPARISONS, default="core")
    parser.add_argument("--runs", type=int, default=6)
    parser.add_argument("--output", type=Path, default=HERE / "bin/results-compare.json")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--client-cpus", type=cpu_list)
    parser.add_argument("--server-cpus", type=cpu_list)
    args = parser.parse_args()
    check_outputs(parser, args.output)
    if args.runs < 1:
        parser.error("runs must be positive")
    if set(args.client_cpus or ()) & set(args.server_cpus or ()):
        parser.error("client and server CPUs must be disjoint")
    binaries = {"before": args.before.resolve(), "after": args.after.resolve()}
    workloads = COMPARISONS[args.mode]
    mode = None if args.mode == "core" else args.mode
    records = []
    report = dict(utc=datetime.datetime.now(datetime.UTC).isoformat(), runs=args.runs, mode=args.mode,
                  binaries={k: v.name for k, v in binaries.items()},
                  binaries_sha256={k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in binaries.items()},
                  server=subprocess.check_output([SERVER, "--version"], text=True).strip(),
                  client_cpus=args.client_cpus, server_cpus=args.server_cpus,
                  allowed_cpus=sorted(os.sched_getaffinity(0)), results=records)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for count, size, batch in workloads:
        if args.quick:
            count //= 5
        for i in range(args.runs):
            for tag in (list(binaries)[::-1] if i % 2 else list(binaries)):
                with server(js=mode is not None, cpus=args.server_cpus) as env:
                    sample = trial(env, binaries[tag], count, size, batch, mode, cpus=args.client_cpus)
                records.append(dict(program=tag, run=i + 1, **sample))
        for tag in binaries:
            subset = [r for r in records if r["program"] == tag and r["size"] == size
                      and r["batch"] == batch]

            typical = trial_medians(subset)

            print(f"{tag:6} {size:>6} B × {batch:3} | {typical['msg_s']:>11,.0f} msg/s | "
                  f"{typical['rss_kib']:>6,.0f} KiB peak | {typical['cpu_ns_per_msg']:>7,.0f} CPU ns/msg"
                  + (f" | p50/p99 {typical['p50_us']:.2f}/{typical['p99_us']:.2f} µs" if batch == 1 else ""),
                  flush=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

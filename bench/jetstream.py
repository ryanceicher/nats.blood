"""Matched JetStream benchmarks. Use isolated brokers and verify every result."""
import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from compare import trial, trial_medians
from run import CLIENTS, HERE, check_outputs, server


def workloads(quick):
    for size, batch, count in [(128, 1, 10000), (128, 128, 100000),
                               (1024, 128, 60000), (16384, 32, 6000)]:
        for mode in ("pub", "pull", "round"):
            yield mode, size, batch, count // (5 if quick else 1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--quick", action="store_true")
    p.add_argument("--output", type=Path, default=HERE / "bin/results-jetstream.json")
    p.add_argument("--blood", type=Path, default=CLIENTS["Blood"])
    p.add_argument("--go", type=Path, default=CLIENTS["Go"])
    p.add_argument("--mode", choices=["pub", "pull", "round"])
    p.add_argument("--size", type=int)
    p.add_argument("--batch", type=int)
    args = p.parse_args()
    check_outputs(p, args.output)
    if args.runs < 1:
        p.error("--runs must be positive")
    binaries = {"Blood": args.blood.resolve(), "Go": args.go.resolve()}
    records = []
    for mode, size, batch, count in workloads(args.quick):
        if ((args.mode and mode != args.mode) or (args.batch and args.batch != batch)
                or (args.size and args.size != size)):
            continue
        subset = []
        for run in range(1, args.runs + 1):
            for tag in (list(binaries) if run % 2 else list(binaries)[::-1]):
                # Give both clients a fresh server heap and fresh stream.
                with server(js=True) as env:
                    row = trial(env, binaries[tag], count, size, batch, mode)
                subset.append(dict(program=tag, run=run, mode=mode, **row))
        records.extend(subset)
        for tag in binaries:
            rows = [r for r in subset if r["program"] == tag]
            typical = trial_medians(rows)
            print(f"{mode:5} {tag:5} {size:5} B × {batch:3} | {typical['msg_s']:>10,.0f} msg/s | "
                  f"{typical['rss_kib']:>6,.0f} KiB peak" +
                  (f" | p50/p99 {typical['p50_us']:.2f}/{typical['p99_us']:.2f} µs" if batch == 1 else ""),
                  flush=True)
    if not records:
        p.error("no matching workload")
    report = dict(utc=datetime.now(UTC).isoformat(), storage="memory",
                  notes="Wall time excludes setup and pull preload. CPU and RSS cover the entire client process.",
                  binaries={k: v.name for k, v in binaries.items()},
                  allowed_cpus=sorted(os.sched_getaffinity(0)), results=records)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()


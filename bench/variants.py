"""Paired measurements for alternative Blood APIs on identical workloads."""
import argparse
import hashlib
import json
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path

from compare import trial, trial_medians
from run import CLIENTS, HERE, SERVER, check_outputs, cpu_list, server
from suite import capture, order, responder

PAIRS = {
    "reuse": [("bench", "bench-into"), ("pull", "pull-into"), ("round", "round-into")],
    "ingest": [("rolling", "fast")],
    "shared": [("core", "core-batch"), ("pub", "pub-batch", "pub-queue"), ("rpc-shared", "rpc-direct")],
}
CONFIGS = {
    "reuse": [(128, 128, 180019), (1024, 128, 100003), (16384, 32, 7507)],
    "ingest": [(128, 32, 125003), (128, 128, 250007), (128, 512, 250007),
               (1024, 128, 90001), (16384, 32, 6007)],
    "shared": [(128, 16, 40001), (128, 128, 65003), (1024, 128, 50021), (16384, 32, 6007)],
}
NOTES = {
    "reuse": "One owner on Core and JetStream. Compare returning owned messages with reusing "
             "the receive buffer. JetStream starts one fetch for each group.",
    "ingest": "Memory streams with fast batches enabled. Rolling individual acknowledgments "
              "versus two intervals of fast-ingest flow, gaps disabled. The window is a maximum. "
              "Elapsed time includes publisher setup and final confirmation.",
    "shared": "One producer using individual and bulk Core or JetStream commands. The JetStream "
              "queue variant uses a separate publisher task and one future per message. RPC compares "
              "one producer with shared request handles against direct buffered requests. Both "
              "use a separate Go responder. JetStream uses ordinary per-message acknowledgments. "
              "All modes wait for each group before submitting the next.",
}


def measure(args, config, modes):
    size, window, count = config
    if args.quick:
        count //= 5
    rows = []
    for run in range(args.runs):
        for mode in order(modes, run):
            js = args.group == "ingest" or mode.startswith(("pub", "pull", "round"))
            if mode.startswith("bench"):
                command = [mode]
            else:
                command = ["sharedbench" if args.group == "shared" else "jsbench", mode]
            with server(js=js, cpus=args.server_cpus) as env:
                echo = (responder(env, args.server_cpus, size, count, window)
                        if mode.startswith("rpc") else nullcontext())
                with echo:
                    sample = trial(env, args.blood.resolve(), count, size, window,
                                   command=command, cpus=args.client_cpus)
                rows.append(dict(mode=mode, run=run + 1, **sample))
    for mode in modes:
        typical = trial_medians([row for row in rows if row["mode"] == mode])
        print(f"{mode:11} {size:5} B × {window:4} | {typical['msg_s']:10,.0f} msg/s | "
              f"{typical['cpu_ns_per_msg']:6,.0f} CPU ns/msg | {typical['rss_kib']:6,.0f} KiB peak",
              flush=True)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("group", choices=PAIRS)
    p.add_argument("--runs", type=int, default=6)
    p.add_argument("--quick", action="store_true")
    p.add_argument("--blood", type=Path, default=CLIENTS["Blood"])
    p.add_argument("--output", type=Path)
    p.add_argument("--client-cpus", type=cpu_list)
    p.add_argument("--server-cpus", type=cpu_list)
    args = p.parse_args()
    if args.output is None:
        args.output = HERE / f"bin/results-{args.group}.json"
    check_outputs(p, args.output)
    if args.runs < 1:
        p.error("runs must be positive")
    if set(args.client_cpus or ()) & set(args.server_cpus or ()):
        p.error("client and server CPUs must be disjoint")
    report = dict(
        utc=datetime.now(UTC).isoformat(), runs=args.runs,
        blood=capture("blood", "--version"), server=capture(SERVER, "--version"),
        client_cpus=args.client_cpus, server_cpus=args.server_cpus,
        binary_sha256=hashlib.sha256(args.blood.read_bytes()).hexdigest(),
        notes=NOTES[args.group] + " Whole-process CPU and peak RSS include warmup and verification.",
        results=[],
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for config in CONFIGS[args.group]:
        for modes in PAIRS[args.group]:
            report["results"].extend(measure(args, config, modes))
            args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

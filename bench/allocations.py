"""Compare the Blood allocator counters from two release builds. No timing data."""
import argparse
import json
import os
import subprocess
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryFile

from evidence import digest, git_revision
from report import check
from run import SERVER, check_outputs, cpu_list, server
from suite import PROGRAMS, capture, order, responder

CLIENTS = ("Blood", "Before")
MODES = ("core", "varying", "topics", "headers", "fanout", "pipeline", "pub", "pull", "round")
COUNT, SIZE, WIDTH, RUNS = 12003, 128, 128, 6


def counters(raw):
    # Read the same v1 totals as blood profile. The optional per-site
    # profiler returned missing totals for pipelined requests here.
    fields = raw.split()
    check(len(fields) == 4 and fields[0] == b"blood.profile.stats.v1" and
          all(field.isdigit() for field in fields[1:]), "missing or invalid Blood runtime counters")
    allocs, size, _copies = map(int, fields[1:])
    check(0 < allocs <= size, "inconsistent Blood runtime counters")
    return dict(heap_allocs=allocs, heap_bytes=size)


def sample(args, program, mode):
    js = mode in ("pub", "pull", "round")
    command = ["bench"] if mode == "core" else ["jsbench" if js else "traffic", mode]
    prefix = ["taskset", "--cpu-list", ",".join(map(str, args.client_cpus))]
    cmd = [*prefix, program, *command, str(COUNT), str(SIZE), str(WIDTH)]
    with server(js=js, cpus=args.server_cpus) as env, TemporaryFile() as stats:
        with responder(env, args.server_cpus, SIZE, COUNT) if mode == "pipeline" else nullcontext():
            output = subprocess.check_output(cmd, env=dict(env, BLOOD_PROFILE_STATS_FD=str(stats.fileno())),
                                             pass_fds=(stats.fileno(),), timeout=120)
        done, elapsed, _, _ = map(int, output.split())
        check(done == COUNT and elapsed > 0, "allocation workload did not finish")
        stats.seek(0)
        return counters(stats.read())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--blood", type=Path, default=PROGRAMS["Blood"])
    parser.add_argument("--client-cpus", type=cpu_list, required=True)
    parser.add_argument("--server-cpus", type=cpu_list, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    check_outputs(parser, args.output)
    if args.output.exists() or set(args.client_cpus) & set(args.server_cpus):
        parser.error("use a new output path and disjoint CPU sets")
    for key in ("BLOOD_THREADS", "BLOOD_NATS_SANITIZER", "GOMAXPROCS"):
        os.environ.pop(key, None)
    paths = dict(Blood=args.blood.resolve(), Before=args.before.resolve(), server=SERVER, responder=PROGRAMS["Go"])

    def inputs():
        return dict(source=git_revision(args.output), blood=capture("blood", "--version"),
                    client_cpus=args.client_cpus, server_cpus=args.server_cpus, script_sha256=digest(Path(__file__)),
                    binaries_sha256={name: digest(path) for name, path in paths.items()})

    report = dict(schema=1, utc=datetime.now(UTC).isoformat(), inputs=inputs(), runs=RUNS,
                  count=COUNT, size=SIZE, batch=WIDTH, results=[])
    for mode in MODES:
        for i in range(RUNS):
            for slot, name in enumerate(order(CLIENTS, i)):
                counters = sample(args, paths[name], mode)
                report["results"].append(dict(mode=mode, program=name, run=i + 1, slot=slot + 1, **counters))
        print(f"{mode} allocation profiles complete", flush=True)
    check(report["inputs"] == inputs(), "allocation inputs changed during the run")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        json.dump(report, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()

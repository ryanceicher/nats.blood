"""Replicated JetStream publication on a private three-node file-backed cluster."""
import argparse
import json
import sys
from pathlib import Path

from compare import trial
from run import HERE, check_outputs, cpu_list
from suite import OFFICIAL_COMPARISON, PROGRAMS, metadata, order, print_summary

# Reuse the cluster fixture that exercises leader loss and catch-up.
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "tests"))
from cluster import cluster, eventually
from support import execute

CASES = [(128, 1, 3000), (128, 128, 40000), (1024, 128, 28000)]


def placement(env):
    cfg = dict(name="PLACEMENT", subjects=["probe"], num_replicas=3, storage="file")
    eventually(lambda: execute(env, "js", "stream", "config", "create", json.dumps(cfg)))

    def current():
        out = execute(env, "js", "stream", "info", "PLACEMENT")
        info = json.loads(out.stdout)
        group = info.get("cluster") or {}
        followers = group.get("replicas", [])
        return (group.get("leader") and len(followers) == 2
                and all(p["current"] and not p["offline"] for p in followers))

    eventually(current)
    execute(env, "js", "stream", "delete", "PLACEMENT")


def collect(args):
    report = metadata(args)
    report.update(replicas=3, nodes=3, timing=(
        "Fresh three-node cluster per workload, fresh file stream per trial. Each publication receives "
        "an individual acknowledgment. Stream creation, deletion and warmup are outside elapsed time. "
        "Every client verifies message count, sequence and two followers. Client CPU and peak RSS "
        "include setup. Connections rotate across nodes by run. The server selects stream leaders."))
    for size, batch, count in CASES:
        if args.quick:
            count //= 10
        rows = []
        with cluster(store_parent=HERE / "bin", cpus=args.server_cpus) as nodes:
            placement(nodes[0].env)
            for run in range(args.runs):
                node = nodes[run % len(nodes)]
                env = dict(node.env, BENCH_REPLICAS="3", BENCH_STORAGE="file", BENCH_TOKIO_WORKERS="0")
                env.pop("GOMAXPROCS", None)
                for slot, name in enumerate(order(args.programs, run)):
                    sample = trial(env, PROGRAMS[name], count, size, batch, "pub", cpus=args.client_cpus)
                    rows.append(dict(program=name, run=run + 1, slot=slot + 1, mode="pub",
                                     entry_node=node.name, **sample))
                    for member in nodes:
                        member.check()
                    eventually(lambda node=node: json.loads(execute(node.env, "js", "info").stdout)["streams"] == 0)
        print_summary(rows, args.programs, "pub", size, batch)
        report["results"].extend(rows)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temp = args.output.with_suffix(".json.tmp")
        temp.write_text(json.dumps(report, indent=2) + "\n")
        temp.replace(args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-cpus", type=cpu_list)
    parser.add_argument("--server-cpus", type=cpu_list)
    parser.add_argument("--runs", type=int, default=8)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--output", type=Path, default=HERE / "bin/results-replicated.json")
    args = parser.parse_args()
    check_outputs(parser, args.output)
    if args.runs < 1 or set(args.client_cpus or ()) & set(args.server_cpus or ()):
        parser.error("provide a positive run count and disjoint client and server CPUs")
    args.programs = OFFICIAL_COMPARISON
    args.tokio_workers = 0
    args.tls = False
    args.storage = "file"
    collect(args)


if __name__ == "__main__":
    main()

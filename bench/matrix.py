"""Run the complete set of local performance experiments, one at a time."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

import evidence
from run import HERE, check_outputs, cpu_list

CROSS_MODES = ("pub", "pull", "round", "kv-put", "kv-cas", "kv-get", "obj-put", "obj-get")
CONTROL = ("Blood", "Blood-reuse", "Rust-wire", "Rust")
PROFILES = ("suite", "secure", "tcp-file", "tls-memory", "replicated", "control", "tokio4",
            "shared", "ingest", "reuse", "soak", "deflate-long")
OPTIONAL = ("deflate-endurance", "before-after", "single-upload")


def repeated(flag, values):
    return [value for item in values for value in (flag, str(item))]


def command(args, name):
    output = ["--output", args.output / (name + ".json")]
    if name == "soak":
        return ["soak.py", "--rounds", "160", *output]
    if name in ("deflate-long", "deflate-endurance"):
        rounds = "1024" if name == "deflate-long" else "4096"
        return ["soak.py", "--mode", "shared", "--transport", "ws-deflate", "--rounds", rounds, *output]
    affinity = []
    for label in ("client", "server"):
        cpus = getattr(args, label + "_cpus")
        if cpus:
            affinity.extend(["--" + label + "-cpus", ",".join(map(str, cpus))])
    flags = [*affinity, *output]
    if name == "before-after":
        return ["compare.py", args.before, "--runs", "8", *flags]
    if name == "single-upload":
        return ["compare.py", args.upload_before, "--mode", "obj-put", "--runs", "10", *flags]
    if name == "replicated":
        return ["replicated.py", "--runs", "24", *flags]
    if name in ("shared", "ingest", "reuse"):
        return ["variants.py", name, "--runs", "6", *flags]
    suite = ["suite.py", *flags]
    if name == "control":
        return [*suite, "--runs", "8", "--mode", "core", *repeated("--program", CONTROL)]
    if name == "tokio4":
        return [*suite, "--runs", "6", "--program", "Rust", "--tokio-workers", "4",
                *repeated("--mode", ("parallel", "core", "rpc"))]
    if name in ("secure", "tls-memory"):
        suite.append("--tls")
    if name in ("secure", "tcp-file"):
        suite.extend(["--storage", "file"])
    if name in ("tcp-file", "tls-memory"):
        return [*suite, "--runs", "4", *repeated("--size", (128, 224731)), *repeated("--mode", CROSS_MODES)]
    return [*suite, "--runs", "8"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-cpus", type=cpu_list)
    parser.add_argument("--server-cpus", type=cpu_list)
    parser.add_argument("--only", action="append", choices=PROFILES + OPTIONAL, help="repeat to rerun selected groups")
    parser.add_argument("--resume", action="store_true", help="reuse verified groups from a previous full run")
    parser.add_argument("--endurance", action="store_true", help="add 4,096 compressed WebSocket rounds")
    parser.add_argument("--upload-before", type=Path, help="archived Blood CLI for the Object Store comparison")
    parser.add_argument("--before", type=Path, help="optional archived Blood CLI for the Core comparison")
    parser.add_argument("--output", type=Path, default=HERE / "bin/matrix")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.dry_run:
        check_outputs(parser, args.output)
    if set(args.client_cpus or ()) & set(args.server_cpus or ()):
        parser.error("client and server affinity must be disjoint")
    archives = {"before-after": args.before, "single-upload": args.upload_before}
    for name, path in archives.items():
        if path and not path.is_file():
            parser.error(f"the archived Blood CLI for {name} could not be found")
        if args.only and name in args.only and not path:
            parser.error(f"{name} requires " + ("--before" if name == "before-after" else "--upload-before"))
    selected = args.only or [*PROFILES, *(name for name, path in archives.items() if path)]
    if not args.only and args.endurance:
        selected.append("deflate-endurance")

    env = os.environ.copy()
    for key in ("BLOOD_THREADS", "BLOOD_NATS_SANITIZER", "GOMAXPROCS"):
        env.pop(key, None)
    record = None
    if not args.dry_run and (args.resume or not args.only or (args.output / evidence.RECORD).exists()):
        if not args.only and not args.resume and any(evidence.result_path(args.output, name).exists()
                                                    for name in PROFILES + OPTIONAL):
            parser.error("result files exist. Use --resume or a fresh --output directory.")
        record = evidence.start(args.output, evidence.inputs(args, archives), selected,
                                resume=args.resume, partial=bool(args.only))
    for name in PROFILES + OPTIONAL:
        if name not in selected:
            continue
        if record and args.resume and not args.only and evidence.completed(args.output, record, name):
            print(f"[{name}] verified previous result", flush=True)
            continue
        script, *flags = command(args, name)
        print(f"\n[{name}] {script}", *flags, flush=True)
        if not args.dry_run:
            subprocess.run([sys.executable, HERE / script, *flags], check=True, env=env)
            if record and record["inputs"] != evidence.inputs(args, archives):
                raise ValueError(f"benchmark inputs changed during {name}")
            evidence.finish(args.output, record, name)
    if not args.dry_run and not args.only:
        subprocess.run([sys.executable, HERE / "report.py", "--input", args.output,
                        "--output", args.output / "results.md"], check=True)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError) as error:
        sys.exit(str(error))

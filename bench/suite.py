"""Validated loopback benchmarks for Blood and three official NATS clients."""
import argparse
import hashlib
import json
import os
import platform
import select
import subprocess
import tempfile
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime
from pathlib import Path

from certs import certificates, tls_config
from compare import trial, trial_medians
from jetstream import workloads as jetstream_workloads
from run import CLIENTS, HERE, SERVER, check_outputs, cpu_list, server

PROGRAMS = {
    "Blood": CLIENTS["Blood"],
    "Go": CLIENTS["Go"],
    "C": CLIENTS["C"],
    "Rust": HERE / "bin/async-nats-bench",
    "Blood-reuse": CLIENTS["Blood"],
    "Rust-wire": CLIENTS["Rust"],
}
OFFICIAL_COMPARISON = ("Blood", "Go", "C", "Rust")
FLOW_MODES = ("publisher", "subscriber")
TRAFFIC_MODES = ("topics", "headers", "immutable", "varying", "fanout", "pipeline", *FLOW_MODES)
STORE_MODES = ("kv-put", "kv-cas", "kv-get", "obj-put", "obj-get")
CORE = [
    (128, 1, 30000),
    (128, 128, 750000),
    (1024, 128, 500000),
    (16384, 32, 30000),
    (131072, 4, 4096),
    (1048576, 1, 512),
]


def order(programs, run):
    """Rotate a Williams design. Reversals balance odd-sized groups too."""
    n = len(programs)
    offsets = [-(i // 2) if i % 2 == 0 else (i + 1) // 2 for i in range(n)]
    sequence = [programs[(run + i) % n] for i in offsets]
    return sequence[::-1] if run // n % 2 else sequence


def workloads(args):
    for size, batch, n in CORE:
        yield "core", size, batch, n // (5 if args.quick else 1)
    for size, n in [(128, 12000), (1024, 10000), (131072, 1000)]:
        yield "rpc", size, 1, n // (5 if args.quick else 1)
    # One outstanding RPC per caller on a single connection. Use counts
    # that do not divide evenly across workers to catch truncated tails.
    for size, workers, n in [
        (128, 1, 12007), (128, 4, 24017), (128, 16, 40009), (128, 64, 40009),
        (1024, 16, 32003), (1024, 64, 32003), (16384, 16, 8009),
    ]:
        yield "parallel", size, workers, n // (5 if args.quick else 1)
    yield from jetstream_workloads(args.quick)
    for size, count in [(128, 9000), (16384, 4000)]:
        for mode in ("kv-put", "kv-cas", "kv-get"):
            yield mode, size, 1, count // (5 if args.quick else 1)
    # Include a partial final chunk as well as an exact multiple of 128 KiB.
    for size, count in [(16384, 500), (224731, 250), (1048576, 110)]:
        for mode in ("obj-put", "obj-get"):
            yield mode, size, 1, count // (5 if args.quick else 1)


def capture(*cmd):
    return subprocess.check_output(cmd, text=True).strip().splitlines()[0]


def cpu_model():
    return next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                 if line.startswith("model name")), platform.machine())


def metadata(args):
    datestr = datetime.now(UTC).isoformat()
    binaries = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in PROGRAMS.items()
                if name in args.programs}
    return dict(
        utc=datestr, platform=f"{platform.system()} {platform.release()} {platform.machine()}",
        cpu=cpu_model(), client_cpus=args.client_cpus, server_cpus=args.server_cpus,
        process_affinity=sorted(os.sched_getaffinity(0)), runs=args.runs,
        versions=dict(blood=capture("blood", "--version"), server=capture(SERVER, "--version"),
                      c=capture(PROGRAMS["C"], "--version"), rustc=capture("rustc", "--version"),
                      cc=capture("cc", "--version"), go_module=(HERE / "go.mod").read_text(),
                      rust_manifest=(HERE / "async-rust/Cargo.toml").read_text()),
        binaries_sha256=binaries, tokio_workers=args.tokio_workers, storage=args.storage,
        transport="tls" if args.tls else "tcp", quick=args.quick,
        storage_filesystem=(capture("findmnt", "-n", "-o", "FSTYPE", "-T", HERE / "bin")
                            if args.storage == "file" else None),
        timing="Elapsed time excludes setup, warmup and JS pull preload. "
               "CPU and peak RSS cover the whole client process, including preload. "
               "Throughput counts validated logical messages. Latencies are for batch size one and all parallel RPCs. "
               "For parallel, batch records worker count and each worker has one outstanding request. "
               "Store trials repeatedly access one key or named object. All clients use 128 KiB chunks. "
               "KV does 64 warmup operations, Object Store does 3. Read results are checked byte for byte. "
               "Writes check each revision or object size and chunk count, with final readback outside timing.",
        results=[],
    )


def responder(env, cpus, size, count, workers=1):
    expected = count + max(workers, min(1024, 1048576 // size) + 1)
    return peer(env, cpus, "echo", expected)


@contextmanager
def peer(env, cpus, *args):
    prefix = ["taskset", "--cpu-list", ",".join(map(str, cpus))] if cpus else []
    cmd = [*prefix, PROGRAMS["Go"], *map(str, args)]
    with subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE) as proc:
        try:
            if not select.select([proc.stdout], [], [], 5)[0] or proc.stdout.readline() != b"ready\n":
                raise RuntimeError(f"{args[0]} peer failed to start")
            yield
            if proc.wait(timeout=6):
                raise RuntimeError(f"{args[0]} peer failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def tls_fixture(root, programs, *, paths=PROGRAMS):
    """Prove the benchmark requires the intended CA before collecting TLS data."""
    certificates(root)
    unrelated = root / "wrong"
    unrelated.mkdir()
    certificates(unrelated)
    config = tls_config(root)
    trusted = dict(NATS_TLS="1", NATS_CA_FILE=str(root / "ca.crt"))
    with server(config=config) as env:
        for name in programs:
            cmd = [paths[name], "bench", "3", "128", "1"]
            bad = {**env, **trusted, "NATS_CA_FILE": str(unrelated / "ca.crt")}
            p = subprocess.run(cmd, env=bad, capture_output=True, timeout=10)
            if p.returncode <= 0:
                raise RuntimeError(f"{name}: expected rejection of the wrong CA, got {p.returncode}")
            subprocess.run(cmd, env={**env, **trusted}, check=True, stdout=subprocess.PIPE, timeout=10)
    print("TLS trust check passed for " + ", ".join(programs), flush=True)
    return config, trusted


def measure(args, name, mode, size, batch, count, tls, *, program=None):
    if mode == "core":
        command = ["bench-into" if name == "Blood-reuse" else "bench"]
    elif mode in TRAFFIC_MODES:
        command = ["traffic", mode]
    elif mode == "parallel":
        command = ["rpc-parallel"]
    elif mode == "rpc":
        command = ["rpcbench"]
    else:
        command = ["jsbench", mode]
    # Fresh server per process, no persistent data, no inherited NATS credentials.
    is_rpc = mode in ("rpc", "parallel", "pipeline")
    js = command[0] == "jsbench"
    store_parent = HERE / "bin" if js and args.storage == "file" else None
    config, overrides = tls
    with server(js=js, cpus=args.server_cpus, config=config, store_parent=store_parent) as env:
        env.update(overrides)
        env["BENCH_STORAGE"] = args.storage
        env["BENCH_TOKIO_WORKERS"] = str(args.tokio_workers)
        env.pop("GOMAXPROCS", None)
        workers = batch if mode == "parallel" else 1
        if is_rpc:
            other = responder(env, args.server_cpus, size, count, workers)
        elif mode in FLOW_MODES:
            other = peer(env, args.server_cpus, "flow", mode, count, size, batch)
        else:
            other = nullcontext()
        with other:
            return trial(env, program or PROGRAMS[name], count, size, batch, cpus=args.client_cpus, command=command)


def print_summary(rows, names, mode, size, batch):
    for name in names:
        values = [row for row in rows if row["program"] == name]

        typical = trial_medians(values)

        latency = f" | p50/p99 {typical['p50_us']:.2f}/{typical['p99_us']:.2f} µs" if batch == 1 or mode == "parallel" else ""
        print(f"{mode:8} {name:12} {size:>7} B × {batch:3} | {typical['msg_s']:>11,.0f} msg/s | "
              f"{typical['rss_kib']:>7,.0f} KiB peak | {typical['cpu_ns_per_msg']:>8,.0f} CPU ns/msg{latency}",
              flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs", type=int, default=8)
    p.add_argument("--output", type=Path, default=HERE / "bin/results-suite.json")
    p.add_argument("--quick", action="store_true")
    p.add_argument("--mode", action="append", choices=["core", "rpc", "parallel", "pub", "pull", "round", *STORE_MODES])
    p.add_argument("--size", type=int, action="append")
    p.add_argument("--batch", type=int, action="append")
    p.add_argument("--program", dest="programs", choices=list(PROGRAMS), action="append")
    p.add_argument("--client-cpus", type=cpu_list)
    p.add_argument("--server-cpus", type=cpu_list)
    p.add_argument("--tls", action="store_true", help="require TLS with a temporary trusted loopback CA")
    p.add_argument("--storage", choices=["memory", "file"], default="memory",
                   help="file uses the filesystem under bench/bin and the server's default sync interval")
    p.add_argument("--tokio-workers", type=int, default=0, help="0 for current-thread runtime")
    args = p.parse_args()
    check_outputs(p, args.output)
    args.programs = list(dict.fromkeys(args.programs or OFFICIAL_COMPARISON))
    if args.runs < 1 or args.tokio_workers < 0:
        p.error("runs must be positive and tokio-workers non-negative")
    if set(args.client_cpus or ()) & set(args.server_cpus or ()):
        p.error("client and server CPUs must be disjoint")
    if args.tls and "Rust-wire" in args.programs:
        p.error("the minimal Rust protocol control cannot negotiate TLS")
    with tempfile.TemporaryDirectory() as tmp:
        tls = tls_fixture(Path(tmp), args.programs) if args.tls else (None, {})
        if not collect(args, tls):
            p.error("no matching workloads")


def collect(args, tls):
    report = metadata(args)
    for mode, size, batch, count in workloads(args):
        if ((args.mode and mode not in args.mode) or (args.size and size not in args.size)
                or (args.batch and batch not in args.batch)):
            continue
        names = [n for n in args.programs if mode == "core" or n in OFFICIAL_COMPARISON]
        if not names:
            continue
        rows = []
        for run in range(args.runs):
            for slot, name in enumerate(order(names, run)):
                row = measure(args, name, mode, size, batch, count, tls)
                rows.append(dict(program=name, run=run + 1, slot=slot + 1, mode=mode, **row))
        print_summary(rows, names, mode, size, batch)
        report["results"].extend(rows)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        tmp = args.output.with_suffix(args.output.suffix + ".tmp")
        tmp.write_text(json.dumps(report, indent=2) + "\n")
        tmp.replace(args.output)
    if report["results"]:
        print(f"Raw results saved in {args.output}")
    return bool(report["results"])


if __name__ == "__main__":
    main()

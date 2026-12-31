"""Measure Blood and the official async-nats client, optionally alongside a prior Blood build."""
import argparse
import json
import os
import platform
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from compare import trial_medians
from evidence import digest, git_revision, write_json
from report import Case, check, checked_rows
from run import HERE, SERVER, check_outputs, cpu_list
from suite import PROGRAMS, capture, cpu_model, measure, order, tls_fixture, workloads


# (mode, payload bytes, batch size or callers, logical operations).
# In addition to the original 40 workloads, exercise non-power-of-two
# batches, partial groups, write thresholds, and small and large payloads.
def expanded():
    for size, width, count in [
        (8, 1, 30001), (8, 512, 900013), (128, 4, 90011), (128, 16, 280013),
        (128, 512, 900013), (1024, 1, 25003), (4096, 64, 120011),
        (65535, 8, 8195), (65536, 8, 8195), (131071, 4, 4099), (262144, 4, 2049),
    ]:
        yield "core", size, width, count
    for mode in ("publisher", "subscriber"):
        for size, width, count in [
            (8, 512, 620003), (128, 1, 12001), (128, 16, 128009), (128, 512, 520009),
            (1024, 128, 280003), (16384, 32, 24001), (65536, 8, 6147), (1048576, 1, 384),
        ]:
            yield mode, size, width, count
    for mode in ("topics", "immutable", "headers", "fanout"):
        for size, width, count in [
            (128, 1, 21001), (128, 16, 160009), (128, 128, 400009),
            (1024, 128, 260003), (16384, 16, 21001),
        ]:
            yield mode, size, width, count if mode != "fanout" else count // 3
    for size, width, count in [(65536, 8, 8195), (131072, 4, 4099), (1048576, 1, 512)]:
        yield "immutable", size, width, count
    for size, count in [(8, 14003), (4096, 9001), (65536, 2001), (262144, 901)]:
        yield "rpc", size, 1, count
    for size, width, count in [
        (128, 2, 21007), (128, 8, 42001), (128, 32, 80009), (128, 128, 120013),
        (1024, 4, 24017), (1024, 128, 64007), (16384, 4, 10009), (65536, 8, 3001),
    ]:
        yield "parallel", size, width, count
    for size, width, count in [
        (128, 4, 24017), (128, 16, 52009), (128, 64, 90011), (128, 128, 120013),
        (128, 512, 150013), (1024, 64, 70009), (16384, 16, 9001), (65536, 8, 3001),
    ]:
        yield "pipeline", size, width, count
    for mode in ("pub", "pull", "round"):
        for size, width, count in [
            (8, 256, 120017), (128, 8, 32003), (128, 32, 60013),
            (128, 512, 120017), (4096, 64, 24007), (65536, 8, 1801),
        ]:
            yield mode, size, width, count
    # Include irregular widths and real changes of payload length on one
    # subject. This also exercises the fallback from repeated frames.
    for size, width, count in [
        (128, 1, 21001), (128, 31, 210011), (128, 511, 640021), (1024, 7, 76013),
        (1024, 127, 320009), (16384, 31, 41021), (65536, 15, 12293), (131072, 7, 6011),
    ]:
        yield "varying", size, width, count
    yield "core", 997, 31, 160013
    for mode in ("publisher", "subscriber"):
        yield mode, 1500, 31, 120011
    yield "parallel", 339, 3, 18013
    yield "pipeline", 339, 31, 72013
    for mode in ("pub", "pull", "round"):
        yield mode, 339, 127, 90011


# Longer trials use the same group boundaries and warmup with more measured
# operations. Keep these separate from the 144 cases and their original counts.
SUSTAINED = {
    ("core", 128, 1): 16, ("core", 128, 128): 12,
    ("headers", 128, 128): 12, ("varying", 1024, 127): 20, ("immutable", 65536, 8): 16,
    ("publisher", 1500, 31): 16, ("subscriber", 1500, 31): 16,
    ("rpc", 128, 1): 16, ("pipeline", 128, 64): 20,
    ("parallel", 128, 1): 16, ("parallel", 128, 4): 20,
    ("parallel", 128, 32): 24, ("parallel", 128, 64): 48, ("parallel", 1024, 4): 20,
    ("pub", 128, 128): 8, ("pull", 128, 128): 8, ("pull", 128, 512): 8,
}


def selection(args):
    if args.group == "sustained":
        base = [*workloads(argparse.Namespace(quick=False)), *expanded()]
        for mode, size, width, count in base:
            scale = SUSTAINED.get((mode, size, width))
            if scale:
                yield mode, size, width, count * scale // (5 if args.quick else 1)
        return
    if args.group != "expanded":
        yield from workloads(args)
    if args.group != "standard":
        for mode, size, width, count in expanded():
            yield mode, size, width, count // (5 if args.quick else 1)


def choose(args):
    return [(mode, size, batch, count) for mode, size, batch, count in selection(args)
            if (not args.mode or mode in args.mode) and (not args.size or size in args.size)
            and (not args.batch or batch in args.batch)]


def inputs(args, programs):
    binaries = dict(programs, server=SERVER, responder=PROGRAMS["Go"], measure=HERE / "bin/measure")
    sources = ["rust_compare.py", "rust_matrix.py", "rust_repeat.py", "matrix.py", "run.py", "compare.py",
               "suite.py", "jetstream.py", "report.py", "evidence.py",
               "async-rust/Cargo.lock", "async-rust/Cargo.toml", "certs.py",
               "native/measure.c", "go.mod", "go.sum"]
    sources.extend(p.name for p in sorted(HERE.glob("*.go")))
    sources.extend(str(p.relative_to(HERE)) for p in sorted((HERE / "async-rust/src").glob("*.rs")))
    return dict(
        source=git_revision(args.output), platform=f"{platform.system()} {platform.release()} {platform.machine()}",
        cpu=cpu_model(), client_cpus=args.client_cpus, server_cpus=args.server_cpus,
        affinity=sorted(os.sched_getaffinity(0)), tokio_workers=args.tokio_workers,
        rust_profile=args.rust_profile,
        blood_threads=args.blood_threads, storage=args.storage, transport="tls" if args.tls else "tcp",
        quick=args.quick, group=args.group, runs=args.runs, programs=list(programs),
        versions=dict(blood=capture("blood", "--version"), server=capture(SERVER, "--version"),
                      python=platform.python_version(), cargo=capture("cargo", "--version"),
                      rustc=capture("rustc", "--version"), rust_manifest=(HERE / "async-rust/Cargo.toml").read_text()),
        binaries_sha256={key: digest(path) for key, path in binaries.items()},
        files_sha256={key: digest(HERE / key) for key in sources},
        storage_filesystem=(capture("findmnt", "-n", "-o", "FSTYPE", "-T", HERE / "bin")
                            if args.storage == "file" else None),
    )


def validate(report):
    """Use the same checks for raw comparisons and the archived four-client reports."""
    check(report["schema"] == 1 and report["complete"], "unfinished comparison")
    config = report["inputs"]
    names = config["programs"]
    check(names in (["Blood", "Rust"], ["Blood", "Rust", "Before"]), "unexpected clients")
    check(not set(config["client_cpus"] or ()) & set(config["server_cpus"] or ()), "overlapping CPUs")
    hashes = config["binaries_sha256"]
    check(set(hashes) == {*names, "server", "responder", "measure"}, "unexpected binaries")
    cases = {Case(m, s, b): n for m, s, b, n in report["cases"]}
    check(cases and len(cases) == len(report["cases"]), "missing or duplicate case")
    allowed = {Case(m, s, b): n for m, s, b, n in selection(argparse.Namespace(**config))}
    check(cases.items() <= allowed.items(), "unknown workload or count")
    return checked_rows(dict(runs=config["runs"], binaries_sha256={k: hashes[k] for k in names},
                             results=report["results"]), names, cases)


def checkpoint(path, report):
    write_json(path, report, separators=(",", ":"), allow_nan=False)


def resume_index(report, config, cases):
    """Accept only whole, validated cases from this exact experiment."""
    check(report["schema"] == 1 and report["complete"] is False, "expected an unfinished comparison")
    check(report["inputs"] == config, "benchmark inputs changed, use a new output file")
    check(report["cases"] == cases, "workload selection changed")
    width = config["runs"] * len(config["programs"])
    finished, partial = divmod(len(report["results"]), width)
    check(not partial and finished <= len(cases), "incomplete case in checkpoint")
    if finished:
        validate(dict(report, cases=cases[:finished], complete=True))
    return finished


def collect(args, cases, programs, tls):
    cases = [list(case) for case in cases]
    config = inputs(args, programs)
    now = datetime.now(UTC).isoformat()
    start = 0
    if args.resume:
        report = json.loads(args.output.read_text())
        start = resume_index(report, config, cases)
        report.setdefault("resumes", []).append(dict(utc=now, completed_cases=start))
        checkpoint(args.output, report)
    else:
        report = dict(schema=1, utc=now, cases=cases, inputs=config, results=[], complete=False)
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open("x") as out:
            json.dump(report, out)
    for mode, size, batch, count in cases[start:]:
        samples = {name: [] for name in programs}
        for run in range(args.runs):
            for slot, name in enumerate(order(list(programs), run)):
                try:
                    row = measure(args, name, mode, size, batch, count, tls, program=programs[name])
                except Exception as error:
                    error.add_note(f"{name} {mode} {size} × {batch}, run {run + 1}, slot {slot + 1}")
                    raise
                samples[name].append(row)
                report["results"].append(dict(program=name, run=run + 1, slot=slot + 1, mode=mode, **row))
        typical = {k: trial_medians(v) for k, v in samples.items()}
        ratios = "  ".join(f"vs {k} {typical['Blood']['msg_s'] / v['msg_s']:.3f}×"
                           for k, v in typical.items() if k != "Blood")
        print(f"{mode:10} {size:7} ×{batch:4}  Blood {typical['Blood']['msg_s']:10,.0f}/s  {ratios}", flush=True)
        checkpoint(args.output, report)
    if report["inputs"] != inputs(args, programs):
        raise RuntimeError("benchmark inputs changed during the run")
    report.update(complete=True, finished=datetime.now(UTC).isoformat())
    validate(report)
    checkpoint(args.output, report)


def client_paths(args):
    rust = HERE / "bin/cargo" / args.rust_profile / "async-nats-bench"
    programs = {"Blood": args.blood.resolve(), "Rust": rust}
    if args.before:
        programs["Before"] = args.before.resolve()
    return programs


def run(args, cases, programs):
    for key in ("BLOOD_THREADS", "BLOOD_NATS_SANITIZER", "GOMAXPROCS"):
        os.environ.pop(key, None)
    if args.blood_threads:
        os.environ["BLOOD_THREADS"] = str(args.blood_threads)
    with tempfile.TemporaryDirectory() as tmp:
        tls = tls_fixture(Path(tmp), programs, paths=programs) if args.tls else (None, {})
        collect(args, cases, programs, tls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new JSON file for this experiment")
    parser.add_argument("--resume", action="store_true", help="resume a matching, incomplete case checkpoint")
    parser.add_argument("--rust-profile", choices=("stock", "full-lto", "release"), default="stock",
                        help="Cargo build profile produced by make rust-compare RUST_PROFILE=...")
    parser.add_argument("--before", type=Path, help="Blood CLI compiled with the same workload commands")
    parser.add_argument("--blood", type=Path, default=PROGRAMS["Blood"])
    parser.add_argument("--runs", type=int, default=6, help="use a multiple of six with --before")
    parser.add_argument("--group", choices=("standard", "expanded", "all", "sustained"), default="all",
                        help="all combines standard and expanded. sustained runs 17 cases for longer")
    parser.add_argument("--mode", action="append")
    parser.add_argument("--size", type=int, action="append")
    parser.add_argument("--batch", type=int, action="append")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--client-cpus", type=cpu_list)
    parser.add_argument("--server-cpus", type=cpu_list)
    parser.add_argument("--tokio-workers", type=int, default=0, help="0 selects the current-thread runtime")
    parser.add_argument("--blood-threads", type=int, help="PoolTasks width, default uses the runtime setting")
    parser.add_argument("--tls", action="store_true")
    parser.add_argument("--storage", choices=("file", "memory"), default="memory")
    args = parser.parse_args()
    check_outputs(parser, args.output)
    if args.runs < 1 or args.tokio_workers < 0 or (args.blood_threads is not None and not 1 <= args.blood_threads <= 4096):
        parser.error("expected positive runs, 1..4096 Blood threads and nonnegative Tokio workers")
    if set(args.client_cpus or ()) & set(args.server_cpus or ()):
        parser.error("client and server CPU sets must be disjoint")
    cases = choose(args)
    if not cases:
        parser.error("no matching cases")
    if args.resume and not args.output.is_file():
        parser.error("--resume requires an unfinished output file")
    if not args.resume and args.output.exists():
        parser.error("pick a new output file")
    run(args, cases, client_paths(args))


if __name__ == "__main__":
    main()

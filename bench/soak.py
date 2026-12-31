"""Measure live client memory at synchronized checkpoints on a single connection."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "tests"))
from bench.certs import certificates, tls_config
from bench.run import HERE, check_outputs, read_line, server
from support import VERIFY


def proc_memory(pid):
    # Status is read while the client is waiting for a one-byte continuation.
    # Peak RSS includes the temporary payload used by the fixture itself.
    fields = {"VmRSS": "rss_kib", "VmHWM": "peak_kib", "RssAnon": "anon_kib"}
    lines = Path(f"/proc/{pid}/status").read_text().splitlines()
    return {fields[k]: int(v.split()[0]) for k, v in (line.split(":", 1) for line in lines) if k in fields}


def observe(proc, rounds, *, memory=True):
    samples = []
    try:
        for index in range(rounds + 1):
            line = read_line(proc.stdout, timeout=30)
            if not line:
                raise RuntimeError(f"soak client exited {proc.wait(timeout=3)} before checkpoint {index}")
            sample = json.loads(line)
            if sample["round"] != index:
                raise ValueError("missing memory checkpoint")
            if memory:
                sample.update(proc_memory(proc.pid))
            samples.append(sample)
            proc.stdin.write(b"+")
            proc.stdin.flush()
        output, _ = proc.communicate(timeout=10)
        if proc.returncode != 0 or output:
            raise RuntimeError(f"soak client failed {proc.returncode} {output[:128]}")
    finally:
        if proc.poll() is None:
            proc.kill()
    return samples


def soak(binary, mode, transport, root, rounds, size, count, *, memory=True):
    ws = transport.startswith("ws")
    tls = transport in {"tls", "wss"}
    compress = transport == "ws-deflate"
    cfg = "max_payload: 16777216\n"
    if ws:
        settings = tls_config(root) if tls else "no_tls: true"
        cfg += 'websocket { host: "127.0.0.1", port: -1, compression: true, ' + settings + " }"
    elif tls:
        cfg += tls_config(root)
    with server(config=cfg, transport="websocket" if ws else "nats") as env:
        if tls:
            env["NATS_CA_FILE"] = str(root / "ca.crt")
        env.update(SOAK_ROUNDS=str(rounds), SOAK_BYTES=str(size), SOAK_SMALL=str(count),
                   BLOOD_RT_LOCKDEP="strict", NATS_WS_COMPRESSION=str(int(compress)))
        with subprocess.Popen([binary, "soak-" + mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              env=env) as proc:
            samples = observe(proc, rounds, memory=memory)
    return dict(transport=transport, mode=mode, samples=samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=40)
    parser.add_argument("--size", type=int, default=4194304)
    parser.add_argument("--count", type=int, default=512, help="small messages per round or depth of each backlog")
    parser.add_argument("--transport", choices=["tcp", "tls", "ws", "wss", "ws-deflate"], action="append")
    parser.add_argument("--mode", choices=["direct", "shared", "backlog"], action="append")
    parser.add_argument("--binary", type=Path, default=VERIFY)
    parser.add_argument("--output", type=Path, default=HERE / "bin/results-soak.json")
    args = parser.parse_args()
    check_outputs(parser, args.output)
    if not (1 <= args.rounds <= 100000 and 128 <= args.size <= 16777216 and 1 <= args.count <= 1000000):
        parser.error("rounds, size or count out of range")
    if "backlog" in (args.mode or []) and (args.rounds > 1024 or args.count > 500000):
        parser.error("backlog mode allows up to 1,024 live subscriptions and 500,000 queued messages each")
    report = dict(utc=datetime.now(UTC).isoformat(), rounds=args.rounds, size=args.size,
                  count=args.count, binary=args.binary.name,
                  binary_sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest(), results=[])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        certificates(root)
        for mode in args.mode or ["direct", "shared"]:
            for transport in args.transport or ["tcp", "tls", "ws", "wss", "ws-deflate"]:
                row = soak(args.binary, mode, transport, root, args.rounds, args.size, args.count)
                samples = row["samples"]
                n = max(1, args.rounds // 4)
                start, end = (median(s["rss_kib"] for s in group)
                              for group in (samples[1:n + 1], samples[-n:]))
                print(f"{mode:7} {transport:10} {args.rounds:4} rounds | "
                      f"scratch {samples[-1]['buffers']//1024:6,} KiB | "
                      f"RSS first/last quarter {start:7,.0f}/{end:7,.0f} KiB | "
                      f"peak {samples[-1]['peak_kib']:7,} KiB", flush=True)
                report["results"].append(row)
                args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

"""A loopback-only server and process runner. Timing happens inside the clients."""
import argparse
import contextlib
import datetime
import json
import os
import queue
import socket
import statistics
import subprocess
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXE = ".exe" if os.name == "nt" else ""
SERVER = HERE / f"bin/nats-server{EXE}"
CLIENTS = {
    "Blood": HERE.parent / ("dist/windows-x86_64/nats.exe" if os.name == "nt" else "nats"),
    "Go": HERE / f"bin/go-nats{EXE}",
    "C": HERE / f"bin/c-nats{EXE}",
    "Rust": HERE / f"bin/rust-nats{EXE}",
}


def check_outputs(parser, *paths):
    """Keep local measurements and rendered reports out of the source tree."""
    for path in paths:
        if path is None:
            continue
        target = path.resolve()
        if (target.is_relative_to(HERE.parent) and not target.is_relative_to(HERE / "bin")
                and not target.is_relative_to(HERE.parent / "dist")):
            parser.error(f"{path} is in the source tree. Write results to bench/bin/, dist/ or outside the checkout.")


def cpu_list(value):
    result = sorted(set(map(int, value.split(","))))
    if not set(result).issubset(os.sched_getaffinity(0)):
        raise argparse.ArgumentTypeError("use available CPU numbers separated by commas")
    return result


def run_order(rep):
    # Balanced Latin square: each client runs in each slot and follows every
    # other client once per four rounds. Reverse the next block.
    names = list(CLIENTS)
    order = [names[(rep + i) % 4] for i in (0, 1, 3, 2)]
    return order[::-1] if (rep // 4) % 2 else order


def local_env(addr):
    # Local fixtures must never inherit credentials, broker selection or a
    # cluster domain from the developer's NATS CLI environment.
    return dict({k: v for k, v in os.environ.items() if not k.startswith(("NATS_", "BENCH_"))},
                NATS_ADDR=addr)


@contextlib.contextmanager
def server(*, js=False, flags=(), config=None, transport="nats", cpus=None, published_ports=None,
           binary=SERVER, store_parent=None):
    with tempfile.TemporaryDirectory(dir=store_parent) as tmp:
        log = Path(tmp) / "server.log"
        cmd = [binary, "-a", "127.0.0.1", "-p", "-1", "--ports_file_dir", tmp, "-l", log]
        if cpus:
            cmd = ["taskset", "--cpu-list", ",".join(map(str, cpus)), *cmd]
        if js:
            cmd.extend(["-js", "-sd", str(Path(tmp) / "store")])
        if config:
            cfg = Path(tmp) / "server.conf"
            cfg.write_text(config)
            cmd.extend(["-c", cfg])
        with subprocess.Popen([*cmd, *flags]) as proc:
            try:
                ports = Path(tmp) / f"{binary.name}_{proc.pid}.ports"
                for _ in range(200):
                    if proc.poll() is not None:
                        raise RuntimeError(log.read_text() if log.exists() else "server exited")
                    if ports.exists():
                        try:
                            listeners = json.loads(ports.read_text())
                            url = listeners[transport][0]
                            if published_ports is not None:
                                published_ports.update(listeners)
                            break
                        except json.JSONDecodeError:
                            pass
                    time.sleep(0.025)
                else:
                    raise TimeoutError("server did not publish a port")
                yield local_env(url.split("://", 1)[1] if transport == "nats" else url)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


def run(env, client, *args, timeout=10):
    return subprocess.check_output([CLIENTS[client], *map(str, args)],
                                   env=env, timeout=timeout)


def check_heartbeat():
    """Force a server ping during a flush without waiting for a real heartbeat."""
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(5)
        env = local_env("127.0.0.1:%d" % listener.getsockname()[1])
        with subprocess.Popen([CLIENTS["Blood"], "pub", "foo", "abc"], env=env,
                              stderr=subprocess.PIPE) as proc:
            try:
                conn, _ = listener.accept()
                with conn, conn.makefile("rb") as reader:
                    conn.settimeout(5)
                    conn.sendall(b'INFO {"max_payload":1024}\r\n')
                    if not reader.readline().startswith(b"CONNECT ") or reader.readline() != b"PING\r\n":
                        raise RuntimeError("bad handshake")
                    conn.sendall(b"+OK\r\nPONG\r\n")
                    expected = b"PUB foo 3\r\nabc\r\nPING\r\n"
                    if reader.read(len(expected)) != expected:
                        raise RuntimeError("bad publication")
                    conn.sendall(b"PING\r\n")
                    if reader.readline() != b"PONG\r\n":
                        raise RuntimeError("missed heartbeat")
                    conn.sendall(b"-ERR 'test rejection'\r\n")
                    _, err = proc.communicate(timeout=5)
                    if proc.returncode != 1 or b"test rejection" not in err:
                        raise RuntimeError("expected a visible server rejection")
            finally:
                if proc.poll() is None:
                    proc.kill()
    print("OK: heartbeat during flush and server error propagation")


def read_line(stream, timeout=5):
    """Read a child process readiness line. Windows select() only supports sockets."""
    result = queue.SimpleQueue()
    threading.Thread(target=lambda: result.put(stream.readline()), daemon=True).start()
    try:
        return result.get(timeout=timeout)
    except queue.Empty:
        raise TimeoutError("process did not signal readiness") from None


def interop(env, *, interop_only=False):
    check_heartbeat()
    if run(env, "Blood", "demo") != b"hello.blood: Hello from Blood!\n":
        raise RuntimeError("expected delivery during flush")
    # Wait for the subscriber's flush confirmation before starting the publisher.
    for publisher, subscriber in [("Blood", "Go"), ("Go", "Blood")]:
        with subprocess.Popen([CLIENTS[subscriber], "sub", "interop.*"], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as sub:
            try:
                status = read_line(sub.stderr)
                if not status.startswith(b"Subscribed to"):
                    raise RuntimeError(status)
                # A Windows command line cannot hold the entire payload.
                body = "hello, 🩸\r\n".encode() + b"x" * 70000
                subprocess.run([CLIENTS[publisher], "pub", "interop.data", "-"], env=env,
                               input=body, check=True, timeout=10)
                out, err = sub.communicate(timeout=5)
                if sub.returncode or out != b"interop.data: " + body + b"\n":
                    raise RuntimeError(f"{publisher} -> {subscriber} failed: {err!r}")
            finally:
                if sub.poll() is None:
                    sub.kill()
        print(f"OK: {publisher} -> {subscriber} (wildcard, UTF-8, CRLF, >64 KiB)")
    for client in (("Blood", "Go") if interop_only else CLIENTS):
        for count, size, batch in [(31, 8, 1), (259, 128, 128), (3, 1048576, 1)]:
            result = run(env, client, "bench", count, size, batch, timeout=30)
            if int(result.split()[0]) != count:
                raise RuntimeError(f"{client}: wrong message count")
        print(f"OK: {client} latency, partial batch and 1 MiB payload")


def benchmark(env, args):
    records = []
    for batch, count in [(1, args.latency), (args.batch, args.count)]:
        for rep in range(args.runs):
            for slot, client in enumerate(run_order(rep), start=1):
                out = run(env, client, "bench", count, args.size, batch, timeout=120)
                done, ns, p50, p99 = map(int, out.split())
                if done != count or ns <= 0 or (batch == 1 and not 0 < p50 <= p99):
                    raise RuntimeError(f"invalid measurement from {client}: {out!r}")
                row = dict(client=client, run=rep+1, slot=slot, batch=batch, count=count,
                           bytes=args.size, elapsed_ns=ns, msg_s=count*1e9/ns)
                if batch == 1:
                    row.update(p50_us=p50/1000, p99_us=p99/1000)
                records.append(row)
                print(f"batch {batch:4}  run {rep+1}  {client:5}  {row['msg_s']:>12,.0f} msg/s",
                      flush=True)
    print("\nMedians across runs")
    for client in CLIENTS:
        latency = [r for r in records if r["client"] == client and r["batch"] == 1]
        bulk = [r for r in records if r["client"] == client and r["batch"] != 1]
        p50 = statistics.median(r["p50_us"] for r in latency)
        p99 = statistics.median(r["p99_us"] for r in latency)
        rate = statistics.median(r["msg_s"] for r in bulk)
        print(f"{client:5}  p50 {p50:.2f} µs  p99 {p99:.2f} µs  batched {rate:,.0f} msg/s")
    report = dict(utc=datetime.datetime.now(datetime.UTC).isoformat(),
                  allowed_cpus=sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
                  server=subprocess.check_output([SERVER, "-v"], text=True).strip(),
                  blood=subprocess.check_output(["blood", "--version"], text=True).strip(),
                  nats_c=subprocess.check_output([CLIENTS["C"], "--version"], text=True).strip(),
                  rustc=subprocess.check_output(["rustc", "--version"], text=True).strip(),
                  cc=subprocess.check_output(["cc", "--version"], text=True).splitlines()[0],
                  go_module=(HERE / "go.mod").read_text(), results=records)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Raw results: {args.output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["demo", "test", "bench"])
    parser.add_argument("--interop-only", action="store_true", help="test the Blood and Go clients alone")
    parser.add_argument("--runs", type=int, default=8)
    parser.add_argument("--size", type=int, default=128)
    parser.add_argument("--latency", type=int, default=20000)
    parser.add_argument("--count", type=int, default=500000)
    parser.add_argument("--batch", type=int, default=128)
    parser.add_argument("--output", type=Path, default=HERE / "bin/results.json")
    args = parser.parse_args()
    if args.mode == "bench":
        check_outputs(parser, args.output)
    if args.interop_only and args.mode != "test":
        parser.error("--interop-only requires test mode")
    if not (args.runs >= 1 and 2 <= args.batch <= 4096 and 8 <= args.size
            and args.batch*args.size <= 1048576 and 1 <= args.latency <= 100000000
            and 1 <= args.count <= 100000000):
        parser.error("check counts, size >= 8, batch 2..4096 and size*batch <= 1 MiB")
    with server() as env:
        if args.mode == "demo":
            print(run(env, "Blood", "demo").decode(), end="")
        elif args.mode == "test":
            interop(env, interop_only=args.interop_only)
        else:
            benchmark(env, args)


if __name__ == "__main__":
    main()

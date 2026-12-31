"""Run the public-package samples on a disposable JetStream broker."""
import argparse
import subprocess
from pathlib import Path

from bench.run import SERVER, server
from broker import monitor

EXPECTED = {
    "core": "Hello from Blood!",
    "request": "blue has 7 in stock",
    "queue": "Drained 24 jobs from one queue group",
    "recovery": "Received before and after on the same subscription",
    "metrics": {
        "received_messages_total": 1,
        "published_messages_total": 1,
        "dropped_messages_total": 0,
        "reconnects_total": 0,
        "lost_events_total": 0,
        "pending_delivery_bytes": 0,
        "queued_commands": 0,
        "reserved_bytes": 0,
        'rejected_commands_total{reason="full"}': 0,
        'rejected_commands_total{reason="bytes"}': 1,
        'rejected_commands_total{reason="busy"}': 0,
    },
    "worker": "2 deliveries, one result at revision 1",
    "services": "A created 42, B created 43",
    "jetstream": "Confirmed order 42 at sequence 1",
    "publisher": "32 confirmations for 32 orders",
    "stores": "order 42 is paid",
}


def check_metrics(output, expected):
    """Check the sample's fixed metric names, bounded labels and values."""
    lines = iter(output.splitlines())
    family = ""
    for name, value in expected.items():
        key = "nats_client_" + name
        base = key.split("{", 1)[0]
        if base != family:
            family = base
            kind = "counter" if base.endswith("_total") else "gauge"
            if not next(lines, "").startswith(f"# HELP {base} ") or next(lines, "") != f"# TYPE {base} {kind}":
                raise RuntimeError(f"missing metric metadata for {base}")
        if next(lines, "") != f"{key} {value}":
            raise RuntimeError(f"incorrect sample for {key}")
    if next(lines, None) is not None or not output.endswith("\n"):
        raise RuntimeError("unexpected extra metrics or missing final newline")


def check_examples(binary, broker=SERVER, *, verbose=False):
    ports = {}
    with server(js=True, binary=broker, config='http: "127.0.0.1:-1"', published_ports=ports) as env:
        for mode, expected in EXPECTED.items():
            output = subprocess.check_output([binary.resolve(), mode], env=env, timeout=12, text=True)
            if mode == "metrics":
                check_metrics(output, expected)
            elif output.strip() != expected:
                raise RuntimeError(f"{mode} returned {output!r}, expected {expected!r}")
            # Inspect the broker independently of the Blood client. Buckets
            # and Object Stores are streams and must be gone on success too.
            state = monitor(ports["monitoring"][0], "/jsz")
            if state["streams"] or state["consumers"]:
                raise RuntimeError(f"{mode} left {state['streams']} streams and {state['consumers']} consumers")
            if verbose:
                detail = f"{len(expected)} metric samples" if mode == "metrics" else expected
                print(f"{mode} sample passed  {detail}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    check_examples(args.binary, verbose=True)


if __name__ == "__main__":
    main()

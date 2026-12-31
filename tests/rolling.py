"""Rehearse a three-node upgrade with a live Blood client per broker."""
import argparse
import json
import signal
import subprocess
from contextlib import ExitStack
from itertools import pairwise
from pathlib import Path

from broker import eventually, monitor
from cluster import cluster, ready
from support import VERIFY, execute, worker

CONFIG = 'http: "127.0.0.1:-1"\nlame_duck_grace_period: 250ms'
STREAM = dict(name="ROLLING", subjects=["rolling.*"], num_replicas=3, storage="file",
              duplicate_window=600_000_000_000)


def js(node, *args):
    return json.loads(execute(node.env, "js", *args, NATS_TIMEOUT_MS="1000", timeout=3).stdout)


def observe(node, path):
    return monitor(node.ports["monitoring"][0], path)


def quorum(nodes, clients=()):
    """Require a metadata leader, a stream leader and all expected followers."""
    live = {node.name: node for node in nodes}
    meta = observe(nodes[0], "/jsz").get("meta_cluster", {}).get("leader")
    if meta not in live:
        return False

    def caught_up(group):
        current = {replica["name"] for replica in group.get("replicas", [])
                   if replica.get("current") and not replica.get("offline")}
        current.add(group.get("leader"))
        return live.keys() <= current and group.get("leader") in live

    if not caught_up(observe(live[meta], "/jsz")["meta_cluster"]):
        return False
    if not caught_up(js(nodes[0], "stream", "info", "ROLLING").get("cluster") or {}):
        return False
    for client in clients:
        if not caught_up(js(nodes[0], "consumer", "info", "ROLLING", client).get("cluster") or {}):
            return False
    return meta


def subscriptions(nodes, clients):
    owners = {}
    for node in nodes:
        for conn in observe(node, "/connz?subs=1").get("connections") or []:
            client = conn.get("name", "").removeprefix("upgrade-")
            if client in clients and f"advance.{client}" in conn.get("subscriptions_list", []):
                owners[client] = node
    return owners if len(owners) == len(clients) else None


def exercise(nodes, clients, step):
    owners = eventually(lambda: subscriptions(nodes, clients))
    for index, name in enumerate(clients):
        node = owners[name]
        response = execute(node.env, "req", f"advance.{name}", step, NATS_RAW="1",
                           NATS_TIMEOUT_MS="10000", timeout=12)
        result = json.loads(response.stdout)
        expected = step * len(clients) + index + 1
        if result["sequence"] != expected or result["server"] != node.name:
            raise AssertionError(f"wrong sequence or server for {name} at step {step}: {result}")
        version = json.loads(execute(node.env, "info", NATS_JSON="1").stdout)["version"]
        if result["version"] != version:
            raise AssertionError(f"stale INFO for {name} at step {step}: {result}")
        if step == len(clients) + 1 and (not result["notices"] or not result["reconnects"]):
            raise AssertionError(f"missing lame duck notice or recovery for {name}: {result}")
    state = js(nodes[0], "stream", "info", "ROLLING")["state"]
    count = (step + 1) * len(clients)
    if (state["messages"], state["last_seq"]) != (count, count):
        raise AssertionError(f"expected {count} unique records after step {step}: {state}")


def upgrade(before, after):
    """Replace one binary at a time, leaving the original metadata leader last."""
    def version(binary):
        return subprocess.check_output([binary, "-v"], text=True).strip().split()[-1]

    def verify_version(node, expected):
        actual = observe(node, "/varz")["version"]
        if actual != expected.removeprefix("v"):
            raise AssertionError(f"expected {expected} on {node.name}, got {actual}")

    old, new = version(before), version(after)
    print(f"Rolling upgrade {old} to {new}", flush=True)
    with cluster(extra=CONFIG, binary=before) as nodes, ExitStack() as stack:
        eventually(lambda: js(nodes[0], "stream", "config", "create", json.dumps(STREAM)))
        eventually(lambda: quorum(nodes))
        clients = {}
        for node in nodes:
            verify_version(node, old)
            clients[node.name] = stack.enter_context(worker(
                node.env, "rolling", binary=VERIFY, ready=b"ready", NATS_WORKER=node.name,
                BLOOD_RT_LOCKDEP="strict",
            ))
        leader = eventually(lambda: quorum(nodes, clients))
        for step, node in enumerate(sorted(nodes, key=lambda item: item.name == leader), 1):
            node.proc.send_signal(signal.SIGUSR2)
            status = node.proc.wait(timeout=15)
            if status:
                raise RuntimeError(f"{node.name} failed graceful shutdown: {status}")
            node.stop()
            live = [member for member in nodes if member is not node]
            eventually(lambda live=live: quorum(live, clients))
            exercise(live, clients, step)
            node.start(binary=after)
            verify_version(node, new)
            eventually(lambda: ready(nodes) and quorum(nodes, clients))
            print(f"  {node.name} upgraded, stream and all three durables caught up", flush=True)
        exercise(nodes, clients, 4)
        for proc in clients.values():
            proc.wait(timeout=5)
        print("  15 unique deliveries, 12 duplicate publish retries, all acknowledgments confirmed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("servers", type=Path, nargs="+", help="oldest to newest executables")
    args = parser.parse_args()
    if len(args.servers) < 2:
        parser.error("provide at least two NATS Server binaries")
    for old, new in pairwise(args.servers):
        upgrade(old, new)

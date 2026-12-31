"""A private, replicated NATS cluster for failure and redelivery tests."""
import json
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path

from bench.run import SERVER
from broker import Broker, eventually, reserve_port
from support import execute


def ready(nodes):
    for node in nodes:
        node.check()
        info = json.loads(execute(node.env, "info", NATS_JSON="1", timeout=2).stdout)
        if info["server_count"] != len(nodes):
            return False
    # Discovering a route does not guarantee that JetStream is serving requests.
    execute(nodes[0].env, "js", "info", NATS_TIMEOUT_MS="500", timeout=2)
    return True


@contextmanager
def cluster(size=3, extra="", *, store_parent=None, cpus=None, binary=SERVER):
    with tempfile.TemporaryDirectory(dir=store_parent) as tmp, ExitStack() as stack:
        routes = [reserve_port(stack) for _ in range(size)]
        nodes = []
        for i in range(size):
            node = Broker(Path(tmp), i, reserve_port(stack), extra, routes, js=True,
                          name=f"node{i}", binary=binary, cpus=cpus, go_threads=None)
            nodes.append(node)
            stack.callback(node.stop)
            node.start()
        eventually(lambda: ready(nodes))
        yield nodes

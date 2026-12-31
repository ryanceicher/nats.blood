import json
import unittest

from cluster import cluster, eventually
from support import VERIFY, execute, read_line, worker


def inspect(env, *args):
    output = execute(env, "js", *args, NATS_TIMEOUT_MS="700", timeout=2)
    return json.loads(output.stdout)


def group_ready(details, count):
    group = details.get("cluster") or {}
    return (group.get("leader") and
            sum(r["current"] and not r["offline"] for r in group["replicas"]) >= count - 1)


class Cluster(unittest.TestCase):
    def test_object_reads_through_a_follower(self):
        with cluster() as nodes:
            env = nodes[0].env
            for bucket in ("DATA", "REFS"):
                config = json.dumps(dict(bucket=bucket, num_replicas=3, storage="memory"))
                eventually(lambda config=config: execute(env, "obj", "config", "create", config))
                eventually(lambda bucket=bucket: group_ready(inspect(env, "stream", "info", "OBJ_" + bucket), 3))
            leader = inspect(env, "stream", "info", "OBJ_DATA")["cluster"]["leader"]
            primary = next(node for node in nodes if node.name == leader)
            follower = next(node for node in nodes if node.name != leader)
            execute(primary.env, "obj", "put", "DATA", "latest", "-", NATS_LEADER_READS="1", data=b"original")
            execute(primary.env, "obj", "link", "REFS", "alias", "DATA", "latest", NATS_LEADER_READS="1")
            self.assertEqual(execute(follower.env, "obj", "get", "REFS", "alias", "-",
                                     NATS_LEADER_READS="1").stdout, b"original")
            execute(follower.env, "object-leader", binary=VERIFY, NATS_NEXT=primary.addr,
                    BLOOD_RT_LOCKDEP="strict", timeout=30)
            eventually(lambda: inspect(env, "stream", "info", "OBJ_DATA")["state"]["consumer_count"] == 0)

    def test_fresh_managed_pulls_across_routes(self):
        with cluster() as nodes:
            env = nodes[0].env
            cfg = dict(name="ROUTED", subjects=["route.item"], num_replicas=1, storage="memory")
            eventually(lambda: inspect(env, "stream", "config", "create", json.dumps(cfg)))
            leader = eventually(lambda: inspect(env, "stream", "info", "ROUTED")["cluster"].get("leader"))
            self.assertEqual(inspect(env, "pub", "route.item", "routed")["seq"], 1)
            peers = [n for n in nodes if n.name != leader]
            self.assertEqual(len(peers), 2)
            for node in peers:
                with self.subTest(peer=node.name):
                    execute(node.env, "js-fresh-routes", binary=VERIFY, timeout=30)
            self.assertEqual(inspect(env, "stream", "info", "ROUTED")["state"]["consumer_count"], 0)

    def test_shared_receipts_and_prefetch_after_leader_loss(self):
        with cluster() as nodes:
            cfg = dict(name="HA", subjects=["ha.*"], num_replicas=3, duplicate_window=120_000_000_000)
            eventually(lambda: inspect(nodes[0].env, "stream", "config", "create", json.dumps(cfg)))
            eventually(lambda: group_ready(inspect(nodes[0].env, "stream", "info", "HA"), 3))
            group = inspect(nodes[0].env, "stream", "info", "HA")["cluster"]
            leader = next(n for n in nodes if n.name == group["leader"])
            live = next(n for n in nodes if n != leader)
            with worker(leader.env, "shared-cluster", binary=VERIFY, ready=b"ready",
                        BLOOD_RT_LOCKDEP="strict") as p:
                leader.stop()
                self.assertEqual(read_line(p.stdout, timeout=7), b"reconnected\n")
                eventually(lambda: group_ready(inspect(live.env, "stream", "info", "HA"), 2))
                # Ordered recovery creates a new consumer. STREAM.INFO uses
                # the stream leader, but CREATE needs the metadata leader.
                eventually(lambda: "HA" in inspect(live.env, "stream", "list"))
                execute(live.env, "pub", "control.next", "go")
            leader.start()
            eventually(lambda: group_ready(inspect(leader.env, "stream", "info", "HA"), 3))
            state = inspect(leader.env, "stream", "info", "HA")["state"]
            self.assertEqual((state["messages"], state["last_seq"]), (33, 33))

    def test_leader_loss_and_replica_catchup(self):
        with cluster() as nodes:
            cfg = dict(name="HA", subjects=["ha.*"], num_replicas=3, allow_atomic=True)
            # A fresh cluster can expose its metadata API before all three
            # servers can place the first stream.
            eventually(lambda: inspect(nodes[0].env, "stream", "config", "create", json.dumps(cfg)))
            eventually(lambda: group_ready(inspect(nodes[0].env, "stream", "info", "HA"), 3))
            group = inspect(nodes[0].env, "stream", "info", "HA")["cluster"]
            leader = next(n for n in nodes if n.name == group["leader"])
            live = next(n for n in nodes if n != leader)
            with worker(leader.env, "cluster", binary=VERIFY, ready=b"ready") as p:
                leader.stop()
                self.assertEqual(read_line(p.stdout, timeout=6), b"reconnected\n")
                eventually(lambda: group_ready(inspect(live.env, "stream", "info", "HA"), 2))
                eventually(lambda: group_ready(inspect(live.env, "consumer", "info", "HA", "worker"), 2))
                execute(live.env, "pub", "control.continue", "go")
            leader.start()
            eventually(lambda: group_ready(inspect(leader.env, "stream", "info", "HA"), 3))
            details = inspect(leader.env, "stream", "info", "HA")
            self.assertEqual(details["state"]["messages"], 3)
            self.assertEqual(details["state"]["last_seq"], 3)
            self.assertTrue(details["cluster"]["traffic_account"])
            self.assertEqual(execute(leader.env, "js", "get", "HA", 3, NATS_RAW="1").stdout, b"three")


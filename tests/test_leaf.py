"""A hub and a leaf with separate local JetStream domains."""
import time
import unittest
from contextlib import ExitStack

from broker import monitor
from support import VERIFY, execute, server


class LeafNode(unittest.TestCase):
    def test_kv_write_through_and_offline_read(self):
        config = """
        jetstream { domain: HUB }
        leafnodes { host: 127.0.0.1, port: -1 }
        http: "127.0.0.1:-1"
        """
        with ExitStack() as hub_stack:
            ports = {}
            hub = hub_stack.enter_context(server(js=True, config=config, published_ports=ports))
            execute(hub, "kv", "create", "registry")
            execute(hub, "kv", "put", "registry", "version", "first")
            url = ports["monitoring"][0]
            listener = monitor(url, "/varz")["leaf"]
            self.assertEqual(listener["host"], "127.0.0.1")
            remote = f"leaf://127.0.0.1:{listener['port']}"
            leaf_config = 'jetstream { domain: LEAF }\nleafnodes { remotes: [{url: "' + remote + '"}] }'
            with server(js=True, config=leaf_config) as leaf:
                until = time.monotonic() + 4
                while monitor(url, "/leafz")["leafnodes"] == 0:
                    self.assertLess(time.monotonic(), until, "leaf never connected")
                    time.sleep(.01)
                execute(leaf, "js-kv-cross", binary=VERIFY, timeout=15)
                self.assertEqual(execute(hub, "kv", "get", "registry", "version", NATS_RAW="1").stdout, b"third")
                hub_stack.close()
                self.assertEqual(execute(leaf, "kv", "get", "offline", "version", NATS_RAW="1").stdout, b"third")
                execute(leaf, "kv", "get", "offline", "temp", error=b"Deleted")


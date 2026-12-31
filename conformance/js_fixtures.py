"""Private NATS accounts and JetStream domains used by the Blood ports."""
from contextlib import ExitStack, contextmanager

from bench.run import server
from broker import eventually, monitor
from servers import managed


def metadata_ready(views):
    """Only the metadata leader reports the progress of every replica."""
    leaders = {group.get("leader") for group in views.values()}
    if len(leaders) != 1:
        return False
    leader = leaders.pop()
    if leader not in views:
        return False
    current = {peer.get("name") for peer in views[leader].get("replicas") or []
               if peer.get("current") and not peer.get("offline")}
    return current == views.keys() - {leader}


def jetstream_cluster(tmp, size=3, *, resettable=False):
    def ready(nodes, env):
        urls = {node.name: node.ports["monitoring"][0] for node in nodes}
        for i, node in enumerate(nodes):
            env[f"PORT_MONITOR_{i}"] = urls[node.name]
        # A quorum can elect a leader before the last peer is available
        # for a three-replica stream. Check the whole cluster in one poll.
        eventually(lambda: metadata_ready({
            name: monitor(url, "/jsz").get("meta_cluster") or {} for name, url in urls.items()
        }))

    generation = 0

    def reset(command, nodes):
        nonlocal generation
        if command != "fresh":
            return False
        # Each Go subtest starts its own cluster. Keep the client and
        # route addresses but start fresh processes with empty stores.
        generation += 1
        for node in nodes:
            node.stop()
        for node in nodes:
            store = node.directory / "store"
            if store.exists():
                store.rename(node.directory / f"store-{generation}")
            node.start()
        ready(nodes, {})
        return True

    return managed(tmp, size, js=True, clustered=True, extra='http: "127.0.0.1:-1"',
                   on_ready=ready, on_control=reset if resettable else None)


@contextmanager
def account_limits():
    # A readiness check that calls INFO would perturb the initial API counters.
    enabled = 'accounts { A: {users: [{user: foo}], jetstream: enabled} }\nno_auth_user: foo'
    limits = """
    jetstream {domain: "test-domain"}
    accounts {
      A: {users: [{user: foo}], jetstream: {
        max_mem: 64MB, max_file: 32MB, max_streams: 10, max_consumers: 20,
        max_ack_pending: 100, memory_max_stream_bytes: 2048,
        store_max_stream_bytes: 4096, max_stream_bytes: true
      }}
    }
    no_auth_user: foo
    """
    disabled = enabled.replace("jetstream: enabled", "jetstream: disabled")
    with (server(js=True, config=enabled) as base, server(js=True, config=limits) as limited,
          server() as core, server(js=True, config=disabled) as off):
        yield dict(base, PORT_LIMITED=limited["NATS_ADDR"], PORT_DISABLED=off["NATS_ADDR"],
                   PORT_CORE=core["NATS_ADDR"])


# Service imports map a custom API prefix to the owner's JetStream API.
# Replies to the importing account use its custom inbox prefix.
KV_ACCOUNTS = """
accounts {
  A: {
    users: [{ user: a, password: a }]
    jetstream: enabled
    exports: [
      { service: '$JS.API.>' }
      { service: '$KV.>' }
      { stream: 'accI.>' }
    ]
  }
  I: {
    users: [{ user: i, password: i }]
    imports: [
      { service: { account: A, subject: '$JS.API.>' }, to: 'fromA.>' }
      { service: { account: A, subject: '$KV.>' }, to: 'fromA.$KV.>' }
      { stream: { account: A, subject: 'accI.>' } }
    ]
  }
}
no_auth_user: a
"""


@contextmanager
def leaf_pair():
    """Keep the leaf alive when the mirror test disconnects its origin."""
    config = """
    jetstream { domain: HUB }
    leafnodes { host: 127.0.0.1, port: -1 }
    http: "127.0.0.1:-1"
    """
    with ExitStack() as stack:
        ports = {}
        hub = stack.enter_context(server(js=True, config=config, published_ports=ports))
        url = ports["monitoring"][0]
        port = monitor(url, "/varz")["leaf"]["port"]
        leaf_cfg = ('jetstream { domain: LEAF }\n'
                    'leafnodes { remotes: [{ url: "leaf://127.0.0.1:%d" }] }' % port)
        with server(js=True, config=leaf_cfg) as leaf:
            eventually(lambda url=url: monitor(url, "/leafz")["leafnodes"] > 0)

            def control(command):
                if command != "stop 0":
                    raise ValueError(command)
                stack.close()

            yield dict(hub, PORT_LEAF=leaf["NATS_ADDR"]), control

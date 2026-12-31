"""Narrow Go controls for intermittent and timing-sensitive Blood cases."""
import json
import re
from collections import Counter, defaultdict

from catalog import subtests

FOCUS = {
    "alternates": (
        "jetstream/test/stream.TestStreamInfoAlternates",
        "test/js.TestJetStreamStreamInfoAlternates",
    ),
    "publish": (
        "jetstream/test/publish.TestPublishAsyncResetPendingOnReconnect",
        "test/js.TestPublishAsyncResetPendingOnReconnect",
    ),
    "subscribers": ("test/js.TestJetStream_ClusterMultipleSubscribe",),
    "limits": ("test/js.TestJetStreamPullSubscribeOptions",),
    "cluster": ("jetstream/test/pull.TestPullConsumerConsume_WithCluster",),
    "restart": (
        "jetstream/test/ordered.TestOrderedConsumerConsume",
        "jetstream/test/ordered.TestOrderedConsumerMessages",
        "jetstream/test/pull.TestPullConsumerMessages",
        "jetstream/test/pull.TestPullConsumerConsume",
        "jetstream/test/pull.TestPullConsumerConsume_WithCluster",
    ),
    "delivery": (
        "jetstream/test/consumer.TestConsumerPrioritized",
        "jetstream/test/kv.TestKeyValueWatchContext",
        "jetstream/test/kv.TestKeyValueCrossAccounts",
        "test/kv.TestKeyValueWatchContext",
        "test/kv.TestKeyValueCrossAccounts",
        "test/kv.TestListKeysFromPurgedStream",
        "micro/test/service.TestServiceSlowConsumerOnEndpoint",
        "micro/test/service.TestEndpointPendingLimits",
    ),
}

RESTART = "server_(shutdown|restart)"


def go_selection(focus):
    cases = FOCUS[focus]
    names = sorted({k.rsplit(".", 1)[1] for k in cases})
    pattern = "^(" + "|".join(names) + ")$"
    if focus == "restart":
        pattern += "/" + RESTART
    return pattern, sorted({"./" + k.rpartition("/")[0] for k in cases})


def expected_names(focus):
    return {key: {name for name in subtests().get(key, ())
                  if focus != "restart" or re.search(RESTART, name)}
            for key in FOCUS[focus]}


def read_focus(events, ids, focus, repeat):
    """Require a start and a terminal result for every expected repetition."""
    names = expected_names(focus)
    expected = {(k, s) for k, children in names.items() for s in ["", *children]}
    started = Counter()
    outcomes = defaultdict(Counter)
    for line in events:
        row = json.loads(line)
        if not row.get("Test") or row["Action"] not in {"run", "pass", "fail", "skip"}:
            continue
        parent, _, child = row["Test"].partition("/")
        item = ids[(row["Package"], parent)], child
        if item not in expected:
            raise ValueError(f"unexpected Go test {item}")
        if row["Action"] == "run":
            if started[item] != sum(outcomes[item].values()):
                raise ValueError(f"overlapping Go results {item}")
            started[item] += 1
        else:
            outcomes[item][row["Action"]] += 1
            if started[item] != sum(outcomes[item].values()):
                raise ValueError(f"Go terminal result without a start {item}")
    for item in expected:
        if started[item] != repeat or sum(outcomes[item].values()) != repeat:
            raise ValueError(f"incomplete Go control {item}, {outcomes[item]} over {repeat} runs")
    return {k: dict(counts=outcomes[k, ""], subtests={s: outcomes[k, s] for s in sorted(children)})
            for k, children in names.items()}

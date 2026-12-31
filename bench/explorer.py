"""Build an offline chart from the same validated groups as the report."""
import json
from pathlib import Path
from statistics import median

from suite import OFFICIAL_COMPARISON

TEMPLATE = Path(__file__).with_name("explorer.html.in")
METRICS = ("msg_s", "cpu_ns_per_msg", "rss_kib", "p50_us", "p99_us")


def span(rows, metric):
    values = [r[metric] for r in rows]
    scale = 1024 if metric == "rss_kib" else 1
    return [round(f(values) / scale, 4) for f in (min, median, max)]


def series(groups, leader=None):
    result = []
    for case, group in groups.items():
        metrics = METRICS if case.batch == 1 or case.mode == "parallel" else METRICS[:3]
        clients = []
        for name in OFFICIAL_COMPARISON:
            rows = [row for row in group[name].values()
                    if leader is None or (row["entry_node"] == row["leader"]) == leader]
            values = [span(rows, m) for m in metrics] if rows else []
            clients.append([name, len(rows), values])
        result.append([case.mode, case.size, case.batch, clients])
    return result


def render_html(main, cross, replicated):
    profiles = {
        "TCP · memory": series(main["suite"]),
        "TLS · file": series(main["secure"]),
        "TCP · file": series(cross["tcp-file"]),
        "TLS · memory": series(cross["tls-memory"]),
        "3 replicas · all routes": series(replicated),
        "3 replicas · leader": series(replicated, True),
        "3 replicas · follower": series(replicated, False),
    }
    encoded = json.dumps(profiles, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return TEMPLATE.read_text().replace("/*BENCHMARK_DATA*/", encoded)

"""Render the saved outcomes as an offline, searchable conformance report."""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from urllib.parse import quote

from catalog import HERE, ROOT, UPSTREAM, WORK, discover, inventory
from results import load_report, regressions
from snapshot import group

sys.path.insert(0, str(ROOT))
from bench.run import check_outputs

LABELS = {
    "pass": "Passed", "fail": "Failed", "partial": "Partial", "unstable": "Intermittent",
    "skip": "Skipped", "error": "Runner error", "timeout": "Timed out",
    "missing": "Missing", "unreached": "Unreached",
}

BARS = """
:root {
  --pass:var(--success); --fail:var(--destructive); --partial:var(--warning);
  --unstable:var(--info); --skip:var(--muted-foreground);
  --error:var(--destructive); --timeout:var(--destructive);
  --missing:var(--muted-foreground); --unreached:var(--muted-foreground)
}
.chart, .legend { font-size:13px; line-height:1.4; font-variant-numeric:tabular-nums }
.legend { display:flex; flex-wrap:wrap; gap:5px 15px; margin-bottom:12px }
.legend span { display:flex; align-items:center; gap:6px }
.legend i { width:9px; height:9px; border-radius:2px }
.chart .entry { display:grid; grid-template-columns:145px minmax(55px,1fr) 78px;
                gap:10px; height:29px; align-items:center }
.chart .entry strong { font-weight:550; text-align:right }
.chart .band { display:flex; height:12px; border-radius:3px; overflow:hidden }
.chart .entry:first-child { border-bottom:1px solid var(--border); font-weight:600;
                           padding-bottom:6px; margin-bottom:5px }
.chart .entry:first-child .band { height:16px }
.chart .head { color:var(--muted-foreground); font-size:12px; display:flex; justify-content:space-between }
.chart .head strong { font-weight:500 }
.comparison .entry { grid-template-columns:145px minmax(55px,1fr) 118px }
.comparison .head { margin-bottom:5px }
.comparison .band i { min-width:1px }
@media (max-width:470px) {
  .chart, .legend { font-size:12px }
  .chart .entry { grid-template-columns:120px minmax(50px,1fr) 59px; gap:6px }
  .comparison .entry { grid-template-columns:119px minmax(15px,1fr) 99px }
  .comparison .head { font-size:11px }
}
"""


def groups(report):
    areas = defaultdict(Counter)
    for key, row in report["tests"].items():
        areas[group(key)][row["status"]] += 1
    return sorted(areas.items(), key=lambda p: -sum(p[1].values()))


def markdown_table(report):
    statuses = [s for s in LABELS if report["counts"].get(s)]
    rows = ["| Upstream area | " + " | ".join(LABELS[s] for s in statuses) + " | Total |",
            "| --- |" + " ---: |" * (len(statuses) + 1)]
    for name, amounts in [*groups(report), ("All functions", report["counts"])]:
        fields = [name, *[str(amounts.get(s, 0)) for s in statuses], str(sum(amounts.values()))]
        if name == "All functions":
            fields = [f"**{value}**" for value in fields]
        rows.append("| " + " | ".join(fields) + " |")
    return "\n".join(rows)


def chart(report):
    counts = report["counts"]
    statuses = [s for s in LABELS if counts.get(s)]
    legend = "".join(f'<span><i style="background:var(--{s})"></i>{counts[s]} {LABELS[s].lower()}</span>'
                     for s in statuses)
    rows = []
    for name, amounts in [("All tests", counts), *groups(report)]:
        total = sum(amounts.values())
        segments = "".join(f'<i style="flex:{amounts[s]};background:var(--{s})"></i>'
                           for s in statuses if amounts.get(s))
        caption = ", ".join(f"{amounts.get(s, 0)} {LABELS[s].lower()}" for s in statuses)
        rows.append(f'<div class="entry" title="{caption}"><span>{escape(name)}</span>'
                    f'<span class="band" role="img" aria-label="{caption}">{segments}</span>'
                    f'<strong>{amounts.get("pass", 0)} / {total}</strong></div>')
    return (f'<div class="legend">{legend}</div><div class="chart">'
            '<div class="head"><span>nats.go v1.56.0</span><strong>Passed / total</strong></div>'
            f'<div>{"".join(rows)}</div></div>')


def comparison_chart(report, previous):
    """Compare the same active tests, even when rendering a filtered run."""
    totals = Counter()
    areas = defaultdict(Counter)
    for key, result in report["tests"].items():
        before = previous["tests"][key]["status"]
        after = result["status"]
        if (before == "skip") != (after == "skip"):
            # The two fractions have different denominators.
            return chart(report)
        if after == "skip":
            continue
        if before == "pass":
            label = "kept" if after == "pass" else "lost"
        else:
            label = "gained" if after == "pass" else "open"
        totals[label] += 1
        areas[group(key)][label] += 1
    if not totals:
        return chart(report)
    categories = {"kept": ("Passed both", "info"), "gained": ("New passes", "pass"),
                  "lost": ("Lost passes", "fail"), "open": ("Still open", "partial")}
    legend = "".join(f'<span><i style="background:var(--{color})"></i>{totals[key]} {text.lower()}</span>'
                     for key, (text, color) in categories.items() if totals[key])
    rows = []
    ordered = sorted(areas.items(), key=lambda p: -sum(p[1].values()))
    for name, counts in [("All active tests", totals), *ordered]:
        n = sum(counts.values())
        old, new = counts["kept"] + counts["lost"], counts["kept"] + counts["gained"]
        caption = f"{name} · {old} of {n} passed before, {new} of {n} now"
        bars = "".join(f'<i style="flex:{counts[key]};background:var(--{color})"></i>'
                       for key, (_, color) in categories.items() if counts[key])
        rows.append(f'<div class="entry" title="{escape(caption)}"><span>{escape(name)}</span>'
                    f'<span class="band" role="img" aria-label="{escape(caption)}">{bars}</span>'
                    f'<strong>{old} → {new} / {n}</strong></div>')
    skipped = report["counts"].get("skip", 0)
    note = f" · {skipped} skipped" if skipped else ""
    return (f'<div class="legend">{legend}</div><div class="chart comparison">'
            f'<div class="head"><span>nats.go v1.56.0{note}</span><strong>Before → now / active</strong></div>'
            f'<div>{"".join(rows)}</div></div>')


def overview(report, previous=None):
    # Use the host's palette in the inline chart.
    content = comparison_chart(report, previous) if previous is not None else chart(report)
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<style>{BARS}</style><body>{content}</body></html>')


def prior_outcome(previous, key, result):
    """A previous run may have a different port, but must name the same Go test."""
    old = previous["tests"][key]
    def diagnostic(row):
        return row.get("detail", "") or row.get("port", {}).get("partial", "")

    issues = list(regressions({key: old}, {key: result}))
    before = dict(status=old["status"], detail=diagnostic(old), regression=bool(issues))
    children = old.get("subtests", {})
    before["changed"] = {name: [entry["status"], diagnostic(entry)]
                         for name, entry in children.items()
                         if entry["status"] != result.get("subtests", {}).get(name, {}).get("status")}
    return before


def payload(report, folder, previous=None):
    if previous is not None:
        for field in ("upstream", "inventory_sha256", "subtests_sha256", "stress"):
            if previous[field] != report[field]:
                raise ValueError(f"cannot compare reports with different {field}")
        if not report["tests"].keys() <= previous["tests"].keys():
            raise ValueError("baseline is missing selected tests")
    registry = inventory()
    locations = discover(registry)
    prefix = "https://github.com/nats-io/nats.go/blob/" + UPSTREAM.split("@")[1]
    controls = report.get("controls", [])
    tests = []
    for key, result in report["tests"].items():
        upstream = registry[key]
        source = f"{prefix}/{upstream['file']}#L{upstream['line']}-L{upstream['end']}"
        local = ""
        entry = {k: result[k] for k in ("status", "detail", "counts", "by_run", "port") if k in result}
        port = entry.get("port")
        if port:
            # A saved run may predate a move. Resolve links by the stable Go ID
            # without changing the recorded fixture, outcome or limitations.
            if key in locations:
                current = locations[key]
                port = entry["port"] = dict(port, file=current.file, line=current.line)
            relative = Path(os.path.relpath(HERE / port["file"], folder)).as_posix()
            local = quote(relative) + f"#L{port['line']}"
        entry["subtests"] = [[name, row["status"], row.get("detail", ""), row.get("counts"), row.get("by_run")]
                             for name, row in result.get("subtests", {}).items()]
        entry.update(key=key, group=group(key), source=source, local=local)
        if previous is not None:
            entry["prior"] = prior_outcome(previous, key, result)
        if controls:
            entry["go"] = ["fail" if key in c.get("failed", {}) else "skip" if key in c["skipped"] else "pass"
                           for c in controls]
        tests.append(entry)
    runs = report.get("runs") or [dict(started=report["started"], flags=report["flags"],
                                      repetitions=len(report["rounds"]), jobs=report["jobs"],
                                      selection="selected tests")]
    return dict(labels=LABELS, tests=tests, runs=runs, controls=controls, focused=report.get("focused", []),
                **{k: report[k] for k in ("compiler", "server", "stress", "counts", "nested",
                                          "client_sha256", "ports_sha256", "inventory_sha256")})


def explorer(report, folder, previous=None):
    template = (HERE / "explorer.html.in").read_text()
    # Treat all process diagnostics and server responses as untrusted text.
    data = json.dumps(payload(report, folder, previous), ensure_ascii=False, separators=(",", ":"))
    data = data.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    display = chart(report)
    if previous is not None:
        change = comparison_chart(report, previous)
        if change != display:
            display = (f'<div id="areaChange">{change}</div>'
                       f'<div id="areaStatus" hidden>{display}</div>')
    return (template.replace("/* BARS */", BARS).replace("<!-- CHART -->", display)
            .replace("<!-- DATA -->", data))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", nargs="?", type=Path, default=HERE / "current.json")
    cli.add_argument("--against", type=Path, help="compare outcomes with an earlier run of this inventory")
    cli.add_argument("--output", type=Path, default=WORK / "report.html")
    cli.add_argument("--overview", type=Path, help="also emit a compact chart for inline display")
    cli.add_argument("--table", action="store_true", help="print a Markdown table instead of writing HTML")
    args = cli.parse_args()
    if args.against is None and args.input.resolve() == (HERE / "current.json").resolve():
        args.against = HERE / "baseline.json"
    paths = [p for p in (args.input, args.output, args.overview, args.against) if p]
    if len({p.resolve() for p in paths}) != len(paths):
        cli.error("use distinct input and output paths")
    report = load_report(args.input)
    if args.table:
        print(markdown_table(report))
        return
    check_outputs(cli, args.output, args.overview)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    try:
        prior = load_report(args.against) if args.against else None
        page = explorer(report, args.output.parent, prior)
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    args.output.write_text(page)
    print(f"Report in {args.output}")
    if args.overview:
        args.overview.parent.mkdir(exist_ok=True, parents=True)
        args.overview.write_text(overview(report, prior))


if __name__ == "__main__":
    main()

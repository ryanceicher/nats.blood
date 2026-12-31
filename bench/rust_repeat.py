"""Repeat material throughput and p99 changes and resource increases on the same builds."""
import argparse
import json
from pathlib import Path

import rust_compare
from report import Case, check, middle
from run import check_outputs
from rust_matrix import PROFILES
from suite import PROGRAMS

PRIMARY = ("tcp", "tls")
BAND = 0.05


def signals(group):
    # Keep the rule symmetric for rate and latency. Additional resource
    # checks focus on regressions. Zero means the test did not sample latency.
    result = []
    for metric in ("msg_s", "p99_us", "cpu_ns_per_msg", "rss_kib"):
        prior = middle(group, "Before", metric)
        if not prior:
            continue
        ratio = middle(group, "Blood", metric) / prior
        if ratio > 1 + BAND or (metric in ("msg_s", "p99_us") and ratio < 1 - BAND):
            result.append(metric)
    return result


def chosen(profile, groups):
    # Reverse the case order for a second pass later in the session.
    return [c for c in reversed(profile.cases()) if signals(groups[Case(*c[:3])])]


def repeat(args, name):
    profile = PROFILES[name]
    main = json.loads((args.input / f"{name}.json").read_text())
    groups = rust_compare.validate(main)
    config = main["inputs"]
    check(main["cases"] == [list(c) for c in profile.cases()], f"expected the full {name} comparison")
    path = args.input / f"repeat-{name}.json"
    options = argparse.Namespace(**profile.settings(), output=path, blood=args.blood, before=args.before,
                                 client_cpus=config["client_cpus"], server_cpus=config["server_cpus"],
                                 resume=args.resume and path.exists())
    programs = rust_compare.client_paths(options)
    check(config == rust_compare.inputs(options, programs), f"{name} measurement inputs have changed")
    cases = chosen(profile, groups)
    if not cases:
        print(f"No {name} cases above the repeat threshold")
        return
    options.runs *= 2
    if options.resume:
        raw = json.loads(path.read_text())
        if raw["complete"]:
            check(raw["inputs"] == dict(config, runs=options.runs), f"{name} repeat inputs changed")
            check(raw["cases"] == [list(c) for c in cases], f"{name} repeat selection changed")
            rust_compare.validate(raw)
            print(f"{name} repeat verified, already complete")
            return
    print(f"Repeating {len(cases)} {name} cases, {options.runs} runs per client", flush=True)
    rust_compare.run(options, cases, programs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="directory with completed tcp.json and tls.json")
    parser.add_argument("--blood", type=Path, default=PROGRAMS["Blood"])
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    check_outputs(parser, *(args.input / f"repeat-{name}.json" for name in PRIMARY))
    for name in PRIMARY:
        repeat(args, name)


if __name__ == "__main__":
    main()

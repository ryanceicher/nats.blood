"""Compare async-nats and the current Blood client against a previous build."""
import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import rust_compare
from matrix import CROSS_MODES
from report import check
from run import check_outputs, cpu_list
from suite import PROGRAMS


@dataclass(frozen=True)
class Profile:
    tls: bool
    rust_profile: str = "full-lto"
    workers: int = 0
    cross: bool = False

    @property
    def primary(self):
        return self.rust_profile == "full-lto" and not self.workers and not self.cross

    def settings(self):
        return dict(tls=self.tls, storage="file" if self.tls != self.cross else "memory",
                    rust_profile=self.rust_profile, tokio_workers=self.workers,
                    runs=12 if self.primary else 6, blood_threads=None,
                    quick=False, group="all", mode=CROSS_MODES if self.cross else None, size=None, batch=None)

    def cases(self):
        return rust_compare.choose(argparse.Namespace(**self.settings()))


PROFILES = {
    "tcp": Profile(False),
    "tls": Profile(True),
    "tcp-stock": Profile(False, "stock"),
    "tls-stock": Profile(True, "stock"),
    "tcp-pool": Profile(False, workers=4),
    "tls-pool": Profile(True, workers=4),
    "tcp-stock-pool": Profile(False, "stock", workers=4),
    "tls-stock-pool": Profile(True, "stock", workers=4),
    "tcp-file": Profile(False, cross=True),
    "tls-memory": Profile(True, cross=True),
}


def measure_all(args):
    for name, profile in PROFILES.items():
        file = args.output / f"{name}.json"
        options = argparse.Namespace(**profile.settings(), output=file, blood=args.blood,
                                     before=args.before if profile.primary else None,
                                     client_cpus=args.client_cpus, server_cpus=args.server_cpus,
                                     resume=args.resume and file.exists())
        programs = rust_compare.client_paths(options)
        if options.resume:
            saved = json.loads(file.read_text())
            if saved["complete"]:
                check(saved["inputs"] == rust_compare.inputs(options, programs), f"changed {name} inputs")
                check(saved["cases"] == [list(c) for c in profile.cases()], f"changed {name} workloads")
                rust_compare.validate(saved)
                print(f"{name} verified, already complete", flush=True)
                continue
        print(f"Measuring {name}", flush=True)
        rust_compare.run(options, profile.cases(), programs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new directory outside Git or under dist/")
    parser.add_argument("--blood", type=Path, default=PROGRAMS["Blood"])
    parser.add_argument("--before", type=Path, required=True, help="the same CLI built with the earlier library")
    parser.add_argument("--client-cpus", required=True, type=cpu_list)
    parser.add_argument("--server-cpus", required=True, type=cpu_list)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    check_outputs(parser, args.output)
    if set(args.client_cpus) & set(args.server_cpus):
        parser.error("client and server CPU sets must be disjoint")
    if args.output.exists() and not args.resume:
        parser.error("use a new directory or --resume")
    if args.resume and not (args.output / "tcp.json").is_file():
        parser.error("no matrix to resume")
    if not args.blood.is_file() or not args.before.is_file() or args.before.samefile(args.blood):
        parser.error("--before requires a separate build with the original library")
    measure_all(args)


if __name__ == "__main__":
    main()

"""Check the paired runner and smoke-test the two real clients with --live."""
import argparse
import socket
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

import allocations
import rust_compare
import rust_matrix
import rust_repeat
import rust_report
from run import server
from suite import PROGRAMS, TRAFFIC_MODES, measure, order

LIVE = "--live" in sys.argv
if LIVE:
    sys.argv.remove("--live")


class ComparisonTests(unittest.TestCase):
    def test_failed_checkpoint_preserves_previous_trials_and_removes_temp_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "trials.json"
            rust_compare.checkpoint(path, {"results": []})
            rust_compare.checkpoint(path, {"results": [1]})
            with self.assertRaises(ValueError):
                rust_compare.checkpoint(path, {"results": [float("nan")]})
            self.assertEqual(path.read_bytes(), b'{"results":[1]}\n')
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_runtime_totals(self):
        stats = b"blood.profile.stats.v1\t420\t12345\t1\n"
        self.assertEqual(allocations.counters(stats), dict(heap_allocs=420, heap_bytes=12345))
        for invalid in (b"", stats * 2, stats[:-2], stats.replace(b"v1", b"v2"),
                        stats.replace(b"420", b"-1"), stats.replace(b"12345", b"419")):
            with self.assertRaises(ValueError):
                allocations.counters(invalid)

    def test_profiles_cover_both_runtimes_and_storage_controls(self):
        matrix = rust_matrix.PROFILES
        full = matrix["tcp"].cases()
        stores = [case for case in full if case[0] in rust_matrix.CROSS_MODES]
        self.assertEqual(len(stores), 45)
        for tls in (True, False):
            profiles = [profile for profile in matrix.values() if profile.tls == tls]
            self.assertEqual(sum(p.primary for p in profiles), 1)
            self.assertEqual(sum(p.cross for p in profiles), 1)
            self.assertEqual({(p.rust_profile, p.workers) for p in profiles if not p.cross},
                             {("stock", 0), ("stock", 4), ("full-lto", 0), ("full-lto", 4)})
            for profile in profiles:
                self.assertEqual(profile.cases(), stores if profile.cross else full)
                self.assertEqual(profile.settings()["storage"] == "file", tls != profile.cross)
                self.assertEqual(profile.settings()["runs"], 12 if profile.primary else 6)

    def test_report_keeps_pairs_and_band_edges(self):
        def group(rate):
            return {"Blood": {1: dict(msg_s=rate - 1, p99_us=0), 2: dict(msg_s=rate + 1, p99_us=0)},
                    "Rust": {2: dict(msg_s=102, p99_us=0), 1: dict(msg_s=98, p99_us=0)}}

        groups = [group(value) for value in (94, 95, 100, 105, 106)]
        self.assertEqual(rust_report.band_counts(groups), (1, 3, 1))
        self.assertEqual(rust_report.faster_pairs(group(99), "Rust"), 0)
        self.assertEqual(rust_report.faster_pairs(group(100), "Rust"), 1)
        self.assertEqual(rust_report.lower_count(groups, "p99_us", "Rust"), "0/0")
        self.assertEqual(rust_report.span(group(100.00007), "Blood", "msg_s")[1], 100.00007)
        modes = [mode for family in rust_report.FAMILIES.values() for mode in family]
        self.assertCountEqual(modes, {case[0] for case in rust_matrix.PROFILES["tcp"].cases()})

    def test_repeat_selection_checks_both_directions(self):
        base = dict(msg_s=100, p99_us=0, cpu_ns_per_msg=100, rss_kib=100)

        def selected(**changes):
            return rust_repeat.signals({"Blood": {1: dict(base, **changes)}, "Before": {1: base}})

        self.assertEqual(selected(msg_s=105, cpu_ns_per_msg=105, rss_kib=80), [])
        self.assertEqual(selected(msg_s=94, rss_kib=106), ["msg_s", "rss_kib"])
        base["p99_us"] = 40
        self.assertEqual(selected(msg_s=106, p99_us=37), ["msg_s", "p99_us"])
        self.assertEqual(selected(p99_us=43, cpu_ns_per_msg=106), ["p99_us", "cpu_ns_per_msg"])

    def test_report_rejects_changed_inputs(self):
        runs = {}
        for name, profile in rust_matrix.PROFILES.items():
            binaries = dict(Blood="candidate", Rust=profile.rust_profile)
            if profile.primary:
                binaries["Before"] = "previous"
            config = dict(profile.settings(), source="revision", platform="Linux", cpu="host", affinity=[0, 1],
                          client_cpus=[0], server_cpus=[1], files_sha256={}, versions={}, binaries_sha256=binaries,
                          storage_filesystem="btrfs")
            runs[name] = rust_report.Experiment({}, config, "", "", "", 0)
        rust_report.check_consistency(runs)
        for name, key, val in (("tls", "source", "other"), ("tcp", "client_cpus", [2]),
                               ("tls-stock", "storage_filesystem", "tmpfs")):
            changed = deepcopy(runs)
            changed[name].inputs[key] = val
            with self.assertRaises(ValueError):
                rust_report.check_consistency(changed)
        for name, key in (("tcp-stock", "Rust"), ("tls", "Blood"), ("tls", "Before")):
            changed = deepcopy(runs)
            changed[name].inputs["binaries_sha256"][key] = "changed"
            with self.assertRaises(ValueError):
                rust_report.check_consistency(changed)

    def test_sustained_trials_use_the_same_cases_for_longer(self):
        base = {c[:3]: c[3] for c in rust_matrix.PROFILES["tcp"].cases()}
        self.assertEqual(len(rust_compare.SUSTAINED), 17)
        for quick in (False, True):
            options = argparse.Namespace(group="sustained", quick=quick, mode=None, size=None, batch=None)
            cases = rust_compare.choose(options)
            self.assertCountEqual([c[:3] for c in cases], list(rust_compare.SUSTAINED))
            for row in cases:
                case, count = row[:3], row[3]
                self.assertEqual(count, base[case] * rust_compare.SUSTAINED[case] // (5 if quick else 1))
                self.assertGreater(count, base[case])
                if case[0] in rust_matrix.CROSS_MODES:
                    self.assertLessEqual(count, 1_000_000)
                    self.assertLessEqual(case[1] * count, 128 * 1048576)
            options.mode, options.batch = ["parallel"], [4]
            self.assertEqual(len(rust_compare.choose(options)), 2)

    def test_cases_fit_both_clients(self):
        for quick in (False, True):
            cases = list(rust_compare.selection(argparse.Namespace(quick=quick, group="all")))
            self.assertEqual(len(cases), 144)
            self.assertEqual(len(cases), len(set(c[:3] for c in cases)))
            counts = Counter(mode for mode, *_ in cases)
            for mode in TRAFFIC_MODES:
                self.assertGreater(counts[mode], 1)
            for mode, size, width, count in cases:
                self.assertLessEqual(size * width, 262144 if mode == "fanout" else 1048576)
                self.assertGreater(count, 0)
                if mode == "parallel":
                    self.assertLessEqual(width, min(count, 128))
                if mode in ("pub", "pull", "round"):
                    self.assertLessEqual(size * count, 128 * 1048576)

    def valid_report(self):
        names = ["Blood", "Rust", "Before"]
        hashes = {n: "a" * 64 for n in [*names, "measure", "responder", "server"]}
        config = dict(runs=6, quick=False, group="all", programs=names, binaries_sha256=hashes,
                      client_cpus=[0], server_cpus=[1])
        rows = [dict(mode="core", size=128, batch=1, count=30000, program=program, slot=i+1, run=r+1,
                     elapsed_ns=300000000, msg_s=100000, p50_us=9, p99_us=12, rss_kib=8000,
                     user_s=0.03, system_s=0.03, cpu_ns_per_msg=2000)
                for r in range(6) for i, program in enumerate(order(names, r))]
        return dict(schema=1, complete=True, inputs=config, cases=[["core", 128, 1, 30000]], results=rows)

    def test_reject_incomplete_or_inconsistent_data(self):
        full = self.valid_report()
        config, rows = full["inputs"], full["results"]
        self.assertEqual(len(rust_compare.validate(full)), 1)
        for invalid in [dict(full, complete=False), dict(full, results=rows[:-1]),
                        dict(full, cases=full["cases"]*2), dict(full, inputs=dict(config, server_cpus=[0]))]:
            with self.assertRaises(ValueError):
                rust_compare.validate(invalid)
        for field in ("count", "msg_s", "cpu_ns_per_msg", "p99_us", "slot", "run"):
            corrupted = deepcopy(full)
            corrupted["results"][0][field] = 0
            with self.assertRaises(ValueError):
                rust_compare.validate(corrupted)

    def test_offline_report_embeds_individual_trials(self):
        data = self.valid_report()
        groups = rust_compare.validate(data)
        run = rust_report.Experiment(groups, data["inputs"], "", "", "", 0)
        html = rust_report.render_html({"tcp": run})
        self.assertIn('"trials":{"Blood":[', html)
        self.assertNotIn("__MEASUREMENTS__", html)

    def test_resume_only_matching_complete_case_prefix(self):
        report = self.valid_report()
        config, rows = report["inputs"], report["results"]
        cases = report["cases"] + [["rpc", 128, 1, 12000]]
        partial = dict(report, cases=cases, complete=False)
        self.assertEqual(rust_compare.resume_index(partial, config, cases), 1)
        self.assertEqual(rust_compare.resume_index(dict(partial, results=[]), config, cases), 0)
        for changed in [dict(partial, complete=True), dict(partial, cases=cases[::-1]),
                        dict(partial, inputs=dict(config, runs=12)), dict(partial, results=rows[:-1]),
                        dict(partial, results=rows[1:] + rows[-1:]), dict(partial, results=rows * 2)]:
            with self.assertRaises(ValueError):
                rust_compare.resume_index(changed, config, cases)

    @unittest.skipUnless(LIVE, "requires the two clients and a broker")
    def test_variable_payloads_match_on_the_wire(self):
        # One complete measured cycle. An independent subscriber checks
        # both the warmup and timed sequence, including each byte length.
        for name in ("Blood", "Rust"):
            with self.subTest(client=name), server() as env:
                host, port = env["NATS_ADDR"].split(":")
                with socket.create_connection((host, int(port)), timeout=5) as conn, conn.makefile("rb") as stream:
                    self.assertTrue(stream.readline().startswith(b"INFO "))
                    conn.sendall(b'CONNECT {"verbose":false}\r\nSUB bench.loop 1\r\nPING\r\n')
                    self.assertEqual(stream.readline(), b"PONG\r\n")
                    command = [PROGRAMS[name], "traffic", "varying", "257", "264", "31"]
                    subprocess.run(command, env=env, check=True, stdout=subprocess.PIPE, timeout=10)
                    for seq in [*range(257, 257 + 1025), *range(257)]:
                        size = 8 + seq * 73 % 257
                        self.assertEqual(stream.readline(), f"MSG bench.loop 1 {size}\r\n".encode())
                        expected = seq.to_bytes(8, "little") + b"x" * (size - 8) + b"\r\n"
                        self.assertEqual(stream.read(size + 2), expected)

    @unittest.skipUnless(LIVE, "requires the two clients and a broker")
    def test_multiple_groups_and_partial_tail(self):
        args = argparse.Namespace(server_cpus=None, client_cpus=None, tokio_workers=0, storage="memory")
        for mode in TRAFFIC_MODES:
            for name in ("Blood", "Rust"):
                for batch in (1, 7):
                    with self.subTest(mode=mode, name=name, batch=batch):
                        row = measure(args, name, mode, 128, batch, 31, (None, {}), program=PROGRAMS[name])
                        self.assertEqual(row["count"], 31)
                        self.assertEqual(row["p99_us"] > 0, batch == 1)


if __name__ == "__main__":
    unittest.main()

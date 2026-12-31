"""Sanity checks for trial order, report validation and CPU accounting."""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from itertools import pairwise, permutations
from pathlib import Path
from unittest.mock import patch

import evidence
import matrix
import run as runner
from compare import trial_medians
from explorer import render_html, series
from report import Case, change_label, checked_rows, fastest, middle, paired_ratio, ratio, report_args
from suite import OFFICIAL_COMPARISON, order


class ReportTests(unittest.TestCase):
    def test_changes_smaller_than_display_precision(self):
        for factor in (1, 0.9996, 1.0004):
            self.assertEqual(change_label(factor), "0.0%")
        self.assertEqual(change_label(0.999), "-0.1%")
        self.assertEqual(change_label(1.001), "+0.1%")

    def test_paired_change_survives_a_shift_in_host_speed(self):
        before = {i: {"msg_s": rate} for i, rate in enumerate([200, 200, 200, 100])}
        after = {i: {"msg_s": rate} for i, rate in reversed(list(enumerate([200, 200, 100, 100])))}
        self.assertEqual(paired_ratio(before, after), 1)
        del after[0]
        with self.assertRaisesRegex(ValueError, "unmatched"):
            paired_ratio(before, after)

    def test_balanced_order(self):
        for n in (2, 3, 4):
            names = OFFICIAL_COMPARISON[:n]
            runs = [order(names, i) for i in range(2 * n)]
            for slot in zip(*runs, strict=True):
                self.assertEqual(Counter(slot), {name: 2 for name in names})
            adjacent = Counter(pair for run in runs for pair in pairwise(run))
            self.assertEqual(adjacent, {pair: 2 for pair in permutations(names, 2)})

    def setUp(self):
        # Synthetic values exercise the arithmetic only. No fixtures are
        # included in measured reports.
        self.case = Case("core", 128, 1)
        self.cases = {self.case: 100}
        self.names = OFFICIAL_COMPARISON
        self.report = dict(runs=4, binaries_sha256={name: name for name in self.names}, results=[])
        for run in range(4):
            for index, name in enumerate(order(self.names, run)):
                elapsed = (1 + self.names.index(name)) * 1000000
                self.report["results"].append(dict(
                    program=name, mode="core", size=128, batch=1, count=100, run=run + 1, slot=index + 1,
                    elapsed_ns=elapsed, msg_s=100e9 / elapsed, user_s=0.001, system_s=0.0005,
                    cpu_ns_per_msg=15000, rss_kib=2048, p50_us=3, p99_us=10))

    def test_medians_and_choice_of_competitor(self):
        row = checked_rows(self.report, self.names, self.cases)[self.case]
        self.assertEqual(middle(row, "Blood"), 100000)
        self.assertEqual(fastest(row), "Go")
        self.assertEqual(ratio(row), 2)

    def test_cli_medians_match_the_selected_trials(self):
        rows = [r for r in self.report["results"] if r["program"] == "Blood"]
        for row, rss in zip(rows, [2048, 8192, 1024, 4096], strict=True):
            row["rss_kib"] = rss
        self.assertEqual(trial_medians(rows), {
            "msg_s": 100000, "rss_kib": 3072, "cpu_ns_per_msg": 15000, "p50_us": 3, "p99_us": 10,
        })

    def test_interactive_ranges_and_server_routes(self):
        for row in self.report["results"]:
            row["entry_node"] = "node0"
            row["leader"] = "node0" if row["run"] == 1 else "node1"
            row["rss_kib"] = 1024 * row["run"]
        group = checked_rows(self.report, self.names, self.cases)
        all_rows = series(group)[0][3]
        self.assertEqual([n[0] for n in all_rows], list(self.names))
        self.assertEqual(all_rows[0][2][2], [1, 2.5, 4])
        self.assertEqual(all_rows[0][2][0], [100000, 100000, 100000])
        self.assertEqual(series(group, True)[0][3][0][1], 1)
        self.assertEqual(series(group, False)[0][3][0][2][2], [2, 3, 4])
        batched = {Case("pub", 128, 128): group[self.case]}
        self.assertEqual(len(series(batched)[0][3][0][2]), 3)
        page = render_html({"suite": group, "secure": group}, {"tcp-file": group, "tls-memory": group}, group)
        self.assertNotIn("/*BENCHMARK_DATA*/", page)
        self.assertIn('["core",128,1,', page)

    def test_missing_and_duplicate(self):
        for change in ("missing", "duplicate", "absent"):
            with self.subTest(change=change), self.assertRaises(ValueError):
                report = deepcopy(self.report)
                rows = report["results"]
                if change == "missing":
                    rows.pop()
                elif change == "duplicate":
                    rows.append(rows[0])
                else:
                    rows.clear()
                checked_rows(report, self.names, self.cases)

    def test_reject_invalid_measurements(self):
        for key, value in (("msg_s", 0), ("elapsed_ns", -1), ("slot", 2), ("program", "X"),
                           ("p50_us", 11), ("p99_us", float("inf")), ("count", 99), ("rss_kib", 0),
                           ("cpu_ns_per_msg", 1), ("system_s", 0.1), ("size", 1024), ("run", 0)):
            with self.subTest(field=key), self.assertRaises(ValueError):
                report = deepcopy(self.report)
                report["results"][0][key] = value
                checked_rows(report, self.names, self.cases)


class MatrixEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.inputs = {"client_cpus": [0, 2], "binaries_sha256": {"Blood": "sample"}}
        self.path = self.folder / "suite.json"

    def test_reports_default_to_the_selected_matrix(self):
        with patch.object(sys, "argv", ["report.py", "--input", str(self.folder), "--check"]):
            args = report_args("test", self.folder / "other", "results.md", "matrix")
        self.assertEqual(args.output, self.folder / "results.md")
        self.assertTrue(args.check)
        self.assertFalse(args.output.exists())

    def test_reports_cannot_overwrite_source_or_follow_links_into_it(self):
        root = self.folder / "checkout"
        docs = root / "docs"
        docs.mkdir(parents=True)
        (root / "dist").mkdir()
        (root / "dist/report.html").symlink_to(docs / "guide.md")
        with patch.object(runner, "HERE", root / "bench"):
            for path in (None, docs / "results.md", root / "dist/../README.md", root / "dist/report.md"):
                argv = ["report.py", "--input", str(docs)]
                if path:
                    argv += ["--output", str(path)]
                with self.subTest(path=path), patch.object(sys, "argv", argv):
                    with contextlib.redirect_stderr(io.StringIO()) as errors, self.assertRaises(SystemExit):
                        report_args("test", self.folder, "results.md", "matrix")
                    self.assertIn("bench/bin/", errors.getvalue())
            for path in (self.folder, root / "dist", root / "bench/bin"):
                path.mkdir(parents=True, exist_ok=True)
                with patch.object(sys, "argv", ["report.py", "--input", str(path)]):
                    self.assertEqual(report_args("test", path, "results.md", "matrix").output, path / "results.md")

    def test_matrix_rejects_source_destination_before_running(self):
        with (patch.object(sys, "argv", ["matrix.py", "--output", str(runner.HERE / "results")]),
              patch.object(evidence, "inputs") as inputs, contextlib.redirect_stderr(io.StringIO()) as errors):
            with self.assertRaises(SystemExit):
                matrix.main()
            self.assertIn("bench/bin/", errors.getvalue())
            inputs.assert_not_called()

    def start(self, resume=False, partial=False):
        return evidence.start(self.folder, self.inputs, ["suite"], resume=resume, partial=partial)

    def test_resume_ignores_unfinished_files_and_verifies_completed_groups(self):
        record = self.start()
        self.path.write_text("interrupted")
        self.assertFalse(evidence.completed(self.folder, self.start(resume=True), "suite"))
        self.path.write_text("complete")
        evidence.finish(self.folder, record, "suite")
        self.assertTrue(evidence.completed(self.folder, self.start(resume=True), "suite"))
        self.assertEqual(evidence.verify(self.folder, ["suite"]), self.inputs)
        for modified in (None, "replacement"):
            if modified is None:
                self.path.unlink()
            else:
                self.path.write_text(modified)
            with self.assertRaisesRegex(ValueError, "changed or missing"):
                evidence.verify(self.folder, ["suite"])
        # A deliberate single-group rerun can replace the changed artifact.
        evidence.finish(self.folder, self.start(partial=True), "suite")
        self.assertEqual(evidence.verify(self.folder, ["suite"]), self.inputs)

    def test_resume_requires_matching_inputs_and_group_inventory(self):
        self.assertIsNone(self.start(partial=True))
        with self.assertRaisesRegex(ValueError, "no matrix.json"):
            self.start(resume=True)
        original = self.start()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            evidence.verify(self.folder, ["suite"])
        self.inputs["client_cpus"] = [6]
        with self.assertRaisesRegex(ValueError, "client_cpus"):
            self.start(resume=True)
        self.inputs["binaries_sha256"]["Blood"] = "different"
        with self.assertRaisesRegex(ValueError, "binaries_sha256"):
            self.start(partial=True)
        self.assertNotEqual(evidence.load(self.folder)["inputs"], self.inputs)
        self.assertEqual(original["completed"], {})

    def test_resume_requires_matching_archive_even_before_first_result(self):
        old = self.folder / "prototype"
        old.write_text("old")
        self.inputs["archives_sha256"] = {"before-after": evidence.digest(old)}
        groups = ["suite", "before-after"]
        evidence.start(self.folder, self.inputs, groups, resume=False, partial=False)
        with self.assertRaisesRegex(ValueError, "optional groups"):
            self.start(resume=True)
        old.write_text("replacement")
        self.inputs["archives_sha256"]["before-after"] = evidence.digest(old)
        with self.assertRaisesRegex(ValueError, "archives_sha256"):
            evidence.start(self.folder, self.inputs, groups, resume=True, partial=False)

    def test_restart_interrupted_matrix_and_repair_changed_result(self):
        calls = []

        def run(cmd, *, check, env=None):
            if cmd[1].name == "report.py":
                evidence.verify(self.folder, matrix.PROFILES)
                calls.append("report")
                return
            output = cmd[cmd.index("--output") + 1]
            calls.append(output.stem)
            output.write_text(str(len(calls)))
            if len(calls) == 2:
                raise subprocess.CalledProcessError(1, cmd)

        def execute(*args):
            with (patch.object(sys, "argv", ["matrix.py", "--output", str(self.folder), *args]),
                  patch.object(evidence, "inputs", return_value=self.inputs),
                  patch.object(subprocess, "run", side_effect=run),
                  contextlib.redirect_stdout(io.StringIO())):
                matrix.main()

        with self.assertRaises(subprocess.CalledProcessError):
            execute()
        self.assertEqual(list(evidence.load(self.folder)["completed"]), ["suite"])
        execute("--resume")
        self.assertEqual(calls, ["suite", "secure", *matrix.PROFILES[1:], "report"])
        self.path.write_text("changed")
        with self.assertRaisesRegex(ValueError, "changed or missing"):
            execute("--resume")
        execute("--resume", "--only", "suite")
        execute("--resume")
        self.assertEqual(calls[-3:], ["report", "suite", "report"])

    def test_changed_script_during_first_group_keeps_it_incomplete(self):
        changed = dict(self.inputs, scripts_sha256={"bench/suite.py": "different"})
        with (patch.object(sys, "argv", ["matrix.py", "--output", str(self.folder)]),
              patch.object(evidence, "inputs", side_effect=[self.inputs, changed]),
              patch.object(subprocess, "run"), contextlib.redirect_stdout(io.StringIO()),
              self.assertRaisesRegex(ValueError, "changed during suite")):
            matrix.main()
        self.assertEqual(evidence.load(self.folder)["completed"], {})


if __name__ == "__main__":
    unittest.main()

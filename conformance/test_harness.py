"""Fast, offline checks for the port inventory, process protocol and scorekeeping."""
import json
import os
import re
import socket
import unittest
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from tempfile import TemporaryDirectory
from unittest.mock import patch

import catalog
import focus
import reference
import report
import results
import run
import servers
import snapshot
from js_fixtures import metadata_ready


class InventoryTests(unittest.TestCase):
    def test_full_dispatch(self):
        tests = catalog.inventory()
        ports = catalog.discover(tests)
        self.assertEqual(tests.keys(), ports.keys())
        code = run.dispatch(ports)
        for name, port in ports.items():
            self.assertEqual(1, code.count(f'"{name}" => {port.function}()?,'))
        self.assertEqual(len(reference.go_ids(tests)), len(tests))

    def test_subtests(self):
        tests = catalog.inventory()
        for stress, total in [(False, 1209), (True, 1211)]:
            rows = catalog.subtests(stress)
            self.assertLessEqual(rows.keys(), tests.keys())
            self.assertEqual(total, sum(map(len, rows.values())))
            self.assertTrue(all(len(x) == len(set(x)) for x in rows.values()))

    def test_reject_ambiguous_or_unbound_ports(self):
        with TemporaryDirectory() as root, patch.object(catalog, "SOURCES", Path(root)):
            path = Path(root) / "sample.blood"
            for text in ("// @go missing\npriv fn test()", "// @go x", "// @go x\n// @go x\npriv fn test()",
                         "// @go x\npriv fn test(arg: str)"):
                with self.subTest(text=text):
                    path.write_text(text)
                    with self.assertRaises(ValueError):
                        catalog.discover({"x": {}})

    def test_matching(self):
        self.assertTrue(run.matches("test/js.TestExample", ["example", "test/js.*"]))
        self.assertTrue(run.matches("test/js.TestExample", ["Example"]))
        self.assertFalse(run.matches("test/js.TestExample", ["test/kv.*"]))


    def test_repeat_plan(self):
        output = Path("folder/dev.json")
        self.assertEqual(run.repeat_plan(["delivery=2", "publish=51"], output),
                         {"delivery": (2, Path("folder/dev-delivery.json")),
                          "publish": (51, Path("folder/dev-publish.json"))})
        for args in (["publish=1", "publish=2"], ["limits"], ["restart=0"], ["x=1"],
                     ["cluster=-10"], ["delivery=1.5"], ["publish=1=2"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                run.repeat_plan(args, output)

    def test_repeat_focus_builds_once_and_counts_each_selection(self):
        ids = [focus.FOCUS["publish"][0], focus.FOCUS["publish"][1]]
        tests = {k: catalog.inventory()[k] for k in ids}
        ports = {k: catalog.Port("cases/example.blood", i + 1, "port") for i, k in enumerate(tests)}
        meta = dict(server="broker", compiler="test", flags=["--dev"], rejections=[])
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            path = Path(tmp) / "main.json"
            stack.enter_context(patch.dict(os.environ))
            stack.enter_context(patch.object(run, "WORK", Path(tmp)))
            stack.enter_context(patch.object(run, "inventory", return_value=tests))
            stack.enter_context(patch.object(run, "discover", return_value=ports))
            stack.enter_context(patch("sys.argv", ["run.py", "--output", str(path), "--repeat", "2",
                                                   "--repeat-focus", "publish=3"]))
            stack.enter_context(patch("builtins.print"))
            build = stack.enter_context(patch.object(run, "build", return_value=meta))
            probe = stack.enter_context(patch.object(run, "measure", return_value=dict(status="pass", detail="", elapsed=1)))
            self.assertEqual(0, run.main())
            build.assert_called_once()
            self.assertEqual(10, probe.call_count)
            full = results.load_report(path)
            subset = results.load_report(path.with_name("main-publish.json"))
            self.assertEqual(2, len(full["rounds"]))
            self.assertEqual(3, len(subset["rounds"]))
            self.assertEqual({"pass": 3}, subset["tests"][ids[0]]["counts"])

class RestartPorts(unittest.TestCase):
    def test_cluster_requires_agreement_and_current_replicas(self):
        first = dict(name="a", current=True)
        second = dict(name="b", current=True)
        leader = dict(leader="c", replicas=[first, second])
        # Followers know the leader but cannot attest to each other's progress.
        views = {"a": dict(leader="c", replicas=[dict(second, current=False)]),
                 "b": dict(leader="c"), "c": leader}
        self.assertTrue(metadata_ready(views))
        for view in ({}, dict(leader="a")):
            with self.subTest(view=view):
                self.assertFalse(metadata_ready({**views, "a": view}))
        self.assertFalse(metadata_ready({"a": dict(leader="other")}))
        for replicas in ([first], [first, dict(second, current=False)],
                         [first, dict(second, offline=True)], [first, dict(second, name="old")]):
            with self.subTest(replicas=replicas):
                self.assertFalse(metadata_ready({**views, "c": dict(leader, replicas=replicas)}))

    def test_passive_reservation_allows_restarts(self):
        with ExitStack() as stack:
            addr = ("127.0.0.1", servers.reserve_port(stack))
            for _ in range(3):
                with self.assertRaises(ConnectionRefusedError):
                    socket.create_connection(addr, timeout=0.5).close()
                with socket.create_server(addr) as listener:
                    listener.settimeout(1)
                    with socket.create_connection(addr, timeout=0.5), listener.accept()[0]:
                        self.assertEqual(addr, listener.getsockname())


class ProcessResults(unittest.TestCase):
    @staticmethod
    def interpret(stderr=b"", code=0, stdout=b"PORT_OK x\n", limited=False, names=()):
        p = CompletedProcess([], code, stdout, stderr)
        return results.interpret("x", p, limited, names)

    def test_require_final_marker(self):
        self.assertEqual("pass", self.interpret()[0])
        self.assertEqual("partial", self.interpret(limited=True)[0])
        for code, output in [(0, b"PORT_OK y\n"), (0, b""), (0, b"PORT_OK x\nmore\n"),
                             (1, b"PORT_OK x\n"), (-11, b"PORT_OK x\n")]:
            self.assertEqual("error", self.interpret(stdout=output, code=code)[0])

    def test_expected_skip_and_failure(self):
        self.assertEqual(("skip", "why"), self.interpret(b"PORT_SKIP why\n", code=77)[:2])
        self.assertEqual("error", self.interpret(b"unknown", code=77)[0])
        self.assertEqual(("fail", "distinct"), self.interpret(b"PORT_ERROR distinct\n", code=1)[:2])
        self.assertEqual("fail", self.interpret(b"PORT_ERROR missing\n", code=1, limited=True)[0])

    def test_sanitizer_diagnostics_take_precedence(self):
        for message in [b"==12==ERROR: LeakSanitizer: detected a leak",
                        b"ERROR: AddressSanitizer: heap-use-after-free",
                        b"lib/example.blood:8: runtime error: overflow"]:
            status, detail, _ = self.interpret(b"PORT_ERROR assertion failed\n" + message, code=1)
            self.assertEqual("error", status)
            self.assertIn(message.decode(), detail)

    def test_child_evidence(self):
        status, _, rows = self.interpret(b'PORT_ROW 1 fail "x\\ny"\nPORT_ROW 0 pass\n', names=["a", "b"])
        self.assertEqual("fail", status)
        self.assertEqual(["a", "b"], list(rows))
        self.assertEqual("x\ny", rows["b"]["detail"])
        status, _, rows = self.interpret(b"PORT_ROW 1 pass\n", names=["a", "b"])
        self.assertEqual("error", status)
        self.assertEqual("unreached", rows["a"]["status"])
        self.assertEqual("partial", self.interpret(b"PORT_ROW 0 partial\n", names=["a"])[0])

    def test_bad_evidence_is_not_a_pass(self):
        for bad in [b"0 pass\nPORT_ROW 0 pass", b"0 missing", b"-1 pass", b"1 pass",
                    b'0 fail {"a":1}', b"0", b"xyz pass"]:
            with self.subTest(row=bad):
                with self.assertRaises(ValueError):
                    self.interpret(b"PORT_ROW " + bad, names=["x"])

    @contextmanager
    def script(self, source):
        with TemporaryDirectory() as d:
            tmp = Path(d)
            program = tmp / "client"
            program.write_text("#!/usr/bin/env python3\nimport sys, time\n" + source)
            program.chmod(0o700)
            yield program, tmp

    def test_many_rows_before_control(self):
        commands = []
        code = """sys.stderr.write("a" * 300000 + "\\n")
sys.stderr.flush()
print("CONTROL first", flush=True)
assert input() == "+"
print("CONTROL second", flush=True)
assert input() == "+"
print("PORT_OK x")
"""
        with self.script(code) as (program, tmp):
            p = servers.controlled(program, "x", tmp, 5, os.environ, commands.append)
            self.assertEqual(0, p.returncode)
            self.assertEqual(["first", "second"], commands)
            self.assertEqual(300001, len(p.stderr))
            self.assertTrue(p.stdout.endswith(b"PORT_OK x\n"))

    def test_incomplete_control_line_respects_timeout(self):
        with self.script('print("CONTRO", end="", flush=True)\ntime.sleep(5)') as (program, tmp):
            with self.assertRaises(TimeoutExpired):
                servers.controlled(program, "x", tmp, 0.2, os.environ, self.fail)


class Accounting(unittest.TestCase):
    def report(self):
        first = "bench/benchlib.TestRate"
        row = dict(status="pass", detail="", elapsed=1.2)
        return dict(upstream=catalog.UPSTREAM, inventory_sha256=catalog.inventory_hash(),
                    subtests_sha256=catalog.subtest_hash(), stress=False, tests={first: row},
                    counts={"pass": 1}, nested={})

    def test_reports_round_trip(self):
        with TemporaryDirectory() as folder:
            p = Path(folder) / "report.json"
            report = self.report()
            results.write_json(p, report)
            self.assertEqual(report, results.load_report(p))
            for field in ("upstream", "inventory_sha256", "subtests_sha256", "counts", "nested"):
                with self.subTest(field=field):
                    results.write_json(p, {**report, field: "wrong"})
                    with self.assertRaises(ValueError):
                        results.load_report(p)

    def test_repeats_count_unique_cases(self):
        def attempt(outcome):
            child = dict(status=outcome, detail="failure" if outcome == "fail" else "")
            return dict(**child, elapsed=0.2, subtests={"a": child})
        stats = results.summarize([attempt("pass"), attempt("fail"), attempt("pass")])
        self.assertEqual("unstable", stats["status"])
        self.assertEqual("unstable", stats["subtests"]["a"]["status"])
        self.assertEqual({"pass": 2, "fail": 1}, stats["counts"])
        self.assertEqual("failure", stats["detail"])
        self.assertEqual(3, len(stats["attempts"]))
        self.assertEqual(0.6, stats["elapsed"])
        with self.assertRaises(ValueError):
            results.summarize([])
        self.assertEqual("error", results.summarize([attempt("pass"), attempt("error")])["status"])

    def test_regression_inside_known_failure(self):
        old = {"x": dict(status="fail", subtests={"a": dict(status="pass"), "b": dict(status="fail")})}
        new = {"x": dict(status="fail", subtests={"a": dict(status="fail"), "b": dict(status="pass")})}
        self.assertEqual([("x/a", "pass", "fail")], list(results.regressions(old, new)))

    def test_regression_rules(self):
        for old, new in (("pass", "partial"), ("pass", "skip"), ("pass", "fail"),
                         ("fail", "skip"), ("fail", "unreached"), ("partial", "fail"),
                         ("skip", "error"), ("fail", "timeout"), ("fail", "missing")):
            self.assertEqual((old, new), results.regression(dict(status=old), dict(status=new)))
        flaky = dict(status="unstable", counts={"pass": 3, "fail": 1})
        self.assertIsNone(results.regression(flaky, dict(status="pass")))
        self.assertIsNone(results.regression(flaky, dict(status="fail")))
        self.assertIsNotNone(results.regression(dict(status="pass"), flaky))
        self.assertIsNotNone(results.regression(dict(status="fail"), dict(status="fail", limited=True)))
        self.assertIsNone(results.regression(dict(status="fail"), dict(status="partial")))


class Snapshots(unittest.TestCase):
    def setUp(self):
        self.key = "bench/benchlib.TestRate"
        self.catalog = {self.key: catalog.inventory()[self.key]}
        self.port = asdict(catalog.Port("cases/example.blood", 1, "example"))

    def raw(self, start, *outcomes):
        attempts = [dict(status=s, detail='</script> & "untrusted"' if s == "fail" else "", elapsed=0.2)
                    for s in outcomes]
        summary = results.summarize(attempts)
        return dict(upstream=catalog.UPSTREAM, inventory_sha256=catalog.inventory_hash(), started=start,
                    subtests_sha256=catalog.subtest_hash(), client_sha256="client", ports_sha256="ports",
                    compiler="blood", server="broker", stress=False, rejections=[], flags=["--dev"],
                    tests={self.key: dict(**summary, port=self.port)}, jobs=1, timeout=120,
                    rounds=[dict(counts={s: 1}, elapsed=0.2) for s in outcomes],
                    counts={summary["status"]: 1}, nested={})

    def assemble(self, *runs):
        with patch.object(snapshot, "inventory", return_value=self.catalog):
            return snapshot.assemble(runs)

    def test_combine_modes_and_repeats(self):
        base = self.raw("a", "pass", "pass")
        extra = self.raw("b", "fail")
        extra["flags"] = ["--release"]
        combined = self.assemble(base, extra)
        self.assertEqual({"unstable": 1}, combined["counts"])
        self.assertEqual({"pass": 2, "fail": 1}, combined["tests"][self.key]["counts"])
        self.assertEqual({"0": {"pass": 2}, "1": {"fail": 1}}, combined["tests"][self.key]["by_run"])
        self.assertEqual(2, len(combined["runs"]))
        self.assertNotIn("attempts", combined["tests"][self.key])
        self.assertEqual([], list(results.regressions(combined["tests"], extra["tests"])))

    def test_reject_repeated_inputs_and_incomplete_runs(self):
        base = self.raw("a", "pass")
        with self.assertRaises(ValueError):
            self.assemble(base, base)
        for bad in ("missing", "timeout", "error"):
            with self.assertRaises(ValueError):
                self.assemble(base, self.raw("b", bad))
        for field in ("stress", "compiler", "server", "client_sha256", "ports_sha256"):
            extra = self.raw("b", "pass")
            extra[field] = "different"
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.assemble(base, extra)

    def test_inconsistent_raw_data(self):
        for problem in ("count", "status", "missing", "mapping"):
            base = self.raw("a", "pass")
            repeat = self.raw("b", "pass", "pass")
            row = repeat["tests"][self.key]
            if problem == "count":
                repeat["rounds"][0]["counts"] = {"fail": 1}
            if problem == "status":
                row["attempts"][1]["status"] = "fail"
            if problem == "missing":
                del row["attempts"]
            if problem == "mapping":
                row["port"] = dict(self.port, line=9)
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                self.assemble(base, repeat)

    def test_report_escapes_diagnostics_and_links_sources(self):
        for result in [self.raw("a", "fail"), self.assemble(self.raw("a", "pass", "fail"))]:
            rendered = report.explorer(result, catalog.HERE)
            self.assertNotIn('</script> & "untrusted"', rendered)
            embedded = rendered.split('<script id="data" type="application/json">')[1].split("</script>")[0]
            entry = json.loads(embedded)["tests"][0]
            self.assertEqual('</script> & "untrusted"', entry["detail"])
            self.assertIn("nats.go/blob/v1.56.0/bench/benchlib_test.go#L", entry["source"])
            current = catalog.discover(catalog.inventory())[entry["key"]]
            self.assertEqual(f"{current.file}#L{current.line}", entry["local"])
            self.assertEqual("cases/example.blood", result["tests"][entry["key"]]["port"]["file"])

    def test_report_compares_each_outcome_and_escapes_previous_errors(self):
        current = self.raw("b", "pass", "pass")
        previous = self.raw("a", "fail")
        page = report.explorer(current, catalog.HERE, previous)
        self.assertNotIn('</script> & "untrusted"', page)
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        row = json.loads(data)["tests"][0]
        self.assertEqual("pass", row["status"])
        self.assertEqual(dict(status="fail", detail='</script> & "untrusted"', regression=False, changed={}),
                         row["prior"])
        backwards = report.payload(previous, catalog.HERE, current)["tests"][0]
        self.assertTrue(backwards["prior"]["regression"])
        self.assertNotIn("prior", report.payload(previous, catalog.HERE)["tests"][0])

    def test_report_includes_subtest_regressions_with_unchanged_parent(self):
        now = self.raw("b", "fail")
        before = self.raw("a", "fail")
        before["tests"][self.key]["subtests"] = {"topic": {"status": "pass"}}
        now["tests"][self.key]["subtests"] = {"topic": {"status": "fail"}}
        comparison = report.payload(now, catalog.HERE, before)["tests"][0]["prior"]
        self.assertTrue(comparison["regression"])
        self.assertEqual({"topic": ["pass", ""]}, comparison["changed"])

    def test_overview_compares_only_matching_active_ids(self):
        now, prior = self.raw("b", "pass"), self.raw("a", "fail")
        self.assertIn("0 → 1 / 1", report.overview(now, prior))
        self.assertIn("1 → 0 / 1", report.overview(prior, now))
        skip = self.raw("c", "skip")
        self.assertEqual(report.overview(now), report.overview(now, skip))
        self.assertEqual(report.overview(skip), report.overview(skip, skip))

    def test_unrelated_reports_cannot_be_compared(self):
        now = self.raw("b", "pass")
        for changes in [dict(stress=True), dict(inventory_sha256="other"), dict(subtests_sha256="other"),
                        dict(tests={}), dict(upstream="unrelated")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                report.payload(now, catalog.HERE, dict(now, **changes))

    def test_reference_must_agree_with_the_inventory(self):
        ref = dict(upstream=catalog.UPSTREAM, inventory_sha256=catalog.inventory_hash(), stress_only=False,
                   tests={self.key: {"status": "pass", "subtests": {}}}, counts={"pass": 1}, nested={},
                   matched_server=True, go="go", server="server")
        ordinary = self.raw("a", "pass")
        with patch.object(snapshot, "subtests", return_value={}):
            self.assertEqual(ref["counts"], snapshot.go_control(ref, ordinary)["counts"])
            ref["tests"][self.key]["subtests"] = {"spurious": "pass"}
            with self.assertRaises(ValueError):
                snapshot.go_control(ref, ordinary)

    def test_preserve_full_go_failure_and_diagnostic(self):
        ref = dict(upstream=catalog.UPSTREAM, inventory_sha256=catalog.inventory_hash(), stress_only=False,
                   tests={self.key: dict(status="fail", subtests={"topic": "fail"}, detail="no messages")},
                   counts={"fail": 1}, nested={"fail": 1}, matched_server=True, go="go", server="server")
        ordinary = self.raw("a", "pass")
        with patch.object(snapshot, "subtests", return_value={self.key: ["topic"]}):
            control = snapshot.go_control(ref, ordinary)
            self.assertEqual({"detail": "no messages", "subtests": ["topic"]}, control["failed"][self.key])
            ordinary["controls"] = [control]
            self.assertEqual(["fail"], report.payload(ordinary, catalog.HERE)["tests"][0]["go"])
            ref["tests"][self.key]["status"] = "pass"
            ref["counts"] = {"pass": 1}
            with self.assertRaises(ValueError):
                snapshot.go_control(ref, ordinary)
            ref["tests"][self.key]["status"] = "timeout"
            ref["counts"] = {"timeout": 1}
            with self.assertRaises(ValueError):
                snapshot.go_control(ref, ordinary)


class GoReference(unittest.TestCase):
    def parse(self, *events):
        rows = [json.dumps(dict(Package=reference.MODULE, Action=action, Test=name, Output=msg))
                for action, name, msg in events]
        return reference.read_results(rows, {"nats.TestA": {}})

    def test_focus_matches_expected_names(self):
        counts = {"alternates": 0, "publish": 0, "restart": 8, "cluster": 6,
                  "subscribers": 6, "limits": 8, "delivery": 8}
        self.assertEqual(counts.keys(), focus.FOCUS.keys())
        for profile, count in counts.items():
            selected = focus.expected_names(profile)
            self.assertEqual(count, sum(map(len, selected.values())))
            self.assertLessEqual(selected.keys(), catalog.inventory().keys())
            pattern, packages = focus.go_selection(profile)
            for key in selected:
                self.assertIn(key.rsplit(".", 1)[1], pattern)
                self.assertIn("./" + key.rpartition("/")[0], packages)

    def test_focus_reconciles_each_repeat(self):
        keys = focus.FOCUS["publish"]
        ids = reference.go_ids(keys)
        events = [json.dumps(dict(Package=p, Test=k, Action=action))
                  for p, k in ids for _ in range(2) for action in ("run", "pass")]
        raw = focus.read_focus(events, ids, "publish", 2)
        self.assertEqual({"pass": 2}, raw[keys[0]]["counts"])
        for broken in [events[:-1], events[1:], events + events[:2], events[:1] + events]:
            with self.assertRaises(ValueError):
                focus.read_focus(broken, ids, "publish", 2)
        ref = dict(upstream=catalog.UPSTREAM, inventory_sha256=catalog.inventory_hash(), tests=raw,
                   focus="publish", repetitions=2, server="server", started="now", go="go")
        report_ = dict(stress=False, tests=raw)
        self.assertEqual(2, snapshot.focused_control(ref, report_)["repetitions"])
        raw[keys[1]]["counts"] = {"pass": 1, "fail": 1}
        self.assertEqual(raw[keys[1]], snapshot.focused_control(ref, report_)["failed"][keys[1]])
        raw[keys[1]]["counts"] = {"pass": 1, "fail": 2}
        with self.assertRaises(ValueError):
            snapshot.focused_control(ref, report_)

    def test_names_and_ancestors(self):
        output = self.parse(("run", "TestA", ""), ("run", "TestA/topic", ""),
                            ("run", "TestA/topic/detail", ""),
                            ("pass", "TestA/topic/detail", ""), ("pass", "TestA/topic", ""),
                            ("pass", "TestA", ""))
        self.assertEqual({"topic/detail": "pass", "topic": "pass"}, output["nats.TestA"]["subtests"])
        with self.assertRaises(ValueError):
            self.parse(("run", "TestA", ""), ("pass", "TestA", ""),
                       ("run", "TestA", ""), ("pass", "TestA", ""))
        with self.assertRaises(ValueError):
            reference.verify_subtests(output)

    def test_full_reference_requires_one_start_and_one_end(self):
        for actions in [("pass",), ("run",), ("run", "run", "pass"), ("run", "pass", "fail")]:
            with self.subTest(actions=actions), self.assertRaises(ValueError):
                self.parse(*[(a, "TestA", "") for a in actions])

    def test_timeout_without_go_fail_marker(self):
        output = self.parse(("run", "TestA", ""), ("run", "TestA/topic", ""),
                            ("output", "", "panic: test timed out after 8m0s"))
        row = output["nats.TestA"]
        self.assertEqual("timeout", row["status"])
        self.assertEqual({"topic": "timeout"}, row["subtests"])


class RecordedResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = results.load_report(catalog.HERE / "baseline.json")

    def test_full_inventory_and_documented_counts(self):
        self.assertEqual(catalog.inventory().keys(), self.saved["tests"].keys())
        self.assertFalse(self.saved["stress"])
        self.assertFalse(set(results.INFRA) & self.saved["counts"].keys())
        self.assertNotIn("unreached", self.saved["nested"])
        guide = (catalog.ROOT / "docs" / "conformance.md").read_text()
        self.assertIn(report.markdown_table(self.saved), guide)

    def test_matching_sources_have_every_mapping_and_expected_rejection(self):
        # A historical baseline remains useful after changing the client or tests.
        if self.saved["ports_sha256"] != catalog.source_hashes()["ports_sha256"]:
            return
        ports = catalog.discover(catalog.inventory())
        for key, port in ports.items():
            self.assertEqual(asdict(port), self.saved["tests"][key]["port"], key)
        src = (catalog.HERE / "rejections.blood.in").read_text()
        expected = re.findall(r"^priv fn reject_(\w+)\(", src, flags=re.M)
        self.assertCountEqual(expected, [r.split("=")[0] for r in self.saved["rejections"]])

    def test_repetitions_and_mixed_outcomes(self):
        runs = self.saved["runs"]
        for key, row in self.saved["tests"].items():
            selected = {str(i): r["repetitions"] for i, r in enumerate(runs)
                        if r["selection"] == "all" or key in r["selection"]}
            for entry in [row, *row.get("subtests", {}).values()]:
                counts = entry.get("counts", {entry["status"]: 1})
                self.assertEqual(sum(selected.values()), sum(counts.values()), key)
                if entry["status"] == "unstable":
                    split = entry["by_run"]
                    self.assertEqual(selected, {i: sum(d.values()) for i, d in split.items()}, key)
                    self.assertEqual(counts, {s: sum(d.get(s, 0) for d in split.values()) for s in counts}, key)

    def test_control_results(self):
        keys = set(catalog.inventory())
        compat = {k for k in keys if k.startswith("test/compat.")}
        skipped = {k for k, row in self.saved["tests"].items() if row["status"] == "skip"}
        for control in self.saved["controls"]:
            self.assertEqual(compat, set(control["local_compatibility"]))
            self.assertEqual(len(keys), sum(control["counts"].values()))
            self.assertEqual(1209, sum(control["nested"].values()))
            self.assertEqual(len(control["failed"]), control["counts"].get("fail", 0))
            self.assertEqual(len(control["skipped"]), control["counts"].get("skip", 0))
            self.assertEqual(skipped, set(control["skipped"]))
            self.assertTrue(set(control["failed"]) | set(control["skipped"]) <= keys)
        for control in self.saved["focused"]:
            selected = {k: set(v) for k, v in control["tests"].items()}
            self.assertEqual(focus.expected_names(control["focus"]), selected)


class CurrentResults(RecordedResults):
    @classmethod
    def setUpClass(cls):
        cls.saved = results.load_report(catalog.HERE / "current.json")
        cls.historical = results.load_report(catalog.HERE / "baseline.json")

    def test_no_lost_coverage(self):
        self.assertFalse(list(results.regressions(self.historical["tests"], self.saved["tests"])))
        self.assertEqual([k for k, r in self.historical["tests"].items() if r["status"] == "skip"],
                         [k for k, r in self.saved["tests"].items() if r["status"] == "skip"])

    def test_offline_report_tracks_saved_comparison(self):
        page = report.explorer(self.saved, catalog.WORK, self.historical)
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        rows = json.loads(data)["tests"]
        self.assertCountEqual([row["key"] for row in rows], self.saved["tests"])
        ports = catalog.discover(catalog.inventory())
        for row in rows:
            key = row["key"]
            self.assertEqual(row["status"], self.saved["tests"][key]["status"], key)
            self.assertEqual(row["prior"]["status"], self.historical["tests"][key]["status"], key)
            path, line = row["local"].split("#L")
            self.assertEqual((catalog.WORK / path).resolve(), catalog.HERE / ports[key].file)
            self.assertEqual(int(line), ports[key].line)


if __name__ == "__main__":
    unittest.main()


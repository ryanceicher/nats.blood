"""Exercise compiler responses even when the compiler itself returns success."""
import contextlib
import io
import unittest

from .checks import diagnose, violations


class Diagnostics(unittest.TestCase):
    def test_failed_case_retains_the_reason_and_replay(self):
        case = dict(name="client", observation=dict(stop="Failed", detail="no reply", rerun="blood test client"))
        report = dict(ok=False, passed=0, failed=1, skipped=0, refused=0, cached=0, choices=[case])
        with contextlib.redirect_stderr(io.StringIO()) as errors, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "blood test"):
                diagnose("test", report)
        self.assertIn("no reply", errors.getvalue())
        self.assertIn("blood test client", errors.getvalue())

    def test_zero_exit_status_is_insufficient(self):
        report = dict(count=0, findings=[], errors=0, warnings=0, advice=0)
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            with self.assertRaisesRegex(ValueError, "blood check"):
                diagnose("check", dict(ok=True, diagnostics=["unexpected advisory"]))
            self.assertIn("unexpected advisory", errors.getvalue())
            for severity in ("errors", "warnings", "advice"):
                with self.subTest(severity=severity), self.assertRaisesRegex(ValueError, "blood lint"):
                    diagnose("lint", {**report, severity: 1, "count": 1, "findings": [severity]})
                self.assertIn(severity, errors.getvalue())
        diagnose("lint", report)
        diagnose("check", dict(ok=True, diagnostics=[]))

    def test_comments_examples_and_suppressions(self):
        for path, source in [
            ("lib/core.blood", 'let label = "natscli.main()" // dbg(x)'),
            ("lib/package.blood", '// Dep { name: "natscli" }'),
            ("tests/example.py", 'print("# type: ignore")'),
            ("tools/example.py", '# actively ignore local changes'),
        ]:
            self.assertEqual(list(violations(path, source)), [])
        for path, source in [
            ("lib/package.blood", 'deps: [Dep { name: "natscli" }]'),
            ("lib/core.blood", "std.dbg(x)"),
            ("tools/guide.py", "# ruff: noqa"),
            ("tests/sample.py", "x = 1  # type: ignore"),
            ("bench/control.rs", "#![allow(warnings)]"),
            ("bench/native/benchmark.h", '#pragma clang diagnostic ignored "-Wunused"'),
            ("bench/control.go", "package main //nolint"),
            ("lib/native/check.c", '#pragma GCC diagnostic ignored "-Wunused"'),
        ]:
            with self.subTest(path=path):
                self.assertIn(f"{path}:1", "\n".join(violations(path, source)))

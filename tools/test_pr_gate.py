"""Check the PR gate against both human Markdown and GitHub's event format."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from .pr_gate import problems
from .starter import ROOT

PROOF = "## Verification\n`make demo` timed out on the base revision and delivered hello.blood on this branch."


class PullRequest(unittest.TestCase):
    def test_template_and_hidden_placeholders(self):
        template = (ROOT / ".github/pull_request_template.md").read_text()
        self.assertEqual(len(list(problems(template))), 2)
        for issue in ("", "No issue:", "No issue: <reason>", "No issue: TBD", "Closes #0", "Fixes #<n>",
                      "<!-- Closes #8 -->", "`Fixes #9`", "> Fixes #8", "~~~\nCloses #9\n~~~"):
            with self.subTest(issue=issue):
                self.assertIn("Closes #", "\n".join(problems(issue + "\n" + PROOF)))
        for evidence in ("", "<!-- output -->", "TBD", "- [ ]", "- [x]", "- [x] tests pass",
                         "Tests pass.", "Before: ...\nAfter: TBD",
                         "## Risks\nUnclear", "~~Deleted evidence~~", "> Copied a quote", "### Subheading"):
            with self.subTest(evidence=evidence):
                body = "Closes #27\n## Verification\n" + evidence
                self.assertIn("## Verification", "\n".join(problems(body)))
        self.assertTrue(list(problems("Closes #4\n```md\n" + PROOF + "\n```")))
        for prefix in ("    ", "\t"):
            example = "\n".join(prefix + line for line in ("Closes #42\n" + PROOF).splitlines())
            self.assertEqual(len(list(problems(example))), 2)

    def test_explicit_issue_or_explanation(self):
        for link in ("Closes #42", "fixes #10", "No issue: Documentation typo only"):
            self.assertEqual(list(problems(link + "\r\n" + PROOF)), [])
        self.assertEqual(list(problems("Fixes #8\n## Verification\n```\nmake demo\nhello.blood delivered\n```")), [])

    def test_action_treats_body_as_data(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "event.json"
            for body in (None, "Closes #17\n" + PROOF + "\n$(touch untrusted)"):
                path.write_text(json.dumps({"pull_request": {"body": body}}))
                result = subprocess.run([sys.executable, "-I", ROOT / "tools/pr_gate.py", "--event", path],
                                        cwd=temp, text=True, capture_output=True)
                self.assertEqual(result.returncode, int(body is None), result.stderr)
                self.assertFalse((path.parent / "untrusted").exists())
                self.assertNotIn("untrusted", result.stdout + result.stderr)

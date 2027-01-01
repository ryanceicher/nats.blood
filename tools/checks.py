"""Check source boundaries and reject diagnostics that otherwise exit successfully."""
import io
import json
import os
import re
import subprocess
import sys
import tokenize
from pathlib import Path

from .members import COMMENTS
from .starter import ROOT

# Shared by the staged Git search and working-tree scan. Only inspect source,
# never the compiler cache, downloaded peers or generated benchmark trees.
CANDIDATES = "#.*(noqa|ignore|disable|allow|expect)|//[ \t]*nolint|natscli|dbg"
EXTENSIONS = (".py", ".go", ".rs", ".c", ".h")
SOURCES = ("lib/*.blood", *("*" + ext for ext in EXTENSIONS))
SUPPRESSION = re.compile(r"#\s*(?:(?:ruff|flake8)\s*:\s*)?noqa\b|"
                         r"#\s*(?:type|pyright|mypy|pylint)\s*:\s*(?:ignore|disable)", re.I)
NATIVE = re.compile(r"^\s*#\s*(?:!?\s*\[\s*(?:allow|expect)\b|pragma\s+\w+\s+diagnostic\s+ignored)|//\s*nolint\b")


def violations(name, text):
    if name.endswith(".blood"):
        for number, line in enumerate(text.splitlines(), 1):
            # The manifest names dependencies in strings. In code a quoted
            # example or a comment mentioning the CLI is harmless.
            code = COMMENTS.sub(r"\1" if name == "lib/package.blood" else "", line)
            if re.search(r"\bnatscli\b", code):
                yield f"{name}:{number} Move CLI code to cli/ and pass options into lib/. Remove any natscli dependency."
            if re.search(r"\bdbg\s*\(|\bstd\s*\.\s*dbg\b", code):
                yield f"{name}:{number} Remove dbg or use std.Log. Blood rejects debug calls in external dependencies."
        return

    if name.endswith(".py"):
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        try:
            for token in tokens:
                if token.type == tokenize.COMMENT and SUPPRESSION.search(token.string):
                    yield f"{name}:{token.start[0]} Fix the lint or type error at its source. Run make tools-check."
        except (SyntaxError, tokenize.TokenError) as exc:
            yield f"{name}: Fix Python syntax before checking suppressions ({exc})."
        return

    for number, line in enumerate(text.splitlines(), 1):
        if NATIVE.search(line):
            yield f"{name}:{number} Remove the diagnostic suppression and fix the original compiler or lint finding."


def working_tree():
    # Also check unstaged changes and extracted source releases without Git.
    pattern = re.compile(CANDIDATES, re.I)
    for area in ("lib", "bench", "conformance", "tests", "tools"):
        for parent, dirs, files in os.walk(ROOT / area):
            dirs[:] = [d for d in dirs if d not in {"bin", "target", "__pycache__"}]
            for file in files:
                if not (file.endswith(EXTENSIONS) or area == "lib" and file.endswith(".blood")):
                    continue
                path = Path(parent, file)
                source = path.read_text(encoding="utf-8")
                if pattern.search(source):
                    yield from violations(path.relative_to(ROOT).as_posix(), source)


def diagnose(verb, report):
    if verb == "test":
        print("blood test", *(f"{k}={report[k]}" for k in ("passed", "failed", "skipped", "refused", "cached")))
        if not report["ok"]:
            for case in report["choices"]:
                result = case.get("observation") or {}
                if case.get("refusal") or result.get("stop") not in (None, "Complete"):
                    print(case["name"], case.get("refusal"), result.get("detail"), result.get("rerun"), file=sys.stderr)
            raise ValueError("Resolve the failing cases. Run blood test for the full report.")
    elif verb == "check":
        for error in report["diagnostics"]:
            print(error, file=sys.stderr)
        if not report["ok"] or report["diagnostics"]:
            raise ValueError("Resolve every Blood diagnostic above and rerun blood check.")
    else:
        for finding in report["findings"]:
            print(finding, file=sys.stderr)
        if report["count"] or report["findings"] or any(report[k] for k in ("errors", "warnings", "advice")):
            raise ValueError("Fix every finding, including advice. Run blood lint for details.")


def blood(verb):
    flags = ["--engine", "native"] if verb == "test" and os.name == "nt" else []
    result = subprocess.run(["blood", verb, "--frozen", "--json", *flags], stdout=subprocess.PIPE)
    try:
        report = json.loads(result.stdout)
        diagnose(verb, report)
    except (json.JSONDecodeError, TypeError, KeyError) as exc:
        sys.stderr.buffer.write(result.stdout)
        raise ValueError(f"Expected JSON from the pinned Blood compiler. Run blood {verb} for details.") from exc
    if result.returncode:
        raise ValueError(f"blood {verb} exited {result.returncode}. Run blood {verb} for details.")
    if verb != "test":
        print(f"blood {verb} passed with no findings.")


if __name__ == "__main__":
    try:
        problems = list(working_tree())
        if problems:
            raise ValueError("\n".join(problems))
        blood("check")
        blood("lint")
        blood("test")
    except ValueError as exc:
        sys.exit(str(exc))

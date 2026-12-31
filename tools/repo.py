"""Check source layout in the Git index and in commits being shared."""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from .checks import CANDIDATES, SOURCES, violations
from .starter import ROOT, check_member

# Keep the root small. Ordinary additions within a source area need no registration.
ROOT_FILES = set("""
.editorconfig .gitattributes .gitignore .gitleaks.toml ruff.toml
AGENTS.md CHANGELOG.md CODE_OF_CONDUCT.md CONTRIBUTING.md LICENSE MAINTAINERS.md
NOTICE README.md SECURITY.md dependencies.md Makefile main.blood package.blood package.lock t3.json workspace.blood
""".split())
SOURCE_TYPES = {
    ".github": (".yml", ".yaml"),
    "bench": (".py", ".go", ".c", ".h", ".rs", ".html.in", ".blood"),
    "cli": (".blood",),
    "conformance": (".py", ".go", ".blood", ".blood.in", ".html.in"),
    "examples": (".blood",),
    "integration": (".blood",),
    "lib": (".blood", ".c"),
    "tests": (".py", ".sh", ".blood", ".go"),
    "tools": (".py", ".sh", ".ps1"),
}
SUPPORT_FILES = set("""
.agents/hooks.json .github/pull_request_template.md bench/README.md bench/go.mod bench/go.sum
.agents/skills/verify-nats-blood/SKILL.md
bench/async-rust/Cargo.toml bench/async-rust/Cargo.lock
conformance/LICENSE conformance/baseline.json conformance/current.json conformance/subtests.json
conformance/upstream.tsv conformance/vectors/go.mod conformance/vectors/go.sum conformance/vectors/samples.json
examples/README.md lib/LICENSE lib/NOTICE lib/README.md tests/authfixture/go.mod tests/authfixture/go.sum
tools/requirements-lint.txt
""".split())
MAX_BYTES = 1024 * 1024
GUIDE_DIRS = ("docs", ".agents/skills/verify-nats-blood/features")
REQUIRED = {".gitignore", "docs/README.md", ".github/ISSUE_TEMPLATE/config.yml"}


def git(*args, env=None):
    return subprocess.check_output(["git", *args], cwd=ROOT, env=env)


def problem(name, mode, size, eol, ignored, guides):
    if name in ignored:
        return "ignored by .gitignore. Unstage it and keep local output in dist/ or bench/bin/"
    if mode not in ("100644", "100755") or eol == "-text":
        return "commit regular text sources only. Keep binaries in dist/ and fetch external dependencies at build time"
    if int(size) > MAX_BYTES:
        return "larger than 1 MiB. Split source files or keep generated artifacts in dist/"
    if name in ("tools/agent_git.py", "tests/verify_client.py") and mode != "100755":
        return f"restore the executable with git update-index --chmod=+x {name}"
    if name in ROOT_FILES or name in SUPPORT_FILES:
        return None
    area, _, path = name.partition("/")
    folder, _, filename = name.rpartition("/")
    if folder in GUIDE_DIRS and filename.endswith(".md"):
        if filename != "README.md" and name not in guides:
            return f"link the guide from {folder}/README.md or keep private notes in dist/"
    elif not path or not path.endswith(SOURCE_TYPES.get(area, ())):
        return "use the source layout in CONTRIBUTING.md or move local files to dist/"
    return None


def matching_files(env, *args):
    try:
        paths = git("grep", "--cached", "--threads=1", "-lz", *args, env=env)
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:  # git grep exits with 1 for no matches
            raise
        return []
    return paths.decode().split("\0")[:-1]


def path_errors(entries, ignored, guides):
    seen = {}
    for metadata, name in entries:
        try:
            check_member(name, seen)
        except ValueError as exc:
            yield f"{name!r} — {exc}. Use a unique, Windows-compatible path"
            continue
        reason = problem(name, *metadata.split(" "), ignored, guides)
        if reason:
            yield f"{name!r} — {reason}"


def check(revision=None):
    """Read staged blobs, including the ignore rules and guide index, independently of working files."""
    env = os.environ.copy()

    with tempfile.TemporaryDirectory(prefix="nats-index-") as tmp:
        if revision:
            env["GIT_INDEX_FILE"] = str(Path(tmp) / "index")
            git("read-tree", revision, env=env)
        fields = "--format=%(objectmode) %(objectsize) %(eolinfo:index)%x09%(path)"
        records = git("ls-files", "-z", fields, env=env).decode().split("\0")[:-1]
        entries = [record.split("\t", 1) for record in records]
        names = {name for _, name in entries}
        errors = [f"Restore {path} before publishing" for path in sorted(REQUIRED - names)]
        # Only the root ignore file is allowed. Do not apply personal excludes.
        rules = Path(tmp) / "rules"
        rules.write_bytes(git("cat-file", "blob", ":.gitignore", env=env) if ".gitignore" in names else b"")
        ignored = set(git("ls-files", "-zci", f"--exclude-from={rules}", env=env).decode().split("\0"))
        guides = set()
        for folder in GUIDE_DIRS:
            index = f"{folder}/README.md"
            if index in names:
                text = git("cat-file", "blob", ":" + index, env=env).decode()
                guides.update(str(PurePosixPath(folder, unquote(link))) for link in re.findall(r"\]\(([^#)\n]+)", text))
        # Catch output from report.py and rust_report.py pasted into a real guide.
        for page in matching_files(env, "-F", "-e", "Generated by `bench/report.py`.",
                                   "-e", "[Explore the measurements offline](", "--", "*.md"):
            errors.append(f"{page!r} contains a generated report. Save it in dist/ and document the workload instead")
        errors.extend(path_errors(entries, ignored, guides))
        if not errors:
            for path in matching_files(env, "-iE", CANDIDATES, "--", *SOURCES):
                errors.extend(violations(path, git("cat-file", "blob", ":" + path, env=env).decode()))
        if errors:
            raise ValueError("\n".join(errors))
        return len(entries)


def check_history(tips, bases):
    """A clean final tree can still expose intermediate commits."""
    if not tips:
        return
    revisions = git("rev-list", "--reverse", *tips, "--not", *bases, "--").decode().splitlines()
    for revision in revisions:
        try:
            check(revision)
        except ValueError as exc:
            raise ValueError(f"Commit {revision} would publish these files. Review the branch history.\n{exc}") from None
    print(f"Checked {len(revisions)} commits for publication.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="also check commits introduced since this base commit")
    args = parser.parse_args()
    print(f"Checked {check()} paths in the Git index.")
    if args.base:
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", args.base):
            parser.error("specify a full Git object ID for --base")
        check_history(["HEAD"], [args.base] if int(args.base, 16) else [])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Repository check failed\n{exc}")

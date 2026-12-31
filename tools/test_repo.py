"""Exercise the publication checks in real, disposable Git repositories."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from .repo import MAX_BYTES, path_errors
from .starter import ROOT


class Repository(unittest.TestCase):
    def command(self, *args, fails=False, stdin=None):
        result = subprocess.run(args, cwd=self.repo, env=self.env, text=True, capture_output=True, input=stdin)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode != 0, fails, f"{args}\n{output}")
        return output if fails else result.stdout

    def git(self, *args, **kwargs):
        return self.command("git", *args, **kwargs)

    def write(self, path, data=b"example\n"):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "client"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHONPATH"))}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file")
        self.git("init", "-q", "-b", "work")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        for name in (".gitignore", ".github/ISSUE_TEMPLATE/config.yml", "tools/repo.py", "tools/hooks.py",
                     "tools/checks.py", "tools/members.py",
                     "tools/starter.py", "tools/release.py"):
            self.write(name, (ROOT / name).read_bytes())
        self.write("docs/README.md")
        self.write("lib/package.blood", b'Package {\n    version: "0.2.0"\n}\n')
        self.git("add", ".")
        self.git("commit", "-qm", "Initial sources")
        self.base = self.git("rev-parse", "HEAD").strip()

    def install(self, **kwargs):
        return self.command(sys.executable, "-m", "tools.hooks", "--install", **kwargs)

    def check(self, *args, **kwargs):
        return self.command(sys.executable, "-m", "tools.repo", *args, **kwargs)

    def test_commit_checks_the_index_including_partially_staged_rules(self):
        self.install()
        self.install()
        rules = self.repo / ".gitignore"
        original = rules.read_bytes()
        rules.write_bytes(original + b"\n/tests/local.py\n")
        self.write("tests/local.py")
        self.git("add", "-f", ".gitignore", "tests/local.py")
        rules.write_bytes(original)
        message = self.git("commit", "-qm", "Accidental forced add", fails=True)
        self.assertIn("tests/local.py", message)
        self.assertIn("Unstage", message)
        self.assertEqual(self.base, self.git("rev-parse", "HEAD").strip())
        self.git("add", ".gitignore")
        self.write(".git/info/exclude", b"/tests/local.py\n")
        self.write("tests/local.py", b"binary\0on disk only")
        self.git("commit", "-qm", "Use the staged text")
        self.assertEqual(self.git("show", "HEAD:tests/local.py"), "example\n")

    def test_windows_paths_without_creating_reserved_names_on_disk(self):
        names = ("conformance/cases/aux/sample.blood", "lib/Storage/get.blood", "lib/storage/put.blood")
        errors = list(path_errors([("100644 12 lf", name) for name in names], set(), set()))
        self.assertEqual(len(errors), 2)
        self.assertIn("Windows-compatible", errors[0])
        self.assertIn("conflicting archive directory", errors[1])

    def test_boundaries_are_checked_on_staged_sources(self):
        self.install()
        sources = {
            "lib/adapter.blood": b"namespace nats\npub fn start() -> u8 { natscli.main() }\n",
            "lib/package.blood": b'Package { name: "nats", deps: [Dep { name: "natscli" }] }\n',
            "lib/observe.blood": b"namespace nats\npub fn value() -> u64 { dbg(1) }\n",
            "tests/helper.py": b"value = 1  # type: ignore\n",
            "tools/example.py": b"import sys  # noqa\n",
            "bench/peer.go": b"package main //nolint\n",
            "bench/control.rs": b"#![allow(warnings)]\n",
            "bench/scope.rs": b"#[expect(dead_code)]\n",
            "bench/native/benchmark.h": b'#pragma clang diagnostic ignored "-Wunused"\n',
            "lib/native/io.c": b'#pragma GCC diagnostic ignored "-Wunused"\n',
        }
        for name, data in sources.items():
            self.write(name, data)
        self.git("add", ".")
        for name in sources:
            self.write(name, b"\n")
        errors = self.git("commit", "-qm", "Staged mistakes", fails=True)
        for name in sources:
            self.assertIn(name + ":", errors)
        for hint in ("Move CLI code", "use std.Log", "make tools-check", "Remove the diagnostic suppression"):
            self.assertIn(hint, errors)
        self.git("add", ".")
        self.git("commit", "-qm", "No suppressed diagnostics or CLI dependencies")

    def test_layout_and_new_guides(self):
        for path in ("HANDOFF.md", ".agents/skills/blood/std.sig", "bench/fresh/trials.json",
                     "bench/bin/measure.py", "docs/comparison.html", "dist/out.md", "docs/checkpoint.md",
                     "conformance/run.json", "lib/profile.json"):
            self.write(path)
        self.write("docs/scratch.md")
        self.write("tests/binary.py", b"blob\0")
        self.write("tools/large.py", b"x" * (MAX_BYTES + 1))
        self.git("add", "-f", ".")
        errors = self.check(fails=True)
        for text in ("HANDOFF.md", "std.sig", "trials.json", "measure.py", "comparison.html", "out.md",
                     "checkpoint.md", "run.json", "profile.json", "link the guide", "regular text", "1 MiB"):
            self.assertIn(text, errors)
        self.git("restore", "--staged", ".")
        for path in ("lib/storage/get.blood", "bench/new.py", "bench/view.html.in", "conformance/current.json",
                     "conformance/vectors/samples.json", "docs/guide.md"):
            self.write(path)
            self.git("add", path)
        self.write("docs/README.md", b"[Guide](guide.md#start)\n")
        self.assertIn("guide.md", self.check(fails=True))
        self.git("add", "docs/README.md")
        self.check()

    def test_release_and_push_recheck_commits_even_after_cleanup(self):
        self.git("init", "-q", "--bare", "../remote.git")
        self.git("remote", "add", "origin", "../remote.git")
        self.write("bench/archive.json")
        self.git("add", "bench/archive.json")
        self.git("commit", "-qm", "Add local output before installing hooks")
        self.git("rm", "bench/archive.json")
        self.install()
        self.check()
        error = self.command(sys.executable, "-m", "tools.release", fails=True)
        self.assertIn("bench/archive.json", error)
        self.assertFalse((self.repo / "dist").exists())
        self.git("commit", "-qm", "Clean up")
        self.check()
        self.assertIn("bench/archive.json", self.check("--base", self.base, fails=True))
        # A repointed origin can still have the previous destination's refs.
        self.git("update-ref", "refs/remotes/origin/work", "HEAD")
        self.assertIn("bench/archive.json", self.git("push", "origin", "work", fails=True))
        self.assertEqual(self.git("ls-remote", "origin"), "")
        self.git("push", "origin", self.base + ":refs/heads/work")
        self.assertIn(self.base, self.git("ls-remote", "origin"))

    def test_disguised_reports_and_missing_policy(self):
        self.write("README.md", b"Generated by `bench/report.py`. Each main entry is a median.")
        self.write("bench/README.md", b"[Explore the measurements offline](local.html)")
        self.git("add", "README.md", "bench/README.md")
        self.git("rm", ".github/ISSUE_TEMPLATE/config.yml")
        errors = self.check(fails=True)
        self.assertEqual(errors.count("contains a generated report"), 2)
        self.assertIn("Restore .github/ISSUE_TEMPLATE/config.yml", errors)
        self.git("restore", "--staged", ".")
        self.check()

    def test_install_preserves_custom_hooks(self):
        hook = self.write(".git/hooks/pre-push", b"custom")
        self.assertIn("existing", self.install(fails=True))
        self.assertEqual(hook.read_bytes(), b"custom")
        self.assertFalse((hook.parent / "pre-commit").exists())
        self.git("config", "core.hooksPath", "my-hooks")
        self.assertIn("core.hooksPath", self.install(fails=True))
        self.assertFalse((self.repo / "my-hooks").exists())

    def test_main_is_readable_but_not_a_commit_or_push_destination(self):
        python = "python" if os.name == "nt" else "python3"
        self.write(".git/hooks/pre-commit", f"#!/bin/sh\nexec {python} -m tools.repo\n".encode())
        self.write(".git/hooks/pre-push", f"#!/bin/sh\nexec {python} -m tools.hooks --push\n".encode())
        self.install()
        self.git("branch", "-m", "main")
        self.check()
        for name in ("pre-commit", "pre-merge-commit"):
            self.assertIn("topic branch", self.git("hook", "run", name, fails=True))
        self.git("switch", "-c", "topic")
        self.git("hook", "run", "pre-commit")
        self.git("hook", "run", "pre-merge-commit")
        zero = "0" * len(self.base)
        good = f"refs/heads/topic {self.base} refs/heads/topic {zero}\n"
        push = (sys.executable, "-m", "tools.hooks", "--push")
        delete = f"(delete) {zero} refs/heads/main {self.base}\n"
        for update in (f"HEAD {self.base} refs/heads/main {zero}\n", delete):
            self.assertIn("topic branch", self.command(*push, stdin=good + update, fails=True))
        self.assertIn("Checked 1 commits", self.command(*push, stdin=good))
        # Simulate a linked checkout whose module predates the main branch rule.
        # Use Git's shell on Windows too, without requiring git hook --to-stdin.
        self.write("tools/hooks.py", b"import sys\nprint(sys.stdin.read(), end='')\n")
        probe = ("-c", "alias.probe=!.git/hooks/pre-push", "probe")
        self.assertIn("topic branch", self.git(*probe, stdin=good + delete, fails=True))
        self.assertEqual(self.git(*probe, stdin=good), good)

    def test_guard_files_are_narrow_exceptions(self):
        for name in (".agents/hooks.json", "t3.json", ".github/workflows/pr-gate.yml", "tools/agent_git.py"):
            self.write(name, (ROOT / name).read_bytes())
        self.git("add", ".")
        self.git("update-index", "--chmod=-x", "tools/agent_git.py")
        self.assertIn("--chmod=+x", self.check(fails=True))
        self.git("update-index", "--chmod=+x", "tools/agent_git.py")
        self.check()
        base = ".agents/skills/verify-nats-blood"
        for path in ("SKILL.md", "features/README.md", "features/core.md"):
            self.write(f"{base}/{path}", (ROOT / base / path).read_bytes())
        self.git("add", base)
        self.check()
        for name in ("t3.local.json", ".agents/tasks.json", ".agents/skills/blood/SKILL.md",
                     ".agents/skills/verify-unrelated/SKILL.md", f"{base}/features/scratch.md"):
            self.write(name)
            self.git("add", "-f", name)
            self.assertIn(name, self.check(fails=True))
        self.git("restore", "--staged", ".")
        self.check()

    def test_agent_hook_runs_from_its_configuration_directory(self):
        hooks = ROOT / ".agents"
        group, = json.loads((hooks / "hooks.json").read_bytes())["nats-git"]["PreToolUse"]
        self.assertEqual(group["matcher"], "run_command")
        handler, = group["hooks"]
        self.assertEqual(handler["type"], "command")

        def run(payload):
            response = subprocess.run(handler["command"], cwd=hooks, env=self.env, shell=True, check=True,
                                      timeout=handler["timeout"], text=True, input=payload, capture_output=True)
            return json.loads(response.stdout)

        def command(text):
            return run(json.dumps(dict(cwd=str(self.repo), hookEventName="PreToolUse",
                                       toolCall=dict(name="run_command", args=dict(CommandLine=text)))))

        for text in ("git push origin main", "git push origin HEAD:refs/heads/main", "git push --mirror",
                     "git -C . push -u origin +topic:main", "git add . && git commit --no-verify",
                     "git status\ngit.exe push --no-verify origin topic", "git commit -n -m example",
                     "git commit -an -m example", "git commit -nm example", "git push origin HEAD:main>/tmp/log"):
            with self.subTest(text=text):
                self.assertEqual(command(text)["decision"], "deny")
        for text in ("make check", "git push origin topic", "git push origin HEAD", "git push origin main:topic",
                     "git status && git push origin feature/main", "echo 'git push origin main'"):
            with self.subTest(text=text):
                self.assertEqual(command(text), {})
        self.git("branch", "-m", "main")
        self.assertEqual(command("git push")["decision"], "deny")
        for text in ("git stash push -u", "git log -n 5 --grep commit", "git push origin --tags"):
            self.assertEqual(command(text), {})
        self.assertEqual(run("{")["decision"], "deny")

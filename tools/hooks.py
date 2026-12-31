"""Install repository-local Git checks without replacing custom hooks."""
import argparse
import os
import subprocess
import sys

from .repo import check_history, git
from .starter import ROOT

BRANCH_HINT = "Use a topic branch and a pull request. Start with git switch -c <topic>."


def install():
    if not ROOT.samefile(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\n"))):
        raise ValueError("Run make install-hooks at the top of a Git clone of this project.")
    if subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=ROOT,
                      stdout=subprocess.DEVNULL).returncode != 1:
        raise ValueError("Custom core.hooksPath. Keep it and call make repo-check from your own commit hook.")
    folder = ROOT / os.fsdecode(git("rev-parse", "--git-path", "hooks").rstrip(b"\n"))
    folder.mkdir(parents=True, exist_ok=True)
    python = "python" if os.name == "nt" else "python3"
    old_commit = f"#!/bin/sh\nexec {python} -m tools.repo\n".encode()
    old_push = f"#!/bin/sh\nexec {python} -m tools.hooks --push\n".encode()
    # Worktrees share hooks, including with checkouts that predate this guard.
    commit = f"""#!/bin/sh
if test "$(git symbolic-ref -q HEAD)" = refs/heads/main; then
    echo 'No commits on main. {BRANCH_HINT}' >&2
    exit 1
fi
exec {python} -m tools.repo
""".encode()
    # Only the destination field can have a space on both sides of the ref.
    pre_push = f"""#!/bin/sh
updates=$(cat) || exit 1
test -n "$updates" || exit 0
case "$updates" in
    *' refs/heads/main '*) echo 'No direct updates to main. {BRANCH_HINT}' >&2; exit 1 ;;
esac
printf '%s\\n' "$updates" | {python} -m tools.hooks --push
""".encode()
    hooks = {folder / "pre-commit": (commit, old_commit), folder / "pre-merge-commit": (commit, old_commit),
             folder / "pre-push": (pre_push, old_push)}
    for path, known in hooks.items():
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1
                                                    or path.read_bytes() not in known)):
            raise ValueError(f"Keep the existing {path} hook. Integrate the checks in tools/hooks.py manually.")
    for path, (data, old) in hooks.items():
        if path.exists():
            if path.read_bytes() == old:
                path.write_bytes(data)
        else:
            with path.open("xb") as stream:
                stream.write(data)
        path.chmod(0o755)
        print(f"Enabled {path}")


def push(lines):
    # A name like origin can be repointed. Only the remote's advertised
    # old object IDs establish which history is already present there.
    tips, bases = set(), set()
    for line in lines:
        _, tip, destination, base = line.split()
        if destination == "refs/heads/main":
            raise ValueError(f"No direct updates to main. {BRANCH_HINT}")
        if not int(tip, 16):  # Deletions introduce no files.
            continue
        tips.add(tip)
        if int(base, 16):
            bases.add(base)
    check_history(tips, bases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--install", action="store_true")
    mode.add_argument("--push", action="store_true", help="read Git pre-push updates from stdin")
    args = parser.parse_args()
    try:
        if args.install:
            install()
        else:
            push(sys.stdin)
    except (ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Repository hook failed\n{exc}")

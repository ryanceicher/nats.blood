#!/usr/bin/env python3
"""Antigravity PreToolUse for run_command. Git's pre-push hook checks the resolved refs."""
import json
import re
import shlex
import subprocess
import sys

TOPIC = "Push a topic branch and open a pull request. Direct updates to main are blocked."
BYPASS = "Remove the hook bypass flag. Fix the reported problem and rerun make repo-check."


def commands(command):
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()<>\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    words = []
    for token in lexer:
        if re.fullmatch(r"[;&|()<>\n]+", token):
            yield words
            words = []
        else:
            words.append(token)
    yield words


def reason(words, cwd):
    for i, word in enumerate(words):
        if word.replace("\\", "/").split("/")[-1].lower() not in ("git", "git.exe"):
            continue
        args = iter(words[i + 1:])
        directories = []
        for action in args:
            if action == "-C":
                directories.extend(["-C", next(args, "")])
            elif action in ("-c", "--git-dir", "--work-tree", "--namespace", "--config-env"):
                next(args, None)
            elif not action.startswith("-"):
                break
        else:
            continue
        flags = list(args)
        if "--no-verify" in flags or (action == "commit" and any(re.match(r"-[aqievpsoz]*n", f) for f in flags)):
            return BYPASS
        if action != "push":
            continue
        push = flags
        refs = [arg.lstrip("+").split(":")[-1] for arg in push if not arg.startswith("-")]
        if any(a in ("--all", "--branches", "--mirror") for a in push):
            return TOPIC
        if any(ref in ("main", "refs/heads/main", "*", "refs/heads/*", "") for ref in refs):
            return TOPIC
        if (len(refs) < 2 and "--tags" not in push) or "HEAD" in refs:
            branch = subprocess.check_output(["git", *directories, "branch", "--show-current"], cwd=cwd or None,
                                             timeout=2, stderr=subprocess.DEVNULL)
            if branch.strip() == b"main":
                return TOPIC
    return None


def decision(event):
    args = event["toolCall"]["args"]
    for words in commands(args["CommandLine"]):
        if message := reason(words, args.get("Cwd") or event.get("cwd")):
            return {"decision": "deny", "reason": message}
    return {}


if __name__ == "__main__":
    try:
        result = decision(json.load(sys.stdin))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
        # Workspace hooks fail open on nonzero exit or invalid output.
        result = {"decision": "deny", "reason": "Could not check the command. Check quoting, Git and the hook input."}
    print(json.dumps(result))

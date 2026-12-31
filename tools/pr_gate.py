"""Check a PR description from stdin or a GitHub event. Never execute or echo its contents."""
import argparse
import json
import re
import sys
from pathlib import Path

ISSUE = re.compile(r"\b(?:closes|fixes):?\s+#[1-9]\d*\b", re.I)
EXCEPTION = re.compile(r"^(?:[-*]\s*)?no issue:\s*(.*)$", re.I)
EMPTY = re.compile(r"(?:n/?a|none|todo|tbd|tba|placeholder|pending|fill (?:this )?in|reason|"
                   r"before|after|results?|commands?|tests? pass(?:ed)?|verified)(?: here)?", re.I)


def populated(line):
    line = re.sub(r"^(?:[-*+]\s+)?\[[ xX]\]\s*", "", line)
    line = re.sub(r"<[^>]*>|~~.*?~~", "", line).strip(" \t-*[]_`.:…")
    line = re.sub(r"^(?:before|after|commands?|results?)\W+", "", line, flags=re.I)
    return any(ch.isalnum() for ch in line) and not EMPTY.fullmatch(line)


def problems(body):
    linked = verified = verifying = False
    fence = ""
    for raw in re.sub(r"<!--.*?(?:-->|$)", "", body or "", flags=re.S).splitlines():
        line = raw.strip()
        if raw.expandtabs(4).startswith("    "):
            # An indented transcript can contain evidence but cannot link the PR.
            verified |= verifying and populated(line)
            continue
        if fence:
            if line.rstrip(fence[0]) == "" and len(line) >= len(fence):
                fence = ""
            elif verifying and populated(line):
                verified = True
            continue
        if marker := re.match(r"^`{3,}|^~{3,}", line):
            fence = marker[0]
            continue
        if line.startswith(">"):
            continue
        if re.match(r"^#{1,2}\s", line):
            verifying = bool(re.fullmatch(r"##\s+Verification(?:\s+#+)?", line, re.I))
            continue
        plain = re.sub(r"`[^`]*`|~~.*?~~", "", line)
        if reason := EXCEPTION.match(plain):
            linked |= populated(reason[1])
        elif ISSUE.search(plain):
            linked = True
        elif verifying and not line.startswith("#") and populated(line):
            verified = True
    if not linked:
        yield "Link the work with Closes #<number> or Fixes #<number>. For a trivial change write No issue: and explain why."
    if not verified:
        yield "Fill in ## Verification with the command and observed before/after results outside comments."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", type=Path, help="GitHub pull_request event JSON instead of Markdown on stdin")
    args = parser.parse_args()
    body = json.loads(args.event.read_bytes())["pull_request"]["body"] if args.event else sys.stdin.read()
    errors = list(problems(body))
    if errors:
        sys.exit("\n".join(errors))
    print("Found an issue link or exception and a populated verification section.")


if __name__ == "__main__":
    main()

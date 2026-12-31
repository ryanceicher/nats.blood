"""Check local Markdown destinations and Blood snippets against the examples."""
import argparse
import re
from functools import cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


@cache
def anchors(path):
    names = set()
    for title in re.findall(r"^#+ (.*)$", path.read_text(), flags=re.M):
        anchor = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
        names.add(anchor)
    return names


@cache
def line_count(path):
    return len(path.read_text().splitlines())


def resolves(root, source, destination):
    url = urlsplit(destination)
    if url.scheme or url.netloc:
        return True
    target = (source.parent / unquote(url.path)).resolve() if url.path else source
    if not target.is_relative_to(root) or not target.exists():
        return False
    anchor = unquote(url.fragment)
    if not anchor:
        return True
    if not target.is_file():
        return False
    if re.fullmatch(r"L[0-9]+", anchor):
        return 1 <= int(anchor[1:]) <= line_count(target)
    return target.suffix == ".md" and anchor in anchors(target)


def normalized(text):
    return "\n".join(line.strip() for line in text.strip().splitlines())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="checkout or extracted source package")
    parser.add_argument("--starter", action="store_true", help="check the smaller standalone starter workspace")
    args = parser.parse_args()
    root = args.root.resolve()
    skill = root / ".agents/skills/verify-nats-blood"
    paths = (".", "docs", "lib", "examples", "bench", ".github", skill, skill / "features")
    documents = sorted(path for folder in paths for path in (root / folder).glob("*.md"))
    if root / "README.md" not in documents:
        parser.error("missing README.md")
    examples = [normalized(path.read_text()) for path in (root / "examples").glob("*.blood")]
    links = snippets = 0
    errors = []
    if args.starter:
        if (root / ".agents").exists() or (root / "AGENTS.md").exists():
            parser.error("Keep repository tooling out of the starter. Review tools/starter.py sources().")
    else:
        for required in (skill / "SKILL.md", skill / "features/README.md"):
            if not required.is_file():
                parser.error(f"Restore {required.relative_to(root)} for the live verification map.")
        index = (skill / "features/README.md").read_text(encoding="utf-8")
    for source in documents:
        text = source.read_text()
        label = source.relative_to(root)
        if not args.starter and source.parent == skill / "features" and source.name != "README.md":
            if index.count(f"]({source.name})") != 1:
                errors.append(f"Link {source.name} exactly once from {label.parent}/README.md")
            titles = re.findall(r"^## (.+)$", text, re.M)
            if (len(titles) != 4 or titles[:2] != ["Sub-features", "How to get to it (user POV)"]
                    or not titles[2].startswith("Driving it with ") or titles[3] != "Gotchas"):
                errors.append(f"{label} needs Sub-features, How to get to it (user POV), Driving it with <harness> "
                              "and Gotchas as its four level-two headings")
        for dest in re.findall(r"\]\(([^)\n]+)\)", text):
            if not resolves(root, source, dest):
                errors.append(f"{label} has an unresolved target {dest}")
            links += 1
        for block in re.findall(r"^```blood\n(.*?)^```$", text, flags=re.M | re.S):
            if source == root / "README.md" and block.startswith("namespace hello\n"):
                # This standalone application is compiled and run by make package-check.
                snippets += 1
                continue
            if not any(normalized(block) in sample for sample in examples):
                errors.append(f"{label} has an outdated Blood example starting with {block.splitlines()[0]}")
            snippets += 1
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {links} links and {snippets} Blood snippets in {len(documents)} documents.")


if __name__ == "__main__":
    main()

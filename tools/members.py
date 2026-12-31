"""Public data types and service contracts from the pinned Blood compiler."""
import html
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = {"struct": "Structures", "enum": "Enums", "service": "Services", "trait": "Traits",
            "bundle": "Capability bundles", "const": "Constants"}
# Separate outer fields, preserving e.g. Map<K, V>, quoted commas, inline
# defaults and function pointers. Validate the order against compiler output.
STRING = r'"(?:\\.|[^"\\])*"'
COMMENTS = re.compile(f"({STRING})|//[^\n]*")
TOKENS = re.compile(f'{STRING}|->|=>|[][{{}}()<>,]')
PAIRS = {"]": "[", ")": "(", "}": "{", ">": "<"}
FIELD = re.compile(r'(?:@std\.Json\([^)]*\)\s*)*(priv\s+)?(\w+)\s*:\s*(.+)', re.S)
METHOD = re.compile(r"^    (fn (\w+)\b.*?)(;|(?<!fails )(?<!needs )(?<!from )\{)", re.M | re.S)


@dataclass(frozen=True)
class Member:
    name: str
    declaration: str
    doc: str = ""


@dataclass(frozen=True)
class Details:
    doc: str
    members: list[Member]
    opaque: bool = False


def outer_fields(body):
    body = COMMENTS.sub(r"\1", body)
    start = 0
    stack = []
    for match in TOKENS.finditer(body):
        symbol = match[0]
        if symbol in PAIRS.values():
            stack.append(symbol)
        elif symbol in PAIRS:
            if not stack or stack.pop() != PAIRS[symbol]:
                raise ValueError("mismatched field delimiter")
        elif symbol == "," and not stack:
            yield body[start:match.start()].strip()
            start = match.end()
    if stack:
        raise ValueError("unbalanced field declaration")
    if rest := body[start:].strip():
        yield rest


def fields(body, declared):
    # member_docs includes private fields. Never expose a field unless
    # the compiler's source and signature agree on it and its position.
    for raw, member in zip(outer_fields(body), declared, strict=True):
        match = FIELD.fullmatch(raw)
        if not match or match[2] != member["name"]:
            raise ValueError(f"unexpected field, expected {member['name']}")
        if not match[1]:
            name = member["name"]
            label = f"{name}: {member['ty']}"
            if default := re.search(r"=(?!>)", match[3]):
                label += " = " + match[3][default.end():].strip()
            yield Member(name, label, member["doc"])


def describe(kind, source, signature):
    doc = signature["doc"]
    declared = signature["member_docs"]
    declaration = re.search(r"^pub ", source, re.M)
    if not declaration:
        raise ValueError("missing public declaration")
    source = source[declaration.start():]
    if kind == "const":
        label = source.removeprefix("pub const ").strip()
        return Details(doc, [Member(label.split(":")[0], label)])
    if "{" not in source or "}" not in source:
        raise ValueError("missing declaration body")
    body = source.split("{", 1)[1].rsplit("}", 1)[0]
    if kind == "struct":
        public = list(fields(body, declared))
        return Details(doc, public, len(public) != len(declared))
    if kind == "enum":
        variants = []
        for member in declared:
            ty = member.get("ty", "")
            label = member["name"] + (" " if ty.startswith("{") else "") + ty
            variants.append(Member(member["name"], label, member["doc"]))
        return Details(doc, variants)
    if kind == "bundle":
        return Details(doc, [Member(name, name) for name in outer_fields(body)])
    docs = {m["name"]: m["doc"] for m in declared}
    methods = []
    for declaration, name, end in METHOD.findall(body):
        label = " ".join(declaration.split())
        note = docs.get(name, "")
        if end == "{":
            note = (note + " Default implementation available.").strip()
        methods.append(Member(name, label, note))
    if not methods or len(methods) != len(re.findall(r"^\s*fn \w+", body, re.M)) or docs.keys() - {m.name for m in methods}:
        raise ValueError("unrecognized service or trait declaration")
    return Details(doc, methods)


def inspect_types(items):
    types = {f"nats.{item.name}": item for item in items if item.kind in SECTIONS}

    def show(*flags):
        command = ["blood", "show", "--json", *flags, *types]
        result = json.loads(subprocess.check_output(command, cwd=ROOT))
        # A single lookup is unwrapped in Blood's JSON interface.
        if not result["ok"]:
            raise ValueError("blood show failed")
        entries = {row["name"]: row for row in result.get("items", [result])}
        if entries.keys() != types.keys():
            raise ValueError("incomplete type information from blood show")
        return entries

    sources = show()
    signatures = show("--sig", "--docs")
    result = {}
    for name, item in types.items():
        try:
            if sources[name]["hash"] != signatures[name]["hash"]:
                raise ValueError("source changed during inspection")
            result[item.name] = describe(item.kind, sources[name]["text"], signatures[name])
        except (KeyError, ValueError) as exc:
            raise ValueError(f"could not document {name}: {exc}") from exc
    return result


def prose(text):
    """Keep compiler comments as plain prose, including e.g. <duration>."""
    return html.escape(" ".join(text.split()), quote=False).replace("*", "&#42;")


def render(items, details):
    methods = {item.section() for item in items if item.kind == "fn"}
    sections = [(kind, title, sorted((i for i in items if i.kind == kind), key=lambda i: i.name))
                for kind, title in SECTIONS.items()]
    lines = [
        "# Public types and defaults", "",
        "Use the [signature index](api.md) for functions and layers. "
        "Each declaration below links to its implementation. Structures list public fields "
        "and show defaults where declared. Fields without a default are required in a literal. "
        "Services and traits list the methods available to their callers.", "",
        " · ".join(f"[{title}](#{title.lower().replace(' ', '-')})" for _, title, group in sections if group),
    ]
    for _, title, group in sections:
        if not group:
            continue
        lines.extend(["", "## " + title, "",
                      " · ".join(f"[{i.name}](#{i.name.lower()})" for i in group)])
        for item in group:
            info = details[item.name]
            link = f"[`{item.signature}`](../{item.path}#L{item.line})"
            if item.name in methods:
                link += f" · [Methods](api.md#{item.name.lower()})"
            lines.extend(["", "### " + item.name, "", link])
            if info.doc:
                lines.extend(["", prose(info.doc)])
            if info.opaque:
                lines.extend(["", "Other fields are private." if info.members else "All fields are private."])
            if info.members:
                lines.append("")
            for member in info.members:
                label = f"- `{member.declaration}`"
                if member.doc:
                    label += " — " + prose(member.doc)
                lines.append(label)
    return "\n".join(lines) + "\n"


def lookup(query, items):
    """Print a type, or one of its public fields, variants or methods."""
    name, sep, field = query.removeprefix("nats.").partition(".")
    selected = [i for i in items if i.kind in SECTIONS and i.name.casefold() == name.casefold()]
    if not selected:
        raise SystemExit(f"No public type or constant named {name}.")
    item, = selected
    detail = inspect_types(selected)[item.name]
    matches = [m for m in detail.members if not sep or m.name.casefold() == field.casefold()]
    if sep and not matches:
        raise SystemExit(f"No public member {field} in {item.name}.")
    print(f"{item.path}:{item.line}  {item.signature}")
    if detail.doc:
        print(detail.doc)
    for match in matches:
        print("  " + match.declaration)
        if match.doc:
            print("    " + " ".join(match.doc.split()))
    if detail.opaque and not sep:
        print("  Other fields are private." if matches else "  All fields are private.")

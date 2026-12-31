"""Run release-specific protocol scenarios against real, isolated NATS servers."""
import subprocess
import sys
from pathlib import Path

from bench.run import SERVER
from examples import EXPECTED, check_examples
from support import GO, VERIFY, execute, server
from test_object import RENAME_CASES
from test_quickstart import quickstart

# Keep features that genuinely work on older releases in the common list.
# js-compat also verifies the expected errors for unsupported operations.
FEATURES = {
    (2, 10): (
        "core", "shared", "shared-futures", "js-compat", "js-stream", "js-objects", "js-kv-watch",
        "js-kv-replication", "js-async", "js-pull", "js-push", "js-prefetch",
        "js-ordered", "js-cursor", "shared-cursor", "js-json", "shared-json", "shared-watch",
        "shared-objects", "graceful", "shared-graceful", "scope-subs", "shared-channels",
        "shared-service-pool", "shared-pubqueue-tiny", "shared-pubqueue", "js-lost-pull",
        "shared-lost-pull", "js-ordered-push", "shared-ordered-push", "js-backup", "shared-backup",
        *RENAME_CASES,
    ),
    (2, 11): (
        "js-kv", "js-key-list", "js-publish", "js-snapshot", "shared-snapshot",
        "js-direct", "shared-direct",
    ),
    (2, 12): ("js-advanced", "js-priority"),
    (2, 14): (
        "js-fast", "shared-fast", "js-atomic", "shared-atomic", "js-handles", "shared-handles",
        "js-consumers", "shared-js",
    ),
}


def check(binary: Path, expected=None):
    banner = subprocess.check_output([binary, "-v"], text=True).strip()
    version = banner.split()[-1].removeprefix("v")
    if expected and version != expected:
        raise RuntimeError(f"expected {expected}, got {banner}")
    release = tuple(map(int, version.split(".")[:2]))
    cases = [name for minimum, names in FEATURES.items() if release >= minimum for name in names]
    if not cases:
        raise RuntimeError(f"{banner} predates the releases covered by this suite")
    case = "examples"
    try:
        check_examples(SERVER.parent / "sample", binary)
        case = "CLI walkthrough"
        quickstart(binary)
        for case in cases:
            with server(js=case not in {"core", "shared", "shared-futures"}, binary=binary) as env:
                execute(env, case, binary=VERIFY, BLOOD_RT_LOCKDEP="strict")
        for case in ("js", "kv", "obj"):
            with server(js=True, binary=binary) as env:
                execute(env, case + "-create", binary=GO)
                prefix = "js" if case == "js" else "js-" + case
                execute(env, prefix + "-interop", binary=VERIFY)
                execute(env, case + "-check", binary=GO)
                if case != "js":
                    execute(env, prefix + "-verify", binary=VERIFY)
    except Exception as error:
        raise RuntimeError(f"{banner} failed {case}") from error
    print(f"{banner} passed {len(cases)} scenarios, {len(EXPECTED)} examples, the CLI walkthrough "
          "and 3 Go interoperability checks", flush=True)


if __name__ == "__main__":
    for pinned in sys.argv[1:]:
        check(SERVER.parent / "compat" / pinned / SERVER.name, expected=pinned)
    check(SERVER)

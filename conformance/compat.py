"""Drive unmodified nats.go compatibility responders and their Blood ports.

The Go peer is a local substitute for the external controller, not the
implementation under test. Both sides exchange messages over a fresh broker.
"""
import select
import shutil
import subprocess
import sys
from pathlib import Path

from catalog import ROOT, discover, inventory

sys.path.insert(0, str(ROOT))
from bench.run import server

BENCH = ROOT / "bench"
GO = ["mise", "exec", "go@1.27.5", "--", "go"] if shutil.which("mise") else ["go"]


def build_peer(work):
    subprocess.run([*GO, "build", "-o", work / "compat-peer", "../conformance/peer/main.go"],
                   cwd=BENCH, check=True)


def drive(binary, key, scenario, tmp, timeout, *, reference=False):
    with server(js=True) as env, subprocess.Popen(
        [binary.parent / "compat-peer", scenario], env=env, cwd=tmp,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as peer:
        try:
            if not select.select([peer.stdout], [], [], 5)[0]:
                raise RuntimeError("compatibility peer was not ready")
            startup = peer.stdout.readline().decode().strip().split()
            if not startup or startup[0] != "ready":
                raise RuntimeError("compatibility peer startup failed " + peer.stderr.read().decode())
            env.update(BLOOD_THREADS="4", PORT_SCENARIO=scenario,
                       PORT_PAYLOAD_URL=startup[1] if len(startup) > 1 else "")
            if reference:
                env["NATS_URL"] = "nats://" + env["NATS_ADDR"]
                args = [binary, "-test.run=^" + key.split(".")[-1] + "$", "-test.timeout=20s", "-test.v"]
            else:
                args = [binary, key]
            result = subprocess.run(args, env=env, cwd=tmp, capture_output=True, timeout=timeout)
            if result.returncode and peer.poll() is None:
                return result
            _, errors = peer.communicate(timeout=2)
            if peer.returncode:
                raise AssertionError("compatibility peer - " + errors.decode().strip())
            return result
        finally:
            if peer.poll() is None:
                peer.kill()


def verify_go():
    """Independently validate this driver against the pinned Go responders."""
    from tempfile import TemporaryDirectory
    sys.path.insert(0, str(ROOT / "tests"))
    from fixtures import go_source
    cases = {k: p for k, p in discover(inventory()).items() if k.startswith("test/compat.")}
    if len(cases) != 10:
        raise ValueError("expected all 10 compat tests")
    with TemporaryDirectory(prefix="compat-reference-") as name:
        tmp = Path(name)
        binary = tmp / "compat-reference"
        build_peer(tmp)
        subprocess.run([*GO, "test", "-tags", "compat", "-c", "-o", binary,
                        go_source() / "test" / "compat_test.go"], cwd=BENCH, check=True)
        for key, port in cases.items():
            res = drive(binary, key, port.fixture.removeprefix("compat-"), tmp, 25, reference=True)
            if res.returncode or b"--- PASS: " + key.split(".")[-1].encode() not in res.stdout:
                raise RuntimeError((res.stdout + res.stderr).decode())
            print("Go reference passed", key)
    return list(cases)


if __name__ == "__main__":
    verify_go()

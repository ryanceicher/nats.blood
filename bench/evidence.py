"""Bind a long local benchmark run to its inputs and completed result files."""
import hashlib
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

from run import HERE, SERVER
from suite import PROGRAMS, cpu_model

RECORD = "matrix.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git_revision(output):
    root = HERE.parent

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.DEVNULL, text=True).strip()

    try:
        if Path(git("rev-parse", "--show-toplevel")).resolve() == root:
            paths = ["."]
            if output.resolve().is_relative_to(root) and output.resolve() != root:
                paths.append(":(exclude,literal)" + str(output.resolve().relative_to(root)))
            return dict(commit=git("rev-parse", "HEAD"), dirty=bool(git("status", "--porcelain", "--", *paths)))
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass  # Source distributions have no Git metadata.
    return None


def inputs(args, archives):
    binaries = dict(PROGRAMS, server=SERVER, measure=HERE / "bin/measure", verify=HERE / "bin/verify")
    tests = HERE.parent / "tests"
    tools = [*HERE.glob("*.py"), tests / "broker.py", tests / "cluster.py", tests / "support.py"]
    return dict(
        source=git_revision(args.output), blood_release_flags=os.environ.get("MATRIX_BLOOD_FLAGS"),
        cpu=cpu_model(), kernel=platform.release(), architecture=platform.machine(), python=platform.python_version(),
        client_cpus=args.client_cpus, server_cpus=args.server_cpus, affinity=sorted(os.sched_getaffinity(0)),
        binaries_sha256={name: digest(path) for name, path in binaries.items()},
        archives_sha256={name: digest(path) for name, path in archives.items() if path},
        scripts_sha256={str(path.relative_to(HERE.parent)): digest(path) for path in sorted(tools)},
    )


def load(folder):
    data = json.loads((folder / RECORD).read_text())
    if not isinstance(data, dict) or data.get("schema") != 1 or not all(
        isinstance(data.get(k), dict) for k in ("inputs", "completed")
    ):
        raise ValueError(f"invalid {RECORD}")
    groups = data.get("groups")
    if (not isinstance(groups, list) or not all(isinstance(k, str) for k in groups)
            or len(set(groups)) != len(groups) or set(data["completed"]) - set(groups)):
        raise ValueError(f"invalid {RECORD}")
    return data


def write_json(path, data, **options):
    """Close the temporary file before replacing a checkpoint, as required on Windows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8", newline="\n")
    staged = Path(tmp.name)
    try:
        with tmp:
            json.dump(data, tmp, **options)
            tmp.write("\n")
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def save(folder, data):
    write_json(folder / RECORD, data, indent=2, sort_keys=True)


def start(folder, current, selected, *, resume, partial):
    """Keep a partial rerun tied to an existing matrix. Standalone groups need no manifest."""
    manifest = folder / RECORD
    if not resume and not partial:
        if manifest.exists():
            raise ValueError(f"{manifest} exists. Use --resume or a fresh --output directory.")
        record = dict(schema=1, inputs=current, groups=sorted(selected), completed={})
        save(folder, record)
        return record
    if not manifest.is_file():
        if partial and not resume:
            return None
        raise ValueError(f"no {RECORD} to resume in {folder}")
    record = load(folder)
    expected = set(record["groups"])
    if set(selected) - expected or (not partial and expected != set(selected)):
        raise ValueError("include the optional groups from the original run when resuming")
    if record["inputs"] != current:
        keys = sorted(k for k in record["inputs"].keys() | current.keys()
                      if record["inputs"].get(k) != current.get(k))
        raise ValueError(f"benchmark inputs changed ({', '.join(keys)}). Use a new --output directory.")
    return record


def result_path(folder, name):
    return folder / f"{name}.json"


def completed(folder, record, name):
    if name not in record["completed"]:
        return False
    path = result_path(folder, name)
    if not path.is_file() or digest(path) != record["completed"][name]:
        raise ValueError(f"changed or missing {name}.json. Repeat the group with --resume --only {name}.")
    return True


def finish(folder, record, name):
    if record is None:
        return
    record["completed"][name] = digest(result_path(folder, name))
    save(folder, record)


def verify(folder, names):
    # Older public snapshots and separately assembled reports predate the record.
    if not (folder / RECORD).exists():
        return None
    record = load(folder)
    if set(names) != set(record["groups"]) or set(names) != set(record["completed"]):
        raise ValueError(f"incomplete or mixed benchmark groups in {RECORD}")
    for name in names:
        completed(folder, record, name)
    return record["inputs"]

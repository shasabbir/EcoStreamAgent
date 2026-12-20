"""Activate the validated runtime after live profiling and release the main plan."""

import json
from pathlib import Path
import subprocess
import sys

from ecostream.batch import _sealed
from ecostream.episode import EpisodeConfig, _source_hash
from ecostream.kubernetes import Kube
from ecostream.protocol import read_assignments
from ecostream.provenance import sha256_file, sha256_json, write_atomic_json

ROOT = Path("artifacts/raw/gemma-study-20261211")
PROGRESS = ROOT / "progress"
PREVIEW = Path("tmp/main-runtime-preview")
FILES = tuple(Path(f"src/ecostream/{name}.py") for name in ("episode", "protocol", "study_model"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def projected_source():
    paths = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--",
         "src", "infrastructure", "workloads", "pyproject.toml", "requirements.txt"],
        text=True,
    ).splitlines()
    return sha256_json({
        name: sha256_file(PREVIEW / name if Path(name) in FILES else Path(name))
        for name in sorted(set(paths)) if Path(name).is_file()
    })


def record_preview():
    identity = {
        "source_before": _source_hash(),
        "expected_source_after": projected_source(),
        "files": {
            path.as_posix(): {"before": sha256_file(path), "after": sha256_file(PREVIEW / path)}
            for path in FILES
        },
    }
    write_atomic_json(PREVIEW / "release-identity.json", identity)


def ensure_profiles_complete():
    for lane in ("a", "b"):
        plan = ROOT / f"main-release-calibration-{lane}"
        assigned = read_assignments(plan)
        if len(assigned) != 26 or any(
            _sealed(plan / "runs" / run, EpisodeConfig.model_validate(config)) is None
            for run, config in assigned.items()
        ):
            raise ValueError(f"main-release-calibration-{lane} still has assigned runs in progress")
    for context in ("k3d-ecostream", "k3d-ecostream-lane-b"):
        kube = Kube(("wsl.exe", "-d", "EcoStreamUbuntu", "--", "kubectl"), context)
        if kube.run("get", "lease", "ecostream-active-episode", "--ignore-not-found", "-o", "name"):
            raise ValueError(f"finish the active {context} episode before activating new source")


def activate():
    ensure_profiles_complete()
    identity = read_json(PREVIEW / "release-identity.json")
    if set(identity["files"]) != {path.as_posix() for path in FILES}:
        raise ValueError("unexpected paths in release source preview")
    model_candidate = PROGRESS / "main-model-release-candidate.json"
    if read_json(PROGRESS / "main-fit-status.json").get("status") != "candidate_validated":
        raise ValueError("the candidate intervention model has not passed fit validation")
    new = read_json(model_candidate)
    qualification = PROGRESS / "main-parallel-qualification.json"
    qualified = read_json(qualification)
    if not qualified["qualified"] or qualified["source"] != identity["source_before"]:
        raise ValueError("the preceding parallel hardware qualification must match the original runtime")

    for path in FILES:
        hashes = identity["files"][path.as_posix()]
        if sha256_file(path) not in {hashes["before"], hashes["after"]}:
            raise ValueError(f"source changed since preview: {path}")
        if sha256_file(PREVIEW / path) != hashes["after"]:
            raise ValueError(f"preview changed after review: {path}")
    if projected_source() != identity["expected_source_after"]:
        raise ValueError("another runtime or workload file changed after preview")
    if all(sha256_file(path) == identity["files"][path.as_posix()]["before"] for path in FILES):
        if _source_hash() != identity["source_before"]:
            raise ValueError("other runtime or workload source changed after parallel qualification")

    for path in FILES:
        if sha256_file(path) == identity["files"][path.as_posix()]["before"]:
            temporary = path.with_name(f".{path.name}.main-release")
            temporary.write_bytes((PREVIEW / path).read_bytes())
            temporary.replace(path)

    if _source_hash() != identity["expected_source_after"]:
        raise ValueError("installed runtime differs from the verified source preview")
    subprocess.run([sys.executable, "-m", "pytest", "-q"], check=True)
    write_atomic_json(PROGRESS / "main-runtime-install.json", {
        **identity, "source_after": _source_hash(), "qualification_sha256": sha256_file(qualification),
        "compatibility_basis": (
            "The qualification used development profiles. The release edits add a held-out decision gate, "
            "model identity checks, and explicit sink delays for the plan. The Kubernetes and Flink "
            "execution adapter, measurement path and workload image are shared with the qualification."
        ),
    })
    target = ROOT / "main-model.json"
    if target.is_file() and read_json(target) != new:
        raise ValueError("a different main intervention model is already present")
    write_atomic_json(target, new)
    subprocess.run([
        sys.executable, "research/runs/prepare-gemma-study.py", "freeze-main",
        "--protocol", str(PROGRESS / "main-protocol-release-candidate.yaml"),
        "--settings", str(PROGRESS / "main-settings-release-candidate.yaml"),
    ], check=True)
    print("The main plan passed freeze validation and is available to the coordinator.")


if __name__ == "__main__":
    if sys.argv[1:] == ["record-preview"]:
        record_preview()
    elif sys.argv[1:] == ["activate"]:
        activate()
    else:
        raise SystemExit("usage: install-main-release.py record-preview|activate")

"""Resume a sequential batch from sealed episode evidence."""

from __future__ import annotations

import json
import re
import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .episode import _source_hash, run_episode
from .models import RunManifest, RunStatus
from .provenance import sha256_file, sha256_json, write_atomic_json

SUCCESS = {"pass", "check_pass", "profile_complete"}
ACTIVE_LEASE = "ecostream-active-episode"


@contextmanager
def batch_lock(path: Path):
    with path.open("a+b") as handle:
        try:
            if sys.platform == "win32":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(f"another dispatcher is using {path.parent}") from exc
        yield


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _sealed(directory: Path, config) -> dict | None:
    index = directory / "sha256.json"
    if not index.exists():
        return None
    required = {"private/config.json", "private/runtime.json", "manifest.json", "summary.json"}
    try:
        hashes = _read(index)
        if not isinstance(hashes, dict) or not required <= hashes.keys():
            raise ValueError("missing required evidence")
        for name, expected in hashes.items():
            path = (directory / name).resolve()
            if not path.is_relative_to(directory.resolve()) or sha256_file(path) != expected:
                raise ValueError(f"hash mismatch: {name}")
        manifest = RunManifest.model_validate(_read(directory / "manifest.json"))
        if (
            manifest.run_id != directory.name
            or manifest.status not in {RunStatus.COMPLETE, RunStatus.FAILED}
            or _read(directory / "private/config.json") != config.saved_config()
        ):
            raise ValueError("terminal manifest or assignment mismatch")
        return _read(directory / "summary.json")
    except (OSError, ValueError) as exc:
        raise ValueError(f"invalid sealed evidence at {directory}: {exc}") from exc


def _recover(directory: Path, kube) -> None:
    owner = directory / "private/runtime.json"
    if not owner.exists():
        return  # The resource name is persisted before creating its lease.
    name = _read(owner)["resource_name"]
    if not re.fullmatch(re.escape(directory.name) + "-[a-f0-9]{8}", name):
        raise ValueError(f"unexpected runtime owner for {directory}")
    lease = kube.run("get", "lease", ACTIVE_LEASE, "--ignore-not-found", "-o", "json")
    if not lease or json.loads(lease)["spec"]["holderIdentity"] != name:
        return
    snapshots = kube.get("flinkstatesnapshots")["items"]
    resources = [
        ("flinkstatesnapshot", row["metadata"]["name"])
        for row in snapshots
        if row["spec"].get("jobReference", {}).get("name") == name
    ]
    resources.extend((("flinkdeployment", name), ("pod", f"{name}-source"), ("lease", ACTIVE_LEASE)))
    for kind, resource in resources:
        kube.run("delete", kind, resource, "--ignore-not-found", "--timeout=45s", timeout=50)


def run_resumable(jobs, assigned, root, kube, image, prometheus) -> int:
    root.mkdir(parents=True, exist_ok=True)
    with batch_lock(root / ".dispatcher.lock"):
        receipt = root / "batch.json"
        identity = {
            "plan": sha256_json(list(assigned.items())),
            "source": _source_hash(),
            "image": image,
            "kubernetes": list(kube.command),
            "prometheus": prometheus,
            "calibrations": {
                model: sha256_file(Path(model))
                for model in sorted({config["model"] for config in assigned.values() if config.get("model")})
            },
        }
        if receipt.exists():
            if _read(receipt) != identity:
                raise ValueError("batch plan, code, runtime or calibration changed; use a new output root")
        else:
            if any(root.glob("ec-*")):
                raise ValueError("existing runs require their original resumable batch receipt")
            write_atomic_json(receipt, identity)
        failed = False
        for config, path in jobs:
            summary = _sealed(path, config) if path.exists() else None
            if summary is not None:
                if summary.get("cleanup_error"):
                    _recover(path, kube)
                state = "resumed"
            else:
                if path.exists():
                    _recover(path, kube)
                    archive = root / "_interrupted" / f"{path.name}-{uuid4().hex[:8]}"
                    archive.parent.mkdir(exist_ok=True)
                    path.rename(archive)
                summary = run_episode(
                    config, path, kube, image, prometheus, resource_name=f"{path.name}-{uuid4().hex[:8]}"
                )
                state = "executed"
            record = {"directory": str(path), "result": summary["result"], "state": state}
            print(json.dumps(record), flush=True)
            if state == "executed" and summary.get("cleanup_error"):
                return 1
            failed |= summary["result"] not in SUCCESS
        return int(failed)

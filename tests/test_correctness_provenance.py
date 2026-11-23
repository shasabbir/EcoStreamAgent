from __future__ import annotations

import json
from datetime import timedelta

import pytest
from pydantic import ValidationError

from ecostream.correctness import ResourceSample, account_resources, multiset_oracle
from ecostream.models import CorrectnessStatus, RunManifest, RunStatus, utc_now
from ecostream.provenance import sha256_json, write_manifest


def manifest(**updates) -> RunManifest:
    values = dict(
        run_id="run-1",
        source_hash="a" * 40,
        config_hash="b" * 64,
        container_digests={"flink": "sha256:" + "c" * 64},
        workload="nexmark-q5",
        workload_seed=1,
        scenario="capacity-step",
        policy="ecostream",
        policy_version="0.1.0",
        model_provider="deterministic",
        model_version="table-v1",
        prompt_hashes={},
        hardware_manifest="research/environment/machine-manifest.json",
        action_catalogue_version="0.1.0",
        calibration_snapshot="calibration-v1",
        evidence_locations=("artifacts/raw/run-1",),
        raw_output_location="artifacts/runs/run-1",
        started_at=utc_now(),
    )
    values.update(updates)
    return RunManifest(**values)


def test_multiset_oracle_detects_missing_and_duplicate() -> None:
    result = multiset_oracle([1, 2, 3], [1, 2, 2])
    assert result.status == CorrectnessStatus.FAIL
    assert result.missing == 1
    assert result.unexpected == 1
    assert result.duplicate_excess == 1


def test_resource_accounting_boundaries() -> None:
    result = account_resources(
        [
            ResourceSample(2, 4, 8, 3),
            ResourceSample(3, 2, 4, 2),
        ]
    )
    assert result.allocated_cpu_core_seconds == 14
    assert result.allocated_memory_gib_seconds == 28
    assert result.consumed_cpu_seconds == 5


def test_terminal_manifest_requires_finish_time() -> None:
    with pytest.raises(ValidationError):
        manifest(status=RunStatus.COMPLETE)


def test_manifest_round_trip_and_hash(tmp_path) -> None:
    item = manifest(status=RunStatus.COMPLETE, finished_at=utc_now() + timedelta(seconds=1))
    destination = tmp_path / "manifest.json"
    write_manifest(destination, item)
    loaded = json.loads(destination.read_text(encoding="utf-8"))
    assert loaded["run_id"] == "run-1"
    assert len(sha256_json(loaded)) == 64


def test_manifest_forbids_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        manifest(undeclared="leak")

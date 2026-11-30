from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
import yaml

from ecostream.episode import _verify_public_records
from ecostream.measurement import bounded_observation
from ecostream.protocol import analyze, plan_study
from ecostream.study_model import EFFECTS, HYPOTHESES, StudyModel, fit_model
from ecostream.workload import (
    AuditRecord,
    EventRecord,
    check_acknowledgements,
    expected_outputs,
    verify_outputs,
)


def test_window_oracles_detect_joins_duplicates_and_shifted_windows() -> None:
    events = [
        EventRecord(0, 500, 3, "impression", 1),
        EventRecord(1, 900, 3, "click", 1),
        EventRecord(2, 12000, 3, "impression", 1),
        EventRecord(3, 13000, 3, "click", 1),
        EventRecord(-1, 30000, -1, "watermark", 1),
    ]
    assert list(expected_outputs("join", events)) == [
        ("join", 3, 10000, 1, 0, 1),
        ("join", 3, 20000, 1, 2, 3),
    ]
    assert list(expected_outputs("aggregation", events)) == [
        ("aggregation", 3, 10000, 2, -1, -1),
        ("aggregation", 3, 20000, 2, -1, -1),
    ]
    assert list(expected_outputs("stateful-window", events)) == [("stateful-window", 3, 30000, 6, -1, -1)]
    actual = AuditRecord("join", 3, 10000, 1, 0, 1, 11000, 11030)
    oracle = verify_outputs("join", events, [actual, actual])
    assert (oracle.missing, oracle.unexpected, oracle.duplicate_excess) == (1, 1, 1)
    with pytest.raises(ValueError, match="Kafka offsets"):
        check_acknowledgements(events, [(event, index + 1) for index, event in enumerate(events)])


def test_pilot_plan_is_exactly_36_and_reproducible() -> None:
    from_yaml = yaml.safe_load(Path("config/experiments/pilot-36.yaml").read_text(encoding="utf-8"))
    options = {"split": "pilot", "model": "future-model.json"}
    plan = plan_study(from_yaml, options)
    assert len(plan) == len({row["run_id"] for row in plan}) == 36
    blocks = Counter((r["config"]["query"], r["config"]["scenario"], r["config"]["seed"]) for r in plan)
    assert set(blocks.values()) == {3}
    assert len(blocks) == 12
    assert plan == plan_study(from_yaml, options)


def test_observation_drops_private_and_unrequested_data() -> None:
    raw = {
        "captured_at": "2026-11-30T10:00:05+00:00",
        "job_id": "j",
        "vertices": ["v"],
        "configuration": {
            "parallelism": 2,
            "taskmanager_cpu_cores": 2,
            "taskmanager_memory_mib": 2048,
            "checkpoint_interval_ms": 30000,
            "injector_flag": 73,
        },
        "containers": {"taskmanager/id/container": {}},
        "metrics": {"offered_rate": 21, "private_fault_label": 33},
        "diagnostics": {"sink-delay": 50},
        "private_schedule": "future-scenario",
    }
    observation = bounded_observation([raw], "obs-1")
    assert observation.metrics == {"offered_rate": 21}
    assert "injector" not in observation.model_dump_json()
    assert "future-scenario" not in observation.model_dump_json()
    assert "sink-delay" not in observation.model_dump_json()
    with pytest.raises(ValueError, match="injector-only keys"):
        _verify_public_records([{"provider": [{"private_schedule": "future"}]}], {"private_schedule"})


def test_calibration_rejects_reused_seeds_and_unbounded_recovery() -> None:
    settings = {
        "thresholds": {"backlog": 1},
        "weights": dict.fromkeys(EFFECTS, 1),
        "scales": dict.fromkeys(EFFECTS, 1),
        "interval_coverage": 0.8,
    }

    def row(split: str, seed: int, hypothesis: str) -> dict:
        return {
            "split": split,
            "episode_id": f"{split}-{seed}-{hypothesis}",
            "seed": seed,
            "hypothesis": hypothesis,
            "metrics": {"backlog": 0},
            "action_id": "parallelism-4",
            "effects": dict.fromkeys(EFFECTS, 0),
        }

    development = [row("development", 1, h) for h in HYPOTHESES]
    with pytest.raises(ValueError, match="seeds overlap"):
        fit_model(development, [row("calibration", 1, HYPOTHESES[0])], settings)
    model = StudyModel(fit_model(development, [row("calibration", 2, h) for h in HYPOTHESES], settings))
    posterior = model.posterior({"backlog": 0})
    assert sum(posterior.values()) == pytest.approx(1)
    assert model.costs({"parallelism-4"}, posterior, recovery_limit=180) == {}


def test_paired_analysis_preserves_failed_episodes(tmp_path) -> None:
    runs = []
    for seed, left, right in ((1, 1.0, 2.0), (2, None, 2.0)):
        for policy, score in (("ecostream", left), ("numerical", right)):
            directory = tmp_path / f"{seed}-{policy}"
            private = directory / "private"
            private.mkdir(parents=True)
            (directory / "manifest.json").write_text(
                json.dumps(
                    {
                        "run_id": directory.name,
                        "workload": "join",
                        "scenario": "traffic_burst",
                        "workload_seed": seed,
                        "policy": policy,
                        "source_hash": "same-revision",
                    }
                )
            )
            (private / "config.json").write_text('{"split":"pilot"}')
            (directory / "summary.json").write_text(
                json.dumps(
                    {
                        "result": "pass" if score is not None else "failed",
                        "allocated_cpu_core_seconds_per_correct_event": score,
                    }
                )
            )
            runs.append(directory)
    result = analyze(runs, [("ecostream", "numerical")], repetitions=100)["contrasts"][0]
    assert result["matched_blocks"] == 2
    assert result["success_rate_difference"] == -0.5
    assert result["mean_difference"] == -1
    assert len(result["valid_pair_differences"]) == 1

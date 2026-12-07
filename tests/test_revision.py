import csv
import io
import json
from pathlib import Path

import pytest
import yaml

from ecostream.catalogue import FeasibilityContext
from ecostream.decision import QueryBudget
from ecostream.episode import EpisodeConfig
from ecostream.profiling import profile_row
from ecostream.protocol import pilot_readiness, plan_study
from ecostream.replay import ReplayClock, project_slice
from ecostream.study_model import EFFECTS, HYPOTHESES, StudyModel, fit_model
from ecostream.supervisor import decide
from ecostream.workload import expected_outputs


def settings(name):
    return yaml.safe_load((Path("config/experiments") / name).read_text())


def test_small_is_an_exact_subset_and_no_model_is_reported():
    options = settings("pilot-settings.example.yaml") | {"model": "missing-model-for-test.json"}
    small = plan_study(settings("pilot-small.yaml"), options)
    full = plan_study(settings("pilot-36.yaml"), options)
    assert len(small) == 18
    assert small == [r for r in full if r["config"]["query"] == "join"]
    assert not pilot_readiness(small)["model_checks_pass"]
    assert all(r["config"]["alert_seconds"] == 150 for r in small)
    with pytest.raises(ValueError, match="alert"):
        EpisodeConfig(alert_seconds=4)


def test_diagnostic_feasibility_scopes_hypotheses_and_leaves_only_no_change():
    support = ("sink_throttling", "worker_degradation")
    options = settings("model-settings.yaml") | {"diagnostic_only": True, "hypotheses": support}

    def rows(split, start):
        return [
            dict(
                episode_id=f"{split}-{i}",
                seed=start + i,
                split=split,
                hypothesis=hypothesis,
                action_id="no-change",
                metrics={},
                tools={},
                tool_costs={},
                effects=dict.fromkeys(EFFECTS, 0),
            )
            for i, hypothesis in enumerate(support)
        ]

    development, calibration = rows("development", 1), rows("calibration", 10)
    model = StudyModel(fit_model(development, calibration, options))
    assert set(model.posterior({})) == set(support)
    assert set(model.costs({"no-change", "parallelism-4"}, model.posterior({}), 180)) == {"no-change"}
    development[0]["action_id"] = "parallelism-4"
    with pytest.raises(ValueError, match="no-change"):
        fit_model(development, calibration, options)


def test_state_model_conditional_and_pooled_decisions(observation):
    def row(split, seed, hypothesis, action, size):
        x = 5 + size if action != "no-change" else 0
        values = dict.fromkeys(EFFECTS, 0)
        values.update(
            transition_seconds=x,
            recovery_seconds=x,
            allocated_cpu_core_seconds=40 if action == "no-change" else 0,
        )
        return dict(
            episode_id=f"{seed}-{hypothesis}-{action}",
            seed=seed,
            split=split,
            hypothesis=hypothesis,
            action_id=action,
            metrics={"checkpoint_state_bytes": size, "checkpoint_age_seconds": 3, "backlog": size},
            tools={},
            tool_costs={},
            effects=values,
        )

    def rows(split, offset):
        return [
            row(split, seed + offset, h, a, size)
            for h in HYPOTHESES
            for a in ("no-change", "parallelism-4")
            for seed, size in enumerate((0, 1, 5, 100, 130))
        ]

    options = settings("model-settings.yaml")
    options.update(thresholds={}, scales=dict.fromkeys(EFFECTS, 1), weights=dict.fromkeys(EFFECTS, 1))
    development, calibration = rows("development", 1), rows("calibration", 101)
    model = StudyModel(fit_model(development, calibration, options))
    metrics = development[0]["metrics"]
    affected = "parallelism-4"
    cell = model.effects(metrics)[affected][HYPOTHESES[0]]
    assert cell["basis"] == "state" and cell["estimate"]["transition_seconds"] < 10
    assert model.effects(metrics, pooled=True)[affected][HYPOTHESES[0]]["estimate"]["transition_seconds"] > 40
    assert (
        model.effects(metrics | {"checkpoint_age_seconds": 121})[affected][HYPOTHESES[0]]["basis"] == "pooled"
    )
    for ablation, expected in [(None, affected), ("average_transition_cost", "no-change")]:
        _, audit = decide(
            observation.model_copy(update={"metrics": metrics}),
            lambda _: None,
            FeasibilityContext(24, 32768),
            model,
            "numerical",
            ablation,
            QueryBudget(0, 0),
            200,
        )
        assert audit["initial_action"] == audit["action"] == expected
    # Incomplete calibration assignments cannot silently create a finite recovery bound.
    for r in calibration:
        if r["action_id"] == affected:
            r["effects"]["recovery_seconds"] = None
    model = StudyModel(fit_model(development, calibration, options))
    assert affected not in model.costs({affected}, model.posterior({}), 200)


def test_missing_profile_retains_assignment(tmp_path):
    (tmp_path / "private").mkdir()
    for name, value in {
        "private/config.json": {
            "policy": "profiling",
            "split": "development",
            "profile_action": "parallelism-4",
        },
        "manifest.json": {"workload_seed": 9, "run_id": "ec-test"},
        "summary.json": {"result": "failed", "error": "job failed before decision"},
    }.items():
        (tmp_path / name).write_text(json.dumps(value))
    row = profile_row(tmp_path, HYPOTHESES[0], {})
    assert row["action_id"] == "parallelism-4" and row["disposition"] == "execution_unobserved"
    assert row["effects"]["recovery_seconds"] is None and row["effects"]["correctness_risk"] is None
    (tmp_path / "summary.json").unlink()
    interrupted = profile_row(tmp_path, HYPOTHESES[0], {})
    assert interrupted["episode_result"] == "interrupted" and interrupted["recovery_unobserved"]


def test_replay_projects_independent_conversion_clock_and_counts():
    text = (
        "timestamp\tcampaign\tconversion_timestamp\tconversion_id\n"
        "0\t7\t13\t5\n10\t7\t13\t5\n12\t9\t19\t6\n13\t9\t20\t6\n19\t8\t-1\t-1\n"
    )
    records, info = project_slice(csv.DictReader(io.StringIO(text), delimiter="\t"), 10, 20, 2)
    assert info["conflicting_conversion_ids"] == 1 and info["conversions"] == 1
    assert sorted((k, v) for _, k, _, v, _, _ in expected_outputs("criteo", records)) == [
        (-1, 1),
        (7, 1),
        (8, 1),
        (9, 2),
    ]
    clock = ReplayClock(20000, 4)
    assert clock.wall(31000) == 22750 and clock.event(22750) == 31000
    with pytest.raises(ValueError, match="held-out"):
        EpisodeConfig(query="criteo", criteo_archive="fixture", split="pilot")

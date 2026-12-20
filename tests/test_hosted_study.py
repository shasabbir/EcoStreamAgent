import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

from ecostream.catalogue import FeasibilityContext
from ecostream.cli import main
from ecostream.decision import QueryBudget, QueryModel
from ecostream.interpretation import (
    GEMINI_ENDPOINT,
    CompatibleProvider,
    Interpretation,
    InvalidInterpretation,
    api_key,
)
from ecostream.measurement import integrate
from ecostream.protocol import analyze, development_issues, plan_study, read_assignments
from ecostream.study_model import HYPOTHESES
from ecostream.supervisor import decide

CONFIGS = Path("config/experiments")


def spec(name):
    return yaml.safe_load((CONFIGS / name).read_text())


def test_stages_preserve_randomized_assignments_and_disjoint_seeds():
    settings = spec("pilot-hosted-settings.yaml")
    small = plan_study(spec("pilot-24.yaml"), settings)
    full = plan_study(spec("pilot-60.yaml"), settings)
    dev = plan_study(spec("development-pairs.yaml"), spec("development-hosted-settings.yaml"))
    assert (len(dev), len(small), len(full)) == (10, 24, 60)
    assert full[:24] == small
    assert all(r["config"]["policy"] == "numerical" and r["config"]["query"] == "join" for r in full[24:30])
    assert set(Counter(r["config"]["seed"] for r in small).values()) == {4}
    assert set(Counter(r["config"]["seed"] for r in full).values()) == {5}
    assert sum(r["config"]["provider"] == "hosted" for r in small) == 12
    with pytest.raises(ValueError, match="same hosted interpreter"):
        plan_study(spec("pilot-24.yaml"), spec("pilot-settings.example.yaml"))
    draft = spec("full-matrix-draft.yaml")
    with pytest.raises(ValueError, match="frozen"):
        plan_study(draft, settings | {"split": "held-out"})
    main_rows = plan_study(draft | {"status": "frozen"}, settings | {"split": "held-out"})
    counts = Counter(r["config"]["seed"] for r in main_rows)
    assert len(main_rows) == 936 and len(counts) == 108 and set(counts.values()) == {8, 9}
    parts = [set(r["config"]["seed"] for r in main_rows if r["part"] == part) for part in (1, 2)]
    assert len(parts[0]) == len(parts[1]) == 54 and parts[0].isdisjoint(parts[1])
    assert Counter(r["part"] for r in main_rows) == {1: 468, 2: 468}
    for part in (1, 2):
        cells = {
            (r["config"]["query"], r["config"]["scenario"], r["config"]["keys"])
            for r in main_rows
            if r["part"] == part
        }
        assert len(cells) == 36
    assert set(counts).isdisjoint(r["config"]["seed"] for r in full + dev)
    broken = spec("pilot-24.yaml")
    first, second = broken["block_seeds"].values()
    second[0] = first[0]
    with pytest.raises(ValueError, match="unique integer"):
        plan_study(broken, settings)


def test_missing_and_interrupted_assignments(tmp_path):
    plan = tmp_path / "plan"
    assert (
        main(["plan", str(CONFIGS / "pilot-24.yaml"), str(CONFIGS / "pilot-hosted-settings.yaml"), str(plan)])
        == 0
    )
    assigned = read_assignments(plan)
    paths = [tmp_path / name for name in assigned]
    by_policy = {assigned[p.name]["policy"]: p for p in paths[:4]}
    partial, complete = by_policy["ecostream"], by_policy["conventional-diagnostic"]
    partial.mkdir()
    (partial / "decision-in-flight.json").write_text("{")
    complete.mkdir()
    cfg = assigned[complete.name]
    (complete / "private").mkdir()
    (complete / "private/config.json").write_text(json.dumps(cfg))
    (complete / "manifest.json").write_text(
        json.dumps(
            {
                "run_id": complete.name,
                "workload_seed": cfg["seed"],
                "policy": cfg["policy"],
                "split": "pilot",
                "workload": cfg["query"],
                "scenario": cfg["scenario"],
                "ablation": None,
                "status": "complete",
                "source_hash": "fixture",
            }
        )
    )
    (complete / "summary.json").write_text(
        json.dumps(
            {"result": "pass", "resource_complete": True, "allocated_cpu_core_seconds_per_correct_event": 2}
        )
    )
    result = analyze(paths, [("ecostream", "conventional-diagnostic")], assigned=assigned)
    assert Counter(r["disposition"] for r in result["assignments"]) == {
        "completed": 1,
        "interrupted": 1,
        "unstarted": 22,
    }
    assert result["attempted"] == 2
    contrast = result["contrasts"][0]
    assert contrast["matched_blocks"] == 1 and contrast["success_rate_difference"] == -1
    assert contrast["valid_pair_differences"] == []
    assert not (partial / "summary.json").exists()


@pytest.mark.parametrize(
    "policy,ablation,calls",
    [
        ("ecostream", None, 1),
        ("ecostream", "fixed_query_budget", 1),
        ("conventional-diagnostic", None, 2),
    ],
)
def test_matched_initial_interpretation_and_only_useful_followups(observation, policy, ablation, calls):
    model = Mock()
    h = HYPOTHESES[0]
    model.posterior.return_value = model.update.return_value = {h: 1.0}
    model.effects.return_value = {"no-change": {h: {"basis": "pooled"}}}
    model.costs.return_value = {"no-change": {h: 0.0}}
    model.queries.return_value = {
        name: QueryModel(name, {h: {"low": 1.0}}, 0.1, 0.1) for name in ("worker-health", "operator-skew")
    }
    model.bundle = {"provider_likelihoods": {h: {h: 1.0}}}
    provider = Mock(model="fixture")
    provider.interpret.side_effect = [
        Interpretation((h,), ("obs",), "worker-health", 4),
        Interpretation((h,), ("worker-health",), None, 5),
    ]
    _, audit = decide(
        observation,
        lambda _: 1,
        FeasibilityContext(24, 32768),
        model,
        policy,
        ablation,
        QueryBudget(2, 30),
        180,
        provider,
    )
    assert provider.interpret.call_count == calls
    assert len(audit["provider_attempts"]) == calls and audit["interpreted_posterior"] == {h: 1.0}
    if calls == 2:
        assert provider.interpret.call_args.args[2] == {"worker-health": 1}
    if ablation:
        assert len(audit["tools"]) == 2


def test_numbered_key_selection_and_mocked_hydrogen_request(tmp_path, monkeypatch, observation):
    for name in (
        "ECOSTREAM_LLM_API_KEY",
        "ECOSTREAM_LLM_API_KEY1",
        "ECOSTREAM_LLM_API_KEY2",
        "ECOSTREAM_LLM_KEY_NAME",
    ):
        monkeypatch.delenv(name, raising=False)
    file = tmp_path / ".env"
    file.write_text("ECOSTREAM_LLM_API_KEY1=fixture-one\nECOSTREAM_LLM_API_KEY2=fixture-two\n")
    assert api_key(GEMINI_ENDPOINT, file) == "fixture-one"
    monkeypatch.setenv("ECOSTREAM_LLM_KEY_NAME", "ECOSTREAM_LLM_API_KEY2")
    assert api_key(GEMINI_ENDPOINT, file) == "fixture-two"
    with pytest.raises(RuntimeError):
        api_key("https://different.invalid", file)
    monkeypatch.setenv("ECOSTREAM_LLM_API_KEY", "fixture-override")
    response = Mock(status_code=200)
    response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {"hypotheses": [HYPOTHESES[0]], "evidence": ["tool"], "next_query": None}
                    )
                }
            }
        ],
        "usage": {"total_tokens": 7},
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("ecostream.interpretation.requests.post", post)
    hint = CompatibleProvider(GEMINI_ENDPOINT, "gemini-4-hydrogen").interpret(
        observation, set(), {"tool": 3}, 2
    )
    assert hint.tokens == 7
    assert post.call_args.kwargs["json"]["reasoning_effort"] == "low"
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer fixture-override"
    response.json.return_value["choices"][0]["message"]["content"] = "{"
    with pytest.raises(InvalidInterpretation) as failed:
        CompatibleProvider(GEMINI_ENDPOINT, "gemini-4-hydrogen").interpret(observation, set(), {}, 2)
    assert failed.value.tokens == 7


def test_allocation_requires_opening_snapshot_and_worker_coverage():
    start = datetime.now(UTC)
    containers = {
        f"{group}/one/main": {"requested_cpu": 1}
        for group in ("source", "kafka", "prometheus", "operator", "jobmanager", "taskmanager")
    }
    sample = dict(
        captured_at=start.isoformat(),
        containers=containers,
        reported_workers=1,
        state="RUNNING",
        lifecycle="STABLE",
    )
    later = start + timedelta(seconds=5)
    after_scale = sample | {"captured_at": later.isoformat(), "reported_workers": 2}
    end = later + timedelta(seconds=5)
    report = integrate([sample, after_scale], start, end)
    assert report["coverage_gaps"] == [{"at": later.isoformat(), "missing": ["taskmanager replica coverage"]}]
    after_scale["containers"] = containers | {"taskmanager/two/main": {"requested_cpu": 1}}
    report = integrate([sample, after_scale], start, end)
    assert not report["coverage_gaps"] and report["components"]["taskmanager"]["requested_cpu"] == 15
    assert integrate([after_scale], start, end)["coverage_gaps"][0]["missing"] == ["opening allocation"]


def test_operating_point_needs_healthy_traces_and_distinct_paired_preferences():
    cfg = {"query": "join", "rate": 24}
    base = dict(
        operating_point=cfg,
        action_id="no-change",
        service_pass=True,
        disposition="no_change",
        allocated_cpu=10,
        data_events=10,
    )
    rows = [base | dict(seed=i, scenario="nominal") for i in (1, 2)]
    faults = {"sink_throttling", "worker_degradation"}
    for fault in faults:
        for seed in (3, 4):
            row = base | dict(seed=seed, scenario=fault, hypothesis=fault)
            rows.extend(
                [
                    row,
                    row
                    | dict(
                        action_id="parallelism-4",
                        disposition="retained",
                        allocated_cpu=5 if fault == "worker_degradation" else 20,
                    ),
                ]
            )
    assert not development_issues(cfg, rows, faults)
    assert development_issues(cfg | {"aligned_progress_markers": True}, rows, faults)
    assert development_issues(cfg | {"rate": 100}, rows, faults)
    assert development_issues(cfg, rows[:-2], faults)

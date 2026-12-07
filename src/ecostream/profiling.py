"""Turn recorded development/calibration episodes into fit inputs."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any

from .study_model import HYPOTHESES


def select_fixed(runs: list[Path]) -> dict[str, int]:
    """Select the lowest allocated CPU configuration meeting all constraints in matched nominal trials."""
    groups: dict[str, dict[int, dict[int, float | None]]] = defaultdict(lambda: defaultdict(dict))
    for directory in runs:
        config = json.loads((directory / "private/config.json").read_text(encoding="utf-8"))
        summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
        if (config["split"], config["scenario"], config["policy"], config["profile_action"]) != (
            "development",
            "nominal",
            "profiling",
            "no-change",
        ):
            raise ValueError("fixed tuning needs nominal development profiles with no intervention")
        trials = groups[config["query"]][config["initial_parallelism"]]
        if config["seed"] in trials:
            raise ValueError("a fixed configuration has duplicate trials for a seed")
        accounting = summary.get("accounting", {})
        ok = (
            summary.get("result") == "profile_complete"
            and summary["slo_pass"]
            and summary["cleared"]
            and summary["oracle"]["status"] == "pass"
            and summary.get("resource_complete") is True
        )
        trials[config["seed"]] = (
            sum(component["requested_cpu"] for component in accounting["components"].values())
            / summary["offered_events"]
            if ok
            else None
        )
    selections = {}
    for query, candidates in sorted(groups.items()):
        if len({tuple(sorted(values)) for values in candidates.values()}) != 1:
            raise ValueError(f"fixed tuning trials do not share seeds for {query}")
        eligible = [
            (mean(values.values()), parallelism)
            for parallelism, values in candidates.items()
            if all(value is not None for value in values.values())
        ]
        if not eligible:
            raise ValueError(f"no fixed configuration meets the constraints for {query}")
        selections[query] = min(eligible)[1]
    return selections


def profile_row(directory: Path, hypothesis: str, query_cost: dict[str, float]) -> dict[str, Any]:
    if hypothesis not in HYPOTHESES:
        raise ValueError("use an independently verified hypothesis label")

    def load(name: str) -> Any:
        return json.loads((directory / name).read_text(encoding="utf-8"))

    manifest = load("manifest.json")
    config = load("private/config.json")
    if config["policy"] != "profiling" or config["split"] not in {"development", "calibration"}:
        raise ValueError("only development/calibration profiling episodes can become fit rows")

    def records(name: str) -> list:
        if (directory / name).exists():
            return load(name)
        pattern = "outcome-*.json" if name == "actions.json" else "decision-*.json"
        return [load(p.name) for p in sorted(directory.glob(pattern))]

    interrupted = (
        manifest.get("status") in {"running", "incomplete"} or not (directory / "summary.json").exists()
    )
    details = [] if interrupted else records("decisions.json")
    actions = [] if interrupted else records("actions.json")
    if len(details) > 1 or len(actions) > 1:
        raise ValueError("a profile permits at most one assigned decision")
    detail = details[0] if details else {}
    costs = {
        tool: {
            "seconds": fields["seconds"],
            "cost": fields["seconds"] / query_cost["delay_seconds_scale"]
            + fields["cpu_seconds"] / query_cost["cpu_seconds_scale"],
        }
        for tool, fields in detail.get("tool_costs", {}).items()
    }
    row = {
        "episode_id": manifest["run_id"],
        "seed": manifest["workload_seed"],
        "split": config["split"],
        "hypothesis": hypothesis,
        "metrics": detail.get("observation", {}).get("metrics", {}),
        "tools": detail.get("profile_tools", {}),
        "tool_costs": costs,
    }
    if detail.get("provider"):
        row["provider_hint"] = detail["provider"][0]["hypotheses"][0]
        row["provider_identity"] = [
            config["provider_url"],
            manifest["model_version"],
            manifest["prompt_hashes"]["interpretation"],
        ]

    summary = {"result": "interrupted"} if interrupted else load("summary.json")
    assigned = config["profile_action"]
    outcome = actions[0] if actions else None
    if not outcome:
        disposition = "no_change" if detail and assigned == "no-change" else "execution_unobserved"
    elif outcome["retained"]:
        disposition = "retained"
    elif outcome["rollback"] in {"applied", "failed"}:
        disposition = {"applied": "rolled_back", "failed": "rollback_failed"}[outcome["rollback"]]
    elif str(outcome.get("failure_reason")).startswith("execution or verification failed"):
        disposition = "execution_failed"
    else:
        disposition = "rejected"
    components = list(summary.get("accounting", {}).get("components", {}).values())

    def total(field: str) -> float | None:
        if (
            summary.get("resource_complete") is True
            and components
            and all(c.get(field) is not None for c in components)
        ):
            return sum(c[field] for c in components)
        return None

    measurements = outcome["measurements"] if outcome else {}
    transition = measurements.get("transition_seconds")
    rollback = measurements.get("rollback_seconds")
    recovery = None
    if outcome:
        elapsed = (
            datetime.fromisoformat(outcome["finished_at"]) - datetime.fromisoformat(outcome["started_at"])
        ).total_seconds()
        if transition is not None and disposition in {"retained", "rolled_back"}:
            recovery = max(0, elapsed - transition - (rollback or 0))
    if disposition == "no_change":
        transition = recovery = 0.0
    oracle = summary.get("oracle", {}).get("status")
    latency = summary.get("p99_eligible_latency_ms")
    effects = {
        "allocated_cpu_core_seconds": total("requested_cpu"),
        "allocated_memory_gb_seconds": total("requested_memory_gib"),
        "consumed_cpu_seconds": total("consumed_cpu"),
        "p99_eligible_latency_ms": latency if latency is not None and latency >= 0 else None,
        "violation_seconds": summary.get("violation_seconds"),
        "backlog_clearance_seconds": summary.get("backlog_clearance_seconds"),
        "checkpoint_seconds": summary.get("last_checkpoint_seconds"),
        "transition_seconds": transition,
        "recovery_seconds": recovery,
        "rollback_seconds": 0.0 if disposition in {"no_change", "retained"} else rollback,
        "failure_probability": float(disposition not in {"no_change", "retained"}) if detail else None,
        "correctness_risk": float(oracle != "pass") if oracle else None,
        "local_cpu_seconds": summary.get("local_cpu_seconds"),
    }
    row.update(
        action_id=assigned,
        disposition=disposition,
        has_decision=bool(detail),
        episode_result=summary["result"],
        failure_reason=summary.get("error") or (outcome or {}).get("failure_reason"),
        cleared=summary.get("cleared"),
        recovery_unobserved=recovery is None,
        effects=effects,
        operating_point={
            k: config.get(k)
            for k in ("query", "rate", "partitions", "keys", "slo_ms", "delay_ms", "initial_parallelism")
        },
        scenario=config.get("scenario"),
        aligned_progress_markers=config.get("aligned_progress_markers", False),
        service_pass=(
            summary["result"] == "profile_complete"
            and oracle == "pass"
            and summary.get("resource_complete") is True
            and summary.get("slo_pass") is True
            and summary.get("cleared") is True
        ),
        data_events=summary.get("offered_events"),
        missing_effects=[key for key, value in effects.items() if value is None],
    )
    return row

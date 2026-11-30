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
            and accounting["max_sample_gap_seconds"] <= 10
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
    details = load("decisions.json")
    if len(details) != 1:
        raise ValueError("a profile needs one diagnostic decision")
    detail = details[0]
    costs = {
        tool: {
            "seconds": fields["seconds"],
            "cost": fields["seconds"] / query_cost["delay_seconds_scale"]
            + fields["cpu_seconds"] / query_cost["cpu_seconds_scale"],
        }
        for tool, fields in detail["tool_costs"].items()
    }
    row = {
        "episode_id": manifest["run_id"],
        "seed": manifest["workload_seed"],
        "split": config["split"],
        "hypothesis": hypothesis,
        "metrics": detail["observation"]["metrics"],
        "tools": detail["profile_tools"],
        "tool_costs": costs,
    }
    if detail.get("provider"):
        row["provider_hint"] = detail["provider"][0]["hypotheses"][0]

    summary = load("summary.json")
    actions = load("actions.json")
    components = list(summary["accounting"]["components"].values())
    observed = (
        summary.get("p99_eligible_latency_ms"),
        summary.get("backlog_clearance_seconds"),
        summary.get("last_checkpoint_seconds"),
        *(component["consumed_cpu"] for component in components),
    )
    if (
        not summary.get("processing_complete", summary["finished"])
        or not components
        or any(value is None for value in observed)
    ):
        return row
    assigned = config["profile_action"]
    if assigned != "no-change" and (not actions or not actions[0]["applied_settings"]):
        return row
    outcome = actions[0] if actions else None
    elapsed = 0.0
    measurements = {}
    if outcome:
        elapsed = (
            datetime.fromisoformat(outcome["finished_at"]) - datetime.fromisoformat(outcome["started_at"])
        ).total_seconds()
        measurements = outcome["measurements"]
    correct = summary["oracle"]["status"] == "pass"
    row.update(
        action_id=assigned,
        effects={
            "allocated_cpu_core_seconds": sum(component["requested_cpu"] for component in components),
            "allocated_memory_gb_seconds": sum(component["requested_memory_gib"] for component in components),
            "consumed_cpu_seconds": sum(component["consumed_cpu"] for component in components),
            "p99_eligible_latency_ms": max(0, summary["p99_eligible_latency_ms"]),
            "violation_seconds": summary["violation_seconds"],
            "backlog_clearance_seconds": summary["backlog_clearance_seconds"],
            "checkpoint_seconds": summary["last_checkpoint_seconds"],
            "transition_seconds": measurements.get("transition_seconds", 0),
            "recovery_seconds": max(0, elapsed - measurements.get("transition_seconds", 0)),
            "rollback_seconds": measurements.get("rollback_seconds", 0),
            "failure_probability": float(bool(outcome and outcome["failure_reason"])),
            "correctness_risk": float(not correct),
            "local_cpu_seconds": summary["local_cpu_seconds"],
        },
    )
    return row

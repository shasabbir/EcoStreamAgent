"""Plan matched blocks and analyze saved episodes without touching the runtime."""

from __future__ import annotations

import itertools
import json
import math
from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import mean
from typing import Any

from .episode import EpisodeConfig
from .provenance import sha256_json
from .study_model import StudyModel

QUERY_NAMES = {
    "nexmark-join": "join",
    "nexmark-aggregation": "aggregation",
    "nexmark-stateful-window": "stateful-window",
}


def plan_study(spec: dict[str, Any], settings: dict[str, Any]) -> list[dict[str, Any]]:
    phase = settings["split"]
    if phase == "held-out" and spec.get("status") != "frozen":
        raise ValueError("the main protocol must contain a frozen repetition schedule")
    workloads = spec["workloads"]
    scenarios = spec["scenarios"]
    seeds = spec["seeds"]
    policies = spec["policies"]
    if any(
        not values or len(set(values)) != len(values) for values in (workloads, scenarios, seeds, policies)
    ):
        raise ValueError("protocol factors must be nonempty and unique")
    if "repetitions_per_condition" in spec and len(seeds) != spec["repetitions_per_condition"]:
        raise ValueError("repetitions_per_condition must agree with the paired seed list")
    timings = spec["episode"]
    plan = []
    sizes = spec.get("key_counts", [settings.get("keys", 16)])
    if not sizes or len(set(sizes)) != len(sizes) or any(int(k) < 1 for k in sizes):
        raise ValueError("key counts must be distinct and positive")
    for workload, scenario, seed, keys in itertools.product(workloads, scenarios, seeds, sizes):
        query = QUERY_NAMES.get(workload, workload)
        order = [(policy, None) for policy in policies]
        if phase in {"pilot", "held-out"}:
            order += [("ecostream", ablation) for ablation in spec.get("ablations", [])]
        if spec.get("randomize_policy_order_within_block", True):
            Random(sha256_json([workload, scenario, seed, keys])).shuffle(order)
        for position, (policy, ablation) in enumerate(order):
            specific = settings.get("policy_settings", {}).get(policy, {})
            if set(specific) - {"provider", "provider_url", "provider_model"}:
                raise ValueError("policy overrides are limited to provider settings within a matched block")
            base = {
                key: value
                for key, value in settings.items()
                if key not in {"policy_settings", "fixed_parallelism_by_workload"}
            }
            if policy == "fixed":
                base["initial_parallelism"] = settings.get("fixed_parallelism_by_workload", {}).get(query, 2)
            config = EpisodeConfig.model_validate(
                {
                    **base,
                    **specific,
                    "policy": policy,
                    "ablation": ablation,
                    "query": query,
                    "scenario": scenario,
                    "seed": seed,
                    "keys": keys,
                    "warmup_seconds": timings["warmup_seconds"],
                    "incident_seconds": timings["incident_seconds"],
                    "clearance_seconds": timings["recovery_and_clearance_timeout_seconds"],
                    "duration_seconds": timings["warmup_seconds"] + timings["incident_seconds"],
                    "slo_ms": spec["constraints"]["p99_eligible_latency_slo_ms"],
                    "max_queries": spec["query_budget"]["max_queries"],
                    "max_query_delay_seconds": spec["query_budget"]["max_delay_seconds"],
                }
            )
            identity = sha256_json(config.model_dump(mode="json"))[:16]
            plan.append(
                {"run_id": f"ec-{identity}", "order": position, "config": config.model_dump(mode="json")}
            )
    return plan


def pilot_readiness(assignments: list[dict]) -> dict:
    """Offline structural checks. Node availability, capacity and label validity require live evidence."""
    issues = []
    model_paths = {r["config"]["model"] for r in assignments if r["config"].get("model")}
    seeds = {r["config"]["seed"] for r in assignments}
    for path in sorted(model_paths):
        if not Path(path).is_file():
            issues.append(f"Missing fitted model: {path}")
            continue
        model = StudyModel(json.loads(Path(path).read_text(encoding="utf-8")))
        if model.bundle.get("version") != 2:
            issues.append("A revision-2 model with assignment accounting is required for the revised pilot.")
        if seeds.intersection(model.bundle["training_seeds"]):
            issues.append("Evaluation and model-training seeds overlap.")
        posterior = model.posterior({})
        costs = model.costs(
            set(model.bundle["effects"]),
            posterior,
            min(r["config"]["recovery_limit_seconds"] for r in assignments),
        )
        if "no-change" not in costs or not (set(costs) - {"no-change"}):
            issues.append("Pooled fallback lacks a supported no-change / intervention comparison.")
        if not model.queries():
            issues.append("No diagnostic has fitted cost and outcome observations.")
    return {
        "episodes": len(assignments),
        "paired_seeds": sorted(seeds),
        "model_checks_pass": not issues,
        "issues": issues,
    }


def _paired_interval(differences: list[float], repetitions: int, rng: Random) -> list[float] | None:
    if len(differences) < 2:
        return None
    bootstrap = sorted(mean(rng.choices(differences, k=len(differences))) for _ in range(repetitions))
    return [bootstrap[int(0.025 * (repetitions - 1))], bootstrap[math.ceil(0.975 * (repetitions - 1))]]


def _paired_probability(differences: list[float], rng: Random, repetitions: int) -> float | None:
    if not differences:
        return None
    observed = abs(sum(differences))
    if len(differences) <= 14:
        signs = itertools.product((-1, 1), repeat=len(differences))
        total = 2 ** len(differences)
        return (
            sum(
                abs(sum(a * b for a, b in zip(differences, row, strict=True))) >= observed - 1e-12
                for row in signs
            )
            / total
        )
    extremes = sum(
        abs(sum(value * rng.choice((-1, 1)) for value in differences)) >= observed - 1e-12
        for _ in range(repetitions)
    )
    return (1 + extremes) / (repetitions + 1)


def analyze(runs: list[Path], contrasts: list[tuple[str, str]], repetitions: int = 2000) -> dict[str, Any]:
    if repetitions < 100:
        raise ValueError("analysis requires at least 100 bootstrap draws")
    cells: dict[tuple, dict[str, dict]] = defaultdict(dict)
    counts: dict[tuple, dict] = defaultdict(lambda: {"episodes": 0, "passed": 0, "failures": []})
    phase = None
    implementation = None
    snapshots = set()
    matched_config = {}
    for directory in runs:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        config = json.loads((directory / "private/config.json").read_text(encoding="utf-8"))
        summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
        split = config["split"]
        if split not in {"pilot", "held-out", "external", "transfer"} or phase not in {None, split}:
            raise ValueError("analyze one evaluation phase at a time")
        phase = split
        if implementation not in {None, manifest["source_hash"]}:
            raise ValueError("paired analysis cannot pool source revisions")
        implementation = manifest["source_hash"]
        block = (
            manifest["workload"],
            manifest["scenario"],
            manifest["workload_seed"],
            config.get("keys"),
            config.get("slice_start_seconds", 0),
            config.get("replay_speed", 1),
        )
        policy = manifest["policy"] + (f"/{config['ablation']}" if config.get("ablation") else "")
        snapshot = manifest.get("calibration_snapshot")
        if snapshot and snapshot != "none":
            snapshots.add(snapshot)
            if len(snapshots) > 1:
                raise ValueError("paired analysis cannot pool calibration snapshots")
        assignment = {
            k: v
            for k, v in config.items()
            if k
            not in {
                "policy",
                "provider",
                "provider_url",
                "provider_model",
                "ablation",
                "model",
                "initial_parallelism",
            }
        }
        if matched_config.setdefault(block, assignment) != assignment:
            raise ValueError("paired configurations disagree on common episode settings")
        if policy in cells[block]:
            raise ValueError(f"duplicate policy within matched block: {block} {policy}")
        decisions_file = directory / "decisions.json"
        decisions = (
            json.loads(decisions_file.read_text(encoding="utf-8"))
            if decisions_file.exists()
            else [
                json.loads(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("decision-*.json"))
            ]
        )
        audited = [d for d in decisions if "initial_action" in d]
        summary["decision_audit"] = (
            {
                "audited_decisions": len(audited),
                "queries": sum(len(d["tools"]) for d in audited),
                "query_action_switches": sum(
                    s["before"] != s["after"] for d in audited for s in d["query_steps"]
                ),
                "tool_ms": sum(s["duration_ms"] for d in audited for s in d["query_steps"]),
            }
            if audited
            else None
        )
        cells[block][policy] = summary
        stratum = (*block[:2], policy)
        counts[stratum]["episodes"] += 1
        passed = summary["result"] == "pass"
        counts[stratum]["passed"] += int(passed)
        if not passed:
            counts[stratum]["failures"].append(manifest["run_id"])

    rng = Random(104729)
    outcome = []
    metric = "allocated_cpu_core_seconds_per_correct_event"
    for left, right in contrasts:
        differences, paired_success = [], []
        candidates = [block for block, rows in cells.items() if left in rows or right in rows]
        for block in sorted(candidates):
            rows = cells[block]
            if left not in rows or right not in rows:
                continue
            a, b = rows[left], rows[right]
            paired_success.append(int(a["result"] == "pass") - int(b["result"] == "pass"))
            if a["result"] == b["result"] == "pass":
                differences.append(
                    {
                        "block": block,
                        "difference": a[metric] - b[metric],
                        "ratio": a[metric] / b[metric] if b[metric] else None,
                    }
                )
        values = [row["difference"] for row in differences]
        outcome.append(
            {
                "contrast": [left, right],
                "matched_blocks": len(paired_success),
                "unmatched_blocks": len(candidates) - len(paired_success),
                "success_rate_difference": mean(paired_success) if paired_success else None,
                "paired_success_differences": paired_success,
                "valid_pair_differences": differences,
                "mean_difference": mean(values) if values else None,
                "bootstrap_95": _paired_interval(values, repetitions, rng),
                "randomization_p": _paired_probability(values, rng, repetitions),
            }
        )
    ranked = sorted(
        (row for row in outcome if row["randomization_p"] is not None), key=lambda row: row["randomization_p"]
    )
    adjusted = 0.0
    for i, row in enumerate(ranked):
        adjusted = max(adjusted, min(1, row["randomization_p"] * (len(ranked) - i)))
        row["holm_p"] = adjusted
    return {
        "phase": phase,
        "episodes": [
            {
                "block": block,
                "policy": policy,
                **{
                    k: s.get(k)
                    for k in (
                        "result",
                        "oracle",
                        "p99_eligible_latency_ms",
                        "cleared",
                        "decision_audit",
                        metric,
                    )
                },
            }
            for block, policies in sorted(cells.items())
            for policy, s in sorted(policies.items())
        ],
        "constrained_success": [{"stratum": key, **value} for key, value in sorted(counts.items())],
        "contrasts": outcome,
    }

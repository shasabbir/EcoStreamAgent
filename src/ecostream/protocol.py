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
    for workload, scenario, seed in itertools.product(workloads, scenarios, seeds):
        query = QUERY_NAMES.get(workload, workload)
        order = [(policy, None) for policy in policies]
        if phase == "held-out":
            order += [("ecostream", ablation) for ablation in spec.get("ablations", [])]
        if spec.get("randomize_policy_order_within_block", True):
            Random(sha256_json([workload, scenario, seed])).shuffle(order)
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
                    "warmup_seconds": timings["warmup_seconds"],
                    "incident_seconds": timings["incident_seconds"],
                    "clearance_seconds": timings["recovery_and_clearance_timeout_seconds"],
                    "duration_seconds": timings["warmup_seconds"] + timings["incident_seconds"],
                    "slo_ms": spec["constraints"]["p99_eligible_latency_slo_ms"],
                    "max_queries": spec["query_budget"]["max_queries"],
                    "max_query_delay_seconds": spec["query_budget"]["max_delay_seconds"],
                }
            )
            identity = sha256_json([phase, query, scenario, seed, policy, ablation])[:16]
            plan.append(
                {"run_id": f"ec-{identity}", "order": position, "config": config.model_dump(mode="json")}
            )
    return plan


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
        block = (manifest["workload"], manifest["scenario"], manifest["workload_seed"])
        policy = manifest["policy"] + (f"/{config['ablation']}" if config.get("ablation") else "")
        if policy in cells[block]:
            raise ValueError(f"duplicate policy within matched block: {block} {policy}")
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
        "constrained_success": [{"stratum": key, **value} for key, value in sorted(counts.items())],
        "contrasts": outcome,
    }

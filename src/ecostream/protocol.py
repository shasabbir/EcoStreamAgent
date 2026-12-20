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
from .interpretation import INSTRUCTIONS, api_key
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
    legacy_seeds = spec.get("seeds")
    policies = spec["policies"]
    if any(not values or len(set(values)) != len(values) for values in (workloads, scenarios, policies)):
        raise ValueError("protocol factors must be nonempty and unique")
    if spec.get("required_split", phase) != phase:
        raise ValueError("settings split does not match the protocol")
    if spec.get("shared_hosted_interpreter"):
        settings_by_policy = settings.get("policy_settings", {})
        hosted = [settings | settings_by_policy.get(p, {}) for p in ("ecostream", "conventional-diagnostic")]
        identities = {(c.get("provider"), c.get("provider_url"), c.get("provider_model")) for c in hosted}
        if (
            len(identities) != 1
            or any(not value for value in next(iter(identities)))
            or hosted[0].get("provider") == "deterministic"
        ):
            raise ValueError("both diagnostic policies need the same hosted interpreter")
        controls = set(policies) - {"ecostream", "conventional-diagnostic"}
        controls.update(p for group in spec.get("supplemental_policies", {}).values() for p in group)
        if any(
            (settings | settings_by_policy.get(p, {})).get("provider", "deterministic") != "deterministic"
            for p in controls
        ):
            raise ValueError("non-hosted comparison policies require deterministic settings")
    timings = spec["episode"]
    plan = []
    sizes = spec.get("key_counts", [settings.get("keys", 16)])
    if not sizes or len(set(sizes)) != len(sizes) or any(int(k) < 1 for k in sizes):
        raise ValueError("key counts must be distinct and positive")
    sink_delays = spec.get("sink_delay_ms_by_keys")
    if sink_delays is not None and (
        not isinstance(sink_delays, dict)
        or "sink_throttling" not in scenarios
        or set(sink_delays) != set(sizes)
        or any(type(delay) is not int or not 0 < delay <= 5000 for delay in sink_delays.values())
    ):
        raise ValueError("provide a positive sink delay for every key count")
    blocks = []
    seed_map = spec.get("block_seeds")
    if seed_map is None:
        if not legacy_seeds or len(set(legacy_seeds)) != len(legacy_seeds):
            raise ValueError("legacy seed list must be nonempty and unique")
        if len(legacy_seeds) != spec.get("repetitions_per_condition", len(legacy_seeds)):
            raise ValueError("repetitions_per_condition must agree with the paired seed list")
        blocks = itertools.product(workloads, scenarios, legacy_seeds, sizes)
    else:
        expected = set()
        used = set()
        for workload, scenario, keys in itertools.product(workloads, scenarios, sizes):
            cell = f"{workload}/{scenario}/{keys}"
            expected.add(cell)
            seeds = seed_map.get(cell, [])
            if not seeds or len(seeds) != spec["repetitions_per_condition"]:
                raise ValueError(f"wrong repetition count for {cell}")
            for seed in seeds:
                if type(seed) is not int or seed in used:
                    raise ValueError("independent blocks require unique integer seeds")
                used.add(seed)
                blocks.append((workload, scenario, seed, keys))
        if expected != set(seed_map) or legacy_seeds is not None:
            raise ValueError("seed map must exactly match the protocol cells")
    ablations = spec.get("ablations", [])
    scoped = spec.get("ablation_scenarios", {})
    if set(scoped) - set(ablations) or any(
        not scope or set(scope) - set(scenarios) for scope in scoped.values()
    ):
        raise ValueError("scoped ablations must name declared variants and scenarios")
    two_parts = spec.get("execution_parts", 1) == 2
    if spec.get("execution_parts", 1) not in {1, 2} or (
        two_parts and (not seed_map or len(sizes) != 2 or spec.get("supplemental_policies"))
    ):
        raise ValueError("two parts require matched seed cells, two sizes and no supplemental policies")
    repetitions: dict[tuple, int] = defaultdict(int)
    for workload, scenario, seed, keys in blocks:
        cell = (workload, scenario, keys)
        if two_parts:
            offset = sizes.index(keys) + workloads.index(workload) + scenarios.index(scenario)
            part = 1 + (repetitions[cell] + offset) % 2
            repetitions[cell] += 1
        query = QUERY_NAMES.get(workload, workload)
        block_policies = spec.get("policies_by_workload", {}).get(workload, policies)
        if not block_policies or len(set(block_policies)) != len(block_policies):
            raise ValueError("block policies must be nonempty and distinct")
        order = [(policy, None) for policy in block_policies]
        if phase in {"pilot", "held-out"}:
            order += [
                ("ecostream", variant) for variant in ablations if scenario in scoped.get(variant, scenarios)
            ]
        profiling = spec.get("profile_actions_by_scenario")
        if profiling:
            if block_policies != ["profiling"] or phase not in {"development", "calibration"}:
                raise ValueError("assigned actions require a dedicated profiling plan")
            order = [("profiling", action) for action in profiling[scenario]]
        if spec.get("randomize_policy_order_within_block", True):
            Random(sha256_json([workload, scenario, seed, keys])).shuffle(order)
        supplemental = spec.get("supplemental_policies", {}).get(workload, [])
        if len(set(supplemental)) != len(supplemental) or set(supplemental).intersection(block_policies):
            raise ValueError("supplemental policies must be distinct from the first-stage policies")
        order.extend((policy, None) for policy in supplemental)
        for position, (policy, ablation) in enumerate(order):
            specific = settings.get("policy_settings", {}).get(policy, {})
            if set(specific) - {"provider", "provider_url", "provider_model"}:
                raise ValueError("policy overrides are limited to provider settings within a matched block")
            base = {
                key: value
                for key, value in settings.items()
                if key not in {"policy_settings", "fixed_parallelism_by_workload"}
            }
            if scenario == "sink_throttling" and sink_delays is not None:
                base["delay_ms"] = sink_delays[keys]
            if profiling:
                base["profile_action"], ablation = ablation, None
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
                    "duration_seconds": timings.get(
                        "duration_seconds", timings["warmup_seconds"] + timings["incident_seconds"]
                    ),
                    "slo_ms": spec["constraints"]["p99_eligible_latency_slo_ms"],
                    "max_queries": spec["query_budget"]["max_queries"],
                    "max_query_delay_seconds": spec["query_budget"]["max_delay_seconds"],
                }
            )
            saved = config.saved_config()
            identity = sha256_json(saved)[:16]
            row = {"run_id": f"ec-{identity}", "order": position, "config": saved}
            if two_parts:
                row["part"] = part
            plan.append(row)
    if two_parts:
        plan.sort(key=lambda row: row["part"])
    # Keep the initial randomized blocks intact when adding delayed comparisons.
    supplemental = spec.get("supplemental_policies", {})
    if supplemental:
        first = QUERY_NAMES[workloads[0]]
        extra = supplemental.get(workloads[0], [])
        plan.sort(
            key=lambda r: (
                r["config"]["query"] != first,
                r["config"]["policy"] in extra if r["config"]["query"] == first else False,
            )
        )
    if len({r["run_id"] for r in plan}) != len(plan):
        raise ValueError("protocol contains duplicate assignments")
    return plan


def development_issues(config: dict, checks: list[dict], faults: set[str]) -> list[str]:
    """Compare paired prescribed actions at the pilot operating point on development traffic."""
    rows = [
        r
        for r in checks
        if all(config.get(k) == v for k, v in r["operating_point"].items())
        and bool(r.get("aligned_progress_markers")) == config.get("aligned_progress_markers", False)
    ]
    healthy = {
        r["seed"]
        for r in rows
        if r["scenario"] == "nominal"
        and r["action_id"] == "no-change"
        and r["service_pass"]
        and r["disposition"] == "no_change"
    }
    issues = (
        [] if len(healthy) >= 2 else [f"{config['query']}: two passing healthy development traces pending"]
    )
    if not faults:
        return issues
    preferences = {}
    for fault in sorted(faults):
        trials = defaultdict(dict)
        for r in rows:
            if (
                r["scenario"] == fault
                and r["hypothesis"] == fault
                and r["action_id"] in {"no-change", "parallelism-4"}
            ):
                if r["action_id"] in trials[r["seed"]]:
                    issues.append(f"duplicate development assignment for {fault} seed {r['seed']}")
                trials[r["seed"]][r["action_id"]] = r
        winners = []
        paired = [actions for actions in trials.values() if {"no-change", "parallelism-4"} <= actions.keys()]
        for actions in paired:
            scores = {}
            for action in ("no-change", "parallelism-4"):
                r = actions[action]
                if r["disposition"] not in {"no_change", "retained", "rolled_back"}:
                    break
                if r["allocated_cpu"] is None or not r["data_events"]:
                    break
                valid = r["service_pass"] and r["disposition"] in {"no_change", "retained"}
                scores[action] = r["allocated_cpu"] / r["data_events"] if valid else math.inf
            if len(scores) == 2 and len(set(scores.values())) == 2:
                winners.append(min(scores, key=scores.get))
        if len(winners) == len(paired) and len(winners) >= 2 and len(set(winners)) == 1:
            preferences[fault] = winners[0]
    if len(preferences) != len(faults) or len(set(preferences.values())) < 2:
        issues.append(
            f"{config['query']}: paired development checks have not established distinct action preferences"
        )
    return issues


def pilot_readiness(assignments: list[dict]) -> dict:
    """Offline structural checks. Node availability, capacity and label validity require live evidence."""
    issues = []
    model_paths = {r["config"]["model"] for r in assignments if r["config"].get("model")}
    seeds = {r["config"]["seed"] for r in assignments}
    diagnostic_only = bool(assignments) and all(r["config"].get("diagnostic_only") for r in assignments)
    if not diagnostic_only and any(r["config"].get("diagnostic_only") for r in assignments):
        issues.append("Diagnostic feasibility and intervention assignments must use separate plans.")
    hosted = [
        r["config"]
        for r in assignments
        if r["config"]["provider"] != "deterministic"
        and r["config"].get("ablation") != "deterministic_interpretation"
    ]
    identities = {(c["provider_url"], c["provider_model"]) for c in hosted}
    if len(identities) > 1:
        issues.append("Hosted policies disagree on endpoint or model.")
    for url, _ in identities:
        try:
            api_key(url)
        except (RuntimeError, ValueError, OSError):
            issues.append("Selected interpreter credential is unavailable.")
    for path in sorted(model_paths):
        if not Path(path).is_file():
            issues.append(f"Missing fitted model: {path}")
            continue
        model = StudyModel(json.loads(Path(path).read_text(encoding="utf-8")))
        if bool(model.bundle.get("diagnostic_only")) != diagnostic_only:
            issues.append("Assignment and fitted model disagree on diagnostic feasibility mode.")
        if model.bundle.get("version") != 2:
            issues.append("A revision-2 model with assignment accounting is required for the revised pilot.")
        if seeds.intersection(model.bundle["training_seeds"]):
            issues.append("Evaluation and model-training seeds overlap.")
        related = [c for c in hosted if c["model"] == path]
        for workload in sorted({c["query"] for c in related}):
            configs = [c for c in related if c["query"] == workload]
            first = configs[0]
            faults = {c["scenario"] for c in configs}
            identity = [first["provider_url"], first["provider_model"], sha256_json(INSTRUCTIONS)]
            if model.bundle.get("provider_identity") != identity or not model.bundle.get(
                "provider_likelihoods"
            ):
                issues.append("Missing likelihoods fitted for the selected interpreter and prompt.")
            if faults - model.bundle.get("provider_hint_counts", {}).keys():
                issues.append(f"{workload}: missing labeled interpreter observations for pilot faults.")
            issues.extend(
                development_issues(
                    first, model.bundle.get("development_checks", []), set() if diagnostic_only else faults
                )
            )
        posterior = model.posterior({})
        costs = model.costs(
            set(model.bundle["effects"]),
            posterior,
            min(r["config"]["recovery_limit_seconds"] for r in assignments),
        )
        if diagnostic_only and (set(costs) != {"no-change"} or set(model.bundle["effects"]) != {"no-change"}):
            issues.append("Diagnostic feasibility requires a fully fitted no-change model.")
        elif not diagnostic_only and ("no-change" not in costs or not (set(costs) - {"no-change"})):
            issues.append("Pooled fallback lacks a supported no-change / intervention comparison.")
        if not model.queries():
            issues.append("No diagnostic has fitted cost and outcome observations.")
    return {
        "episodes": len(assignments),
        "mode": "diagnostic_feasibility" if diagnostic_only else "intervention_comparison",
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


def read_assignments(plan: Path) -> dict[str, dict]:
    import yaml

    assigned = {}
    for row in json.loads((plan / "order.json").read_text(encoding="utf-8")):
        run_id = row["run_id"]
        if row["config"] != f"{run_id}.yaml" or not run_id.startswith("ec-") or not run_id[3:].isalnum():
            raise ValueError("invalid assignment path")
        config = yaml.safe_load((plan / row["config"]).read_text(encoding="utf-8"))
        if run_id in assigned or run_id != f"ec-{sha256_json(config)[:16]}":
            raise ValueError("duplicate assignment or modified configuration")
        assigned[run_id] = config
    return assigned


def analyze(
    runs: list[Path],
    contrasts: list[tuple[str, str]],
    repetitions: int = 2000,
    assigned: dict[str, dict] | None = None,
) -> dict[str, Any]:
    if repetitions < 100:
        raise ValueError("analysis requires at least 100 bootstrap draws")
    cells: dict[tuple, dict[str, dict]] = defaultdict(dict)
    counts: dict[tuple, dict] = defaultdict(lambda: {"episodes": 0, "passed": 0, "failures": []})
    phase = None
    implementation = None
    snapshots = set()
    matched_config = {}
    ledger = []
    if assigned is not None and (len(runs) != len(assigned) or {p.name for p in runs} != set(assigned)):
        raise ValueError("analysis requires one path for every planned assignment")
    for directory in runs:
        run_id = directory.name
        planned = assigned[run_id] if assigned is not None else None
        config_path = directory / "private/config.json"
        manifest_path = directory / "manifest.json"
        summary_path = directory / "summary.json"
        try:
            config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else planned
        except json.JSONDecodeError:
            if planned is None or manifest_path.exists() or summary_path.exists():
                raise
            config = planned  # interrupted before the manifest was created
        if config is None or (planned is not None and config != planned):
            raise ValueError(f"missing or mismatched assignment configuration: {run_id}")
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest["run_id"] != run_id:
                raise ValueError("run directory and manifest disagree")
            if planned and any(
                manifest.get(k) != config[v]
                for k, v in (
                    ("workload", "query"),
                    ("scenario", "scenario"),
                    ("workload_seed", "seed"),
                    ("policy", "policy"),
                    ("ablation", "ablation"),
                    ("split", "split"),
                )
            ):
                raise ValueError("manifest differs from the assigned block")
        else:
            if planned is None or summary_path.exists():
                raise ValueError(f"missing manifest: {run_id}")
            manifest = dict(
                run_id=run_id,
                workload=config["query"],
                scenario=config["scenario"],
                workload_seed=config["seed"],
                policy=config["policy"],
            )
        status = manifest.get("status")
        if not directory.exists():
            disposition = "unstarted"
        elif not summary_path.exists() or status in {"running", "incomplete", "planned"}:
            disposition = "interrupted"
        else:
            disposition = "completed"
        ledger.append(
            {
                "run_id": run_id,
                "disposition": disposition,
                "policy": manifest["policy"],
                "ablation": config.get("ablation"),
                "seed": manifest["workload_seed"],
                "workload": manifest["workload"],
                "scenario": manifest["scenario"],
            }
        )
        summary = (
            json.loads(summary_path.read_text(encoding="utf-8"))
            if disposition == "completed"
            else {"result": disposition}
        )
        if summary["result"] == "pass" and status == "failed":
            raise ValueError("passed outcome disagrees with failed manifest")
        split = config["split"]
        evaluation = split in {"pilot", "held-out", "external", "transfer"}
        if (contrasts and not evaluation) or phase not in {None, split}:
            raise ValueError("analyze one evaluation phase at a time")
        phase = split
        if revision := manifest.get("source_hash"):
            if implementation not in {None, revision}:
                raise ValueError("paired analysis cannot pool source revisions")
            implementation = revision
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
        if not contrasts:
            continue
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
            if decisions_file.exists() and disposition == "completed"
            else [
                json.loads(p.read_text(encoding="utf-8"))
                for p in sorted(directory.glob("decision-*.json"))
                if disposition == "completed"
            ]
        )
        audited = [d for d in decisions if "initial_action" in d]
        summary["decision_audit"] = (
            {
                "audited_decisions": len(audited),
                "queries": sum(len(d["tools"]) for d in audited),
                "provider_attempts": sum(
                    len(d.get("provider_attempts", d.get("provider", []))) for d in audited
                ),
                "provider_seconds": sum(
                    a["elapsed_seconds"]
                    for d in audited
                    for a in d.get("provider_attempts", d.get("provider", []))
                ),
                "reported_tokens": sum(
                    a.get("tokens") or 0
                    for d in audited
                    for a in d.get("provider_attempts", d.get("provider", []))
                ),
                "unmetered_calls": sum(
                    a.get("tokens") is None for d in audited for a in d.get("provider_attempts", [])
                ),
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
        if disposition == "unstarted":
            continue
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
            if "unstarted" in {a["result"], b["result"]}:
                continue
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
                "success_difference_bootstrap_95": _paired_interval(paired_success, repetitions, rng),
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
        "assignments": ledger,
        "attempted": sum(r["disposition"] != "unstarted" for r in ledger),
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

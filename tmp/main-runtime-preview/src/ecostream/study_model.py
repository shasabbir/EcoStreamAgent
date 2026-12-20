"""Fitted discrete likelihoods, action effects, and held-out calibration."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil, exp, isfinite, log, log1p
from statistics import mean
from typing import Any

from .decision import QueryModel, posterior_after
from .models import BottleneckHypothesis

HYPOTHESES = tuple(item.value for item in BottleneckHypothesis)
STABLE_HYPOTHESES = tuple(h for h in HYPOTHESES if h != BottleneckHypothesis.TRANSITION_RECOVERY.value)
CHECKPOINT_FIRST_EXECUTOR = "adaptive-checkpoint-first"
OUTCOMES = ("low", "high", "unavailable")
EFFECTS = (
    "allocated_cpu_core_seconds",
    "allocated_memory_gb_seconds",
    "consumed_cpu_seconds",
    "p99_eligible_latency_ms",
    "violation_seconds",
    "backlog_clearance_seconds",
    "checkpoint_seconds",
    "transition_seconds",
    "recovery_seconds",
    "rollback_seconds",
    "failure_probability",
    "correctness_risk",
    "local_cpu_seconds",
)
TRANSITION = {"transition_seconds", "recovery_seconds", "rollback_seconds"}
STATE_TARGETS = ("transition_seconds", "recovery_seconds")


def _state(metrics: dict[str, float], max_age: float) -> list[float] | None:
    fields = ("checkpoint_state_bytes", "backlog", "checkpoint_age_seconds")
    if any(metrics.get(k) is None or not isfinite(metrics[k]) or metrics[k] < 0 for k in fields):
        return None
    if metrics["checkpoint_age_seconds"] > max_age:
        return None
    return [log1p(metrics[k]) for k in fields[:2]]


def _estimate(cell: dict, metrics: dict, max_age: float) -> tuple[dict, str]:
    """Local means of the three closest development profiles; no extrapolation."""
    estimate = cell["estimate"].copy()
    points = cell.get("state_profiles", [])
    state = _state(metrics, max_age)
    if state is None or len(points) < 4:
        return estimate, "pooled"
    ranges = [(min(p["x"][i] for p in points), max(p["x"][i] for p in points)) for i in range(2)]
    if any(not lo <= x <= hi for x, (lo, hi) in zip(state, ranges, strict=True)):
        return estimate, "pooled"
    if all(lo == hi for lo, hi in ranges):
        return estimate, "pooled"

    def distance(point: dict) -> float:
        return sum(
            ((value - observed) / (hi - lo)) ** 2
            for value, observed, (lo, hi) in zip(point["x"], state, ranges, strict=True)
            if hi > lo
        )

    cutoff = sorted(distance(p) for p in points)[2]
    neighbors = [p for p in points if distance(p) <= cutoff]
    for field in STATE_TARGETS:
        estimate[field] = mean(p[field] for p in neighbors)
    return estimate, "state"


DIAGNOSTICS = {
    "operator-skew": "operator_skew",
    "sink-responsiveness": "sink_busy_ms_per_second",
    "worker-health": "worker_skew",
    "checkpoint-history": "checkpoint_duration_ms",
    "runtime-log-summary": "restart_count",
}
CHEAP_METRICS = {"backpressure_ms_per_second", "backlog", "restart_count"}


def discrete(value: float | None, threshold: float) -> str:
    if value is None or not isfinite(value):
        return "unavailable"
    return "high" if value >= threshold else "low"


def _posterior(bundle: dict[str, Any], metrics: dict[str, float], temperature: float) -> dict[str, float]:
    scores = {h: log(prior) for h, prior in bundle["priors"].items()}
    for feature, likelihoods in bundle["cheap_likelihoods"].items():
        outcome = discrete(metrics.get(feature), bundle["thresholds"][feature])
        for h in scores:
            scores[h] += log(likelihoods[h][outcome])
    peak = max(scores.values())
    weights = {h: exp((score - peak) / temperature) for h, score in scores.items()}
    return {h: weight / sum(weights.values()) for h, weight in weights.items()}


def _scores(predictions: list[tuple[str, dict[str, float]]]) -> dict[str, Any]:
    buckets: dict[int, list[tuple[float, bool]]] = defaultdict(list)
    losses, briers = [], []
    for truth, probs in predictions:
        label = max(probs, key=probs.__getitem__)
        confidence = probs[label]
        buckets[min(9, int(confidence * 10))].append((confidence, label == truth))
        losses.append(-log(max(probs[truth], 1e-15)))
        briers.append(sum((p - (h == truth)) ** 2 for h, p in probs.items()))
    return {
        "log_loss": mean(losses),
        "brier": mean(briers),
        "reliability": [
            {
                "bin": key,
                "n": len(rows),
                "confidence": mean(x[0] for x in rows),
                "accuracy": mean(x[1] for x in rows),
            }
            for key, rows in sorted(buckets.items())
        ],
    }


def fit_model(
    development: list[dict[str, Any]],
    calibration: list[dict[str, Any]],
    settings: dict[str, Any],
) -> dict[str, Any]:
    """Each row is one independently assigned episode with a private truth and observed outcomes."""
    if not development or not calibration:
        raise ValueError("both development and calibration episodes are required")
    diagnostic_only = settings.get("diagnostic_only", False)
    executor = settings.get("executor")
    if executor not in {None, CHECKPOINT_FIRST_EXECUTOR} or (executor is not None and diagnostic_only):
        raise ValueError("invalid calibrated executor scope")
    hypotheses = tuple(settings.get("hypotheses", HYPOTHESES))
    if not hypotheses or len(set(hypotheses)) != len(hypotheses) or set(hypotheses) - set(HYPOTHESES):
        raise ValueError("invalid hypothesis support")
    if diagnostic_only:
        if any(row.get("action_id") != "no-change" for row in development + calibration):
            raise ValueError("diagnostic feasibility fitting uses no-change profiles")
        if any(
            {row["hypothesis"] for row in rows if row.get("has_decision", True)} != set(hypotheses)
            for rows in (development, calibration)
        ):
            raise ValueError("both splits need observed diagnostic examples for every scoped hypothesis")
    elif executor == CHECKPOINT_FIRST_EXECUTOR:
        if hypotheses != STABLE_HYPOTHESES:
            raise ValueError("checkpoint-first fitting uses the stable operating hypotheses")
        if any(
            row.get("action_id") not in {"no-change", "parallelism-4"} for row in development + calibration
        ):
            raise ValueError("checkpoint-first calibration supports hold and parallelism four")
    elif hypotheses != HYPOTHESES:
        raise ValueError("hypothesis scoping is restricted to diagnostic feasibility")
    identifiers = [row["episode_id"] for row in development + calibration]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("model episodes overlap or are repeated")
    if {row["seed"] for row in development} & {row["seed"] for row in calibration}:
        raise ValueError("development and calibration generator seeds overlap")
    if any(row["hypothesis"] not in hypotheses for row in development + calibration):
        raise ValueError("unknown model-training hypothesis")
    if any(
        row["split"] != split
        for split, rows in (("development", development), ("calibration", calibration))
        for row in rows
    ):
        raise ValueError("training rows have an invalid split")
    thresholds = settings["thresholds"]
    if set(thresholds) - (CHEAP_METRICS | set(DIAGNOSTICS)):
        raise ValueError("model requests unsupported or private features")
    if (
        set(settings["scales"]) != set(EFFECTS)
        or any(x <= 0 for x in settings["scales"].values())
        or set(settings["weights"]) != set(EFFECTS)
        or any(x < 0 for x in settings["weights"].values())
    ):
        raise ValueError("every effect needs a positive scale and non-negative weight")
    diagnostic_dev = [r for r in development if r.get("has_decision", True)]
    diagnostic_cal = [r for r in calibration if r.get("has_decision", True)]
    if not diagnostic_dev or not diagnostic_cal:
        raise ValueError("observed diagnostic decisions are needed in both model splits")
    priors = Counter(row["hypothesis"] for row in diagnostic_dev)
    bundle: dict[str, Any] = {
        "version": 2,
        "diagnostic_only": diagnostic_only,
        "max_checkpoint_age_seconds": settings.get("max_checkpoint_age_seconds", 120),
        "assignment_counts": {},
        "thresholds": thresholds,
        "scales": settings["scales"],
        "weights": settings["weights"],
        "priors": {h: (priors[h] + 1) / (len(diagnostic_dev) + len(hypotheses)) for h in hypotheses},
        "cheap_likelihoods": {},
        "queries": {},
        "effects": {},
        "development_episodes": identifiers[: len(development)],
        "calibration_episodes": identifiers[len(development) :],
        "training_seeds": sorted({row["seed"] for row in development + calibration}),
    }
    if executor is not None:
        bundle["executor"] = executor
    for feature, threshold in thresholds.items():
        is_tool = feature in DIAGNOSTICS
        likelihoods = {}
        for h in hypotheses:
            observed = [
                discrete(row["tools" if is_tool else "metrics"].get(feature), threshold)
                for row in development
                if row["hypothesis"] == h and row.get("has_decision", True)
            ]
            likelihoods[h] = {z: (observed.count(z) + 1) / (len(observed) + len(OUTCOMES)) for z in OUTCOMES}
        if is_tool:
            observed_costs = [
                row["tool_costs"][feature] for row in development if feature in row["tool_costs"]
            ]
            if observed_costs:
                bundle["queries"][feature] = {
                    "outcome_likelihoods": likelihoods,
                    "collection_cost": mean(row["cost"] for row in observed_costs),
                    "expected_delay_seconds": max(row["seconds"] for row in observed_costs),
                }
        else:
            bundle["cheap_likelihoods"][feature] = likelihoods
    temperatures = (0.5, 0.75, 1.0, 1.5, 2.0, 3.0)
    diagnostics = {
        temp: _scores([(r["hypothesis"], _posterior(bundle, r["metrics"], temp)) for r in diagnostic_cal])
        for temp in temperatures
    }
    temperature = min(temperatures, key=lambda temp: diagnostics[temp]["log_loss"])
    bundle.update(temperature=temperature, calibration_diagnostics=diagnostics[temperature])
    bundle["development_checks"] = [
        {
            k: row.get(k)
            for k in (
                "operating_point",
                "aligned_progress_markers",
                "scenario",
                "hypothesis",
                "seed",
                "action_id",
                "service_pass",
                "disposition",
                "data_events",
            )
        }
        | {"allocated_cpu": row["effects"].get("allocated_cpu_core_seconds")}
        for row in development
        if row.get("operating_point") and row.get("effects")
    ]
    hints = [row for row in development if row.get("provider_hint") in HYPOTHESES]
    if hints:
        identities = {tuple(row.get("provider_identity", ())) for row in hints}
        if len(identities) != 1 or len(next(iter(identities))) != 3:
            raise ValueError("fitting hosted hints requires a single recorded endpoint, model and prompt")
        bundle["provider_identity"] = list(next(iter(identities)))
        bundle["provider_hint_counts"] = dict(Counter(row["hypothesis"] for row in hints))
        provider_likelihoods = {}
        for h in hypotheses:
            hints = Counter(
                row.get("provider_hint")
                for row in development
                if row["hypothesis"] == h and row.get("provider_hint") in HYPOTHESES
            )
            provider_likelihoods[h] = {
                hint: (hints[hint] + 1) / (sum(hints.values()) + len(HYPOTHESES)) for hint in HYPOTHESES
            }
        bundle["provider_likelihoods"] = provider_likelihoods

    for row in development + calibration:
        if not row.get("action_id"):
            continue
        effects = row["effects"]
        if (
            set(effects) != set(EFFECTS)
            or any(not isfinite(x) or x < 0 for x in effects.values() if x is not None)
            or any((effects[name] or 0) > 1 for name in ("failure_probability", "correctness_risk"))
        ):
            raise ValueError("action effect row contains invalid values")
    confidence = settings["interval_coverage"]
    if not 0 < confidence < 1:
        raise ValueError("interval coverage must be strictly between zero and one")
    for action in sorted({r["action_id"] for r in development + calibration if r.get("action_id")}):
        for h in hypotheses:
            group = [row for row in development if (row.get("action_id"), row["hypothesis"]) == (action, h)]
            other = [row for row in calibration if (row.get("action_id"), row["hypothesis"]) == (action, h)]
            if not group and not other:
                continue
            observed = {k: [r["effects"][k] for r in group if r["effects"][k] is not None] for k in EFFECTS}
            bundle["assignment_counts"].setdefault(action, {})[h] = {
                split: dict(Counter(r.get("disposition", "legacy") for r in rows))
                for split, rows in (("development", group), ("calibration", other))
            }
            counts = {k: len(values) for k, values in observed.items()}
            bundle["assignment_counts"][action][h]["development_observed"] = counts
            if not all(counts.values()):
                continue
            predicted = {k: mean(values) for k, values in observed.items()}
            age = bundle["max_checkpoint_age_seconds"]
            points = []
            for row in group:
                state = _state(row["metrics"], age)
                if state is not None and all(row["effects"][k] is not None for k in STATE_TARGETS):
                    points.append({"x": state, **{k: row["effects"][k] for k in STATE_TARGETS}})
            cell = {
                "estimate": predicted,
                "state_profiles": points,
                "development_n": len(group),
                "calibration_n": len(other),
            }
            # Censored/unobserved recovery has an unbounded upper residual.
            # Never replace it by a successful duration or silently discard the assignment.
            for mode in ("pooled", "state"):
                residuals = []
                for row in other:
                    estimate = _estimate(cell, row["metrics"], age)[0] if mode == "state" else predicted
                    actual = row["effects"]["recovery_seconds"]
                    residuals.append(
                        float("inf") if actual is None else actual - estimate["recovery_seconds"]
                    )
                rank = ceil((len(other) + 1) * confidence)
                margin = sorted(residuals)[rank - 1] if rank <= len(other) else float("inf")
                cell[mode + "_margin"] = max(0, margin) if isfinite(margin) else None
            cell["recovery_upper_seconds"] = (
                None
                if cell["pooled_margin"] is None
                else predicted["recovery_seconds"] + cell["pooled_margin"]
            )
            # An unresolved executed action cannot establish safe operation.
            safety_rows = group + other
            if executor == CHECKPOINT_FIRST_EXECUTOR:
                # Keep pre-traffic development failures in the assignment totals. They
                # supply no safety observation for an intervention that could not start.
                safety_rows = [r for r in group if not r.get("startup_failure", False)] + other
            cell["incomplete_safety"] = any(
                r["effects"]["correctness_risk"] != 0 or r.get("disposition") == "rollback_failed"
                for r in safety_rows
            )
            bundle["effects"].setdefault(action, {})[h] = cell
    return bundle


@dataclass(frozen=True)
class StudyModel:
    bundle: dict[str, Any]

    def posterior(self, metrics: dict[str, float]) -> dict[str, float]:
        return _posterior(self.bundle, metrics, self.bundle["temperature"])

    def queries(self) -> dict[str, QueryModel]:
        return {key: QueryModel(key, **fields) for key, fields in self.bundle["queries"].items()}

    def effects(self, metrics: dict, pooled: bool = False) -> dict:
        output = {}
        for action, rows in self.bundle["effects"].items():
            output[action] = {}
            for h, cell in rows.items():
                estimate, basis = _estimate(
                    cell, {} if pooled else metrics, self.bundle.get("max_checkpoint_age_seconds", 120)
                )
                upper = cell["recovery_upper_seconds"]
                if "state_margin" in cell and not pooled:
                    margin = cell["state_margin"]
                    upper = None if margin is None else estimate["recovery_seconds"] + margin
                output[action][h] = {
                    **cell,
                    "estimate": estimate,
                    "basis": basis,
                    "recovery_upper_seconds": upper,
                }
        return output

    def costs(
        self,
        actions: set[str],
        posterior: dict[str, float],
        recovery_limit: float,
        omit_transition: bool = False,
        effects: dict | None = None,
    ) -> dict[str, dict[str, float]]:
        output = {}
        for action in sorted(actions):
            if action == "escalate":
                continue
            rows = (effects if effects is not None else self.bundle["effects"]).get(action, {})
            if not set(posterior).issubset(rows):
                continue
            if action != "no-change" and any(
                row.get("incomplete_safety")
                or row["recovery_upper_seconds"] is None
                or row["recovery_upper_seconds"] > recovery_limit
                or row["estimate"]["correctness_risk"] > 0
                for row in rows.values()
            ):
                continue
            output[action] = {
                h: sum(
                    value * self.bundle["weights"][field] / self.bundle["scales"][field]
                    for field, value in rows[h]["estimate"].items()
                    if not (omit_transition and field in TRANSITION)
                )
                for h in posterior
            }
        return output

    def update(self, posterior: dict[str, float], tool_id: str, value: float | None) -> dict[str, float]:
        result, _ = posterior_after(
            posterior, self.queries()[tool_id], discrete(value, self.bundle["thresholds"][tool_id])
        )
        return result

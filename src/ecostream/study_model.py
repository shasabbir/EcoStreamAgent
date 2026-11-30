"""Fitted discrete likelihoods, action effects, and held-out calibration."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil, exp, isfinite, log
from statistics import mean
from typing import Any

from .decision import QueryModel, posterior_after
from .models import BottleneckHypothesis

HYPOTHESES = tuple(item.value for item in BottleneckHypothesis)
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
    scores = {h: log(bundle["priors"][h]) for h in HYPOTHESES}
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
    identifiers = [row["episode_id"] for row in development + calibration]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("model episodes overlap or are repeated")
    if {row["seed"] for row in development} & {row["seed"] for row in calibration}:
        raise ValueError("development and calibration generator seeds overlap")
    if any(row["hypothesis"] not in HYPOTHESES for row in development + calibration):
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
    priors = Counter(row["hypothesis"] for row in development)
    bundle: dict[str, Any] = {
        "version": 1,
        "thresholds": thresholds,
        "scales": settings["scales"],
        "weights": settings["weights"],
        "priors": {h: (priors[h] + 1) / (len(development) + len(HYPOTHESES)) for h in HYPOTHESES},
        "cheap_likelihoods": {},
        "queries": {},
        "effects": {},
        "development_episodes": identifiers[: len(development)],
        "calibration_episodes": identifiers[len(development) :],
        "training_seeds": sorted({row["seed"] for row in development + calibration}),
    }
    for feature, threshold in thresholds.items():
        is_tool = feature in DIAGNOSTICS
        likelihoods = {}
        for h in HYPOTHESES:
            observed = [
                discrete(row["tools" if is_tool else "metrics"].get(feature), threshold)
                for row in development
                if row["hypothesis"] == h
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
        temp: _scores([(r["hypothesis"], _posterior(bundle, r["metrics"], temp)) for r in calibration])
        for temp in temperatures
    }
    temperature = min(temperatures, key=lambda temp: diagnostics[temp]["log_loss"])
    bundle.update(temperature=temperature, calibration_diagnostics=diagnostics[temperature])
    if any(row.get("provider_hint") in HYPOTHESES for row in development):
        provider_likelihoods = {}
        for h in HYPOTHESES:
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
            or any(not isfinite(x) or x < 0 for x in effects.values())
            or any(effects[name] > 1 for name in ("failure_probability", "correctness_risk"))
        ):
            raise ValueError("action effect row contains invalid values")
    confidence = settings["interval_coverage"]
    if not 0 < confidence < 1:
        raise ValueError("interval coverage must be strictly between zero and one")
    for action in sorted({r["action_id"] for r in development if r.get("action_id")}):
        for h in HYPOTHESES:
            group = [row for row in development if (row.get("action_id"), row["hypothesis"]) == (action, h)]
            if not group:
                continue
            predicted = {field: mean(row["effects"][field] for row in group) for field in EFFECTS}
            other = [row for row in calibration if (row.get("action_id"), row["hypothesis"]) == (action, h)]
            residuals = sorted(
                row["effects"]["recovery_seconds"] - predicted["recovery_seconds"] for row in other
            )
            rank = ceil((len(residuals) + 1) * confidence)
            upper = (
                predicted["recovery_seconds"] + max(0, residuals[rank - 1])
                if rank <= len(residuals)
                else None
            )
            bundle["effects"].setdefault(action, {})[h] = {
                "estimate": predicted,
                "recovery_upper_seconds": upper,
                "development_n": len(group),
                "calibration_n": len(other),
                "coverage": mean(r["effects"]["recovery_seconds"] <= upper for r in other)
                if upper is not None
                else None,
            }
    return bundle


@dataclass(frozen=True)
class StudyModel:
    bundle: dict[str, Any]

    def posterior(self, metrics: dict[str, float]) -> dict[str, float]:
        return _posterior(self.bundle, metrics, self.bundle["temperature"])

    def queries(self) -> dict[str, QueryModel]:
        return {key: QueryModel(key, **fields) for key, fields in self.bundle["queries"].items()}

    def costs(
        self,
        actions: set[str],
        posterior: dict[str, float],
        recovery_limit: float,
        omit_transition: bool = False,
    ) -> dict[str, dict[str, float]]:
        output = {}
        for action in sorted(actions):
            if action == "escalate":
                continue
            rows = self.bundle["effects"].get(action, {})
            if not set(posterior).issubset(rows):
                continue
            if action != "no-change" and any(
                row["recovery_upper_seconds"] is None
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

"""Action-sensitive query valuation and deterministic stopping."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


class DecisionModelError(ValueError):
    """Raised when probabilities or cost tables are not usable."""


@dataclass(frozen=True)
class QueryModel:
    query_id: str
    outcome_likelihoods: Mapping[str, Mapping[str, float]]
    collection_cost: float
    expected_delay_seconds: float
    supported: bool = True

    def outcomes(self) -> tuple[str, ...]:
        values = {outcome for by_outcome in self.outcome_likelihoods.values() for outcome in by_outcome}
        return tuple(sorted(values))


@dataclass(frozen=True)
class QueryBudget:
    max_queries: int
    max_delay_seconds: float
    used_queries: int = 0
    used_delay_seconds: float = 0.0

    def permits(self, query: QueryModel) -> bool:
        return (
            self.used_queries < self.max_queries
            and self.used_delay_seconds + query.expected_delay_seconds <= self.max_delay_seconds
        )

    def charge(self, actual_delay_seconds: float) -> QueryBudget:
        if actual_delay_seconds < 0:
            raise ValueError("actual delay cannot be negative")
        return QueryBudget(
            max_queries=self.max_queries,
            max_delay_seconds=self.max_delay_seconds,
            used_queries=self.used_queries + 1,
            used_delay_seconds=self.used_delay_seconds + actual_delay_seconds,
        )


@dataclass(frozen=True)
class QueryValue:
    query_id: str
    current_cost: float
    expected_post_query_cost: float
    collection_cost: float
    value: float


def _validate_distribution(values: Mapping[str, float], label: str) -> dict[str, float]:
    if not values:
        raise DecisionModelError(f"{label} is empty")
    if any((not isfinite(v) or v < 0) for v in values.values()):
        raise DecisionModelError(f"{label} contains invalid probabilities")
    total = sum(values.values())
    if abs(total - 1.0) > 1e-6:
        raise DecisionModelError(f"{label} must sum to one, got {total}")
    return dict(values)


def _validate_costs(posterior: Mapping[str, float], action_costs: Mapping[str, Mapping[str, float]]) -> None:
    if not action_costs:
        raise DecisionModelError("no feasible actions")
    hypotheses = set(posterior)
    for action_id, costs in action_costs.items():
        if set(costs) != hypotheses:
            raise DecisionModelError(f"cost table for {action_id} does not match hypotheses")
        if any(not isfinite(v) for v in costs.values()):
            raise DecisionModelError(f"cost table for {action_id} contains a non-finite cost")


def expected_action_cost(
    action_id: str,
    posterior: Mapping[str, float],
    action_costs: Mapping[str, Mapping[str, float]],
) -> float:
    posterior = _validate_distribution(posterior, "hypothesis posterior")
    _validate_costs(posterior, action_costs)
    return sum(posterior[h] * action_costs[action_id][h] for h in posterior)


def choose_action(
    posterior: Mapping[str, float], action_costs: Mapping[str, Mapping[str, float]]
) -> tuple[str, float]:
    posterior = _validate_distribution(posterior, "hypothesis posterior")
    _validate_costs(posterior, action_costs)
    ranked = sorted(
        (expected_action_cost(action_id, posterior, action_costs), action_id) for action_id in action_costs
    )
    cost, action_id = ranked[0]
    return action_id, cost


def posterior_after(
    posterior: Mapping[str, float], query: QueryModel, outcome: str
) -> tuple[dict[str, float], float]:
    posterior = _validate_distribution(posterior, "hypothesis posterior")
    if not query.supported:
        raise DecisionModelError(f"query {query.query_id} is unsupported")
    numerators: dict[str, float] = {}
    for hypothesis, prior in posterior.items():
        likelihoods = query.outcome_likelihoods.get(hypothesis)
        if likelihoods is None:
            raise DecisionModelError(f"query {query.query_id} has no likelihoods for {hypothesis}")
        _validate_distribution(likelihoods, f"{query.query_id}/{hypothesis} outcome likelihoods")
        numerators[hypothesis] = prior * likelihoods.get(outcome, 0.0)
    evidence_probability = sum(numerators.values())
    if evidence_probability <= 0:
        raise DecisionModelError(f"outcome {outcome} has zero probability")
    updated = {h: value / evidence_probability for h, value in numerators.items()}
    return updated, evidence_probability


def query_value(
    posterior: Mapping[str, float],
    action_costs: Mapping[str, Mapping[str, float]],
    query: QueryModel,
) -> QueryValue:
    if query.collection_cost < 0 or query.expected_delay_seconds < 0:
        raise DecisionModelError("query costs must be non-negative")
    _, current_cost = choose_action(posterior, action_costs)
    expected_post = 0.0
    for outcome in query.outcomes():
        try:
            updated, probability = posterior_after(posterior, query, outcome)
        except DecisionModelError as exc:
            if "zero probability" in str(exc):
                continue
            raise
        _, outcome_cost = choose_action(updated, action_costs)
        expected_post += probability * outcome_cost
    value = current_cost - expected_post - query.collection_cost
    return QueryValue(
        query_id=query.query_id,
        current_cost=current_cost,
        expected_post_query_cost=expected_post,
        collection_cost=query.collection_cost,
        value=value,
    )


def select_query(
    posterior: Mapping[str, float],
    action_costs: Mapping[str, Mapping[str, float]],
    queries: Mapping[str, QueryModel],
    budget: QueryBudget,
    acquired: set[str] | None = None,
) -> QueryValue | None:
    acquired = acquired or set()
    candidates: list[QueryValue] = []
    for query_id in sorted(queries):
        query = queries[query_id]
        if query_id in acquired or not query.supported or not budget.permits(query):
            continue
        candidates.append(query_value(posterior, action_costs, query))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item.value, queries[item.query_id].collection_cost, item.query_id))
    return candidates[0] if candidates[0].value > 0 else None


def uncertainty_score(posterior: Mapping[str, float]) -> float:
    values = _validate_distribution(posterior, "hypothesis posterior")
    return 1.0 - max(values.values())

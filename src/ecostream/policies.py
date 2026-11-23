"""Policy interfaces and deterministic reference policies."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from .decision import QueryBudget, QueryModel, QueryValue, choose_action, select_query


@dataclass(frozen=True)
class PolicyDecision:
    action_id: str | None
    query: QueryValue | None
    expected_action_cost: float | None
    reason: str


class Policy(Protocol):
    policy_id: str

    def decide(
        self,
        posterior: Mapping[str, float],
        action_costs: Mapping[str, Mapping[str, float]],
        queries: Mapping[str, QueryModel],
        budget: QueryBudget,
        acquired: set[str],
    ) -> PolicyDecision: ...


@dataclass(frozen=True)
class FixedPolicy:
    action_id: str
    policy_id: str = "fixed"

    def decide(
        self,
        posterior: Mapping[str, float],
        action_costs: Mapping[str, Mapping[str, float]],
        queries: Mapping[str, QueryModel],
        budget: QueryBudget,
        acquired: set[str],
    ) -> PolicyDecision:
        if self.action_id not in action_costs:
            fallback, cost = choose_action(posterior, action_costs)
            return PolicyDecision(fallback, None, cost, "fixed action infeasible; deterministic fallback")
        _, cost = choose_action(posterior, {self.action_id: action_costs[self.action_id]})
        return PolicyDecision(self.action_id, None, cost, "fixed action")


@dataclass(frozen=True)
class NumericalPolicy:
    policy_id: str = "numerical"

    def decide(
        self,
        posterior: Mapping[str, float],
        action_costs: Mapping[str, Mapping[str, float]],
        queries: Mapping[str, QueryModel],
        budget: QueryBudget,
        acquired: set[str],
    ) -> PolicyDecision:
        action, cost = choose_action(posterior, action_costs)
        return PolicyDecision(action, None, cost, "minimum expected operational cost")


@dataclass(frozen=True)
class ConventionalDiagnosticPolicy:
    """Acquire the cheapest remaining supported query before acting."""

    max_queries: int = 1
    policy_id: str = "conventional-diagnostic"

    def decide(
        self,
        posterior: Mapping[str, float],
        action_costs: Mapping[str, Mapping[str, float]],
        queries: Mapping[str, QueryModel],
        budget: QueryBudget,
        acquired: set[str],
    ) -> PolicyDecision:
        eligible = [
            query
            for query in queries.values()
            if query.query_id not in acquired and query.supported and budget.permits(query)
        ]
        if len(acquired) < self.max_queries and eligible:
            selected = min(eligible, key=lambda query: (query.collection_cost, query.query_id))
            return PolicyDecision(None, None, None, f"acquire:{selected.query_id}")
        action, cost = choose_action(posterior, action_costs)
        return PolicyDecision(action, None, cost, "diagnostic budget exhausted")


@dataclass(frozen=True)
class EcoStreamPolicy:
    use_query_cost: bool = True
    action_sensitive: bool = True
    policy_id: str = "ecostream"

    def decide(
        self,
        posterior: Mapping[str, float],
        action_costs: Mapping[str, Mapping[str, float]],
        queries: Mapping[str, QueryModel],
        budget: QueryBudget,
        acquired: set[str],
    ) -> PolicyDecision:
        if not self.action_sensitive:
            action, cost = choose_action(posterior, action_costs)
            return PolicyDecision(action, None, cost, "ablation: action-sensitive querying disabled")
        models = queries
        if not self.use_query_cost:
            models = {
                key: QueryModel(
                    query_id=value.query_id,
                    outcome_likelihoods=value.outcome_likelihoods,
                    collection_cost=0.0,
                    expected_delay_seconds=value.expected_delay_seconds,
                    supported=value.supported,
                )
                for key, value in queries.items()
            }
        query = select_query(posterior, action_costs, models, budget, acquired)
        if query is not None:
            return PolicyDecision(None, query, None, "positive action-sensitive query value")
        action, cost = choose_action(posterior, action_costs)
        return PolicyDecision(action, None, cost, "no remaining supported query has positive value")

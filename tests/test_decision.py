from __future__ import annotations

import pytest

from ecostream.decision import (
    DecisionModelError,
    QueryBudget,
    QueryModel,
    choose_action,
    query_value,
    select_query,
)

POSTERIOR = {"capacity": 0.5, "sink": 0.5}
COSTS = {
    "scale": {"capacity": 1.0, "sink": 9.0},
    "no-change": {"capacity": 9.0, "sink": 1.0},
}


def informative_query(cost: float = 0.5) -> QueryModel:
    return QueryModel(
        query_id="sink-check",
        outcome_likelihoods={
            "capacity": {"healthy": 0.9, "throttled": 0.1},
            "sink": {"healthy": 0.1, "throttled": 0.9},
        },
        collection_cost=cost,
        expected_delay_seconds=2,
    )


def test_action_sensitive_query_has_positive_value() -> None:
    result = query_value(POSTERIOR, COSTS, informative_query())
    assert result.current_cost == pytest.approx(5.0)
    assert result.expected_post_query_cost == pytest.approx(1.8)
    assert result.value == pytest.approx(2.7)


def test_stops_when_query_cost_exceeds_decision_value() -> None:
    query = informative_query(cost=4.0)
    assert select_query(POSTERIOR, COSTS, {query.query_id: query}, QueryBudget(2, 10)) is None


def test_stops_when_budget_disallows_delay() -> None:
    query = informative_query()
    assert select_query(POSTERIOR, COSTS, {query.query_id: query}, QueryBudget(2, 1)) is None


def test_tie_break_is_deterministic() -> None:
    action, cost = choose_action(POSTERIOR, COSTS)
    assert (action, cost) == ("no-change", 5.0)


def test_invalid_probability_distribution_rejected() -> None:
    with pytest.raises(DecisionModelError, match="sum to one"):
        choose_action({"capacity": 0.8, "sink": 0.8}, COSTS)

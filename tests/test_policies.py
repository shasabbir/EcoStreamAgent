from __future__ import annotations

from ecostream.decision import QueryBudget, QueryModel
from ecostream.policies import EcoStreamPolicy, FixedPolicy, NumericalPolicy

POSTERIOR = {"capacity": 0.5, "sink": 0.5}
COSTS = {
    "scale": {"capacity": 1.0, "sink": 9.0},
    "no-change": {"capacity": 9.0, "sink": 1.0},
}
QUERY = QueryModel(
    "sink-check",
    {
        "capacity": {"healthy": 0.9, "throttled": 0.1},
        "sink": {"healthy": 0.1, "throttled": 0.9},
    },
    collection_cost=0.5,
    expected_delay_seconds=2,
)


def test_ecostream_requests_decision_relevant_query() -> None:
    result = EcoStreamPolicy().decide(
        POSTERIOR, COSTS, {QUERY.query_id: QUERY}, QueryBudget(1, 10), set()
    )
    assert result.query is not None
    assert result.action_id is None


def test_action_sensitive_ablation_skips_query() -> None:
    result = EcoStreamPolicy(action_sensitive=False).decide(
        POSTERIOR, COSTS, {QUERY.query_id: QUERY}, QueryBudget(1, 10), set()
    )
    assert result.query is None
    assert result.action_id == "no-change"


def test_numerical_policy_is_deterministic() -> None:
    result = NumericalPolicy().decide(POSTERIOR, COSTS, {}, QueryBudget(0, 0), set())
    assert result.action_id == "no-change"


def test_fixed_policy_falls_back_when_action_infeasible() -> None:
    result = FixedPolicy("missing").decide(POSTERIOR, COSTS, {}, QueryBudget(0, 0), set())
    assert result.action_id == "no-change"
    assert "fallback" in result.reason

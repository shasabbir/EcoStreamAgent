from __future__ import annotations

import pytest

from ecostream.controller import ControllerSnapshot, ControllerState, accept_result, plan_next
from ecostream.decision import QueryBudget, QueryModel
from ecostream.models import ToolResult, ToolStatus, utc_now
from ecostream.tools import DiagnosticRegistry, ToolSpec


def query() -> QueryModel:
    return QueryModel(
        "q",
        {"a": {"x": 0.9, "y": 0.1}, "b": {"x": 0.1, "y": 0.9}},
        collection_cost=0.1,
        expected_delay_seconds=1,
    )


def test_unknown_tool_is_explicitly_unavailable(observation) -> None:
    result = DiagnosticRegistry().collect("missing", observation)
    assert result.status == ToolStatus.UNAVAILABLE
    assert result.facts == {}


def test_stale_observation_is_not_collected(observation) -> None:
    stale = observation.model_copy(update={"timestamp": observation.timestamp.replace(year=2020)})
    registry = DiagnosticRegistry((ToolSpec("q", (), 1, 10, 1, lambda _: {"ok": True}),))
    assert registry.collect("q", stale).status == ToolStatus.INVALID


def test_controller_state_transition_and_posterior_update() -> None:
    model = query()
    costs = {"left": {"a": 0, "b": 10}, "right": {"a": 10, "b": 0}}
    initial = ControllerSnapshot({"a": 0.5, "b": 0.5}, QueryBudget(1, 5))
    acquiring, decision = plan_next(initial, costs, {"q": model})
    assert acquiring.state == ControllerState.ACQUIRING
    assert decision.query is not None
    now = utc_now()
    result = ToolResult(
        query_id="q",
        requested_observation="obs",
        facts={"outcome": "x"},
        started_at=now,
        finished_at=now,
        duration_ms=0,
        collection_cpu_seconds=0,
        collection_memory_mb_seconds=0,
        status=ToolStatus.OK,
    )
    updated = accept_result(acquiring, result, "x", {"q": model})
    assert updated.state == ControllerState.OBSERVING
    assert updated.posterior["a"] == pytest.approx(0.9)
    assert updated.acquired == frozenset({"q"})


def test_failed_query_does_not_change_posterior() -> None:
    model = query()
    snapshot = ControllerSnapshot(
        {"a": 0.5, "b": 0.5}, QueryBudget(1, 5), state=ControllerState.ACQUIRING, pending_query="q"
    )
    now = utc_now()
    result = ToolResult(
        query_id="q",
        requested_observation="obs",
        facts={},
        started_at=now,
        finished_at=now,
        duration_ms=0,
        collection_cpu_seconds=0,
        collection_memory_mb_seconds=0,
        status=ToolStatus.TIMEOUT,
        error="timeout",
    )
    updated = accept_result(snapshot, result, None, {"q": model})
    assert updated.posterior == snapshot.posterior
    assert updated.acquired == frozenset({"q"})

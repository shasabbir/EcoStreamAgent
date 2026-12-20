"""Small deterministic state machine for acquisition, stopping, and execution handoff."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from .decision import QueryBudget, QueryModel, posterior_after
from .models import ToolResult, ToolStatus
from .policies import EcoStreamPolicy, PolicyDecision


class ControllerState(StrEnum):
    OBSERVING = "observing"
    ACQUIRING = "acquiring"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class ControllerSnapshot:
    posterior: Mapping[str, float]
    budget: QueryBudget
    acquired: frozenset[str] = frozenset()
    state: ControllerState = ControllerState.OBSERVING
    pending_query: str | None = None


def plan_next(
    snapshot: ControllerSnapshot,
    action_costs: Mapping[str, Mapping[str, float]],
    queries: Mapping[str, QueryModel],
    policy: EcoStreamPolicy | None = None,
) -> tuple[ControllerSnapshot, PolicyDecision]:
    policy = policy or EcoStreamPolicy()
    if snapshot.pending_query is not None:
        raise ValueError("a diagnostic query is already pending")
    decision = policy.decide(
        snapshot.posterior, action_costs, queries, snapshot.budget, set(snapshot.acquired)
    )
    if decision.query is not None:
        updated = ControllerSnapshot(
            posterior=snapshot.posterior,
            budget=snapshot.budget,
            acquired=snapshot.acquired,
            state=ControllerState.ACQUIRING,
            pending_query=decision.query.query_id,
        )
    else:
        updated = ControllerSnapshot(
            posterior=snapshot.posterior,
            budget=snapshot.budget,
            acquired=snapshot.acquired,
            state=ControllerState.READY,
        )
    return updated, decision


def accept_result(
    snapshot: ControllerSnapshot,
    result: ToolResult,
    outcome: str | None,
    queries: Mapping[str, QueryModel],
) -> ControllerSnapshot:
    if snapshot.pending_query is None or snapshot.state != ControllerState.ACQUIRING:
        raise ValueError("no diagnostic query is pending")
    if result.query_id != snapshot.pending_query:
        raise ValueError("tool result does not match the pending query")
    query = queries[snapshot.pending_query]
    charged = snapshot.budget.charge(result.duration_ms / 1000)
    acquired = snapshot.acquired | {result.query_id}
    if result.status != ToolStatus.OK or outcome is None:
        return ControllerSnapshot(snapshot.posterior, charged, acquired, ControllerState.OBSERVING)
    posterior, _ = posterior_after(snapshot.posterior, query, outcome)
    return ControllerSnapshot(posterior, charged, acquired, ControllerState.OBSERVING)

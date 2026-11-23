"""Shared guarded action executor used by all evaluated policies."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from .catalogue import ActionSpec, FeasibilityContext, feasibility_reasons
from .correctness import OracleResult
from .models import (
    ActionKind,
    ActionOutcome,
    ActionProposal,
    CorrectnessStatus,
    Observation,
    RollbackStatus,
    utc_now,
)


class RuntimeAdapter(Protocol):
    def snapshot(self) -> Mapping[str, Any]: ...

    def apply(self, action: ActionSpec) -> Mapping[str, Any]: ...

    def restore(self, snapshot: Mapping[str, Any]) -> Mapping[str, Any]: ...


class Verifier(Protocol):
    def verify(self, proposal: ActionProposal, applied: Mapping[str, Any]) -> OracleResult: ...


@dataclass
class InMemoryRuntime:
    settings: dict[str, Any]
    fail_apply: bool = False
    fail_restore: bool = False
    history: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def snapshot(self) -> Mapping[str, Any]:
        return dict(self.settings)

    def apply(self, action: ActionSpec) -> Mapping[str, Any]:
        if self.fail_apply:
            raise RuntimeError("injected apply failure")
        updated = dict(self.settings)
        if action.kind == ActionKind.SET_PARALLELISM:
            updated["parallelism"] = action.settings["parallelism"]
        elif action.kind == ActionKind.SET_TASKMANAGER_PROFILE:
            updated.update(action.settings)
        elif action.kind == ActionKind.SET_CHECKPOINT_INTERVAL:
            updated["checkpoint_interval_ms"] = action.settings["interval_ms"]
        self.settings = updated
        self.history.append(("apply", dict(updated)))
        return updated

    def restore(self, snapshot: Mapping[str, Any]) -> Mapping[str, Any]:
        if self.fail_restore:
            raise RuntimeError("injected restore failure")
        self.settings = dict(snapshot)
        self.history.append(("restore", dict(self.settings)))
        return dict(self.settings)


@dataclass(frozen=True)
class FixedVerifier:
    result: OracleResult

    def verify(self, proposal: ActionProposal, applied: Mapping[str, Any]) -> OracleResult:
        return self.result


class GuardedExecutor:
    def __init__(self, runtime: RuntimeAdapter, verifier: Verifier) -> None:
        self.runtime = runtime
        self.verifier = verifier

    def execute(
        self,
        proposal: ActionProposal,
        action: ActionSpec,
        observation: Observation,
        context: FeasibilityContext,
    ) -> ActionOutcome:
        started = utc_now()
        if proposal.action_id != action.action_id or proposal.kind != action.kind:
            return self._rejected(proposal, started, "proposal does not match catalogue action")
        if proposal.catalogue_version != "0.1.0":
            return self._rejected(proposal, started, "proposal uses an unknown catalogue version")
        if proposal.observation_id != observation.observation_id:
            return self._rejected(proposal, started, "proposal is based on stale evidence")
        reasons = feasibility_reasons(action, observation, context)
        if reasons:
            return self._rejected(proposal, started, "; ".join(reasons))

        before = self.runtime.snapshot()
        try:
            applied = dict(self.runtime.apply(action))
        except Exception as exc:
            return self._rejected(proposal, started, f"apply failed: {type(exc).__name__}: {exc}")

        result = self.verifier.verify(proposal, applied)
        retained = result.status == CorrectnessStatus.PASS
        rollback = RollbackStatus.NOT_REQUIRED
        failure_reason = None
        if not retained:
            try:
                self.runtime.restore(before)
                rollback = RollbackStatus.APPLIED
            except Exception as exc:
                rollback = RollbackStatus.FAILED
                failure_reason = f"verification failed; rollback failed: {type(exc).__name__}: {exc}"
            else:
                failure_reason = "verification failed; prior settings restored"
        return ActionOutcome(
            proposal_id=proposal.proposal_id,
            requested_settings=dict(proposal.requested_settings),
            applied_settings=applied,
            started_at=started,
            finished_at=utc_now(),
            measurements={
                "expected_count": float(result.expected_count),
                "actual_count": float(result.actual_count),
                "missing": float(result.missing),
                "unexpected": float(result.unexpected),
            },
            correctness=result.status,
            rollback=rollback,
            retained=retained,
            effective=retained,
            failure_reason=failure_reason,
        )

    @staticmethod
    def _rejected(proposal: ActionProposal, started: Any, reason: str) -> ActionOutcome:
        return ActionOutcome(
            proposal_id=proposal.proposal_id,
            requested_settings=dict(proposal.requested_settings),
            applied_settings={},
            started_at=started,
            finished_at=utc_now(),
            measurements={},
            correctness=CorrectnessStatus.NOT_CHECKED,
            rollback=RollbackStatus.NOT_REQUIRED,
            retained=False,
            effective=False,
            failure_reason=reason,
        )

"""Shared guarded action executor used by all evaluated policies."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from .catalogue import CATALOGUE_VERSION, ActionSpec, FeasibilityContext, catalogue_by_id, feasibility_reasons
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
    def __init__(
        self,
        runtime: RuntimeAdapter,
        verifier: Verifier,
        max_age_seconds: float = 90,
        cooldown_seconds: float = 60,
    ) -> None:
        self.runtime = runtime
        self.verifier = verifier
        self.max_age_seconds = max_age_seconds
        self.cooldown_seconds = cooldown_seconds
        self.last_transition = None

    def execute(
        self,
        proposal: ActionProposal,
        action: ActionSpec,
        observation: Observation,
        context: FeasibilityContext,
    ) -> ActionOutcome:
        started = utc_now()
        if (
            catalogue_by_id().get(action.action_id) != action
            or proposal.action_id != action.action_id
            or proposal.kind != action.kind
            or proposal.requested_settings != dict(action.settings)
        ):
            return self._rejected(proposal, started, "proposal does not match catalogue action")
        if proposal.catalogue_version != CATALOGUE_VERSION:
            return self._rejected(proposal, started, "proposal uses an unknown catalogue version")
        age = (started - observation.timestamp).total_seconds()
        if (
            proposal.observation_id != observation.observation_id
            or not -1 <= age <= self.max_age_seconds
            or abs((started - proposal.created_at).total_seconds()) > self.max_age_seconds
        ):
            return self._rejected(proposal, started, "proposal is based on stale evidence")
        reasons = feasibility_reasons(action, observation, context)
        if reasons:
            return self._rejected(proposal, started, "; ".join(reasons))

        if action.kind in {ActionKind.NO_CHANGE, ActionKind.ESCALATE}:
            return self._rejected(proposal, started, action.kind.value)
        if self.last_transition and (started - self.last_transition).total_seconds() < self.cooldown_seconds:
            return self._rejected(proposal, started, "the shared executor is in cooldown")
        try:
            before = self.runtime.snapshot()
        except Exception as exc:
            return self._rejected(proposal, started, f"rollback point failed: {type(exc).__name__}: {exc}")
        applied: dict[str, Any] = {}
        failure_reason = None
        try:
            applied = dict(self.runtime.apply(action))
            result = self.verifier.verify(proposal, applied)
        except Exception as exc:
            failure_reason = f"execution or verification failed: {type(exc).__name__}: {exc}"
            if not applied and not getattr(self.runtime, "mutation_attempted", False):
                return self._rejected(proposal, started, failure_reason)
            result = OracleResult(CorrectnessStatus.INCOMPLETE, 0, 0, 0, 0, 0)
        retained = result.status == CorrectnessStatus.PASS and getattr(self.verifier, "safe", True)
        rollback = RollbackStatus.NOT_REQUIRED
        restored: Mapping[str, Any] = {}
        if not retained:
            try:
                restored = self.runtime.restore(before)
                verify_rollback = getattr(self.verifier, "verify_rollback", None)
                if verify_rollback and not verify_rollback(proposal, restored):
                    raise RuntimeError("restored configuration failed verification")
                rollback = RollbackStatus.APPLIED
            except Exception as exc:
                rollback = RollbackStatus.FAILED
                failure_reason = f"verification failed; rollback failed: {type(exc).__name__}: {exc}"
            else:
                failure_reason = (failure_reason or "verification failed") + "; prior settings restored"
        self.last_transition = utc_now()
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
                **{
                    key: float(value)
                    for key, value in {**applied, **restored}.items()
                    if key in {"transition_seconds", "rollback_seconds"}
                },
            },
            correctness=result.status,
            rollback=rollback,
            retained=retained,
            effective=retained and getattr(self.verifier, "effective", True),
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

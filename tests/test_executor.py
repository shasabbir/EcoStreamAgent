from __future__ import annotations

from ecostream.catalogue import CATALOGUE_VERSION, FeasibilityContext, catalogue_by_id
from ecostream.correctness import OracleResult
from ecostream.executor import FixedVerifier, GuardedExecutor, InMemoryRuntime
from ecostream.models import (
    ActionProposal,
    CorrectnessStatus,
    PredictedEffects,
    RollbackStatus,
    utc_now,
)


def proposal(action_id: str, kind, observation_id: str = "obs-1") -> ActionProposal:
    return ActionProposal(
        proposal_id="p-1",
        action_id=action_id,
        kind=kind,
        requested_settings={"parallelism": 4},
        predicted_effects=PredictedEffects(
            allocated_cpu_core_seconds=100,
            allocated_memory_gb_seconds=100,
            consumed_cpu_seconds=50,
            p99_eligible_latency_ms=100,
            backlog_clearance_seconds=10,
            transition_seconds=5,
            recovery_seconds=5,
            failure_probability=0.01,
        ),
        predicted_operational_cost=1,
        transition_cost=1,
        preconditions=("healthy",),
        evidence_ids=("e-1",),
        catalogue_version=CATALOGUE_VERSION,
        created_at=utc_now(),
        observation_id=observation_id,
    )


def passing() -> OracleResult:
    return OracleResult(CorrectnessStatus.PASS, 10, 10, 0, 0, 0)


def failing() -> OracleResult:
    return OracleResult(CorrectnessStatus.FAIL, 10, 9, 1, 0, 0)


def test_correct_action_is_retained(observation) -> None:
    action = catalogue_by_id()["parallelism-4"]
    runtime = InMemoryRuntime({"parallelism": 2})
    outcome = GuardedExecutor(runtime, FixedVerifier(passing())).execute(
        proposal(action.action_id, action.kind),
        action,
        observation,
        FeasibilityContext(32, 65536),
    )
    assert outcome.retained
    assert outcome.correctness == CorrectnessStatus.PASS
    assert runtime.settings["parallelism"] == 4


def test_incorrect_action_is_rolled_back(observation) -> None:
    action = catalogue_by_id()["parallelism-4"]
    runtime = InMemoryRuntime({"parallelism": 2})
    outcome = GuardedExecutor(runtime, FixedVerifier(failing())).execute(
        proposal(action.action_id, action.kind),
        action,
        observation,
        FeasibilityContext(32, 65536),
    )
    assert outcome.rollback == RollbackStatus.APPLIED
    assert not outcome.retained
    assert runtime.settings["parallelism"] == 2


def test_stale_proposal_is_rejected_before_apply(observation) -> None:
    action = catalogue_by_id()["parallelism-4"]
    runtime = InMemoryRuntime({"parallelism": 2})
    outcome = GuardedExecutor(runtime, FixedVerifier(passing())).execute(
        proposal(action.action_id, action.kind, observation_id="old"),
        action,
        observation,
        FeasibilityContext(32, 65536),
    )
    assert not outcome.effective
    assert "stale evidence" in (outcome.failure_reason or "")
    assert runtime.history == []


def test_unknown_catalogue_version_is_rejected(observation) -> None:
    action = catalogue_by_id()["parallelism-4"]
    runtime = InMemoryRuntime({"parallelism": 2})
    bad = proposal(action.action_id, action.kind).model_copy(update={"catalogue_version": "future"})
    outcome = GuardedExecutor(runtime, FixedVerifier(passing())).execute(
        bad, action, observation, FeasibilityContext(32, 65536)
    )
    assert "unknown catalogue" in (outcome.failure_reason or "")


def test_rollback_failure_is_recorded(observation) -> None:
    action = catalogue_by_id()["parallelism-4"]
    runtime = InMemoryRuntime({"parallelism": 2}, fail_restore=True)
    outcome = GuardedExecutor(runtime, FixedVerifier(failing())).execute(
        proposal(action.action_id, action.kind),
        action,
        observation,
        FeasibilityContext(32, 65536),
    )
    assert outcome.rollback == RollbackStatus.FAILED
    assert "rollback failed" in (outcome.failure_reason or "")


def test_verifier_exception_still_rolls_back_mutated_runtime(observation) -> None:
    class UnavailableVerifier:
        def verify(self, proposal, applied) -> OracleResult:
            raise TimeoutError("missing verifier response")

    action = catalogue_by_id()["parallelism-4"]
    runtime = InMemoryRuntime({"parallelism": 2})
    outcome = GuardedExecutor(runtime, UnavailableVerifier()).execute(
        proposal(action.action_id, action.kind),
        action,
        observation,
        FeasibilityContext(32, 65536),
    )
    assert outcome.rollback == RollbackStatus.APPLIED
    assert outcome.correctness == CorrectnessStatus.INCOMPLETE
    assert runtime.settings == {"parallelism": 2}

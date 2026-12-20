"""Typed, serializable interfaces shared by every policy and execution path."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EvidenceRef(FrozenModel):
    evidence_id: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    uri: str = Field(min_length=1)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class MetricWindow(FrozenModel):
    start: datetime
    end: datetime
    sample_period_seconds: float = Field(gt=0)

    @model_validator(mode="after")
    def ordered(self) -> MetricWindow:
        if self.end <= self.start:
            raise ValueError("metric window end must be after start")
        return self


class TopologySnapshot(FrozenModel):
    job_id: str = Field(min_length=1)
    vertices: tuple[str, ...]
    edges: tuple[tuple[str, str], ...] = ()
    taskmanagers: int = Field(ge=0)


class ResourceProfile(FrozenModel):
    parallelism: dict[str, int]
    taskmanager_cpu_cores: float = Field(gt=0)
    taskmanager_memory_mib: int = Field(gt=0)
    checkpoint_interval_ms: int = Field(gt=0)

    @field_validator("parallelism")
    @classmethod
    def positive_parallelism(cls, value: dict[str, int]) -> dict[str, int]:
        if not value or any(v <= 0 for v in value.values()):
            raise ValueError("every operator parallelism must be positive")
        return value


class Observation(FrozenModel):
    observation_id: str = Field(min_length=1)
    timestamp: datetime
    metric_window: MetricWindow
    topology: TopologySnapshot
    configuration: ResourceProfile
    metrics: dict[str, float]
    evidence: tuple[EvidenceRef, ...] = ()

    @model_validator(mode="after")
    def timestamp_not_before_window(self) -> Observation:
        if self.timestamp < self.metric_window.end:
            raise ValueError("observation timestamp cannot precede the metric window end")
        return self


class ToolStatus(StrEnum):
    OK = "ok"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    FAILED = "failed"
    INVALID = "invalid"


class ToolResult(FrozenModel):
    query_id: str = Field(min_length=1)
    requested_observation: str = Field(min_length=1)
    facts: dict[str, Any]
    started_at: datetime
    finished_at: datetime
    duration_ms: int = Field(ge=0)
    collection_cpu_seconds: float = Field(ge=0)
    collection_memory_mb_seconds: float = Field(ge=0)
    api_tokens: int = Field(default=0, ge=0)
    status: ToolStatus
    evidence: tuple[EvidenceRef, ...] = ()
    error: str | None = None

    @model_validator(mode="after")
    def consistent_duration(self) -> ToolResult:
        if self.finished_at < self.started_at:
            raise ValueError("tool finish precedes start")
        elapsed = int((self.finished_at - self.started_at).total_seconds() * 1000)
        if abs(elapsed - self.duration_ms) > 1000:
            raise ValueError("duration_ms conflicts with timestamps")
        if self.status == ToolStatus.OK and self.error:
            raise ValueError("successful tool result cannot contain an error")
        return self


class BottleneckHypothesis(StrEnum):
    CAPACITY_PRESSURE = "capacity_pressure"
    LOAD_SKEW = "load_skew"
    SINK_THROTTLING = "sink_throttling"
    CHECKPOINT_PRESSURE = "checkpoint_pressure"
    WORKER_DEGRADATION = "worker_degradation"
    TRANSITION_RECOVERY = "transition_recovery"
    UNSUPPORTED_OR_UNKNOWN = "unsupported_or_unknown"


class CandidateExplanation(FrozenModel):
    hypothesis: BottleneckHypothesis
    probability: float = Field(ge=0, le=1)
    supporting_evidence: tuple[str, ...] = ()
    contradicting_evidence: tuple[str, ...] = ()


class Diagnosis(FrozenModel):
    diagnosis_id: str = Field(min_length=1)
    observation_id: str = Field(min_length=1)
    candidates: tuple[CandidateExplanation, ...]
    interpreter: str = Field(min_length=1)
    interpreter_version: str = Field(min_length=1)
    raw_confidence_note: str | None = None

    @model_validator(mode="after")
    def probabilities_form_distribution(self) -> Diagnosis:
        if not self.candidates:
            raise ValueError("diagnosis needs at least one candidate")
        names = [c.hypothesis for c in self.candidates]
        if len(names) != len(set(names)):
            raise ValueError("duplicate hypotheses are not allowed")
        total = sum(c.probability for c in self.candidates)
        if abs(total - 1.0) > 1e-6:
            raise ValueError("candidate probabilities must sum to one")
        return self


class ActionKind(StrEnum):
    SET_PARALLELISM = "set_parallelism"
    SET_TASKMANAGER_PROFILE = "set_taskmanager_profile"
    SET_CHECKPOINT_INTERVAL = "set_checkpoint_interval"
    NO_CHANGE = "no_change"
    ESCALATE = "escalate"


class PredictedEffects(FrozenModel):
    allocated_cpu_core_seconds: float = Field(ge=0)
    allocated_memory_gb_seconds: float = Field(ge=0)
    consumed_cpu_seconds: float = Field(ge=0)
    p99_eligible_latency_ms: float = Field(ge=0)
    backlog_clearance_seconds: float = Field(ge=0)
    transition_seconds: float = Field(ge=0)
    recovery_seconds: float = Field(ge=0)
    failure_probability: float = Field(ge=0, le=1)


class ActionProposal(FrozenModel):
    proposal_id: str = Field(min_length=1)
    action_id: str = Field(min_length=1)
    kind: ActionKind
    requested_settings: dict[str, Any]
    predicted_effects: PredictedEffects
    predicted_operational_cost: float
    transition_cost: float = Field(ge=0)
    preconditions: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    catalogue_version: str = Field(min_length=1)
    created_at: datetime
    observation_id: str = Field(min_length=1)


class CorrectnessStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    INCOMPLETE = "incomplete"
    NOT_CHECKED = "not_checked"


class RollbackStatus(StrEnum):
    NOT_REQUIRED = "not_required"
    PREPARED = "prepared"
    APPLIED = "applied"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class ActionOutcome(FrozenModel):
    proposal_id: str
    requested_settings: dict[str, Any]
    applied_settings: dict[str, Any]
    started_at: datetime
    finished_at: datetime
    measurements: dict[str, float]
    correctness: CorrectnessStatus
    rollback: RollbackStatus
    retained: bool
    effective: bool
    failure_reason: str | None = None
    evidence: tuple[EvidenceRef, ...] = ()

    @model_validator(mode="after")
    def outcome_consistency(self) -> ActionOutcome:
        if self.finished_at < self.started_at:
            raise ValueError("outcome finish precedes start")
        if self.retained and self.correctness != CorrectnessStatus.PASS:
            raise ValueError("an action cannot be retained without checked correctness")
        if self.retained and self.rollback == RollbackStatus.APPLIED:
            raise ValueError("a rolled-back action cannot be retained")
        return self


class RunStatus(StrEnum):
    PLANNED = "planned"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"
    INCOMPLETE = "incomplete"


class RunManifest(FrozenModel):
    schema_version: str = "1.0.0"
    run_id: str = Field(min_length=1)
    source_hash: str = Field(pattern=r"^[0-9a-f]{40,64}$")
    config_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    container_digests: dict[str, str]
    workload: str
    workload_seed: int
    scenario: str
    policy: str
    policy_version: str
    ablation: str | None = None
    split: str | None = None
    model_provider: str
    model_version: str
    prompt_hashes: dict[str, str]
    hardware_manifest: str
    action_catalogue_version: str
    calibration_snapshot: str
    evidence_locations: tuple[str, ...]
    raw_output_location: str
    started_at: datetime
    finished_at: datetime | None = None
    status: RunStatus = RunStatus.PLANNED
    deviation_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def completion_fields(self) -> RunManifest:
        terminal = {RunStatus.COMPLETE, RunStatus.FAILED, RunStatus.INCOMPLETE}
        if self.status in terminal and not self.finished_at:
            raise ValueError("terminal run status requires finished_at")
        if self.finished_at and self.finished_at < self.started_at:
            raise ValueError("run finish precedes start")
        return self


def utc_now() -> datetime:
    return datetime.now(UTC)

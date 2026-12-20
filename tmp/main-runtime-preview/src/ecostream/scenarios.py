"""Scenario schedules kept separate from controller-visible evidence."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ScenarioKind(StrEnum):
    NOMINAL = "nominal"
    TRAFFIC_BURST = "traffic_burst"
    LOAD_SKEW = "load_skew"
    SINK_THROTTLING = "sink_throttling"
    CHECKPOINT_PRESSURE = "checkpoint_pressure"
    WORKER_DEGRADATION = "worker_degradation"
    BURST_WITH_SINK_THROTTLING = "burst_with_sink_throttling"


@dataclass(frozen=True)
class EpisodeSpec:
    episode_id: str
    workload: str
    seed: int
    duration_seconds: int
    warmup_seconds: int
    slo_p99_ms: float


@dataclass(frozen=True)
class InjectionSchedule:
    """Runner-private schedule; never supplied to a policy or observation adapter."""

    scenario: ScenarioKind
    starts_at_second: int
    ends_at_second: int
    parameters: dict[str, float | int | str]

    def validate_for(self, episode: EpisodeSpec) -> None:
        if self.starts_at_second < episode.warmup_seconds:
            raise ValueError("incident starts before the warm-up boundary")
        if self.ends_at_second <= self.starts_at_second:
            raise ValueError("incident end must follow its start")
        if self.ends_at_second > episode.duration_seconds:
            raise ValueError("incident extends beyond the episode")


@dataclass(frozen=True)
class EpisodeAssignment:
    episode: EpisodeSpec
    policy: str
    randomized_order: int


def paired_assignments(
    workloads: tuple[str, ...],
    seeds: tuple[int, ...],
    policies: tuple[str, ...],
) -> tuple[EpisodeAssignment, ...]:
    """Create complete matched blocks; order is deterministic from each seed."""

    assignments: list[EpisodeAssignment] = []
    for workload in workloads:
        for seed in seeds:
            ranked = sorted(policies, key=lambda policy: (hash_order(seed, policy), policy))
            for order, policy in enumerate(ranked):
                episode = EpisodeSpec(
                    episode_id=f"{workload}-s{seed}-{policy}",
                    workload=workload,
                    seed=seed,
                    duration_seconds=900,
                    warmup_seconds=120,
                    slo_p99_ms=1000,
                )
                assignments.append(EpisodeAssignment(episode, policy, order))
    return tuple(assignments)


def hash_order(seed: int, policy: str) -> str:
    import hashlib

    return hashlib.sha256(f"{seed}:{policy}".encode()).hexdigest()

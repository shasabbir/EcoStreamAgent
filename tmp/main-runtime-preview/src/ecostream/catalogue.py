"""Frozen action catalogue and policy-independent feasibility checks."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .models import ActionKind, Observation

CATALOGUE_VERSION = "0.1.0"


@dataclass(frozen=True)
class ActionSpec:
    action_id: str
    kind: ActionKind
    settings: Mapping[str, Any]
    needs_savepoint: bool
    max_transition_seconds: float


@dataclass(frozen=True)
class FeasibilityContext:
    host_cpu_cores: float
    host_memory_mib: int
    reserved_cpu_cores: float = 4.0
    reserved_memory_mib: int = 8192
    savepoint_available: bool = True
    job_healthy: bool = True
    active_transition: bool = False
    slots_per_worker: int | None = None
    source_parallelism: int = 1
    job_parallelism: int | None = None


DEFAULT_CATALOGUE: tuple[ActionSpec, ...] = (
    ActionSpec("parallelism-2", ActionKind.SET_PARALLELISM, {"parallelism": 2}, True, 180.0),
    ActionSpec("parallelism-4", ActionKind.SET_PARALLELISM, {"parallelism": 4}, True, 180.0),
    ActionSpec("parallelism-8", ActionKind.SET_PARALLELISM, {"parallelism": 8}, True, 240.0),
    ActionSpec(
        "tm-balanced",
        ActionKind.SET_TASKMANAGER_PROFILE,
        {"taskmanagers": 2, "cpu_cores_each": 4.0, "memory_mib_each": 4096},
        True,
        240.0,
    ),
    ActionSpec(
        "tm-wide",
        ActionKind.SET_TASKMANAGER_PROFILE,
        {"taskmanagers": 3, "cpu_cores_each": 6.0, "memory_mib_each": 6144},
        True,
        300.0,
    ),
    ActionSpec("checkpoint-30s", ActionKind.SET_CHECKPOINT_INTERVAL, {"interval_ms": 30000}, False, 60.0),
    ActionSpec("checkpoint-60s", ActionKind.SET_CHECKPOINT_INTERVAL, {"interval_ms": 60000}, False, 60.0),
    ActionSpec("no-change", ActionKind.NO_CHANGE, {}, False, 0.0),
    ActionSpec("escalate", ActionKind.ESCALATE, {}, False, 0.0),
)


def catalogue_by_id(catalogue: tuple[ActionSpec, ...] = DEFAULT_CATALOGUE) -> dict[str, ActionSpec]:
    return {item.action_id: item for item in catalogue}


def feasibility_reasons(
    action: ActionSpec,
    observation: Observation,
    context: FeasibilityContext,
) -> tuple[str, ...]:
    reasons: list[str] = []
    if context.active_transition and action.kind not in {ActionKind.NO_CHANGE, ActionKind.ESCALATE}:
        reasons.append("another transition is active")
    if not context.job_healthy and action.kind not in {ActionKind.NO_CHANGE, ActionKind.ESCALATE}:
        reasons.append("job is not healthy enough to reconfigure")
    if action.needs_savepoint and not context.savepoint_available:
        reasons.append("a restorable savepoint is unavailable")

    if action.kind == ActionKind.SET_PARALLELISM:
        target = int(action.settings["parallelism"])
        if target > 32:
            reasons.append("parallelism exceeds the frozen single-host bound")
        if (
            context.job_parallelism == target
            if context.job_parallelism is not None
            else all(value == target for value in observation.configuration.parallelism.values())
        ):
            reasons.append("target parallelism already active")
        if context.slots_per_worker:
            demand = max(target, context.source_parallelism)
            workers = (demand + context.slots_per_worker - 1) // context.slots_per_worker
            if workers * observation.configuration.taskmanager_cpu_cores > (
                context.host_cpu_cores - context.reserved_cpu_cores
            ) or workers * observation.configuration.taskmanager_memory_mib > (
                context.host_memory_mib - context.reserved_memory_mib
            ):
                reasons.append("parallelism would exceed host-safe worker capacity")

    if action.kind == ActionKind.SET_TASKMANAGER_PROFILE:
        count = int(action.settings["taskmanagers"])
        cpu = count * float(action.settings["cpu_cores_each"])
        memory = count * int(action.settings["memory_mib_each"])
        if cpu > context.host_cpu_cores - context.reserved_cpu_cores:
            reasons.append("requested CPU exceeds host-safe capacity")
        if memory > context.host_memory_mib - context.reserved_memory_mib:
            reasons.append("requested memory exceeds host-safe capacity")
        if context.slots_per_worker:
            parallelism = max(context.source_parallelism, *observation.configuration.parallelism.values())
            slots = (parallelism + count - 1) // count
            if (parallelism + slots - 1) // slots != count:
                reasons.append("requested worker count cannot be realized at active parallelism")
        if (
            observation.topology.taskmanagers,
            observation.configuration.taskmanager_cpu_cores,
            observation.configuration.taskmanager_memory_mib,
        ) == (count, float(action.settings["cpu_cores_each"]), int(action.settings["memory_mib_each"])):
            reasons.append("target worker profile already active")

    if action.kind == ActionKind.SET_CHECKPOINT_INTERVAL:
        interval = int(action.settings["interval_ms"])
        if interval > 60000:
            reasons.append("checkpoint interval exceeds the frozen recovery bound")
        if interval == observation.configuration.checkpoint_interval_ms:
            reasons.append("target checkpoint interval already active")
    return tuple(reasons)


def feasible_actions(
    observation: Observation,
    context: FeasibilityContext,
    catalogue: tuple[ActionSpec, ...] = DEFAULT_CATALOGUE,
) -> tuple[ActionSpec, ...]:
    return tuple(action for action in catalogue if not feasibility_reasons(action, observation, context))

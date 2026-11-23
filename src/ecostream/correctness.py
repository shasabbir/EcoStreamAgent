"""Correctness oracles and explicit measurement boundaries."""

from __future__ import annotations

from collections import Counter
from collections.abc import Hashable, Iterable
from dataclasses import dataclass

from .models import CorrectnessStatus


@dataclass(frozen=True)
class OracleResult:
    status: CorrectnessStatus
    expected_count: int
    actual_count: int
    missing: int
    unexpected: int
    duplicate_excess: int
    note: str = ""


def multiset_oracle(expected: Iterable[Hashable], actual: Iterable[Hashable]) -> OracleResult:
    expected_counts = Counter(expected)
    actual_counts = Counter(actual)
    missing = sum((expected_counts - actual_counts).values())
    unexpected = sum((actual_counts - expected_counts).values())
    duplicate_excess = sum(
        max(0, count - expected_counts.get(item, 0)) for item, count in actual_counts.items()
    )
    status = CorrectnessStatus.PASS if missing == 0 and unexpected == 0 else CorrectnessStatus.FAIL
    return OracleResult(
        status=status,
        expected_count=sum(expected_counts.values()),
        actual_count=sum(actual_counts.values()),
        missing=missing,
        unexpected=unexpected,
        duplicate_excess=duplicate_excess,
    )


@dataclass(frozen=True)
class ResourceSample:
    duration_seconds: float
    allocated_cpu_cores: float
    allocated_memory_gib: float
    consumed_cpu_seconds: float


@dataclass(frozen=True)
class ResourceAccounting:
    allocated_cpu_core_seconds: float
    allocated_memory_gib_seconds: float
    consumed_cpu_seconds: float


def account_resources(samples: Iterable[ResourceSample]) -> ResourceAccounting:
    cpu_alloc = 0.0
    memory_alloc = 0.0
    cpu_used = 0.0
    for sample in samples:
        if min(
            sample.duration_seconds,
            sample.allocated_cpu_cores,
            sample.allocated_memory_gib,
            sample.consumed_cpu_seconds,
        ) < 0:
            raise ValueError("resource samples cannot contain negative values")
        cpu_alloc += sample.duration_seconds * sample.allocated_cpu_cores
        memory_alloc += sample.duration_seconds * sample.allocated_memory_gib
        cpu_used += sample.consumed_cpu_seconds
    return ResourceAccounting(cpu_alloc, memory_alloc, cpu_used)

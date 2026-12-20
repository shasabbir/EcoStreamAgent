"""Bounded diagnostic tool registry with typed, cost-accounted results."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from subprocess import TimeoutExpired
from typing import Any

from requests.exceptions import Timeout as RequestTimeout

from .models import BottleneckHypothesis, Observation, ToolResult, ToolStatus, utc_now

Collector = Callable[[Observation], Mapping[str, Any]]


@dataclass(frozen=True)
class ToolSpec:
    query_id: str
    supported_hypotheses: tuple[BottleneckHypothesis, ...]
    timeout_seconds: float
    max_freshness_seconds: float
    collection_cost: float
    collector: Collector


class DiagnosticRegistry:
    def __init__(self, tools: tuple[ToolSpec, ...] = ()) -> None:
        self._tools = {tool.query_id: tool for tool in tools}
        if len(self._tools) != len(tools):
            raise ValueError("diagnostic tool identifiers must be unique")

    def supported(self, query_id: str) -> bool:
        return query_id in self._tools

    def collect(self, query_id: str, observation: Observation) -> ToolResult:
        started = utc_now()
        cpu_start = time.thread_time()
        spec = self._tools.get(query_id)
        if spec is None:
            return ToolResult(
                query_id=query_id,
                requested_observation=observation.observation_id,
                facts={},
                started_at=started,
                finished_at=started,
                duration_ms=0,
                collection_cpu_seconds=0,
                collection_memory_mb_seconds=0,
                status=ToolStatus.UNAVAILABLE,
                error="query is not registered",
            )
        age = (started - observation.timestamp).total_seconds()
        if age > spec.max_freshness_seconds:
            return ToolResult(
                query_id=query_id,
                requested_observation=observation.observation_id,
                facts={},
                started_at=started,
                finished_at=started,
                duration_ms=0,
                collection_cpu_seconds=0,
                collection_memory_mb_seconds=0,
                status=ToolStatus.INVALID,
                error=f"observation is stale by {age:.3f} seconds",
            )
        try:
            facts = dict(spec.collector(observation))
            finished = utc_now()
            duration = max(0, round((finished - started) / timedelta(milliseconds=1)))
            if duration > spec.timeout_seconds * 1000:
                raise TimeoutError("collector exceeded its diagnostic budget")
            return ToolResult(
                query_id=query_id,
                requested_observation=observation.observation_id,
                facts=facts,
                started_at=started,
                finished_at=finished,
                duration_ms=duration,
                collection_cpu_seconds=time.thread_time() - cpu_start,
                collection_memory_mb_seconds=0,
                status=ToolStatus.OK,
            )
        except (TimeoutError, TimeoutExpired, RequestTimeout) as exc:
            status = ToolStatus.TIMEOUT
            error = str(exc) or "collector timed out"
        except Exception as exc:  # adapters are a fault boundary
            status = ToolStatus.FAILED
            error = f"{type(exc).__name__}: {exc}"
        finished = utc_now()
        duration = max(0, round((finished - started) / timedelta(milliseconds=1)))
        return ToolResult(
            query_id=query_id,
            requested_observation=observation.observation_id,
            facts={},
            started_at=started,
            finished_at=finished,
            duration_ms=duration,
            collection_cpu_seconds=time.thread_time() - cpu_start,
            collection_memory_mb_seconds=0,
            status=status,
            error=error,
        )

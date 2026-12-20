"""Collect operational samples and project an allowlisted observation."""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from statistics import mean
from subprocess import TimeoutExpired
from typing import Any

from .kubernetes import NAMESPACE, FlinkEpisode
from .models import EvidenceRef, MetricWindow, Observation, ResourceProfile, TopologySnapshot
from .provenance import sha256_json

METRICS = {
    "busyTimeMsPerSecond",
    "backPressuredTimeMsPerSecond",
    "idleTimeMsPerSecond",
    "numRecordsInPerSecond",
    "numRecordsOutPerSecond",
    "currentInputWatermark",
    "recordsLagMax",
    "pendingRecords",
}
CHEAP = {
    "busy_ms_per_second",
    "backpressure_ms_per_second",
    "idle_ms_per_second",
    "input_rate",
    "output_rate",
    "offered_rate",
    "watermark_ms",
    "restart_count",
    "backlog",
    "allocated_cpu",
    "allocated_memory_gib",
    "consumed_cpu",
    "checkpoint_duration_ms",
    "kafka_pending_records",
    "checkpoint_age_seconds",
    "checkpoint_state_bytes",
    "failed_checkpoints",
}


def quantity(value: str | int | float) -> float:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([a-zA-Z]*)", str(value))
    if not match:
        raise ValueError(f"unsupported resource quantity {value}")
    magnitude, suffix = match.groups()
    factor = {
        "": 1,
        "n": 1e-9,
        "u": 1e-6,
        "m": 1e-3,
        "k": 1000,
        "M": 10**6,
        "G": 10**9,
        "Ki": 2**10,
        "Mi": 2**20,
        "Gi": 2**30,
    }
    return float(magnitude) * factor[suffix]


def _resource_snapshot(episode: FlinkEpisode) -> dict[str, dict[str, float | None]]:
    usage = {}
    try:
        raw = episode.kube.raw(f"/apis/metrics.k8s.io/v1beta1/namespaces/{NAMESPACE}/pods", timeout=4)
        for pod in json.loads(raw)["items"]:
            timestamp = datetime.fromisoformat(pod["timestamp"])
            if (datetime.now(UTC) - timestamp).total_seconds() > 35:
                continue
            for container in pod["containers"]:
                usage[pod["metadata"]["name"], container["name"]] = container["usage"]
    except (RuntimeError, TimeoutError, TimeoutExpired):
        pass
    resources = {}
    for pod in episode.kube.get("pods", timeout=4)["items"]:
        labels = pod["metadata"].get("labels", {})
        name = pod["metadata"]["name"]
        if pod["status"].get("phase") not in {"Running", "Pending"} or not pod["spec"].get("nodeName"):
            continue
        if name == episode.producer:
            component = "source"
        elif labels.get("app") == episode.name:
            component = labels["component"]
        elif labels.get("app") in {"kafka", "prometheus"}:
            component = labels["app"]
        elif labels.get("app.kubernetes.io/name") == "flink-kubernetes-operator":
            component = "operator"
        else:
            continue
        for container in pod["spec"]["containers"]:
            metrics = usage.get((name, container["name"]))
            spec = container.get("resources", {})
            requests, limits = spec.get("requests", {}), spec.get("limits", {})
            resources[f"{component}/{name}/{container['name']}"] = {
                "requested_cpu": quantity(requests.get("cpu", 0)),
                "requested_memory_gib": quantity(requests.get("memory", 0)) / 2**30,
                "limited_cpu": quantity(limits["cpu"]) if "cpu" in limits else None,
                "limited_memory_gib": quantity(limits["memory"]) / 2**30 if "memory" in limits else None,
                "consumed_cpu": quantity(metrics["cpu"]) if metrics else None,
                "used_memory_gib": quantity(metrics["memory"]) / 2**30 if metrics else None,
            }
    return resources


def capture(episode: FlinkEpisode, offered_rate: float = 0) -> dict[str, Any]:
    resource = episode.deployment()
    status = resource.get("status", {})
    job_status = status.get("jobStatus", {})
    job_id = job_status.get("jobId")
    config = resource["spec"]
    safe_config = {
        "parallelism": config["job"]["parallelism"],
        "taskmanager_cpu_cores": config["taskManager"]["resource"]["cpu"],
        "taskmanager_memory_mib": _flink_memory(config["taskManager"]["resource"]["memory"]),
        "checkpoint_interval_ms": _duration_ms(
            config["flinkConfiguration"]["execution.checkpointing.interval"]
        ),
        "slots_per_worker": int(config["flinkConfiguration"]["taskmanager.numberOfTaskSlots"]),
    }
    containers = _resource_snapshot(episode)
    diagnostics: dict[str, float] = {}
    metrics: dict[str, float] = {"offered_rate": offered_rate}
    groups: dict[str, list[tuple[dict[str, str], float]]] = defaultdict(list)
    expression = "|".join(sorted(METRICS))
    errors = []
    raw_series, details, checkpoints = [], {}, {}
    try:
        raw_series = episode.metrics(f'{{app="{episode.name}",__name__=~"flink_.*_({expression})"}}')
        for row in raw_series:
            labels, value = row["metric"], float(row["value"][1])
            if math.isfinite(value):
                groups[labels["__name__"].rsplit("_", 1)[-1]].append((labels, value))
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        errors.append(f"prometheus: {type(exc).__name__}")
    if job_id:
        try:
            details = episode.rest(f"jobs/{job_id}")
            checkpoints = episode.rest(f"jobs/{job_id}/checkpoints")
        except (RuntimeError, ValueError, TimeoutExpired) as exc:
            errors.append(f"flink_rest: {type(exc).__name__}")
    values = lambda key: [value for _, value in groups[key]]  # noqa: E731
    for source, target in (
        ("busyTimeMsPerSecond", "busy_ms_per_second"),
        ("backPressuredTimeMsPerSecond", "backpressure_ms_per_second"),
        ("idleTimeMsPerSecond", "idle_ms_per_second"),
        ("recordsLagMax", "backlog"),
    ):
        if values(source):
            metrics[target] = max(values(source))
    if values("pendingRecords"):
        metrics["kafka_pending_records"] = sum(values("pendingRecords"))
    watermarks = [value for value in values("currentInputWatermark") if value > 0]
    if watermarks:
        metrics["watermark_ms"] = min(watermarks)
    sink_watermarks = [
        value
        for labels, value in groups["currentInputWatermark"]
        if "episode_audit" in labels.get("task_name", "").lower()
    ]
    for source, target, token in (
        ("numRecordsOutPerSecond", "input_rate", "kafka_episode"),
        ("numRecordsInPerSecond", "output_rate", "episode_audit"),
    ):
        rates = [value for labels, value in groups[source] if token in labels.get("task_name", "").lower()]
        if rates:
            metrics[target] = sum(rates)
    for target, key in (
        ("allocated_cpu", "requested_cpu"),
        ("allocated_memory_gib", "requested_memory_gib"),
        ("consumed_cpu", "consumed_cpu"),
    ):
        vals = [item[key] for item in containers.values()]
        if vals and all(val is not None for val in vals):
            metrics[target] = sum(vals)
    busy = values("busyTimeMsPerSecond")
    if len(busy) >= 2:
        diagnostics["operator_skew"] = max(busy) - min(busy)
    worker_rates = [
        item["consumed_cpu"]
        for component, item in containers.items()
        if component.startswith("taskmanager/") and item["consumed_cpu"] is not None
    ]
    if len(worker_rates) >= 2:
        diagnostics["worker_skew"] = max(worker_rates) - min(worker_rates)
    sink = [
        value
        for labels, value in groups["busyTimeMsPerSecond"]
        if "audit" in labels.get("task_name", "").lower()
    ]
    if sink:
        diagnostics["sink_busy_ms_per_second"] = max(sink)
    latest = checkpoints.get("latest", {}).get("completed")
    if latest:
        metrics["checkpoint_duration_ms"] = diagnostics["checkpoint_duration_ms"] = latest[
            "end_to_end_duration"
        ]
        if "state_size" in latest:
            metrics["checkpoint_state_bytes"] = latest["state_size"]
        if "latest_ack_timestamp" in latest:
            metrics["checkpoint_age_seconds"] = max(
                0, datetime.now(UTC).timestamp() - latest["latest_ack_timestamp"] / 1000
            )
    if "failed" in checkpoints.get("counts", {}):
        metrics["failed_checkpoints"] = checkpoints["counts"]["failed"]
    if raw_series and any("task_attempt_num" in element["metric"] for element in raw_series):
        restart_count = max(int(element["metric"].get("task_attempt_num", "0")) for element in raw_series)
        metrics["restart_count"] = diagnostics["restart_count"] = restart_count
    return {
        "captured_at": datetime.now(UTC).isoformat(),
        "state": job_status.get("state"),
        "lifecycle": status.get("lifecycleState"),
        "job_id": job_id,
        "configuration": safe_config,
        "containers": containers,
        "reported_workers": status.get("taskManager", {}).get("replicas"),
        "jobmanager_status": status.get("jobManagerDeploymentStatus"),
        "vertices": [v["id"] for v in details.get("vertices", [])],
        "metrics": metrics,
        "diagnostics": diagnostics,
        "errors": errors,
        "flink_details": details,
        "checkpoints": checkpoints,
        "prometheus_series": raw_series,
        "sink_watermark_ms": min(sink_watermarks, default=None),
    }


def _flink_memory(value: str) -> int:
    if value.endswith("m"):
        return int(value[:-1])
    raise ValueError("TaskManager memory must be declared as MiB in the deployment")


def _duration_ms(value: str) -> int:
    amount, unit = value.split()
    return int(amount) * {"s": 1000, "ms": 1}[unit]


def collect_diagnostic(episode: FlinkEpisode, tool: str, job_id: str) -> float | None:
    if tool == "checkpoint-history":
        latest = episode.rest(f"jobs/{job_id}/checkpoints").get("latest", {}).get("completed")
        return latest["end_to_end_duration"] if latest else None
    if tool == "runtime-log-summary":
        logs = episode.kube.run("logs", f"deployment/{episode.name}", "--tail=80", timeout=8)
        return float(sum("switched from state RUNNING to FAIL" in line for line in logs.splitlines()))
    if tool == "worker-health":
        rows = [
            value["consumed_cpu"]
            for key, value in _resource_snapshot(episode).items()
            if key.startswith("taskmanager/") and value["consumed_cpu"] is not None
        ]
        return max(rows) - min(rows) if len(rows) >= 2 else None
    series = episode.metrics(f'{{app="{episode.name}",__name__=~"flink_.*_busyTimeMsPerSecond"}}')
    group: dict[str, list[float]] = defaultdict(list)
    for row in series:
        name = row["metric"].get("task_name", "")
        value = float(row["value"][1])
        if math.isfinite(value):
            group[name].append(value)
    if tool == "operator-skew":
        values = [max(rows) - min(rows) for rows in group.values() if len(rows) >= 2]
    elif tool == "sink-responsiveness":
        values = [max(rows) for name, rows in group.items() if "audit" in name.lower()]
    else:
        raise ValueError("unsupported diagnostic")
    return max(values, default=None)


def bounded_observation(samples: list[dict[str, Any]], observation_id: str) -> Observation:
    latest = samples[-1]
    timestamp = datetime.fromisoformat(latest["captured_at"])
    window_start = timestamp - timedelta(seconds=60)
    window = [row for row in samples if datetime.fromisoformat(row["captured_at"]) >= window_start]
    configuration = latest["configuration"]
    if not latest["job_id"] or not latest["vertices"]:
        raise ValueError("a complete live job topology is required")
    metrics = {
        name: mean(row["metrics"][name] for row in window if name in row["metrics"])
        for name in sorted(CHEAP)
        if any(name in row["metrics"] for row in window)
    }
    # Transition predictions use the decision-time backlog and the latest completed checkpoint.
    # A trailing average can mix pre-restart checkpoints with a new job generation.
    for name in ("backlog", "checkpoint_state_bytes", "checkpoint_age_seconds"):
        metrics.pop(name, None)
        value = latest["metrics"].get(name)
        if value is not None and math.isfinite(value) and value >= 0:
            metrics[name] = value
    workers = len({name.split("/")[1] for name in latest["containers"] if name.startswith("taskmanager/")})
    return Observation(
        observation_id=observation_id,
        timestamp=timestamp,
        metric_window=MetricWindow(start=window_start, end=timestamp, sample_period_seconds=5),
        topology=TopologySnapshot(
            job_id=latest["job_id"], vertices=tuple(latest["vertices"]), taskmanagers=workers
        ),
        configuration=ResourceProfile(
            parallelism={vertex: configuration["parallelism"] for vertex in latest["vertices"]},
            **{
                name: configuration[name]
                for name in ("taskmanager_cpu_cores", "taskmanager_memory_mib", "checkpoint_interval_ms")
            },
        ),
        metrics=metrics,
        evidence=(
            EvidenceRef(
                evidence_id=observation_id,
                kind="metrics",
                uri=observation_id,
                sha256=sha256_json(
                    {
                        "metrics": metrics,
                        "window": window_start.isoformat(),
                        "observed_at": latest["captured_at"],
                    }
                ),
            ),
        ),
    )


def integrate(samples: list[dict[str, Any]], start: datetime, end: datetime) -> dict[str, Any]:
    """Left-hold resource integration across recorded allocation and usage boundaries."""
    accounting: dict[str, dict[str, float | None]] = {}
    max_gap = 0.0
    gaps = []
    if not samples or datetime.fromisoformat(samples[0]["captured_at"]) > start:
        gaps.append({"at": start.isoformat(), "missing": ["opening allocation"]})
    for i, row in enumerate(samples):
        at = datetime.fromisoformat(row["captured_at"])
        after = datetime.fromisoformat(samples[i + 1]["captured_at"]) if i + 1 < len(samples) else end
        duration = (min(after, end) - max(at, start)).total_seconds()
        if duration <= 0:
            continue
        max_gap = max(duration, max_gap)
        pods: dict[str, set[str]] = defaultdict(set)
        for identifier in row["containers"]:
            component, pod, _ = identifier.split("/", 2)
            pods[component].add(pod)
        missing = [name for name in ("source", "kafka", "prometheus", "operator") if not pods[name]]
        if (row.get("jobmanager_status") == "READY" or row.get("state") == "RUNNING") and not pods[
            "jobmanager"
        ]:
            missing.append("jobmanager")
        expected = row.get("reported_workers")
        if expected is None or len(pods["taskmanager"]) < expected:
            missing.append("taskmanager replica coverage")
        if row.get("state") == "RUNNING" and not pods["taskmanager"]:
            missing.append("running workers")
        if missing:
            gaps.append({"at": at.isoformat(), "missing": missing})
        for identifier, resource in row["containers"].items():
            component = identifier.split("/")[0]
            totals = accounting.setdefault(component, {})
            totals["container_seconds"] = totals.get("container_seconds", 0.0) + duration
            if resource.get("consumed_cpu") is not None:
                totals["cpu_observed_container_seconds"] = (
                    totals.get("cpu_observed_container_seconds", 0.0) + duration
                )
                totals["observed_cpu_core_seconds"] = totals.get("observed_cpu_core_seconds", 0.0) + (
                    resource["consumed_cpu"] * duration
                )
            for key, value in resource.items():
                before = totals.get(key, 0.0)
                totals[key] = before + value * duration if before is not None and value is not None else None
    return {"components": accounting, "max_sample_gap_seconds": max_gap, "coverage_gaps": gaps}

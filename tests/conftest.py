from __future__ import annotations

from datetime import timedelta

import pytest

from ecostream.models import MetricWindow, Observation, ResourceProfile, TopologySnapshot, utc_now


@pytest.fixture
def observation() -> Observation:
    now = utc_now()
    return Observation(
        observation_id="obs-1",
        timestamp=now,
        metric_window=MetricWindow(
            start=now - timedelta(seconds=60), end=now, sample_period_seconds=5
        ),
        topology=TopologySnapshot(
            job_id="job-1",
            vertices=("source", "map", "sink"),
            edges=(("source", "map"), ("map", "sink")),
            taskmanagers=2,
        ),
        configuration=ResourceProfile(
            parallelism={"source": 2, "map": 2, "sink": 2},
            taskmanager_cpu_cores=4,
            taskmanager_memory_mib=4096,
            checkpoint_interval_ms=30000,
        ),
        metrics={"input_rate": 1000.0, "output_rate": 800.0},
    )

from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError

from ecostream.catalogue import DEFAULT_CATALOGUE, FeasibilityContext, catalogue_by_id, feasibility_reasons
from ecostream.models import Diagnosis, MetricWindow, ResourceProfile, utc_now


def test_metric_window_must_be_ordered() -> None:
    now = utc_now()
    with pytest.raises(ValidationError):
        MetricWindow(start=now, end=now - timedelta(seconds=1), sample_period_seconds=5)


def test_resource_profile_rejects_nonpositive_parallelism() -> None:
    with pytest.raises(ValidationError):
        ResourceProfile(
            parallelism={"map": 0},
            taskmanager_cpu_cores=2,
            taskmanager_memory_mib=2048,
            checkpoint_interval_ms=30000,
        )


def test_diagnosis_needs_distribution() -> None:
    with pytest.raises(ValidationError):
        Diagnosis(
            diagnosis_id="d",
            observation_id="o",
            candidates=(),
            interpreter="deterministic",
            interpreter_version="1",
        )


def test_host_memory_bound_is_policy_independent(observation) -> None:
    action = catalogue_by_id()["tm-wide"]
    context = FeasibilityContext(host_cpu_cores=32, host_memory_mib=20000, reserved_memory_mib=4096)
    assert "requested memory exceeds host-safe capacity" in feasibility_reasons(action, observation, context)


def test_catalogue_ids_are_unique() -> None:
    assert len(catalogue_by_id()) == len(DEFAULT_CATALOGUE)

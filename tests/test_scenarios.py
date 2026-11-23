from __future__ import annotations

from dataclasses import asdict

import pytest

from ecostream.scenarios import EpisodeSpec, InjectionSchedule, ScenarioKind, paired_assignments


def test_paired_assignment_has_every_policy_per_seed() -> None:
    values = paired_assignments(("q1",), (1, 2, 3), ("a", "b", "c"))
    assert len(values) == 9
    for seed in (1, 2, 3):
        assert {item.policy for item in values if item.episode.seed == seed} == {"a", "b", "c"}


def test_episode_ids_are_isolated() -> None:
    values = paired_assignments(("q1",), (1, 2), ("a", "b"))
    assert len({item.episode.episode_id for item in values}) == len(values)


def test_injector_schedule_is_not_part_of_episode_or_assignment() -> None:
    assignment = paired_assignments(("q1",), (1,), ("ecostream",))[0]
    serialized = asdict(assignment)
    assert "scenario" not in serialized
    assert "starts_at_second" not in serialized
    assert "parameters" not in serialized


def test_invalid_injection_window_is_rejected() -> None:
    episode = EpisodeSpec("e", "q", 1, 100, 20, 1000)
    schedule = InjectionSchedule(ScenarioKind.LOAD_SKEW, 10, 50, {"hot_key_fraction": 0.8})
    with pytest.raises(ValueError, match="warm-up"):
        schedule.validate_for(episode)

from collections import Counter

from ecostream.episode import EpisodeConfig
from ecostream.workload import expected_outputs, generate_trace


def test_progress_marker_alignment_keeps_data_trace_and_join_oracle():
    args = ("join", 610001, 0, 30, 24, 4, 128)
    old = list(generate_trace(*args))
    aligned = list(generate_trace(*args, aligned_progress_markers=True))

    assert [r for r in aligned if r.kind != "watermark"] == [r for r in old if r.kind != "watermark"]
    assert list(expected_outputs("join", aligned)) == list(expected_outputs("join", old))
    assert [r.event_ms for r in aligned] == sorted(r.event_ms for r in aligned)
    assert len(aligned) == len(old)
    assert Counter(r.partition for r in aligned if r.kind == "watermark" and r.event_ms == 11_000) == {
        0: 1,
        1: 1,
        2: 1,
        3: 1,
    }


def test_legacy_plan_payload_does_not_add_new_progress_marker_mode():
    assert "aligned_progress_markers" not in EpisodeConfig().saved_config()
    assert EpisodeConfig(aligned_progress_markers=True).saved_config()["aligned_progress_markers"] is True

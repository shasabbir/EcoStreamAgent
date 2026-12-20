"""Seeded episode traces and an independent keyed/windowed reference implementation."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import ceil
from random import Random

from .correctness import OracleResult, multiset_oracle

WINDOW_MS = {"join": 10_000, "aggregation": 10_000, "stateful-window": 30_000, "ysb-external": 10_000}
WINDOW_MS["criteo"] = 10_000


@dataclass(frozen=True)
class EventRecord:
    event_id: int
    event_ms: int
    key: int
    kind: str
    partition: int

    def producer_line(self, send_ms: int) -> str:
        return f"{send_ms},{self.partition},{self.event_id},{self.event_ms},{self.key},{self.kind}\n"

    @classmethod
    def acknowledged(cls, line: str) -> tuple[EventRecord, int]:
        _, partition, offset, event_id, event_ms, key, kind = line.rstrip().split(",")
        return cls(int(event_id), int(event_ms), int(key), kind, int(partition)), int(offset)


@dataclass(frozen=True)
class AuditRecord:
    query: str
    key: int
    window_end: int
    value: int
    left_id: int
    right_id: int
    eligible_ms: int
    arrived_ms: int

    @classmethod
    def parse(cls, line: str) -> AuditRecord:
        query, *fields = line.rstrip().split(",")
        return cls(query, *map(int, fields))

    def identity(self) -> tuple[str, int, int, int, int, int]:
        return self.query, self.key, self.window_end, self.value, self.left_id, self.right_id


def generate_trace(
    query: str,
    seed: int,
    epoch_ms: int,
    seconds: int,
    rate: int,
    partitions: int,
    keys: int,
    incident: tuple[str, int, int] = ("nominal", 0, 0),
    *,
    aligned_progress_markers: bool = False,
) -> Iterator[EventRecord]:
    width = WINDOW_MS[query]
    if min(seconds, rate, partitions, keys) <= 0 or epoch_ms % width:
        raise ValueError("trace requires positive dimensions and a window-aligned epoch")
    rng = Random(seed)
    event_id = 0
    scenario, start, end = incident
    for second in range(seconds):
        active = start <= second < end
        offered = rate * (3 if active and scenario in {"traffic_burst", "burst_with_sink_throttling"} else 1)
        tick = epoch_ms + second * 1000
        if aligned_progress_markers:
            # Publish partition progress at eligibility boundaries before this second's data.
            for partition in range(partitions):
                yield EventRecord(-1, tick, -1, "watermark", partition)
        for index in range(offered):
            key = rng.randrange(keys)
            if active and scenario == "load_skew" and rng.random() < 0.85:
                key = 0
            kind = "impression" if event_id % 2 == 0 else "click"
            if query == "ysb-external":
                kind = ("view", "click", "purchase")[event_id % 3]
            yield EventRecord(event_id, tick + index * 1000 // offered, key, kind, key % partitions)
            event_id += 1
        if not aligned_progress_markers:
            for partition in range(partitions):
                yield EventRecord(-1, tick + 999, -1, "watermark", partition)
    tail = epoch_ms + ceil(seconds * 1000 / width) * width + 1000
    for partition in range(partitions):
        yield EventRecord(-1, tail, -1, "watermark", partition)


def expected_outputs(
    query: str,
    emitted: Iterable[EventRecord],
    through_ms: int | None = None,
) -> Iterator[tuple[str, int, int, int, int, int]]:
    width = WINDOW_MS[query]
    groups: dict[tuple[int, int], list[EventRecord]] = defaultdict(list)
    for event in emitted:
        window_end = (event.event_ms // width + 1) * width
        if event.kind == "watermark" or (through_ms is not None and window_end + 1000 > through_ms):
            continue
        if query == "ysb-external" and event.kind != "view":
            continue
        key = event.key // 8 if query == "ysb-external" else event.key
        groups[-1 if query == "criteo" and event.kind == "conversion" else key, window_end].append(event)
    for (key, end), events in groups.items():
        if query == "join":
            clicks = [event.event_id for event in events if event.kind == "click"]
            for impression in (event for event in events if event.kind == "impression"):
                for click in clicks:
                    yield query, key, end, 1, impression.event_id, click
        else:
            value = sum(event.event_id for event in events) if query == "stateful-window" else len(events)
            yield query, key, end, value, -1, -1


def verify_outputs(
    query: str,
    emitted: Iterable[EventRecord],
    records: Iterable[AuditRecord],
    through_ms: int | None = None,
) -> OracleResult:
    actual = (
        record.identity()
        if record.eligible_ms == record.window_end + 1000
        else ("invalid_eligibility", *record.identity())
        for record in records
        if through_ms is None or record.window_end + 1000 <= through_ms
    )
    return multiset_oracle(expected_outputs(query, emitted, through_ms), actual)


def check_acknowledgements(
    planned: list[EventRecord], acknowledgements: list[tuple[EventRecord, int]]
) -> None:
    if Counter(planned) != Counter(event for event, _ in acknowledgements):
        raise ValueError("Kafka acknowledgements differ from the planned source trace")
    offsets: dict[int, list[int]] = defaultdict(list)
    for event, offset in acknowledgements:
        offsets[event.partition].append(offset)
    if any(sorted(values) != list(range(len(values))) for values in offsets.values()):
        raise ValueError("Kafka offsets are missing, duplicated, or reuse an existing topic")

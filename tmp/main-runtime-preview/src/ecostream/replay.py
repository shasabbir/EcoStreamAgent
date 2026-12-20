"""Slice the pinned Criteo TSV without exposing click or attribution labels to the job."""

import csv
import gzip
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .provenance import sha256_file
from .workload import EventRecord

CRITEO_SHA256 = "94ac7a465564349bc7ba008602211d5990a3c53cc133abc0aadef61ea2391a98"


@dataclass(frozen=True)
class ReplayClock:
    origin_ms: int
    speed: int = 1

    def wall(self, event_ms: int) -> int:
        return self.origin_ms + (event_ms - self.origin_ms) // self.speed

    def event(self, wall_ms: int) -> int:
        return self.origin_ms + (wall_ms - self.origin_ms) * self.speed


def criteo_slice(path: Path, start: int, end: int, partitions: int) -> tuple[list[EventRecord], dict]:
    if sha256_file(path) != CRITEO_SHA256:
        raise ValueError("Criteo archive differs from the pinned release")
    with gzip.open(path, "rt", encoding="utf-8", newline="") as source:
        return project_slice(csv.DictReader(source, delimiter="\t"), start, end, partitions)


def project_slice(reader, start: int, end: int, partitions: int) -> tuple[list[EventRecord], dict]:
    if start < 0 or start % 10 or end <= start or partitions < 1:
        raise ValueError("use a positive slice aligned to the 10-second event-time windows")
    required = {"timestamp", "campaign", "conversion_timestamp", "conversion_id"}
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError("unexpected Criteo TSV header")
    events = []
    counts = Counter()
    conversions = {}
    conflicting = set()
    maximum = -1
    for index, row in enumerate(reader):
        counts["source_rows"] += 1
        try:
            stamp, campaign = int(row["timestamp"]), int(row["campaign"])
            if stamp < 0 or not 0 <= campaign <= 2**31 - 1:
                raise ValueError
        except (TypeError, ValueError):
            counts["invalid_impressions"] += 1
            continue
        maximum = max(maximum, stamp)
        if start <= stamp < end:
            events.append(
                EventRecord(index, (stamp - start) * 1000, campaign, "impression", campaign % partitions)
            )
            counts["impressions"] += 1
        try:
            stamp2, cid = int(row["conversion_timestamp"]), int(row["conversion_id"])
            if stamp2 == cid == -1:
                continue
            if cid < 0 or stamp2 < stamp:
                raise ValueError
        except (ValueError, TypeError):
            counts["invalid_conversion_references"] += 1
            continue
        if cid in conversions:
            counts["repeat_references"] += 1
            if conversions[cid] != stamp2:
                conflicting.add(cid)
        else:
            conversions[cid] = stamp2
    if end > maximum + 1:
        raise ValueError("slice exceeds observed impression time range")
    for cid, stamp in conversions.items():
        if start <= stamp < end and cid not in conflicting:
            events.append(EventRecord(-2 - cid, (stamp - start) * 1000, -1, "conversion", cid % partitions))
            counts["conversions"] += 1
    if not events:
        raise ValueError("empty Criteo slice")
    for sec in range(end - start):
        for part in range(partitions):
            events.append(EventRecord(-1, sec * 1000 + 999, -1, "watermark", part))
    tail = ((end - start + 9) // 10 * 10 + 1) * 1000
    for part in range(partitions):
        events.append(EventRecord(-1, tail, -1, "watermark", part))
    events.sort(key=lambda e: (e.event_ms, e.kind, e.event_id, e.partition))
    return events, {
        **counts,
        "conflicting_conversion_ids": len(conflicting),
        "slice_start": start,
        "slice_end": end,
        "archive_sha256": CRITEO_SHA256,
        "release_revision": "904188a63cbad78bee43cd26ff5ee4ac77903986",
    }

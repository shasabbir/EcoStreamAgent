"""Recompute preliminary engineering results from sealed, paced action checks."""

import json
from pathlib import Path

from .episode import _p99
from .provenance import sha256_file
from .workload import AuditRecord, EventRecord, check_acknowledgements, verify_outputs


def action_checks(root: Path) -> list[dict]:
    rows = []
    paths = (
        [root / "private/config.json"]
        if (root / "manifest.json").exists()
        else sorted(root.glob("ec-*/private/config.json"))
    )
    for path in paths:
        directory = path.parents[1]
        config = json.loads(path.read_text())
        if (
            config["split"] not in {"check", "development", "calibration"}
            or config["policy"] != "profiling"
            or config["fast_check"]
        ):
            continue

        def load(name: str, directory=directory):
            return json.loads((directory / name).read_text(encoding="utf-8"))

        hashes = load("sha256.json")
        required = {"private/config.json", "manifest.json", "summary.json"}
        if not required.issubset(hashes) or any(
            sha256_file(directory / name) != digest for name, digest in hashes.items()
        ):
            raise ValueError(f"evidence verification failed for {directory.name}")
        summary = load("summary.json")
        row = {
            "run": directory.name,
            "seed": config["seed"],
            "assigned": config["profile_action"],
            "seconds": config["duration_seconds"],
            "result": summary["result"],
            "cleared": summary.get("cleared"),
            "slo_ms": config["slo_ms"],
        }
        if {"source.csv", "sink.csv", "offered.csv"} <= hashes.keys() and summary.get("oracle"):
            acks = [
                EventRecord.acknowledged(s)
                for s in (directory / "source.csv").read_text().splitlines()
                if s.startswith("SOURCE,")
            ]
            trace = []
            for line in (directory / "offered.csv").read_text().splitlines():
                _, partition, eid, ts, key, kind = line.split(",")
                trace.append(EventRecord(int(eid), int(ts), int(key), kind, int(partition)))
            check_acknowledgements(trace, acks)
            outputs = [AuditRecord.parse(s) for s in (directory / "sink.csv").read_text().splitlines()]
            oracle = verify_outputs(config["query"], trace, outputs)
            p99 = _p99(outputs)
            if oracle.status != summary["oracle"]["status"] or p99 != summary["p99_eligible_latency_ms"]:
                raise ValueError(f"recomputed result differs for {directory.name}")
            row.update(
                inputs=sum(e.kind != "watermark" for e in trace),
                outputs=oracle.actual_count,
                expected=oracle.expected_count,
                oracle=oracle.status.value,
                p99_ms=p99,
            )
        for stage in ("after-action", "after-rollback"):
            records = [load(name) for name in hashes if name.startswith(stage + "-")]
            row[stage] = [
                {"p99_ms": r["p99_ms"], "passed": r.get("hard_requirements_passed"), "oracle": r["oracle"]}
                for r in records
            ]
        row["split"] = config["split"]
        row["source_hash"] = load("manifest.json")["source_hash"]
        row["sha256_index"] = sha256_file(directory / "sha256.json")
        if "decisions.json" in hashes:
            row["profile_queries"] = [
                {
                    "attempted": len(d["tool_costs"]),
                    "available": sum(v is not None for v in d["profile_tools"].values()),
                    "tool_seconds": sum(v["seconds"] for v in d["tool_costs"].values()),
                }
                for d in load("decisions.json")
                if "tool_costs" in d
            ]
        rows.append(row)
    return rows

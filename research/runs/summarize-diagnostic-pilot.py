"""Generate the supervisor-facing table from the sealed diagnostic feasibility pilot."""

import argparse
import json
from pathlib import Path
from statistics import median

from ecostream.protocol import read_assignments
from ecostream.provenance import sha256_file

POLICY_NAMES = {
    "ecostream": "EcoStream + Flash-Lite",
    "conventional-diagnostic": "Conventional + Flash-Lite",
    "deterministic-ecostream": "Deterministic EcoStream",
    "flink-autoscaler": "Flink autoscaler",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    root = args.plan
    planned = read_assignments(root)
    ledger = json.loads((root / "analysis.json").read_text())["assignments"]
    dispositions = {record["run_id"]: record["disposition"] for record in ledger}
    rows = {}
    for rid, config in planned.items():
        group = rows.setdefault((config["scenario"], config["policy"]), [])
        disposition = dispositions[rid]
        record = {"disposition": disposition, "queries": 0, "calls": 0, "valid_calls": 0, "tokens": 0}
        if disposition == "completed":
            directory = root / "runs" / rid
            hashes = json.loads((directory / "sha256.json").read_text())
            if any(sha256_file(directory / name) != digest for name, digest in hashes.items()):
                raise ValueError(f"unverified evidence: {rid}")
            record["summary"] = json.loads((directory / "summary.json").read_text())
            decisions = directory / "decisions.json"
            if decisions.exists():
                for entry in json.loads(decisions.read_text()):
                    record["queries"] += len(entry.get("tools", []))
                    for call in entry.get("provider_attempts", []):
                        record["calls"] += 1
                        record["valid_calls"] += call.get("status") == "ok"
                        record["tokens"] += call.get("tokens") or 0
        group.append(record)
    lines = [
        "# EcoStream diagnostic feasibility pilot",
        "",
        "Six matched Kafka–Flink join traces, four policies, and a 1,000 ms whole-episode p99 target.",
        "Both hosted policies used Gemini 3.5 Flash-Lite. The supervisory policies held the fitted safe"
        " configuration. The Flink autoscaler ran independently. These measurements evaluate diagnostic"
        " overhead and service feasibility under this operating point.",
        "",
        "| Fault | Policy | Attempted | Passes | Median p99, ms | Probes | Valid / total calls | Tokens |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for (fault, policy), group in rows.items():
        terminal = [r["summary"] for r in group if "summary" in r]
        latencies = [
            s["p99_eligible_latency_ms"] for s in terminal if s.get("p99_eligible_latency_ms") is not None
        ]
        attempts = sum(r["disposition"] != "unstarted" for r in group)
        valid = sum(r["valid_calls"] for r in group)
        calls = sum(r["calls"] for r in group)
        lines.append(
            f"| {fault.replace('_', ' ')} | {POLICY_NAMES[policy]} | {attempts}/{len(group)} | "
            f"{sum(s['result'] == 'pass' for s in terminal)} | "
            f"{median(latencies) if latencies else '—'} | "
            f"{sum(r['queries'] for r in group)} | {valid}/{calls} | {sum(r['tokens'] for r in group)} |"
        )
    lines.extend(
        [
            "",
            "A constrained pass requires correct outputs, clearance, complete resource accounting, and"
            " p99 at or below the target. Median p99 uses the episodes with a recorded p99 in each row."
            " The paired efficiency analysis uses jointly passing blocks only.",
        ]
    )
    (root / "supervisor-results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

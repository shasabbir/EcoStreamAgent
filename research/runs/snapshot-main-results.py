"""Capture an immutable interim view of the main-study tracker's verified evidence."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


def digest(data):
    return sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def arm(row):
    return "/".join(filter(None, (row["policy"], row["ablation"])))


def episode(directory, row, model_hash):
    index_path = directory / "sha256.json"
    stat = index_path.stat()
    if [stat.st_mtime_ns, stat.st_size] != row["seal"]:
        raise ValueError(f"evidence seal changed since tracker validation: {directory}")
    index_bytes = index_path.read_bytes()
    index = json.loads(index_bytes)

    def member(name):
        data = (directory / name).read_bytes()
        if digest(data) != index[name]:
            raise ValueError(f"invalid indexed member: {directory / name}")
        return json.loads(data)

    config = member("private/config.json")
    manifest = member("manifest.json")
    identity = ("query", "scenario", "keys", "seed", "policy", "ablation")
    if (
        any(config[key] != row[key] for key in identity)
        or manifest["run_id"] != row["run_id"]
        or manifest["split"] != "held-out"
        or manifest["calibration_snapshot"] != model_hash
        or manifest["source_hash"] != row["run_source_hash"]
    ):
        raise ValueError(f"held-out identity mismatch: {directory}")
    summary = member("summary.json")
    if (summary["result"] == "pass") != row["service_pass"]:
        raise ValueError(f"service outcome mismatch: {directory}")
    decisions = member("decisions.json") if "decisions.json" in index else [
        member(name) for name in sorted(index) if name.startswith("decision-")
    ]
    interventions = member("actions.json") if "actions.json" in index else [
        member(name) for name in sorted(index) if name.startswith("outcome-")
    ]
    if len(decisions) > 1:
        raise ValueError(f"multiple decisions in a held-out assignment: {directory}")
    oracle = summary.get("oracle") or {}
    decision = decisions[0] if decisions else None
    audit = None
    if decision:
        audit = {
            "probes": len(decision["tools"]),
            "calls": len(decision["provider_attempts"]),
            "calls_ok": sum(attempt["status"] == "ok" for attempt in decision["provider_attempts"]),
            "tokens": sum(attempt.get("tokens") or 0 for attempt in decision["provider_attempts"]),
            **{key: decision[key] for key in ("elapsed_seconds", "initial_action", "action", "stop_reason")},
            "state_conditioned_rescale": "state" in decision.get("effect_basis", {}).get("parallelism-4", {}).values(),
        }
    return {
        **{key: row[key] for key in (*identity, "run_id", "part", "evidence", "service_pass")},
        "seal_sha256": digest(index_bytes),
        "terminal_time": manifest["finished_at"],
        "offered_events": summary.get("offered_events"),
        "oracle": oracle.get("status"),
        "output_count": oracle.get("actual_count"),
        "p99_ms": summary.get("p99_eligible_latency_ms"),
        "clearance_seconds": summary.get("backlog_clearance_seconds"),
        "accounting_complete": summary.get("resource_complete"),
        "allocated_cpu_per_offered_event": summary.get("allocated_cpu_core_seconds_per_correct_event"),
        "error": summary.get("error"),
        "audit": audit,
        "supervisory_interventions": len(interventions),
    }


def decision_values(row):
    audit = row["audit"]
    return (
        audit["probes"],
        audit["calls"],
        audit["calls_ok"],
        audit["tokens"],
        audit["elapsed_seconds"],
        int(audit["action"] != audit["initial_action"]),
    )


def describe(rows):
    audits = [row["audit"] for row in rows if row["audit"] is not None]
    audited = [decision_values(row) for row in rows if row["audit"] is not None]
    result = {
        "sealed": len(rows),
        "passed": sum(row["service_pass"] for row in rows),
        "exact_nonempty": sum(row["oracle"] == "pass" and bool(row["output_count"]) for row in rows),
        "offered_events_recorded": sum(row["offered_events"] or 0 for row in rows),
        "output_records_recorded": sum(row["output_count"] or 0 for row in rows),
        "accounting_complete": sum(row["accounting_complete"] is True for row in rows),
        "clearance_observed": sum(row["clearance_seconds"] is not None for row in rows),
        "audited": len(audited),
        "probes": sum(row[0] for row in audited),
        "provider_calls": sum(row[1] for row in audited),
        "provider_ok": sum(row[2] for row in audited),
        "provider_tokens": sum(row[3] for row in audited),
        "median_decision_s": median(row[4] for row in audited) if audited else None,
        "changed_selection": sum(row[5] for row in audited),
        "hold": sum(audit["action"] == "no-change" for audit in audits),
        "state_conditioned_rescale": sum(audit["state_conditioned_rescale"] for audit in audits),
        "actions": sum(row["supervisory_interventions"] for row in rows),
    }
    for key in ("p99_ms", "allocated_cpu_per_offered_event", "clearance_seconds"):
        values = [row[key] for row in rows if row[key] is not None]
        result[key] = {"n": len(values), "median": median(values) if values else None}
    return result


def paired(left, right, complete_blocks):
    pairs = [(block[left], block[right]) for block in complete_blocks if left in block and right in block]
    both_pass = [(a, b) for a, b in pairs if a["service_pass"] and b["service_pass"]]
    audits = [(decision_values(a), decision_values(b)) for a, b in pairs if a["audit"] and b["audit"]]
    return {
        "n": len(pairs),
        "jointly_passing": len(both_pass),
        "left_only_pass": sum(a["service_pass"] and not b["service_pass"] for a, b in pairs),
        "right_only_pass": sum(b["service_pass"] and not a["service_pass"] for a, b in pairs),
        "dual_audit": len(audits),
        "probes_left_right": [sum(pair[i][0] for pair in audits) for i in (0, 1)],
        "calls_left_right": [sum(pair[i][1] for pair in audits) for i in (0, 1)],
        "selection_changes_left_right": [sum(pair[i][5] for pair in audits) for i in (0, 1)],
        "median_decision_delta_s": median(a[4] - b[4] for a, b in audits) if audits else None,
        "median_p99_delta_ms": median(a["p99_ms"] - b["p99_ms"] for a, b in both_pass) if both_pass else None,
        "median_cpu_delta_percent": median(
            100 * (a["allocated_cpu_per_offered_event"] / b["allocated_cpu_per_offered_event"] - 1)
            for a, b in both_pass
        ) if both_pass else None,
    }


def snapshot(campaign, ledger_path):
    main = campaign / "main"
    order_bytes = (main / "order.json").read_bytes()
    order = json.loads(order_bytes)
    order_hash = digest(order_bytes)
    if read(main / "parallel-dispatch.json")["order_sha256"] != order_hash:
        raise ValueError("assignment order differs from the frozen parallel dispatch")
    model_hash = digest((campaign / "main-model.json").read_bytes())
    ledger_bytes = ledger_path.read_bytes()
    ledger = json.loads(ledger_bytes)
    scheduled = {row["run_id"]: row for row in ledger["runs"] if row["stage"] == "main"}
    if len(order) != len(scheduled) or {entry["run_id"] for entry in order} != scheduled.keys():
        raise ValueError("tracker assignments differ from frozen assignment order")
    rows, planned_groups, observed_groups = [], defaultdict(set), defaultdict(dict)
    for assignment in order:
        row = scheduled[assignment["run_id"]]
        if row["part"] != assignment["part"]:
            raise ValueError(f"assignment lane mismatch: {row['run_id']}")
        block = (row["query"], row["scenario"], row["keys"], row["seed"])
        planned_groups[block].add(arm(row))
        if row["state"] != "verified":
            continue
        expected = f"main/runs-part-{row['part']}/{row['run_id']}"
        if row["evidence"] != expected:
            raise ValueError(f"unexpected evidence root: {row['evidence']}")
        observed = episode(campaign / expected, row, model_hash)
        rows.append(observed)
        observed_groups[block][arm(row)] = observed
    finished_blocks = [block for block, entries in planned_groups.items() if observed_groups[block].keys() == entries]
    complete = [observed_groups[block] for block in finished_blocks]
    policy_counts = Counter(arm(row) for row in scheduled.values())
    cells = sorted({(row["query"], row["scenario"]) for row in scheduled.values()})
    return {
        "snapshot_at": ledger["updated_at"],
        "ledger_sha256": digest(ledger_bytes),
        "order_sha256": order_hash,
        "model_sha256": model_hash,
        "planned": len(order),
        "overall": describe(rows),
        "complete_blocks": len(complete),
        "scheduled_blocks": len(planned_groups),
        "parts": {
            str(part): describe([row for row in rows if row["part"] == part]) for part in (1, 2)
        },
        "arms": {
            key: {"scheduled": count, **describe([row for row in rows if arm(row) == key])}
            for key, count in policy_counts.items()
        },
        "cells": [
            {
                "workload": query,
                "scenario": scenario,
                "scheduled": sum((row["query"], row["scenario"]) == (query, scenario) for row in scheduled.values()),
                "complete_blocks": sum(block[:2] == (query, scenario) for block in finished_blocks),
                **describe([row for row in rows if (row["query"], row["scenario"]) == (query, scenario)]),
            }
            for query, scenario in cells
        ],
        "paired_ecostream": {
            key: paired("ecostream", key, complete) for key in policy_counts if key != "ecostream"
        },
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("tracker_snapshot", type=Path, help="saved copy of the tracker ledger")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = snapshot(args.campaign, args.tracker_snapshot)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

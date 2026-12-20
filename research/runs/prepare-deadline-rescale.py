"""Freeze and report the deadline comparison of two Flink rescale procedures."""

import argparse
import json
import os
from pathlib import Path
from random import Random
from statistics import median

import yaml

from ecostream.batch import _sealed
from ecostream.episode import EpisodeConfig
from ecostream.protocol import read_assignments
from ecostream.provenance import sha256_json, write_atomic_json

ROOT = Path("artifacts/raw/gemma-study-20261211")
LANES = ("deadline-rescale-lane-a", "deadline-rescale-lane-b")
ARMS = {
    "hold": ("no-change", False),
    "ordinary": ("parallelism-4", False),
    "checkpoint-first": ("parallelism-4", True),
}
SCENARIOS = ("worker_degradation", "load_skew")
KEYS = (16, 128)


def plans():
    for lane_index, lane in enumerate(LANES):
        assignments, order = {}, []
        for scenario_index, scenario in enumerate(SCENARIOS):
            for key_index, keys in enumerate(KEYS):
                seed = 678101 + 4 * lane_index + 2 * scenario_index + key_index
                arms = list(ARMS)
                Random(seed).shuffle(arms)
                for position, arm in enumerate(arms):
                    action, checkpoint = ARMS[arm]
                    config = EpisodeConfig(
                        query="join", seed=seed, scenario=scenario, split="development",
                        policy="profiling", profile_action=action, adaptive_rescale=True,
                        checkpoint_before_rescale=checkpoint, keys=keys, rate=24, partitions=4,
                        aligned_progress_markers=True, delay_ms=50, alert_seconds=150,
                        duration_seconds=420, warmup_seconds=120, incident_seconds=300,
                        clearance_seconds=480, slo_ms=1000,
                    ).saved_config()
                    run = f"ec-{sha256_json(config)[:16]}"
                    assignments[run] = config
                    order.append({"run_id": run, "config": f"{run}.yaml", "order": position})
        yield lane, assignments, order


def freeze():
    if (ROOT / "deadline-rescale/canceled.json").is_file():
        raise ValueError("the user canceled the deadline comparison")
    old = yaml.safe_load((ROOT / "deadline-protocol.yaml").read_text(encoding="utf-8"))
    reserved = {seed for seeds in old["block_seeds"].values() for seed in seeds}
    for order in ROOT.glob("*/order.json"):
        if order.parent.name not in LANES:
            reserved.update(c["seed"] for c in read_assignments(order.parent).values())
    for lane, assignments, order in plans():
        if reserved.intersection(c["seed"] for c in assignments.values()):
            raise ValueError("the deadline comparison requires independent fresh traces")
        plan = ROOT / lane
        if (plan / "order.json").exists():
            if list(read_assignments(plan).items()) != list(assignments.items()):
                raise ValueError(f"existing assignments changed in {lane}")
            print(f"{lane} already contains the locked assignments")
            continue
        plan.mkdir(parents=True, exist_ok=True)
        for run_id, config in assignments.items():
            (plan / f"{run_id}.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        write_atomic_json(plan / "order.json", order)
        print(f"Locked {len(order)} assignments for {lane}")


def report():
    if (ROOT / "deadline-rescale/canceled.json").is_file():
        print("The deadline comparison was canceled. Its evidence is preserved.")
        return
    records = []
    for lane, planned, _ in plans():
        plan = ROOT / lane
        assigned = read_assignments(plan)
        if list(assigned.items()) != list(planned.items()):
            raise ValueError(f"assignments changed for {lane}")
        for run_id, config in assigned.items():
            path = plan / "runs" / run_id
            summary = _sealed(path, EpisodeConfig.model_validate(config))
            if summary is None:
                print("Awaiting all 24 sealed assignments.")
                return
            arm = next(
                name for name, (action, checkpoint) in ARMS.items()
                if (config["profile_action"], config.get("checkpoint_before_rescale", False))
                == (action, checkpoint)
            )
            actions_file = path / "actions.json"
            actions = json.loads(actions_file.read_text(encoding="utf-8")) if actions_file.exists() else []
            if len(actions) > 1:
                raise ValueError(f"expected at most one action for {run_id}")
            action = actions[0] if actions else {}
            retained = action.get("retained", False)
            service = all((
                (summary.get("oracle") or {}).get("status") == "pass", summary.get("slo_pass"),
                summary.get("cleared"), summary.get("resource_complete"),
            ))
            records.append({
                "run_id": run_id, "lane": lane, "scenario": config["scenario"], "keys": config["keys"],
                "seed": config["seed"], "arm": arm, "p99_ms": summary.get("p99_eligible_latency_ms"),
                "service_pass": service, "retained": retained, "rollback": action.get("rollback"),
                "intervention_pass": service and retained if arm != "hold" else None,
            })
    output = ROOT / "deadline-rescale"
    write_atomic_json(output / "results.json", records)
    lines = [
        "# Deadline rescale results", "",
        "This paired engineering comparison used eight new join traces. On each testbed, every trace received "
        "hold, ordinary adaptive rescale, and adaptive rescale with a fresh checkpoint. Intervention success "
        "requires both retention of the requested change and all end-to-end service checks.", "",
        "| Assignment | Service passes | Intervention successes | Rollback verification failures | Median p99 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    summary_table_start = len(lines) - 2
    for arm in ARMS:
        rows = [r for r in records if r["arm"] == arm]
        latencies = [r["p99_ms"] for r in rows if r["p99_ms"] is not None]
        successes = "—" if arm == "hold" else f"{sum(r['intervention_pass'] for r in rows)}/{len(rows)}"
        latency = f"{median(latencies):g} ms ({len(latencies)} measured)" if latencies else "Unavailable"
        lines.append(
            f"| {arm} | {sum(r['service_pass'] for r in rows)}/{len(rows)} | {successes} | "
            f"{sum(r['rollback'] == 'failed' for r in rows)} | {latency} |"
        )
    summary_table = "\n".join(lines[summary_table_start:])
    lines.extend([
        "", "| Trace | Scenario | Keys | Hold p99 | Ordinary p99 | Checkpoint-first p99 | "
        "Ordinary success | Checkpoint-first success |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
    ])
    checkpoint_only = ordinary_only = 0
    for seed in sorted({r["seed"] for r in records}):
        block = {r["arm"]: r for r in records if r["seed"] == seed}
        hold, ordinary, fresh = (block[arm] for arm in ARMS)
        checkpoint_only += fresh["intervention_pass"] and not ordinary["intervention_pass"]
        ordinary_only += ordinary["intervention_pass"] and not fresh["intervention_pass"]
        latencies = " | ".join(
            "—" if r["p99_ms"] is None else str(r["p99_ms"]) for r in (hold, ordinary, fresh)
        )
        lines.append(
            f"| {seed} | {hold['scenario'].replace('_', ' ')} | {hold['keys']} | {latencies} | "
            f"{'Yes' if ordinary['intervention_pass'] else 'No'} | "
            f"{'Yes' if fresh['intervention_pass'] else 'No'} |"
        )
    lines.extend([
        "", f"The checkpoint-first procedure succeeded alone on {checkpoint_only} of the eight traces. "
        f"The ordinary procedure succeeded alone on {ordinary_only}.",
        "", "This experiment estimates the effect of checkpoint preparation on prescribed rescaling for the "
        "tested traces. The diagnostic comparisons elsewhere in v1 cover the separate question of probe use.",
        "", "[Per-run results](results.json)", "",
    ])
    temporary = output / f".results-{os.getpid()}.md"
    temporary.write_text("\n".join(lines), encoding="utf-8")
    temporary.replace(output / "results.md")
    manuscript = ROOT / "progress/manuscript/v1/EcoStream-Agent-v1.md"
    if manuscript.is_file():
        source = manuscript.read_text(encoding="utf-8")
        first = "<!-- deadline-rescale-results:start -->"
        last = "<!-- deadline-rescale-results:end -->"
        if source.count(first) == source.count(last) == 1:
            before, body = source.split(first)
            _, after = body.split(last)
            result = (
                "All 24 assignments reached a sealed outcome. "
                f"Checkpoint-first rescaling succeeded alone on {checkpoint_only} of eight paired traces. "
                f"Ordinary rescaling succeeded alone on {ordinary_only}.\n\n"
                f"{summary_table}\n\n"
                "[Full paired results](../../../deadline-rescale/results.md)"
            )
            temporary = manuscript.with_name(f".{manuscript.stem}-{os.getpid()}.md")
            temporary.write_text(f"{before}{first}\n{result}\n{last}{after}", encoding="utf-8")
            temporary.replace(manuscript)
    print(f"Verified the {len(records)} deadline assignments at {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "report"))
    args = parser.parse_args()
    (freeze if args.command == "plan" else report)()

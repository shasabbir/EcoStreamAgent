"""Qualify parallel dispatch against solo replays of the same action traces."""

import argparse
import json
from datetime import datetime
from pathlib import Path

import yaml

from ecostream.batch import _sealed
from ecostream.episode import EpisodeConfig, _source_hash
from ecostream.protocol import read_assignments
from ecostream.provenance import sha256_file, write_atomic_json

ROOT = Path("artifacts/raw/gemma-study-20261211")
SEEDS = {"a": 678102, "b": 678106}
MAX_P99_INCREASE_MS = 125
MIN_OVERLAP_SECONDS = 300
IMAGE = "ecostream/workloads:study-r3-idempotent"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def comparison_pair(lane):
    overlap = ROOT / f"deadline-rescale-lane-{lane}"
    solo = ROOT / f"main-parallel-qualification-{lane}"
    assignment = next(
        (run, config)
        for run, config in read_assignments(overlap).items()
        if config["seed"] == SEEDS[lane] and config.get("checkpoint_before_rescale")
    )
    return overlap, solo, *assignment


def plan():
    for lane in SEEDS:
        _, solo, run, config = comparison_pair(lane)
        order = solo / "order.json"
        if order.exists():
            if read_assignments(solo) != {run: config}:
                raise ValueError(f"solo replay assignment changed in {solo}")
            continue
        solo.mkdir(parents=True, exist_ok=True)
        (solo / f"{run}.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        write_atomic_json(order, [{"run_id": run, "config": f"{run}.yaml", "order": 0}])


def outcome(plan_dir, run, config):
    path = plan_dir / "runs" / run
    summary = _sealed(path, EpisodeConfig.model_validate(config))
    if summary is None:
        return None
    manifest = read_json(path / "manifest.json")
    path_actions = path / "actions.json"
    actions = read_json(path_actions) if path_actions.is_file() else []
    return {
        "evidence": str(path.relative_to(ROOT)),
        "source": manifest["source_hash"],
        "images": sorted(set(manifest["container_digests"].values())),
        "p99_ms": summary.get("p99_eligible_latency_ms"),
        "service_pass": all((
            summary.get("slo_pass"), summary.get("resource_complete"), summary.get("cleared"),
            (summary.get("oracle") or {}).get("status") == "pass",
        )),
        "retained": len(actions) == 1 and actions[0]["retained"],
        "started": manifest["started_at"],
        "finished": manifest["finished_at"],
    }


def qualify():
    comparisons = {}
    for lane in SEEDS:
        overlap, solo, run, config = comparison_pair(lane)
        if read_assignments(solo) != {run: config}:
            raise ValueError(f"solo replay settings differ in {solo}")
        pair = {label: outcome(plan_dir, run, config) for label, plan_dir in (("solo", solo), ("overlap", overlap))}
        if not all(pair.values()):
            print("Waiting for both solo qualification replays and their overlap evidence.")
            return
        comparisons[lane] = pair

    begin = max(datetime.fromisoformat(pair["overlap"]["started"]) for pair in comparisons.values())
    end = min(datetime.fromisoformat(pair["overlap"]["finished"]) for pair in comparisons.values())
    overlap = max(0.0, (end - begin).total_seconds())
    solo_a, solo_b = (comparisons[lane]["solo"] for lane in ("a", "b"))
    solo_serial = (
        datetime.fromisoformat(solo_a["finished"]) <= datetime.fromisoformat(solo_b["started"])
        or datetime.fromisoformat(solo_b["finished"]) <= datetime.fromisoformat(solo_a["started"])
    )
    source = _source_hash()
    qualified = solo_serial and overlap >= MIN_OVERLAP_SECONDS and all(
        all(
            row["retained"] and row["service_pass"] and row["source"] == source and row["images"]
            for row in pair.values()
        )
        and pair["solo"]["images"] == pair["overlap"]["images"]
        and pair["overlap"]["p99_ms"] - pair["solo"]["p99_ms"] <= MAX_P99_INCREASE_MS
        for pair in comparisons.values()
    )
    result = {
        "qualified": qualified, "source": source, "image": IMAGE,
        "overlap_seconds": overlap, "solo_serial": solo_serial, "cases": comparisons,
        "max_p99_increase_ms": MAX_P99_INCREASE_MS,
        "min_overlap_seconds": MIN_OVERLAP_SECONDS,
    }
    write_atomic_json(ROOT / "progress/main-parallel-qualification.json", result)
    print(f"Parallel qualification passed: {qualified}. Measured overlap: {overlap:.0f} seconds.")


def prepare_dispatch():
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("prepare_main", Path(__file__).with_name("prepare-gemma-study.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    module.freeze_main(ROOT / "main-protocol.yaml", ROOT / "main-settings.yaml")
    plan_path = ROOT / "main"
    order = plan_path / "order.json"
    receipt = plan_path / "parallel-dispatch.json"
    proof = ROOT / "progress/main-parallel-qualification.json"
    if receipt.is_file():
        record = read_json(receipt)
        if not proof.is_file() or record != dispatch_record(order, proof):
            raise ValueError("parallel dispatch identities changed; preserve the sealed evidence")
        print("parallel")
        return
    serial_runs = plan_path / "runs"
    if (serial_runs / "batch.json").is_file() or any(serial_runs.glob("ec-*")) or not proof.is_file():
        print("serial")
        return
    qualification = read_json(proof)
    source = _source_hash()
    source_matches = qualification.get("source") == source
    install_path = ROOT / "progress/main-runtime-install.json"
    if not source_matches and install_path.is_file():
        install = read_json(install_path)
        source_matches = (
            install.get("source_before") == qualification.get("source")
            and install.get("source_after") == source
            and install.get("qualification_sha256") == sha256_file(proof)
            and install.get("expected_source_after") == source
        )
    if qualification.get("qualified") is not True or not source_matches or qualification.get("image") != IMAGE:
        print("serial")
        return
    write_atomic_json(receipt, dispatch_record(order, proof))
    print("parallel")


def dispatch_record(order, proof):
    return {
        "order_sha256": sha256_file(order),
        "qualification_sha256": sha256_file(proof),
        "source": _source_hash(),
        "contexts": {"1": "k3d-ecostream", "2": "k3d-ecostream-lane-b"},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "report", "prepare-dispatch"))
    command = parser.parse_args().command
    {"plan": plan, "report": qualify, "prepare-dispatch": prepare_dispatch}[command]()

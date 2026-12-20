"""Schedule and verify missing profiles for the checkpoint-first main executor."""

import argparse
import json
from pathlib import Path
from random import Random

import yaml

from ecostream.batch import _sealed
from ecostream.episode import EpisodeConfig
from ecostream.profiling import profile_row
from ecostream.protocol import read_assignments
from ecostream.provenance import sha256_json, write_atomic_json

ROOT = Path("artifacts/raw/gemma-study-20261211")
LANES = ("main-release-calibration-a", "main-release-calibration-b")
CALIBRATION = ("sink_throttling", "checkpoint_pressure", "nominal", "traffic_burst")
DEVELOPMENT = ("checkpoint_pressure", "checkpoint_pressure", "nominal", "traffic_burst", "worker_degradation")
LABELS = {
    "nominal": "unsupported_or_unknown",
    "traffic_burst": "capacity_pressure",
    "checkpoint_pressure": "checkpoint_pressure",
    "sink_throttling": "sink_throttling",
    "worker_degradation": "worker_degradation",
}


def plan_rows(lane_index):
    tasks = [(scenario, "calibration") for scenario in CALIBRATION for _ in range(2)]
    tasks.extend((scenario, "development") for scenario in DEVELOPMENT)
    assignments = {}
    order = []
    scenario_index = {name: i for i, name in enumerate(LABELS)}
    for offset, (scenario, split) in enumerate(tasks):
        seed = 642001 + lane_index * len(tasks) + offset
        keys = (16, 128)[(lane_index + scenario_index[scenario]) % 2]
        delay = {16: 1, 128: 8}[keys] if scenario == "sink_throttling" else 50
        actions = ["no-change", "parallelism-4"]
        Random(seed).shuffle(actions)
        for position, action in enumerate(actions):
            config = EpisodeConfig(
                query="join", seed=seed, scenario=scenario, split=split, policy="profiling",
                profile_action=action, adaptive_rescale=True, checkpoint_before_rescale=True,
                keys=keys, rate=24, partitions=4, aligned_progress_markers=True, delay_ms=delay,
                alert_seconds=150, duration_seconds=420, warmup_seconds=120, incident_seconds=300,
                clearance_seconds=480, slo_ms=1000,
            ).saved_config()
            run = f"ec-{sha256_json(config)[:16]}"
            assignments[run] = config
            order.append({"run_id": run, "config": f"{run}.yaml", "order": position})
    return assignments, order


def plan():
    prior = {
        config["seed"]
        for order in ROOT.glob("*/order.json")
        if order.parent.name not in LANES
        for config in read_assignments(order.parent).values()
    }
    protocol = yaml.safe_load((ROOT / "deadline-protocol.yaml").read_text(encoding="utf-8"))
    prior.update(seed for seeds in protocol["block_seeds"].values() for seed in seeds)
    for index, lane in enumerate(LANES):
        assigned, order = plan_rows(index)
        if any(config["seed"] in prior for config in assigned.values()):
            raise ValueError("full-study calibration seeds must be independent of earlier plans")
        folder = ROOT / lane
        if (folder / "order.json").is_file():
            if list(read_assignments(folder).items()) != list(assigned.items()):
                raise ValueError(f"full-study calibration assignments changed on {lane}")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        for run, config in assigned.items():
            (folder / f"{run}.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        write_atomic_json(folder / "order.json", order)
        print(f"{lane}: {len(order)} planned profiles")


def report():
    settings = yaml.safe_load(Path("config/experiments/model-settings.yaml").read_text(encoding="utf-8"))
    for lane in LANES:
        folder = ROOT / lane
        rows = []
        for run, config in read_assignments(folder).items():
            path = folder / "runs" / run
            if _sealed(path, EpisodeConfig.model_validate(config)) is None:
                continue
            row = profile_row(path, LABELS[config["scenario"]], settings["query_cost"])
            if config["scenario"] in {"sink_throttling", "checkpoint_pressure", "worker_degradation"}:
                injection = path / "private/injection-events.json"
                events = json.loads(injection.read_text(encoding="utf-8")) if injection.is_file() else []
                control = config["scenario"].split("_", maxsplit=1)[0]
                row["fault_label_verified"] = any(
                    event["control"] == control and event["delay_ms"] == config["delay_ms"] for event in events
                )
            rows.append(row)
        write_atomic_json(folder / "profile-rows.json", rows)
        print(f"{lane}: exported {len(rows)} verified assignments, including failures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "report"))
    (plan if parser.parse_args().command == "plan" else report)()

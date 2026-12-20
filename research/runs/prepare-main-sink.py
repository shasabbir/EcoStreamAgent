"""Prepare fresh main-study sink-capacity checks at lower injected delays."""

import json
from pathlib import Path

import yaml

from ecostream.protocol import plan_study, read_assignments
from ecostream.provenance import write_atomic_json

ROOT = Path("artifacts/raw/gemma-study-20261211")
CONFIG = Path("config/experiments")
CELLS = {"a": (16, 638101, 1), "b": (128, 638102, 8)}


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


spec = load(CONFIG / "gemma-sink-capacity-readiness.yaml")
settings = load(CONFIG / "gemma-sink-capacity-readiness-settings.yaml")
prior = {
    config["seed"]
    for order in ROOT.glob("*/order.json")
    if not order.parent.name.startswith("main-sink-followup-")
    for config in read_assignments(order.parent).values()
}
prior.update(
    seed for seeds in load(ROOT / "deadline-protocol.yaml")["block_seeds"].values() for seed in seeds
)
for lane, (keys, seed, delay) in CELLS.items():
    if seed in prior:
        raise ValueError(f"main sink follow-up seed {seed} already appears in another plan")
    protocol = spec | {"key_counts": [keys], "block_seeds": {f"nexmark-join/sink_throttling/{keys}": [seed]}}
    jobs = plan_study(protocol, settings | {"delay_ms": delay})
    plan = ROOT / f"main-sink-followup-{lane}"
    assigned = {job["run_id"]: job["config"] for job in jobs}
    if (plan / "order.json").is_file():
        if list(read_assignments(plan).items()) != list(assigned.items()):
            raise ValueError(f"sink follow-up assignments changed for lane {lane}")
        continue
    plan.mkdir(parents=True, exist_ok=True)
    for run, config in assigned.items():
        (plan / f"{run}.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    write_atomic_json(
        plan / "order.json",
        [{"run_id": job["run_id"], "config": f"{job['run_id']}.yaml", "order": job["order"]} for job in jobs],
    )
    print(f"{plan.name}: {keys} keys, {delay} ms, two matched assignments")

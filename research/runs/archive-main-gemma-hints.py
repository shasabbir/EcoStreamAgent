"""Evaluate the pinned interpreter on sealed development observations."""

import json
from dataclasses import asdict
from pathlib import Path

import yaml

from ecostream.batch import _sealed
from ecostream.episode import EpisodeConfig
from ecostream.interpretation import INSTRUCTIONS, CompatibleProvider, InvalidInterpretation
from ecostream.models import Observation
from ecostream.protocol import read_assignments
from ecostream.provenance import sha256_json, write_atomic_json
from ecostream.study_model import DIAGNOSTICS

ROOT = Path("artifacts/raw/gemma-study-20261211")
DESTINATION = ROOT / "main-interpreter-development"
STAGES = {
    "native-coverage-readiness": {"nominal", "traffic_burst", "load_skew"},
    "native-transport-check": {"checkpoint_pressure"},
    "worker-native-readiness": {"worker_degradation"},
    "adaptive-development-sweep": {"sink_throttling"},
}


def main():
    local = yaml.safe_load(Path("config/experiments/pilot-gemma-settings.yaml").read_text(encoding="utf-8"))
    pinned = local["policy_settings"]["ecostream"]
    provider = CompatibleProvider(pinned["provider_url"], pinned["provider_model"])
    identity = [provider.url, provider.model, sha256_json(INSTRUCTIONS)]
    records = []
    for stage, scenarios in STAGES.items():
        folder = ROOT / stage
        for run, config in read_assignments(folder).items():
            if (config["split"] != "development" or config["scenario"] not in scenarios
                    or config["profile_action"] != "no-change"):
                continue
            evidence = folder / "runs" / run
            if _sealed(evidence, EpisodeConfig.model_validate(config)) is None:
                raise ValueError(f"unsealed development evidence: {evidence}")
            path = evidence / "decisions.json"
            decisions = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
            if not decisions:
                continue
            observation = Observation.model_validate(decisions[0]["observation"])
            key = {
                "run_id": run, "stage": stage, "seed": config["seed"], "scenario": config["scenario"],
                "provider_identity": identity, "observation_sha256": sha256_json(observation.model_dump(mode="json")),
            }
            cached = DESTINATION / f"{run}.json"
            if cached.exists():
                row = json.loads(cached.read_text(encoding="utf-8"))
                if any(row[field] != value for field, value in key.items()):
                    raise ValueError(f"interpreter input or identity changed for {run}")
            else:
                try:
                    hint = provider.interpret(observation, set(DIAGNOSTICS), {}, 20)
                except InvalidInterpretation as exc:
                    row = key | {"invalid": True, "tokens": exc.tokens}
                else:
                    row = key | {"interpretation": asdict(hint)}
                write_atomic_json(cached, row)
            records.append(row)
    write_atomic_json(DESTINATION / "index.json", records)
    print(f"Archived interpreter outputs for {len(records)} sealed development observations.")


if __name__ == "__main__":
    main()

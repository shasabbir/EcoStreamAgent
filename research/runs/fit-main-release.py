"""Verify input profiles and fit the main checkpoint-first model before freeze."""

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path

import yaml

from ecostream.batch import _sealed
from ecostream.episode import EpisodeConfig
from ecostream.interpretation import INSTRUCTIONS, CompatibleProvider, InvalidInterpretation
from ecostream.models import Observation
from ecostream.profiling import profile_row
from ecostream.protocol import read_assignments
from ecostream.provenance import sha256_file, sha256_json, write_atomic_json
from ecostream.study_model import CHECKPOINT_FIRST_EXECUTOR, DIAGNOSTICS, STABLE_HYPOTHESES, StudyModel, fit_model

ROOT = Path("artifacts/raw/gemma-study-20261211")
CONFIG = Path("config/experiments")
RELEASE = ("main-release-calibration-a", "main-release-calibration-b")
STAGES = RELEASE + (
    "main-sink-followup-a", "main-sink-followup-b",
    "worker-checkpoint-calibration", "load-skew-checkpoint-calibration",
    "load-skew-checkpoint-replay", "load-skew-readiness", "native-coverage-readiness",
)
LABELS = {"nominal": "unsupported_or_unknown", "traffic_burst": "capacity_pressure"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def fault_verified(path, config):
    scenario = config["scenario"]
    if scenario in {"sink_throttling", "checkpoint_pressure", "worker_degradation"}:
        events = path / "private/injection-events.json"
        if not events.is_file():
            return False
        control = scenario.split("_", maxsplit=1)[0]
        return any(
            event["control"] == control and event["delay_ms"] == config["delay_ms"]
            for event in read_json(events)
        )
    if scenario not in {"nominal", "traffic_burst", "load_skew"}:
        return False
    offered = path / "offered.csv"
    if not offered.is_file():
        return False
    with offered.open(encoding="utf-8", newline="") as stream:
        entries = list(csv.reader(stream))
    if not entries:
        return False
    start = min(int(row[3]) for row in entries)
    warmup = start + config["warmup_seconds"] * 1000
    incident = [row for row in entries if int(row[3]) >= warmup and row[5] != "watermark"]
    rate = config["rate"] * (3 if scenario == "traffic_burst" else 1)
    if len(incident) != rate * config["incident_seconds"]:
        return False
    return scenario != "load_skew" or sum(int(row[4]) == 0 for row in incident) / len(incident) >= 0.8


def collect():
    settings = load(CONFIG / "model-settings.yaml")
    groups = {"development": [], "calibration": []}
    pending = []
    for stage in STAGES:
        plan = ROOT / stage
        for run, cfg in read_assignments(plan).items():
            if stage in {"load-skew-readiness", "native-coverage-readiness"} and (
                cfg["scenario"] != "load_skew" or cfg["profile_action"] != "no-change"
            ):
                continue
            if not cfg.get("adaptive_rescale") or (
                cfg["profile_action"] != "no-change" and not cfg.get("checkpoint_before_rescale")
            ):
                raise ValueError(f"{stage}/{run} uses a different action executor")
            path = plan / "runs" / run
            summary = _sealed(path, EpisodeConfig.model_validate(cfg))
            if summary is None:
                pending.append(f"{stage}/{run}")
                continue
            row = profile_row(path, LABELS.get(cfg["scenario"], cfg["scenario"]), settings["query_cost"])
            row["startup_failure"] = (
                row["split"] == "development"
                and str(summary.get("error", "")).startswith(
                    "TimeoutError: timed out waiting for a stable Flink generation"
                )
                and not row["has_decision"]
                and not (path / "offered.csv").exists()
                and not (path / "actions.json").exists()
                and not any(path.glob("outcome-*.json"))
            )
            if row["startup_failure"]:
                row["disposition"] = "startup_failure"
            verified = fault_verified(path, cfg)
            if not verified:
                row["has_decision"] = False
                row["effects"]["recovery_seconds"] = None
                row["effects"]["correctness_risk"] = None
            row["fault_verified"] = verified
            row["evidence"] = str(path.relative_to(ROOT))
            row["seal_sha256"] = sha256_file(path / "sha256.json")
            groups[row["split"]].append(row)
    return groups, pending, settings


def archive_hints(development):
    local = load(CONFIG / "pilot-gemma-settings.yaml")["policy_settings"]["ecostream"]
    provider = CompatibleProvider(local["provider_url"], local["provider_model"])
    identity = [provider.url, provider.model, sha256_json(INSTRUCTIONS)]
    destination = ROOT / "main-interpreter-development"
    for row in development:
        if not row["has_decision"]:
            continue
        path = ROOT / row["evidence"]
        consolidated = path / "decisions.json"
        decisions = read_json(consolidated) if consolidated.is_file() else [
            read_json(file) for file in sorted(path.glob("decision-*.json"))
        ]
        observation = Observation.model_validate(decisions[0]["observation"])
        signature = sha256_json(observation.model_dump(mode="json"))
        response_path = destination / f"{row['episode_id']}.json"
        if response_path.is_file():
            response = read_json(response_path)
            if response["provider_identity"] != identity or response["observation_sha256"] != signature:
                raise ValueError(f"interpreter evidence changed for {row['episode_id']}")
        else:
            response = {"provider_identity": identity, "observation_sha256": signature}
            try:
                response["interpretation"] = asdict(provider.interpret(observation, set(DIAGNOSTICS), {}, 20))
            except InvalidInterpretation as exc:
                response.update(invalid=True, tokens=exc.tokens)
            write_atomic_json(response_path, response)
        if "interpretation" in response:
            row["provider_hint"] = response["interpretation"]["hypotheses"][0]
            row["provider_identity"] = identity
    return identity


def run(command):
    groups, pending, settings = collect()
    if command == "hints":
        archive_hints(groups["development"])
        print(f"Prepared interpreter evidence on {len(groups['development'])} sealed development profiles.")
        return
    status = {
        "status": "profiles_pending" if pending else "ready_to_fit",
        "sealed": {split: len(rows) for split, rows in groups.items()},
        "pending": pending,
    }
    progress = ROOT / "progress"
    status_path = progress / "main-fit-status.json"
    write_atomic_json(status_path, status)
    if pending:
        raise ValueError(f"waiting for {len(pending)} assigned profiles before fitting the full-study model")
    identity = archive_hints(groups["development"])
    labels = set(STABLE_HYPOTHESES)
    for split, rows in groups.items():
        counts = {h: sum(r["hypothesis"] == h and r["has_decision"] for r in rows) for h in sorted(labels)}
        status[f"{split}_observations"] = counts
        write_atomic_json(status_path, status)
        if not all(counts.values()):
            raise ValueError(f"{split} lacks labeled runtime evidence for some operating hypotheses")
    expected = {seed for seeds in load(ROOT / "deadline-protocol.yaml")["block_seeds"].values() for seed in seeds}
    if expected.intersection(r["seed"] for rows in groups.values() for r in rows):
        raise ValueError("held-out seeds overlap model data")
    settings |= {"hypotheses": list(STABLE_HYPOTHESES), "executor": CHECKPOINT_FIRST_EXECUTOR}
    bundle = fit_model(groups["development"], groups["calibration"], settings)
    model = StudyModel(bundle)
    costs = model.costs(set(bundle["effects"]), model.posterior({}), 180)
    status.update(
        feasible=sorted(costs),
        missing_action_hypotheses={
            action: sorted(labels - set(bundle["effects"].get(action, {})))
            for action in ("no-change", "parallelism-4")
        },
        unsafe_action_hypotheses=[
            h for h, cell in bundle["effects"].get("parallelism-4", {}).items()
            if cell["incomplete_safety"] or cell["recovery_upper_seconds"] is None
            or cell["recovery_upper_seconds"] > 180
        ],
    )
    write_atomic_json(progress / "main-fit-rows.json", groups)
    write_atomic_json(status_path, status)
    if set(costs) != {"no-change", "parallelism-4"} or bundle.get("provider_identity") != identity:
        raise ValueError("the candidate has no complete safe hold/rescale comparison for the current interpreter")
    tuned = read_json(ROOT / "fixed-tuning/selection.json")["fixed_parallelism_by_workload"]
    study_settings = load(CONFIG / "main-gemma-settings.example.yaml") | {
        "fixed_parallelism_by_workload": tuned,
        "adaptive_rescale": True,
        "checkpoint_before_rescale": True,
    }
    study_protocol = load(ROOT / "deadline-protocol.yaml") | {
        "sink_delay_ms_by_keys": {16: 1, 128: 8},
    }
    candidate = progress / "main-model-release-candidate.json"
    write_atomic_json(candidate, bundle | {"training_profile_sha256": sha256_json(groups)})
    for name, payload in (
        ("main-protocol-release-candidate.yaml", study_protocol),
        ("main-settings-release-candidate.yaml", study_settings),
    ):
        (progress / name).write_text(yaml.safe_dump(payload), encoding="utf-8")
    write_atomic_json(status_path, status | {"status": "candidate_validated"})
    print(f"Validated {candidate} for hold and adaptive rescale.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("hints", "fit"))
    run(parser.parse_args().command)

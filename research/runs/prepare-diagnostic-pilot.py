"""Prepare the scoped December 8 feasibility model from sealed development and calibration runs."""

import json
from argparse import ArgumentParser
from dataclasses import asdict
from pathlib import Path
from time import sleep

import yaml

from ecostream.interpretation import INSTRUCTIONS, CompatibleProvider
from ecostream.models import Observation
from ecostream.observed_checks import action_checks
from ecostream.profiling import profile_row
from ecostream.protocol import read_assignments
from ecostream.provenance import sha256_json
from ecostream.study_model import DIAGNOSTICS, fit_model

DEC8 = Path("artifacts/raw/pilot24-calibration-20261208")
NATIVE = Path("artifacts/raw/join-fault-development-native-20261207")
RETRY = Path("artifacts/raw/join-fault-development-retry-20261207")
RUNS = Path("artifacts/runs")
CONFIG = Path("config/experiments")
LABELS = {
    "nominal": "unsupported_or_unknown",
    "sink_throttling": "sink_throttling",
    "worker_degradation": "worker_degradation",
}


def sealed_profile(path, scenario, settings):
    if len(action_checks(path)) != 1:
        raise ValueError(f"unverified profile: {path}")
    row = profile_row(path, LABELS[scenario], settings["query_cost"])
    if row["scenario"] != scenario or row["action_id"] != "no-change":
        raise ValueError(f"incompatible profile: {path}")
    if scenario != "nominal" and row["has_decision"]:
        injection = path / "private/injection-events.json"
        if not injection.exists() and row["episode_result"] == "failed":
            # Account for the attempted calibration assignment. Its intervention label is unconfirmed.
            return row | {"has_decision": False, "fault_label_verified": False}
        events = json.loads(injection.read_text())
        control = {"sink_throttling": "sink", "worker_degradation": "worker"}[scenario]
        if not events or events[0]["control"] != control or events[0]["delay_ms"] != 50:
            raise ValueError(f"fault not independently confirmed from runtime record: {path}")
    return row


def main():
    parser = ArgumentParser()
    parser.add_argument("command", choices=("measure-development", "fit"))
    args = parser.parse_args()
    settings = yaml.safe_load((CONFIG / "model-settings.yaml").read_text())
    settings.update(yaml.safe_load((CONFIG / "pilot-diagnostic-model.yaml").read_text()))
    pilot = yaml.safe_load((CONFIG / "pilot-diagnostic-settings.yaml").read_text())
    rows_file = DEC8 / "diagnostic-development-rows.json"
    if args.command == "measure-development":
        entries = (
            (RUNS / "ec-59511f527e77e8a7", "nominal"),
            (RUNS / "ec-3179b4fb592fdca2", "nominal"),
            (NATIVE / "ec-5685a9ac16b9a861-native", "sink_throttling"),
            (RETRY / "ec-3d3fcf29082eaa6d", "sink_throttling"),
            (NATIVE / "ec-6157e552890b5d01-native", "worker_degradation"),
            (NATIVE / "ec-054145f5a53a57e2-native", "worker_degradation"),
        )
        hosted = pilot["policy_settings"]["ecostream"]
        provider = CompatibleProvider(hosted["provider_url"], hosted["provider_model"])
        identity = [provider.url, provider.model, sha256_json(INSTRUCTIONS)]
        rows = []
        for path, scenario in entries:
            row = sealed_profile(path, scenario, settings)
            details = json.loads((path / "decisions.json").read_text())
            observation = Observation.model_validate(details[0]["observation"])
            hint_file = DEC8 / f"diagnostic-hint-{path.name}.json"
            if hint_file.exists():
                hint = json.loads(hint_file.read_text())
            else:
                for wait in (0, 3, 10, 30):
                    sleep(wait)
                    try:
                        hint = asdict(provider.interpret(observation, set(DIAGNOSTICS), {}, 20))
                    except RuntimeError as error:
                        if str(error) != "provider returned HTTP 503" or wait == 30:
                            raise
                    else:
                        break
                with hint_file.open("x", encoding="utf-8") as output:
                    json.dump(hint, output, indent=2)
            row.update(provider_hint=hint["hypotheses"][0], provider_identity=identity)
            rows.append(row)
        with rows_file.open("x", encoding="utf-8") as output:
            json.dump(rows, output, indent=2)
        print(f"Validated {len(rows)} development observations with {provider.model}.")
        return

    development = json.loads(rows_file.read_text())
    calibration = [
        sealed_profile(DEC8 / "runs" / name, config["scenario"], settings)
        for name, config in read_assignments(DEC8).items()
    ]
    model = fit_model(development, calibration, settings)
    if set(model["effects"].get("no-change", {})) != set(settings["hypotheses"]):
        raise ValueError("The audited inputs do not cover no change under all three operating conditions.")
    with (DEC8 / "diagnostic-calibration-rows.json").open("x", encoding="utf-8") as output:
        json.dump(calibration, output, indent=2)
    output = Path(pilot["model"])
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as target:
        json.dump(model, target, indent=2, allow_nan=False)
    print(f"Fitted {output} from {len(development)} development and {len(calibration)} calibration episodes.")


if __name__ == "__main__":
    main()

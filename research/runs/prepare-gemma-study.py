"""Create the fresh Gemma schedules and fit the diagnostic pilot on its development split."""

import argparse
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from statistics import median

import yaml

from ecostream.batch import _sealed
from ecostream.cli import main as cli
from ecostream.episode import EpisodeConfig, _p99
from ecostream.interpretation import INSTRUCTIONS, CompatibleProvider, InvalidInterpretation
from ecostream.models import Observation
from ecostream.observed_checks import action_checks
from ecostream.profiling import profile_row, select_fixed
from ecostream.protocol import analyze, pilot_readiness, plan_study, read_assignments
from ecostream.provenance import sha256_file, sha256_json, write_atomic_json
from ecostream.study_model import DIAGNOSTICS, StudyModel, fit_model
from ecostream.workload import AuditRecord, EventRecord, check_acknowledgements, verify_outputs
from main_run_paths import main_run_roots

CONFIG = Path("config/experiments")
ROOT = Path("artifacts/raw/gemma-study-20261211")


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def schedules():
    ROOT.mkdir(parents=True, exist_ok=True)
    profiles = load(CONFIG / "gemma-diagnostic-profiles.yaml")
    for stage in ("development", "calibration"):
        plan = ROOT / stage
        if not (plan / "order.json").is_file():
            spec = profiles["spec"] | {
                "block_seeds": profiles[stage],
                "repetitions_per_condition": 2,
                "required_split": stage,
            }
            proto, settings = (ROOT / f"{stage}-{name}.yaml" for name in ("protocol", "settings"))
            proto.write_text(yaml.safe_dump(spec), encoding="utf-8")
            settings.write_text(yaml.safe_dump(profiles["settings"] | {"split": stage}), encoding="utf-8")
            cli(["plan", str(proto), str(settings), str(plan)])
    pilot = ROOT / "pilot"
    if not (pilot / "order.json").is_file():
        cli(["plan", str(CONFIG / "pilot-24.yaml"), str(CONFIG / "pilot-gemma-settings.yaml"), str(pilot)])
    readiness = ROOT / "intervention-check"
    if not (readiness / "order.json").is_file():
        cli(
            [
                "plan",
                str(CONFIG / "gemma-intervention-check.yaml"),
                str(ROOT / "development-settings.yaml"),
                str(readiness),
            ]
        )


def pressure_bracket(repeat=False):
    spec = load(CONFIG / "gemma-adaptive-pressure-check.yaml")
    settings = load(CONFIG / "gemma-adaptive-pressure-settings.yaml")
    seeds_by_delay = {85: [637003, 637004]} if repeat else {80: [637001], 85: [637002]}
    for delay, seeds in seeds_by_delay.items():
        name = f"adaptive-pressure-{delay}" + ("-repeat" if repeat else "")
        plan = ROOT / name
        if (plan / "order.json").is_file():
            continue
        protocol_path = ROOT / f"{name}-protocol.yaml"
        settings_path = ROOT / f"{name}-settings.yaml"
        bracket_spec = spec | {
            "repetitions_per_condition": len(seeds),
            "block_seeds": {"nexmark-join/worker_degradation/128": seeds},
        }
        protocol_path.write_text(yaml.safe_dump(bracket_spec), encoding="utf-8")
        settings_path.write_text(yaml.safe_dump(settings | {"delay_ms": delay}), encoding="utf-8")
        cli(["plan", str(protocol_path), str(settings_path), str(plan)])


def fit():
    settings = load(CONFIG / "model-settings.yaml") | load(CONFIG / "pilot-diagnostic-model.yaml")
    pilot = load(CONFIG / "pilot-gemma-settings.yaml")
    local = pilot["policy_settings"]["ecostream"]
    provider = CompatibleProvider(local["provider_url"], local["provider_model"])
    provider_identity = [provider.url, provider.model, sha256_json(INSTRUCTIONS)]
    rows = {"development": [], "calibration": []}
    for stage, group in rows.items():
        plan = ROOT / stage
        for name, config in read_assignments(plan).items():
            directory = plan / "runs" / name
            if len(action_checks(directory)) != 1:
                raise ValueError(f"unverified profile {name}")
            scenario = config["scenario"]
            hypothesis = "unsupported_or_unknown" if scenario == "nominal" else scenario
            row = profile_row(directory, hypothesis, settings["query_cost"])
            decisions = directory / "decisions.json"
            if not decisions.is_file() or not row["has_decision"]:
                group.append(row | {"has_decision": False, "fault_label_verified": False})
                continue
            if scenario != "nominal":
                events = json.loads((directory / "private/injection-events.json").read_text(encoding="utf-8"))
                control = {"sink_throttling": "sink", "worker_degradation": "worker"}[scenario]
                if not any(e["control"] == control and e["delay_ms"] == config["delay_ms"] for e in events):
                    raise ValueError(f"fault injection was unconfirmed for {name}")
            if stage == "development":
                saved = plan / f"gemma-hint-{name}.json"
                if saved.exists():
                    hint = json.loads(saved.read_text(encoding="utf-8"))
                    if hint["provider_identity"] != provider_identity:
                        raise ValueError("cached interpreter identity changed")
                else:
                    detail = json.loads(decisions.read_text(encoding="utf-8"))[0]
                    observation = Observation.model_validate(detail["observation"])
                    try:
                        result = provider.interpret(observation, set(DIAGNOSTICS), {}, 20)
                    except InvalidInterpretation as exc:
                        hint = {"invalid": True, "tokens": exc.tokens}
                    else:
                        hint = asdict(result)
                    hint["provider_identity"] = provider_identity
                    write_atomic_json(saved, hint)
                if not hint.get("invalid"):
                    row.update(provider_hint=hint["hypotheses"][0], provider_identity=provider_identity)
            group.append(row)
        write_atomic_json(plan / "profile-rows.json", group)
    model = fit_model(rows["development"], rows["calibration"], settings)
    if set(model["effects"].get("no-change", {})) != set(settings["hypotheses"]):
        raise ValueError("fresh calibration did not cover no change under all operating conditions")
    write_atomic_json(Path(pilot["model"]), model)
    print(f"Fitted {provider.model} from the sealed development and calibration profiles.")


def freeze_main(protocol_path, settings_path):
    protocol = load(protocol_path) | {"status": "frozen"}
    settings = load(settings_path)
    jobs = plan_study(protocol, settings)
    configs = [job["config"] for job in jobs]
    local = load(CONFIG / "pilot-gemma-settings.yaml")["policy_settings"]["ecostream"]
    if any(
        any(config[key] != value for key, value in local.items())
        for config in configs
        if config["policy"] in {"ecostream", "conventional-diagnostic"}
    ):
        raise ValueError("Main study must use the same pinned Gemma interpreter as the local pilot.")
    workload_names = {config["query"] for config in configs}
    if set(settings.get("fixed_parallelism_by_workload", {})) != workload_names:
        raise ValueError("The fixed policy needs calibrated parallelism for every main workload.")
    model = StudyModel(json.loads(Path(settings["model"]).read_text(encoding="utf-8")))
    if model.bundle.get("diagnostic_only") or {c["seed"] for c in configs} & set(
        model.bundle["training_seeds"]
    ):
        raise ValueError("Main study requires a separate intervention model fitted on disjoint seeds.")
    if settings.get("adaptive_rescale"):
        from ecostream.study_model import CHECKPOINT_FIRST_EXECUTOR

        if not settings.get("checkpoint_before_rescale") or model.bundle.get("executor") != CHECKPOINT_FIRST_EXECUTOR:
            raise ValueError("Main settings and the calibrated checkpoint-first executor do not match.")
    expected = [local["provider_url"], local["provider_model"], sha256_json(INSTRUCTIONS)]
    if model.bundle.get("provider_identity") != expected or not model.bundle.get("provider_likelihoods"):
        raise ValueError("Main calibration does not match the pinned model and shared prompt.")
    baseline = model.costs(
        set(model.bundle["effects"]),
        model.posterior({}),
        min(c["recovery_limit_seconds"] for c in configs),
    )
    if "no-change" not in baseline or len(baseline) < 2:
        raise ValueError(
            "No calibrated changing action is feasible alongside hold at the main recovery limit."
        )
    plan = ROOT / "main"
    protocol_snapshot = ROOT / "main-protocol.yaml"
    settings_snapshot = ROOT / "main-settings.yaml"
    for path, payload in ((protocol_snapshot, protocol), (settings_snapshot, settings)):
        if path.exists() and load(path) != payload:
            raise ValueError(f"The frozen snapshot already exists with different content: {path}")
        if not path.exists():
            path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    order = plan / "order.json"
    if not order.is_file():
        cli(["plan", str(protocol_snapshot), str(settings_snapshot), str(plan)])
    else:
        expected_order = [row | {"config": f"{row['run_id']}.yaml"} for row in jobs]
        expected_configs = {row["run_id"]: row["config"] for row in jobs}
        existing_order = json.loads(order.read_text(encoding="utf-8"))
        if existing_order != expected_order or read_assignments(plan) != expected_configs:
            raise ValueError("Existing main assignments differ from the validated frozen plan.")


def deadline_protocol():
    draft = load(CONFIG / "full-matrix-draft.yaml") | load(CONFIG / "gemma-deadline-ablations.yaml")
    jobs = plan_study(draft | {"status": "frozen"}, load(CONFIG / "main-gemma-settings.example.yaml"))
    counts = {part: sum(row["part"] == part for row in jobs) for part in (1, 2)}
    core = sum(not row["config"]["ablation"] for row in jobs)
    if core != 540 or counts != {1: 306, 2: 306}:
        raise ValueError(
            "Deadline protocol does not match the approved 540 core and 72 ablation assignments."
        )
    path = ROOT / "deadline-protocol.yaml"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(yaml.safe_dump(draft), encoding="utf-8")
    return path


def fit_fixed():
    tuning, nominal = (ROOT / stage for stage in ("fixed-tuning", "fixed-tuning-base"))
    new = read_assignments(tuning)
    matched = {(row["query"], row["keys"], row["seed"]) for row in new.values()}
    previous = {
        name: row
        for name, row in read_assignments(nominal).items()
        if (row["query"], row["keys"], row["seed"]) in matched
    }
    if len(previous) != len(new):
        raise ValueError("Fixed-policy tuning needs one verified prior assignment per new trial.")
    by_trace = {(row["query"], row["keys"], row["seed"]): row for row in previous.values()}
    for config in new.values():
        original = by_trace[(config["query"], config["keys"], config["seed"])]
        if original | {"initial_parallelism": config["initial_parallelism"]} != config:
            raise ValueError("Fixed-policy comparisons must differ only in initial parallelism.")
    paths = []
    for plan, assignments in ((tuning, new), (nominal, previous)):
        for name, config in assignments.items():
            path = plan / "runs" / name
            if _sealed(path, EpisodeConfig.model_validate(config)) is None:
                raise ValueError(f"Fixed-policy tuning needs sealed evidence: {name}")
            paths.append(path)
    write_atomic_json(
        tuning / "selection.json",
        {
            "fixed_parallelism_by_workload": select_fixed(paths),
            "assignment_paths": [path.as_posix() for path in paths],
        },
    )


def deadline_diagnostic_schedule():
    plan = ROOT / "deadline-diagnostic"
    model_path = ROOT / "deadline-diagnostic-model.json"
    if (plan / "order.json").is_file() and all(
        c["model"] == model_path.as_posix() for c in read_assignments(plan).values()
    ):
        return
    if (plan / "runs").exists():
        raise ValueError("Diagnostic assignments already have live evidence.")

    settings = load(CONFIG / "pilot-gemma-settings.yaml")
    pilot_model = Path(settings["model"])
    bundle = json.loads(pilot_model.read_text(encoding="utf-8"))
    nominal = ROOT / "nominal-coverage"
    query_cost = load(CONFIG / "model-settings.yaml")["query_cost"]
    checks = []
    for run, config in read_assignments(nominal).items():
        if config["query"] == "join" or config["keys"] != 128:
            continue
        path = nominal / "runs" / run
        if _sealed(path, EpisodeConfig.model_validate(config)) is None:
            raise ValueError(f"Missing sealed nominal development profile {run}.")
        row = profile_row(path, "unsupported_or_unknown", query_cost)
        checks.append(
            {key: row[key] for key in (
                "operating_point", "aligned_progress_markers", "scenario", "hypothesis", "seed", "action_id",
                "service_pass", "disposition", "data_events",
            )} | {"allocated_cpu": row["effects"]["allocated_cpu_core_seconds"]}
        )
    bundle["development_checks"].extend(checks)
    write_atomic_json(model_path, bundle)
    write_atomic_json(
        ROOT / "deadline-diagnostic-readiness.json",
        {"pilot_model_sha256": sha256_file(pilot_model), "nominal_capacity_checks": checks},
    )
    spec = CONFIG / "gemma-deadline-diagnostic.yaml"
    settings["model"] = model_path.as_posix()
    readiness = pilot_readiness(plan_study(load(spec), settings))
    if not readiness["model_checks_pass"]:
        raise ValueError("Diagnostic readiness failed: " + " / ".join(readiness["issues"]))
    settings_path = ROOT / "deadline-diagnostic-settings.yaml"
    settings_path.write_text(yaml.safe_dump(settings), encoding="utf-8")
    if plan.is_dir():
        archived_plan = ROOT / "deadline-diagnostic-preflight-rejected"
        if any(path.resolve().parent != ROOT.resolve() for path in (plan, archived_plan)):
            raise ValueError("Diagnostic plan paths must stay within the campaign directory.")
        plan.rename(archived_plan)
    cli(["plan", str(spec), str(settings_path), str(plan)])


def verify_pilot_trace(path, config, summary):
    paths = [path / filename for filename in ("offered.csv", "source.csv", "sink.csv")]
    if not summary.get("oracle") or not all(csv.is_file() for csv in paths):
        return False
    offered, source, sink = (csv.read_text(encoding="utf-8").splitlines() for csv in paths)
    trace = []
    for line in offered:
        _, partition, event_id, epoch, key, kind = line.split(",")
        trace.append(EventRecord(int(event_id), int(epoch), int(key), kind, int(partition)))
    check_acknowledgements(
        trace, [EventRecord.acknowledged(line) for line in source if line.startswith("SOURCE,")]
    )
    output = [AuditRecord.parse(line) for line in sink]
    oracle = verify_outputs(config["query"], trace, output)
    saved = summary["oracle"]
    if (oracle.status.value, oracle.expected_count, oracle.actual_count, _p99(output)) != (
        saved["status"],
        saved["expected_count"],
        saved["actual_count"],
        summary.get("p99_eligible_latency_ms"),
    ):
        raise ValueError(f"Pilot replay verification differs from the recorded outcome for {path.name}.")
    return True


def report(stage, part=None, interim=False):
    plan = ROOT / stage
    diagnostic = stage in {"pilot", "deadline-diagnostic"}
    assignments = read_assignments(plan)
    order = json.loads((plan / "order.json").read_text(encoding="utf-8"))
    roots = main_run_roots(plan) if stage == "main" else {None: plan / "runs"}
    evidence = {row["run_id"]: roots[row.get("part")] / row["run_id"] for row in order}
    if part == 1:
        selected = {r["run_id"] for r in order if r.get("part") == 1}
        assignments = {run: config for run, config in assignments.items() if run in selected}
    if interim:
        open_blocks = {
            config["seed"]
            for run, config in assignments.items()
            if not (evidence[run] / "sha256.json").is_file()
        }
        assignments = {
            run: config for run, config in assignments.items() if config["seed"] not in open_blocks
        }
        if not assignments:
            raise ValueError("No complete matched groups are available yet.")
    groups, durations, starts, ends = {}, [], [], []
    verified_traces = 0
    probe_pairs = {}
    for name, config in assignments.items():
        path = evidence[name]
        summary = _sealed(path, EpisodeConfig.model_validate(config))
        if summary is None:
            raise ValueError(f"The requested report needs a sealed assignment for {name}.")
        if diagnostic:
            verified_traces += verify_pilot_trace(path, config, summary)
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        start, end = (datetime.fromisoformat(manifest[key]) for key in ("started_at", "finished_at"))
        starts.append(start)
        ends.append(end)
        durations.append((end - start).total_seconds())
        key = f"{config['policy']}/{config['ablation']}" if config["ablation"] else config["policy"]
        scenario = config["scenario"] if diagnostic else "all"
        if stage == "deadline-diagnostic":
            scenario = f"{config['query']} / {scenario}"
        stratum = (scenario, key)
        group = groups.setdefault(stratum, {"runs": 0, "passes": 0, "p99": [], "calls": [], "probes": 0})
        group["runs"] += 1
        group["passes"] += summary["result"] == "pass"
        if (latency := summary.get("p99_eligible_latency_ms")) is not None:
            group["p99"].append(latency)
        files = [path / "decisions.json"] if (path / "decisions.json").is_file() else []
        decisions = (
            json.loads(files[0].read_text(encoding="utf-8"))
            if files
            else [json.loads(p.read_text(encoding="utf-8")) for p in sorted(path.glob("decision-*.json"))]
        )
        for entry in decisions:
            group["calls"].extend(entry.get("provider_attempts", []))
            group["probes"] += len(entry.get("tools", []))
        if stage == "deadline-diagnostic" and decisions:
            probe_pairs.setdefault(config["seed"], {})[config["policy"]] = sum(
                len(entry.get("tools", [])) for entry in decisions
            )
    label = stage if diagnostic else f"part-{part}"
    if interim:
        label += "-interim"
    opponents = (
        ["conventional-diagnostic", "deterministic-ecostream", "flink-autoscaler"]
        if stage == "pilot"
        else sorted({policy for _, policy in groups} - {"ecostream"})
    )
    contrasts = [("ecostream", opponent) for opponent in opponents]
    if part == 1 or stage == "deadline-diagnostic":
        contrasts = []
    result = analyze([evidence[name] for name in assignments], contrasts, assigned=assignments)
    if stage == "deadline-diagnostic":
        result["diagnostic_probe_pairs"] = [
            {"seed": seed, **counts} for seed, counts in sorted(probe_pairs.items()) if len(counts) == 2
        ]
    for contrast in result["contrasts"]:
        left, right = contrast["contrast"]
        left_blocks = {
            config["seed"]
            for config in assignments.values()
            if config["policy"] == left and not config["ablation"]
        }
        right_blocks = {
            config["seed"]
            for config in assignments.values()
            if (f"{config['policy']}/{config['ablation']}" if config["ablation"] else config["policy"])
            == right
        }
        outside_scope = len(left_blocks - right_blocks)
        contrast["unmatched_blocks"] -= outside_scope
        contrast["blocks_outside_contrast_scope"] = outside_scope
    write_atomic_json(plan / f"analysis-{label}.json", result)
    wall = (max(ends) - min(starts)).total_seconds()
    lines = [
        f"# EcoStream {label} results",
        "",
        "Shared model for the LLM arms is Gemma 4 12B Instruct Q4_0 on the local RTX 4090.",
        f"Verified assignments: {len(assignments)}. Elapsed wall time: {wall / 3600:.2f} h.",
        f"Median episode time: {median(durations) / 60:.2f} min.",
        "",
        "| Workload / scenario | Policy | Passes | p99, ms | Probes | Valid / total calls | Median call, s |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for (scenario, policy), group in sorted(groups.items()):
        calls = group["calls"]
        valid = [call["elapsed_seconds"] for call in calls if call.get("status") == "ok"]
        latency = f"{median(group['p99']):.0f}" if group["p99"] else "—"
        call = f"{median(valid):.2f}" if valid else "—"
        lines.append(
            f"| {scenario.replace('_', ' ')} | {policy} | {group['passes']} / {group['runs']} | "
            f"{latency} | {group['probes']} | "
            f"{len(valid)} / {len(calls)} | {call} |"
        )
    lines.extend(
        ["", "A pass requires correct output, backlog clearance, allocation coverage and p99 ≤ 1 s."]
    )
    if diagnostic:
        lines.append(f"Independently replayed outputs and p99 for {verified_traces}/{len(assignments)} runs.")
        lines.append("The no-change feasibility pilot measures diagnostic overhead and service behavior.")
    if stage == "deadline-diagnostic":
        if interim:
            lines.append("This interim report includes only matched traces with both assignments sealed.")
        pairs = result["diagnostic_probe_pairs"]
        if pairs:
            eco = sum(row["ecostream"] for row in pairs)
            conventional = sum(row["conventional-diagnostic"] for row in pairs)
            pair_count = len(assignments) // 2
            lines.append(f"Both agents reached a decision on {len(pairs)}/{pair_count} paired traces.")
            lines.append(
                f"On those traces EcoStream made {eco} probes and the conventional agent made {conventional}."
            )
        else:
            lines.append("No matched trace produced a decision from both agents.")
    elif part == 1:
        lines.append("Part 1 is a descriptive progress report. Formal contrasts use both parts together.")
    (plan / f"supervisor-{label}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "plan",
            "plan-bracket",
            "plan-pressure-repeat",
            "plan-deadline-diagnostic",
            "fit",
            "fit-fixed",
            "draft-deadline",
            "freeze-main",
            "report",
            "report-deadline",
            "report-main",
        ),
    )
    parser.add_argument("--part", type=int, choices=(1, 2))
    parser.add_argument("--interim", action="store_true")
    parser.add_argument("--protocol", type=Path)
    parser.add_argument("--settings", type=Path)
    args = parser.parse_args()
    if args.command == "plan":
        schedules()
    elif args.command == "plan-bracket":
        pressure_bracket()
    elif args.command == "plan-pressure-repeat":
        pressure_bracket(repeat=True)
    elif args.command == "plan-deadline-diagnostic":
        deadline_diagnostic_schedule()
    elif args.command == "fit":
        fit()
    elif args.command == "fit-fixed":
        fit_fixed()
    elif args.command == "draft-deadline":
        print(deadline_protocol())
    elif args.command == "freeze-main":
        if args.settings is None:
            parser.error("freeze-main requires calibrated held-out settings via --settings")
        freeze_main(args.protocol or deadline_protocol(), args.settings)
    elif args.command == "report":
        report("pilot")
    elif args.command == "report-deadline":
        report("deadline-diagnostic", interim=args.interim)
    elif args.part is None:
        parser.error("report-main requires --part")
    elif args.interim and args.part != 1:
        parser.error("--interim requires main part 1")
    else:
        report("main", args.part, args.interim)

"""Minimal command-line entry point for validation and provenance inspection."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from uuid import uuid4

import yaml

from .models import RunManifest
from .provenance import sha256_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ecostream")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate-manifest", help="validate a run manifest")
    validate.add_argument("path", type=Path)
    digest = subparsers.add_parser("sha256", help="hash a file")
    digest.add_argument("path", type=Path)
    check = subparsers.add_parser("check", help="run a tiny nominal Kafka-to-Flink oracle check")
    check.add_argument(
        "--query", choices=("aggregation", "join", "stateful-window", "ysb-external"), default="aggregation"
    )
    episode = subparsers.add_parser("episode", help="run one explicitly configured live episode")
    episode.add_argument("config", type=Path)
    batch = subparsers.add_parser("run-plan", help="run an explicitly bounded slice of a generated plan")
    batch.add_argument("plan", type=Path)
    batch.add_argument("--start", type=int, default=0)
    selection = batch.add_mutually_exclusive_group(required=True)
    selection.add_argument("--count", type=int)
    selection.add_argument("--part", type=int, choices=(1, 2), help="run one complete planned study part")
    batch.add_argument("--resume", action="store_true", help="skip sealed runs and replay interrupted runs")
    for command in (check, episode, batch):
        command.add_argument("--output", type=Path)
        command.add_argument("--context", default="k3d-ecostream")
        command.add_argument("--wsl-distro", default="EcoStreamUbuntu" if sys.platform == "win32" else None)
        command.add_argument("--image", default="ecostream/workloads:study")
        command.add_argument("--prometheus", default="http://127.0.0.1:9090")
    plan = subparsers.add_parser("plan", help="write single-episode YAMLs in randomized block order")
    plan.add_argument("protocol", type=Path)
    plan.add_argument("settings", type=Path)
    plan.add_argument("output", type=Path)
    readiness = subparsers.add_parser(
        "pilot-readiness", help="check the pilot plan and fitted models offline"
    )
    readiness.add_argument("protocol", type=Path)
    readiness.add_argument("settings", type=Path)
    fit = subparsers.add_parser("fit", help="fit and calibrate model tables from episode-level JSON rows")
    fit.add_argument("development", type=Path)
    fit.add_argument("calibration", type=Path)
    fit.add_argument("settings", type=Path)
    fit.add_argument("output", type=Path)
    profiles = subparsers.add_parser("profiles", help="export labeled profiling artifacts for model fitting")
    profiles.add_argument(
        "labels", type=Path, help="JSON map from run directory to independently checked hypothesis"
    )
    profiles.add_argument("settings", type=Path)
    profiles.add_argument("output", type=Path)
    fixed = subparsers.add_parser("tune-fixed", help="select fixed parallelism from matched development runs")
    fixed.add_argument("runs", type=Path, nargs="+")
    fixed.add_argument("--output", type=Path, required=True)
    analysis = subparsers.add_parser("analyze", help="analyze independent matched evaluation episodes")
    analysis.add_argument("runs", type=Path, nargs="*")
    analysis.add_argument(
        "--plan", type=Path, help="generated assignment directory, including unstarted runs"
    )
    analysis.add_argument("--runs-root", type=Path, default=Path("artifacts/runs"))
    analysis.add_argument(
        "--contrast",
        action="append",
        default=[],
        nargs=2,
        metavar=("LEFT", "RIGHT"),
        help="omit to reconcile the assignment ledger only",
    )
    analysis.add_argument("--output", type=Path, required=True)
    evidence = subparsers.add_parser("observed-checks", help="recompute all archived paced profiling checks")
    evidence.add_argument("root", type=Path)
    evidence.add_argument("--output", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "observed-checks":
        from .observed_checks import action_checks

        records = action_checks(args.root)
        if args.output:
            _write_json(args.output, records)
        else:
            print(json.dumps(records, indent=2))
        return 0
    if args.command == "validate-manifest":
        RunManifest.model_validate(json.loads(args.path.read_text(encoding="utf-8")))
        print("valid")
        return 0
    if args.command == "sha256":
        print(sha256_file(args.path))
        return 0
    if args.command in {"check", "episode"}:
        from .episode import ROOT, EpisodeConfig, run_episode
        from .kubernetes import Kube

        args_dict = (
            {"query": args.query, "fast_check": True}
            if args.command == "check"
            else yaml.safe_load(args.config.read_text(encoding="utf-8"))
        )
        config = EpisodeConfig.model_validate(args_dict)
        kubectl = ("wsl.exe", "-d", args.wsl_distro, "--", "kubectl") if args.wsl_distro else ("kubectl",)
        directory = args.output or ROOT / "artifacts/runs" / f"ec-{uuid4().hex[:16]}"
        summary = run_episode(config, directory, Kube(kubectl, args.context), args.image, args.prometheus)
        print(json.dumps({"directory": str(directory), "summary": summary}, indent=2, default=str))
        return 0 if summary["result"] in {"pass", "check_pass", "profile_complete"} else 1
    if args.command == "run-plan":
        from .episode import ROOT, EpisodeConfig, run_episode
        from .kubernetes import Kube
        from .protocol import pilot_readiness, read_assignments

        assigned = read_assignments(args.plan)
        order = list(assigned)
        if args.part:
            entries = json.loads((args.plan / "order.json").read_text(encoding="utf-8"))
            selected = [row["run_id"] for row in entries if row.get("part") == args.part]
            if not selected or args.start:
                raise ValueError("part selection requires a planned part and no starting index")
        else:
            if not 0 <= args.start < len(order) or args.count < 1 or args.start + args.count > len(order):
                raise ValueError("the requested index range falls outside the episode plan")
            selected = order[args.start : args.start + args.count]
        kubectl = ("wsl.exe", "-d", args.wsl_distro, "--", "kubectl") if args.wsl_distro else ("kubectl",)
        kube = Kube(kubectl, args.context)
        jobs = []
        workloads = {assigned[name]["query"] for name in selected}
        stage = [
            dict(config=c) for c in assigned.values() if c["query"] in workloads and c["split"] == "pilot"
        ]
        if any(r["config"]["provider"] != "deterministic" for r in stage):
            report = pilot_readiness(stage)
            if not report["model_checks_pass"]:
                raise ValueError("pilot preflight failed: " + " / ".join(report["issues"]))
        for name in selected:
            path = (args.output or ROOT / "artifacts/runs") / name
            if path.exists() and not args.resume:
                raise FileExistsError(path)
            config = EpisodeConfig.model_validate(assigned[name])
            jobs.append((config, path))
        if args.resume:
            from .batch import run_resumable

            if args.output is None:
                raise ValueError("--resume requires an explicit batch --output directory")
            return run_resumable(jobs, assigned, args.output, kube, args.image, args.prometheus)
        failed = False
        for config, path in jobs:
            summary = run_episode(config, path, kube, args.image, args.prometheus)
            print(json.dumps({"directory": str(path), "result": summary["result"]}), flush=True)
            if summary.get("cleanup_error"):
                return 1
            failed |= summary["result"] not in {"pass", "check_pass", "profile_complete"}
        return int(failed)
    if args.command in {"plan", "pilot-readiness"}:
        from .protocol import pilot_readiness, plan_study

        assignments = plan_study(
            yaml.safe_load(args.protocol.read_text(encoding="utf-8")),
            yaml.safe_load(args.settings.read_text(encoding="utf-8")),
        )
        if args.command == "pilot-readiness":
            report = pilot_readiness(assignments)
            print(json.dumps(report, indent=2))
            return 0 if report["model_checks_pass"] else 1
        args.output.mkdir(parents=True, exist_ok=False)
        files = []
        for row in assignments:
            filename = f"{row['run_id']}.yaml"
            (args.output / filename).write_text(yaml.safe_dump(row["config"]), encoding="utf-8")
            files.append({"config": filename, "run_id": row["run_id"], "order": row["order"]})
            if "part" in row:
                files[-1]["part"] = row["part"]
        _write_json(args.output / "order.json", files)
        print(f"Planned {len(assignments)} episodes")
        return 0
    if args.command == "fit":
        from .study_model import fit_model

        _write_json(
            args.output,
            fit_model(
                json.loads(args.development.read_text(encoding="utf-8")),
                json.loads(args.calibration.read_text(encoding="utf-8")),
                yaml.safe_load(args.settings.read_text(encoding="utf-8")),
            ),
        )
        return 0
    if args.command == "profiles":
        from .profiling import profile_row

        labels = json.loads(args.labels.read_text(encoding="utf-8"))
        settings = yaml.safe_load(args.settings.read_text(encoding="utf-8"))
        _write_json(
            args.output,
            [profile_row(Path(path), label, settings["query_cost"]) for path, label in labels.items()],
        )
        return 0
    if args.command == "tune-fixed":
        from .profiling import select_fixed

        _write_json(args.output, {"fixed_parallelism_by_workload": select_fixed(args.runs)})
        return 0
    if args.command == "analyze":
        from .protocol import analyze, read_assignments

        if bool(args.runs) == bool(args.plan):
            raise ValueError("supply a generated plan or explicit run directories")
        assigned = read_assignments(args.plan) if args.plan else None
        runs = [args.runs_root / name for name in assigned] if assigned is not None else args.runs
        _write_json(args.output, analyze(runs, [tuple(pair) for pair in args.contrast], assigned=assigned))
        return 0
    return 2


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        json.dump(value, output, indent=2, allow_nan=False)
        output.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())

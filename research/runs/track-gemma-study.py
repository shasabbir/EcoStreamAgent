"""Track sealed EcoStream runs while the live dispatcher advances independently."""

import argparse
import json
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

from ecostream.batch import _sealed, batch_lock
from ecostream.episode import EpisodeConfig
from ecostream.protocol import read_assignments
from ecostream.provenance import write_atomic_json
from main_run_paths import main_run_roots

ROOT = Path("artifacts/raw/gemma-study-20261211")
STAGES = (
    "development",
    "calibration",
    "pilot",
    "intervention-check",
    "nominal-coverage",
    "adaptive-rescale",
    "idempotent-rescale",
    "adaptive-pressure",
    "fixed-tuning-base",
    "fixed-tuning",
    "adaptive-development-sweep",
    "adaptive-pressure-80",
    "adaptive-pressure-85",
    "adaptive-pressure-85-repeat",
    "deadline-diagnostic",
    "main-action-development",
    "action-readiness-repeat",
    "terminal-telemetry-check",
    "native-transport-check",
    "checkpoint-action-calibration",
    "worker-native-readiness",
    "worker-action-calibration",
    "native-coverage-readiness",
    "traffic-action-calibration",
    "load-skew-readiness",
    "load-skew-action-calibration",
    "rescale-checkpoint-replay",
    "worker-checkpoint-calibration",
    "load-skew-checkpoint-replay",
    "load-skew-checkpoint-calibration",
    "sink-capacity-readiness",
    "sink-capacity-lane-b",
    "deadline-rescale-lane-a",
    "deadline-rescale-lane-b",
    "main-parallel-qualification-a",
    "main-parallel-qualification-b",
    "main-sink-followup-a",
    "main-sink-followup-b",
    "main-release-calibration-a",
    "main-release-calibration-b",
    "main",
)
REPORTS = {
    "24-run supervisor report": "pilot/supervisor-pilot.md",
    "Intervention checks": "intervention-check/observed-checks.json",
    "Adaptive rescale checks": "adaptive-rescale/observed-checks.json",
    "Idempotent rescale checks": "idempotent-rescale/observed-checks.json",
    "Replay audit": "idempotent-rescale/replay-audit/index.json",
    "Worker-pressure checks": "adaptive-pressure/observed-checks.json",
    "Fixed baseline tuning": "fixed-tuning/selection.json",
    "Six-scenario development sweep": "adaptive-development-sweep/observed-checks.json",
    "80 ms worker-pressure checks": "adaptive-pressure-80/observed-checks.json",
    "85 ms worker-pressure checks": "adaptive-pressure-85/observed-checks.json",
    "Repeated 85 ms worker-pressure checks": "adaptive-pressure-85-repeat/observed-checks.json",
    "Three-workload diagnostic report": "deadline-diagnostic/supervisor-deadline-diagnostic.md",
    "Main action development profiles": "main-action-development/observed-checks.json",
    "16-key readiness repeat": "action-readiness-repeat/observed-checks.json",
    "Terminal telemetry check": "terminal-telemetry-check/observed-checks.json",
    "Native Kubernetes transport check": "native-transport-check/observed-checks.json",
    "Checkpoint action calibration": "checkpoint-action-calibration/observed-checks.json",
    "Worker degradation native-client readiness": "worker-native-readiness/observed-checks.json",
    "Worker action calibration": "worker-action-calibration/observed-checks.json",
    "Native-client readiness across other disturbances": "native-coverage-readiness/observed-checks.json",
    "Nominal and burst action calibration": "traffic-action-calibration/observed-checks.json",
    "16-key load-skew readiness": "load-skew-readiness/observed-checks.json",
    "Load-skew action calibration": "load-skew-action-calibration/observed-checks.json",
    "Pre-rescale checkpoint replay": "rescale-checkpoint-replay/observed-checks.json",
    "Worker calibration with pre-rescale checkpoints": "worker-checkpoint-calibration/observed-checks.json",
    "Load-skew replays with pre-rescale checkpoints": "load-skew-checkpoint-replay/observed-checks.json",
    "Load-skew calibration with pre-rescale checkpoints": "load-skew-checkpoint-calibration/observed-checks.json",
    "Sink delay capacity check": "sink-capacity-readiness/observed-checks.json",
    "Sink delay capacity check on the second testbed": "sink-capacity-lane-b/observed-checks.json",
    "Deadline rescale comparison": "deadline-rescale/results.md",
    "Deadline comparison cancellation": "deadline-rescale/canceled.json",
    "Main study parallel qualification": "progress/main-parallel-qualification.json",
    "Main sink follow-up, 16 keys": "main-sink-followup-a/observed-checks.json",
    "Main sink follow-up, 128 keys": "main-sink-followup-b/observed-checks.json",
    "Main release profiles, first testbed": "main-release-calibration-a/observed-checks.json",
    "Main release profiles, second testbed": "main-release-calibration-b/observed-checks.json",
    "Two-cluster benchmark": "secondary-testbed/paced-comparison/comparison.json",
    "Main-study Part 1 supervisor report": "main/supervisor-part-1.md",
    "Main-study combined supervisor report": "main/supervisor-part-2.md",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def terminal_record(path, config):
    summary = _sealed(path, EpisodeConfig.model_validate(config))
    manifest = read_json(path / "manifest.json")
    p99 = summary.get("p99_eligible_latency_ms")
    oracle = (summary.get("oracle") or {}).get("status")
    finished = datetime.fromisoformat(manifest["finished_at"])
    elapsed = (finished - datetime.fromisoformat(manifest["started_at"])).total_seconds()
    record = {
        "result": summary["result"],
        "p99_ms": p99,
        "oracle": oracle,
        "cleared": summary.get("cleared"),
        "allocation_complete": summary.get("resource_complete"),
        "service_pass": (
            oracle == "pass"
            and bool(summary.get("cleared"))
            and bool(summary.get("resource_complete"))
            and p99 is not None
            and p99 <= config["slo_ms"]
        ),
        "failure": summary.get("error") or summary.get("cleanup_error"),
        "seconds": elapsed,
        "finished_at": manifest["finished_at"],
        "run_source_hash": manifest["source_hash"],
        "calibration_snapshot": manifest["calibration_snapshot"],
        "model": manifest["model_version"],
    }
    if config["policy"] == "profiling" and (path / "actions.json").is_file():
        record["action_outcomes"] = [
            {key: action.get(key) for key in ("retained", "rollback", "failure_reason", "measurements")}
            for action in read_json(path / "actions.json")
        ]
    if config["split"] == "development" and config["scenario"] == "nominal":
        sizes = []
        if (path / "telemetry.jsonl").is_file():
            with (path / "telemetry.jsonl").open(encoding="utf-8") as telemetry:
                for line in telemetry:
                    size = json.loads(line).get("metrics", {}).get("checkpoint_state_bytes")
                    if size is not None:
                        sizes.append(size)
        record["checkpoint_samples"] = len(sizes)
        record["median_checkpoint_bytes"] = median(sizes) if sizes else None
    return record


def collect(root, previous, plans, verify_all=False):
    cached = {row["evidence"]: row for row in previous.get("runs", [])}
    rows, interrupted = [], {}
    deadline_canceled = (root / "deadline-rescale/canceled.json").is_file()
    for stage in STAGES:
        folder = root / stage
        order = folder / "order.json"
        if not order.is_file():
            continue
        stamp = order.stat().st_mtime_ns
        if stage not in plans or plans[stage][0] != stamp:
            try:
                parts = {row["run_id"]: row.get("part") for row in read_json(order)}
                plans[stage] = (stamp, read_assignments(folder), parts)
            except (FileNotFoundError, json.JSONDecodeError):
                continue  # Planning can create order.json between scans.
        _, assignments, parts = plans[stage]
        roots = main_run_roots(folder) if stage == "main" else {None: folder / "runs"}
        interrupted[stage] = sorted(
            p.name for runs in set(roots.values()) for p in (runs / "_interrupted").glob("ec-*")
        )
        for run, config in assignments.items():
            path = roots[parts[run]] / run
            evidence = path.relative_to(root).as_posix()
            row = {
                "stage": stage,
                "part": parts[run],
                "run_id": run,
                "evidence": evidence,
                **{key: config[key] for key in ("query", "scenario", "seed", "keys", "policy", "ablation")},
            }
            if config["policy"] == "profiling":
                row["profile_action"] = config["profile_action"]
            try:
                seal = (path / "sha256.json").stat()
            except FileNotFoundError:
                if deadline_canceled and stage.startswith("deadline-rescale-lane-"):
                    row["state"] = "canceled"
                    row["interrupted"] = path.exists()
                else:
                    row["state"] = "unsealed" if path.exists() else "pending"
            else:
                signature = [seal.st_mtime_ns, seal.st_size]
                prior = cached.get(evidence, {})
                if prior.get("seal") == signature and not verify_all:
                    row = prior
                else:
                    try:
                        row.update(terminal_record(path, config), state="verified", seal=signature)
                    except (OSError, ValueError, KeyError) as exc:
                        row.update(state="evidence-error", failure=str(exc))
            rows.append(row)
    lifecycle = root / "lifecycle.log"
    markers = lifecycle.read_text(encoding="utf-8").splitlines() if lifecycle.is_file() else []
    return {
        "runs": rows,
        "interrupted_attempts": interrupted,
        "last_milestone": markers[-1] if markers else "",
        "reports": {label: target for label, target in REPORTS.items() if (root / target).is_file()},
    }


def markdown(snapshot):
    stages = defaultdict(list)
    for row in snapshot["runs"]:
        label = f"Main Part {row['part']}" if row["stage"] == "main" else row["stage"]
        stages[label].append(row)
    lines = [
        "# EcoStream study progress",
        "",
        f"Updated {snapshot['updated_at']}",
        "",
        f"Latest dispatcher milestone — {snapshot['last_milestone']}",
        "",
        "| Stage | Verified / planned | Service passes | Matched groups | Unsealed | Evidence errors |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for label, rows in stages.items():
        states = Counter(row["state"] for row in rows)
        blocks = defaultdict(list)
        for row in rows:
            key = tuple(row[k] for k in ("query", "scenario", "keys", "seed"))
            blocks[key].append(row["state"] == "verified")
        passing = sum(row.get("service_pass", False) for row in rows)
        lines.append(
            f"| {label} | {states['verified']} / {len(rows)} | {passing} | "
            f"{sum(all(block) for block in blocks.values())} / {len(blocks)} | "
            f"{states['unsealed']} | {states['evidence-error']} |"
        )
    if not any(row["stage"] == "main" for row in snapshot["runs"]):
        lines.extend(["", "Main study is awaiting intervention validation and protocol freeze."])
    archived = sum(map(len, snapshot["interrupted_attempts"].values()))
    lines.extend(
        [
            "",
            f"Archived interrupted attempts — {archived}.",
            "Verified counts include failures. A matched group has evidence for every scheduled assignment.",
            "",
            "[Per-run evidence ledger](study-ledger.json)",
        ]
    )
    nominal = [row for row in stages.get("nominal-coverage", []) if row["state"] == "verified"]
    if nominal:
        lines.extend(
            [
                "",
                "## Nominal development measurements",
                "",
                "| Workload | Keys | Seed | p99, ms | Median checkpoint bytes | Service pass |",
                "|---|---:|---:|---:|---:|---|",
            ]
        )
        for row in nominal:
            latency = row["p99_ms"] if row["p99_ms"] is not None else "—"
            size = row["median_checkpoint_bytes"]
            lines.append(
                f"| {row['query']} | {row['keys']} | {row['seed']} | {latency} | "
                f"{size if size is not None else '—'} | {'Yes' if row['service_pass'] else 'No'} |"
            )
    for label, target in snapshot["reports"].items():
        lines.extend(["", f"[{label}](../{target})"])
    return "\n".join(lines) + "\n"


def track(root, watch, verify_all):
    progress = root / "progress"
    progress.mkdir(exist_ok=True, parents=True)
    ledger = progress / "study-ledger.json"
    dashboard = progress / "study-progress.md"
    plans = {}
    with batch_lock(progress / ".tracker.lock"):
        while True:
            previous = read_json(ledger) if ledger.is_file() else {}
            snapshot = collect(root, previous, plans, verify_all)
            snapshot["updated_at"] = previous.get("updated_at", "")
            if snapshot != previous or not dashboard.is_file() or verify_all:
                snapshot["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                temporary = dashboard.with_suffix(".tmp")
                temporary.write_text(markdown(snapshot), encoding="utf-8")
                try:
                    temporary.replace(dashboard)
                    write_atomic_json(ledger, snapshot)
                except PermissionError:
                    if not watch:
                        raise
                    time.sleep(30)
                    continue  # Retry if a viewer temporarily has the destination open on Windows.
            if not watch:
                print(dashboard.resolve())
                return
            if (
                any(row["stage"] == "main" for row in snapshot["runs"])
                and (root / "main/supervisor-part-2.md").is_file()
            ):
                return
            time.sleep(30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true")
    mode.add_argument("--verify-all", action="store_true")
    options = parser.parse_args()
    try:
        track(options.root, options.watch, options.verify_all)
    except RuntimeError as error:
        if not (options.watch and str(error).startswith("another dispatcher is using")):
            raise

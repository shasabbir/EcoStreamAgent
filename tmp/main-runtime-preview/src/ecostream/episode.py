"""The live single-episode entry point shared by study policies and smoke checks."""

from __future__ import annotations

import json
import re
import subprocess
import time
from bisect import bisect_right, insort
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .catalogue import CATALOGUE_VERSION, FeasibilityContext, catalogue_by_id
from .correctness import OracleResult
from .decision import QueryBudget
from .executor import GuardedExecutor
from .interpretation import INSTRUCTIONS, CompatibleProvider
from .kubernetes import FlinkEpisode, Kube, KubernetesConnectionError
from .measurement import bounded_observation, capture, collect_diagnostic, integrate
from .models import ActionProposal, CorrectnessStatus, RunManifest, RunStatus, utc_now
from .provenance import canonical_json, sha256_file, sha256_json, write_atomic_json, write_manifest
from .replay import ReplayClock, criteo_slice
from .scenarios import ScenarioKind
from .study_model import CHECKPOINT_FIRST_EXECUTOR, DIAGNOSTICS, StudyModel
from .supervisor import decide
from .workload import (
    WINDOW_MS,
    AuditRecord,
    EventRecord,
    check_acknowledgements,
    generate_trace,
    verify_outputs,
)

ROOT = Path(__file__).resolve().parents[2]
POLICIES = (
    "fixed",
    "flink-autoscaler",
    "numerical",
    "conventional-diagnostic",
    "deterministic-ecostream",
    "ecostream",
    "profiling",
)
ABLATIONS = (
    "deterministic_interpretation",
    "uncertainty_acquisition",
    "fixed_query_budget",
    "no_transition_cost",
    "average_transition_cost",
)
DELAYS = {
    "sink_throttling": "sink",
    "worker_degradation": "worker",
    "checkpoint_pressure": "checkpoint",
    "burst_with_sink_throttling": "sink",
}


class EpisodeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: Literal["aggregation", "join", "stateful-window", "ysb-external", "criteo"] = "aggregation"
    criteo_archive: str | None = None
    slice_start_seconds: int = Field(default=0, ge=0)
    replay_speed: int = Field(default=1, ge=1)
    seed: int = 104729
    scenario: ScenarioKind = ScenarioKind.NOMINAL
    policy: str = "fixed"
    split: Literal["check", "development", "calibration", "pilot", "held-out", "external", "transfer"] = (
        "check"
    )
    duration_seconds: int = Field(default=4, ge=1)
    warmup_seconds: int = Field(default=0, ge=0)
    alert_seconds: int | None = Field(default=None, ge=0)
    incident_seconds: int = Field(default=0, ge=0)
    clearance_seconds: int = Field(default=45, ge=10)
    verification_seconds: int = Field(default=20, ge=5)
    stability_seconds: int = Field(default=15, ge=5)
    rate: int = Field(default=12, ge=1)
    partitions: int = Field(default=2, ge=1, le=8)
    keys: int = Field(default=16, ge=1)
    aligned_progress_markers: bool = False
    diagnostic_only: bool = False
    adaptive_rescale: bool = False
    checkpoint_before_rescale: bool = False
    initial_parallelism: int = Field(default=2, ge=1, le=8)
    delay_ms: int = Field(default=50, ge=0, le=5000)
    slo_ms: int = Field(default=1000, gt=0)
    max_queries: int = Field(default=2, ge=0)
    max_query_delay_seconds: float = Field(default=30, ge=0)
    recovery_limit_seconds: float = Field(default=180, gt=0)
    host_cpu_cores: float = Field(default=24, gt=4)
    host_memory_mib: int = Field(default=32768, gt=8192)
    ablation: str | None = None
    model: str | None = None
    provider: str = "deterministic"
    provider_url: str | None = None
    provider_model: str | None = None
    profile_action: str = "no-change"
    fast_check: bool = False

    @model_validator(mode="after")
    def validate_protocol(self) -> EpisodeConfig:
        if self.diagnostic_only and (self.split != "pilot" or not self.model):
            raise ValueError("diagnostic feasibility requires a pilot and a scoped model")
        if self.policy not in POLICIES or (self.ablation and self.ablation not in ABLATIONS):
            raise ValueError("unknown policy or ablation")
        if self.query == "criteo":
            if self.aligned_progress_markers:
                raise ValueError("aligned progress markers apply only to generated traces")
            if self.split not in {"external", "transfer"} or not self.criteo_archive:
                raise ValueError("Criteo requires the pinned archive and a held-out external/transfer split")
            if self.scenario not in {
                ScenarioKind.NOMINAL,
                ScenarioKind.SINK_THROTTLING,
                ScenarioKind.WORKER_DEGRADATION,
                ScenarioKind.CHECKPOINT_PRESSURE,
            }:
                raise ValueError("use a runtime disturbance that preserves the replayed source trace")
        elif self.criteo_archive or self.replay_speed != 1 or self.slice_start_seconds:
            raise ValueError("replay settings apply only to Criteo")
        if self.fast_check and (self.split != "check" or self.scenario != ScenarioKind.NOMINAL):
            raise ValueError("fast feed is restricted to nominal checks")
        if self.warmup_seconds + self.incident_seconds > self.duration_seconds:
            raise ValueError("incident extends past the offered-load period")
        if self.alert_seconds is not None and self.alert_seconds >= self.duration_seconds:
            raise ValueError("the common alert must precede the end of traffic")
        if self.scenario != ScenarioKind.NOMINAL and not self.incident_seconds:
            raise ValueError("an injected scenario needs a positive incident duration")
        if self.policy not in {"fixed", "flink-autoscaler", "profiling"} and not self.model:
            raise ValueError("this policy requires a development/calibration model snapshot")
        if self.provider != "deterministic" and not (self.provider_url and self.provider_model):
            raise ValueError("the configured provider needs a URL and pinned model")
        if self.query == "ysb-external" and self.split not in {"check", "external", "transfer"}:
            raise ValueError("the external family is excluded from fitting and primary evaluation")
        if self.scenario == ScenarioKind.BURST_WITH_SINK_THROTTLING and self.split not in {
            "check",
            "held-out",
            "external",
            "transfer",
        }:
            raise ValueError("the combined incident is reserved for evaluation")
        if self.policy == "profiling" and self.split not in {"check", "development", "calibration"}:
            raise ValueError("forced profiling actions are restricted to development and calibration")
        if self.adaptive_rescale:
            profiling = (
                self.split in {"development", "calibration"}
                and self.policy == "profiling"
                and self.profile_action in {"no-change", "parallelism-4"}
            )
            evaluation = (
                self.split == "held-out" and self.checkpoint_before_rescale and self.model is not None
                and self.profile_action == "no-change"
            )
            if not (profiling or evaluation):
                raise ValueError("adaptive rescale requires an allowed profile or a calibrated held-out assignment")
        if self.checkpoint_before_rescale and not self.adaptive_rescale:
            raise ValueError("a pre-rescale checkpoint requires the adaptive executor")
        if self.profile_action == "escalate" or self.profile_action not in catalogue_by_id():
            raise ValueError("unknown profile action")
        return self

    @property
    def alert_at(self) -> int:
        return self.warmup_seconds if self.alert_seconds is None else self.alert_seconds

    def saved_config(self) -> dict[str, Any]:
        # Keep the assignment identifier and JSON schema of existing plans when using old pacing.
        exclude = {
            field
            for field in (
                "aligned_progress_markers",
                "diagnostic_only",
                "adaptive_rescale",
                "checkpoint_before_rescale",
            )
            if not getattr(self, field)
        }
        return self.model_dump(mode="json", exclude=exclude)


def _write(path: Path, contents: str) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(contents)


def _json(path: Path, value: Any) -> None:
    _write(path, canonical_json(value) + "\n")


def _source_hash() -> str:
    paths = subprocess.check_output(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "src",
            "infrastructure",
            "workloads",
            "pyproject.toml",
            "requirements.txt",
        ],
        cwd=ROOT,
        text=True,
    ).splitlines()
    return sha256_json(
        {name: sha256_file(ROOT / name) for name in sorted(set(paths)) if (ROOT / name).is_file()}
    )


def _p99(records: list[AuditRecord]) -> float | None:
    delays = sorted(record.arrived_ms - record.eligible_ms for record in records)
    return delays[ceil(0.99 * len(delays)) - 1] if delays else None


def _slo_violation_seconds(records: list[AuditRecord], threshold_ms: int) -> float:
    intervals = sorted(
        (row.eligible_ms + threshold_ms, row.arrived_ms)
        for row in records
        if row.arrived_ms - row.eligible_ms > threshold_ms
    )
    total = 0
    last_end = 0
    for start, end in intervals:
        total += max(0, end - max(start, last_end))
        last_end = max(last_end, end)
    return total / 1000


class AcknowledgedInputs:
    """Track the window frontier of broker-acknowledged input without rereading past records."""

    def __init__(self, path: Path, window_width: int) -> None:
        self.path, self.window_width = path, window_width
        self.offset = 0
        self.windows: list[int] = []
        self.counts: dict[int, int] = {}

    def observe(self, sample: dict[str, Any]) -> None:
        with self.path.open("rb") as handle:
            handle.seek(self.offset)
            while line := handle.readline():
                if not line.endswith(b"\n"):
                    break
                self.offset = handle.tell()
                if not line.startswith(b"SOURCE,"):
                    continue
                event, _ = EventRecord.acknowledged(line.decode("utf-8"))
                if event.kind == "watermark":
                    continue
                window = (event.event_ms // self.window_width + 1) * self.window_width - 1
                if window not in self.counts:
                    insort(self.windows, window)
                self.counts[window] = self.counts.get(window, 0) + 1
        frontier = sample["sink_watermark_ms"]
        if frontier is not None:
            sample["metrics"]["backlog"] = sum(
                self.counts[window] for window in self.windows[bisect_right(self.windows, frontier) :]
            )
            sample["backlog_basis"] = "broker acknowledgement minus sink watermark frontier"


class LiveVerifier:
    def __init__(
        self,
        runtime: FlinkEpisode,
        config: EpisodeConfig,
        trace: list[EventRecord],
        directory: Path,
        before: dict[str, Any],
        clock: ReplayClock,
    ) -> None:
        self.runtime, self.config, self.trace = runtime, config, trace
        self.directory, self.before = directory, before
        self.effective = False
        self.clock = clock
        self.safe = False

    def verify(self, proposal: ActionProposal, applied: dict[str, Any]) -> OracleResult:
        return self._verify("after-action", proposal, applied)

    def verify_rollback(self, proposal: ActionProposal, restored: dict[str, Any]) -> bool:
        result = self._verify("after-rollback", proposal, restored)
        return result.status == CorrectnessStatus.PASS and self.safe

    def _verify(self, label: str, proposal: ActionProposal, generation: dict[str, Any]) -> OracleResult:
        start = utc_now()
        time.sleep(self.config.verification_seconds)
        sample = capture(self.runtime)
        actual = [AuditRecord.parse(line) for line in self.runtime.sink_records().splitlines()]
        horizon = int(utc_now().timestamp() * 1000) - self.config.slo_ms
        result = verify_outputs(self.config.query, self.trace, actual, through_ms=self.clock.event(horizon))
        recent = [
            replace(record, eligible_ms=self.clock.wall(record.eligible_ms))
            for record in actual
            if record.arrived_ms >= start.timestamp() * 1000
        ]
        p99 = _p99(recent)
        metrics, baseline = sample["metrics"], self.before["metrics"]
        healthy = (
            sample["state"] == "RUNNING"
            and sample["lifecycle"] == "STABLE"
            and "failed_checkpoints" in metrics
            and metrics["failed_checkpoints"] <= baseline.get("failed_checkpoints", 0)
        )
        ack_tracker = AcknowledgedInputs(self.directory / "source.csv", WINDOW_MS[self.config.query])
        ack_tracker.observe(sample)
        measured = p99 is not None and 0 <= p99 <= self.config.slo_ms and "backlog" in metrics
        self.safe = healthy and measured and result.expected_count > 0
        self.effective = (
            self.safe
            and result.status == CorrectnessStatus.PASS
            and metrics["backlog"] <= baseline.get("backlog", 0)
            and (
                metrics["backlog"] < baseline.get("backlog", 0)
                or metrics.get("allocated_cpu", float("inf")) < baseline.get("allocated_cpu", 0)
            )
        )
        _json(
            self.directory / f"{label}-{proposal.proposal_id}.json",
            {
                "sample": sample,
                "oracle": asdict(result),
                "p99_ms": p99,
                "effective": self.effective,
                "hard_requirements_passed": self.safe,
                "generation": generation,
            },
        )
        return result


def run_episode(
    config: EpisodeConfig,
    directory: Path,
    kube: Kube,
    image: str,
    prometheus_url: str,
    *,
    resource_name: str | None = None,
) -> dict[str, Any]:
    model = None
    if config.model:
        model = StudyModel(json.loads(Path(config.model).read_text(encoding="utf-8")))
        checkpoint_model = model.bundle.get("executor") == CHECKPOINT_FIRST_EXECUTOR
        checkpoint_evaluation = config.split == "held-out" and config.adaptive_rescale
        if checkpoint_model != checkpoint_evaluation:
            raise ValueError("the fitted executor does not match this assignment")
        if bool(model.bundle.get("diagnostic_only")) != config.diagnostic_only:
            raise ValueError("assignment and fitted model disagree on diagnostic feasibility mode")
        if config.diagnostic_only and set(model.bundle["effects"]) != {"no-change"}:
            raise ValueError("diagnostic feasibility permits only the fitted no-change action")
        if (
            config.split in {"pilot", "held-out", "external", "transfer"}
            and config.seed in model.bundle["training_seeds"]
        ):
            raise ValueError("evaluation seed was used for development/calibration")
    provider = None
    if config.provider != "deterministic" and config.ablation != "deterministic_interpretation":
        provider = CompatibleProvider(config.provider_url, config.provider_model)
        if config.policy in {"ecostream", "conventional-diagnostic"}:
            identity = [provider.url, provider.model, sha256_json(INSTRUCTIONS)]
            if (
                not model
                or not model.bundle.get("provider_likelihoods")
                or model.bundle.get("provider_identity") != identity
            ):
                raise ValueError(
                    "hosted comparison needs likelihoods fitted for the assigned model and prompt"
                )
    if not re.fullmatch(r"ec-[a-z0-9-]{3,50}[a-z0-9]", directory.name):
        raise ValueError("run directory name must be a valid ec-* resource identifier")
    directory.mkdir(parents=True, exist_ok=False)
    runtime = FlinkEpisode(kube, resource_name or directory.name, image, prometheus_url)
    private = directory / "private"
    private.mkdir()
    if resource_name:
        write_atomic_json(private / "runtime.json", {"resource_name": resource_name})
    _json(private / "config.json", config.saved_config())
    manifest = RunManifest(
        run_id=directory.name,
        source_hash=_source_hash(),
        config_hash=sha256_json(
            {
                "episode": config.saved_config(),
                "image": image,
                "context": kube.command,
                "deployment": sha256_file(ROOT / "infrastructure/flink/base-deployment.yaml"),
            }
        ),
        container_digests={},
        workload=config.query,
        workload_seed=config.seed,
        scenario=config.scenario.value,
        policy=config.policy,
        policy_version="3",
        ablation=config.ablation,
        split=config.split,
        model_provider=config.provider if provider else "deterministic",
        model_version=config.provider_model if provider else "local-v1",
        prompt_hashes={"interpretation": sha256_json(INSTRUCTIONS)} if provider else {},
        hardware_manifest=str(ROOT / "research/environment/machine-manifest.json"),
        action_catalogue_version=CATALOGUE_VERSION,
        calibration_snapshot=sha256_file(Path(config.model)) if config.model else "none",
        evidence_locations=(
            "telemetry.jsonl",
            "source.csv",
            "sink.csv",
            "summary.json",
            "private/config.json",
        ),
        raw_output_location=str(directory),
        started_at=utc_now(),
        status=RunStatus.RUNNING,
    )
    write_manifest(directory / "manifest.json", manifest)
    summary: dict[str, Any] = {
        "result": "failed",
        "paired_block": [config.query, config.scenario.value, config.seed],
    }
    process = None
    interrupted = False
    try:
        if not config.fast_check:
            runtime.acquire_run_lock()
        # Determine terminal offsets before deployment. The relative trace is invariant across policies.
        if config.query == "criteo":
            relative, provenance = criteo_slice(
                Path(config.criteo_archive),
                config.slice_start_seconds,
                config.slice_start_seconds + config.duration_seconds * config.replay_speed,
                config.partitions,
            )
            _json(private / "replay.json", {**provenance, "speed": config.replay_speed})
        else:
            relative = list(
                generate_trace(
                    config.query,
                    config.seed,
                    0,
                    config.duration_seconds,
                    config.rate,
                    config.partitions,
                    config.keys,
                    (
                        config.scenario.value,
                        config.warmup_seconds,
                        config.warmup_seconds + config.incident_seconds,
                    ),
                    aligned_progress_markers=config.aligned_progress_markers,
                )
            )
        counts = Counter(event.partition for event in relative)
        runtime.prepare(
            config.query,
            [counts[i] for i in range(config.partitions)],
            ROOT / "infrastructure/flink/base-deployment.yaml",
            config.policy == "flink-autoscaler",
            config.initial_parallelism,
            adaptive_rescale=config.adaptive_rescale,
        )
        opening_sample = capture(runtime) if not config.fast_check else None
        width = WINDOW_MS[config.query]
        now_ms = int(time.time() * 1000)
        epoch = ((now_ms + 3000) // width + 1) * width
        if config.fast_check:
            epoch -= 2 * width
        trace = [replace(event, event_ms=event.event_ms + epoch) for event in relative]
        clock = ReplayClock(epoch, config.replay_speed)
        planned = directory / "offered.csv"
        _write(
            planned,
            "".join(
                event.producer_line(now_ms if config.fast_check else clock.wall(event.event_ms))
                for event in trace
            ),
        )
        runtime_start = datetime.fromtimestamp((now_ms if config.fast_check else epoch) / 1000, UTC)
        process = runtime.start_source(planned, directory / "source.csv", directory / "source.stderr")
        summary.update(
            _monitor(
                runtime, config, directory, runtime_start, trace, process, model, provider, opening_sample
            )
        )
        pod_ids = summary.pop("image_ids")
        manifest = manifest.model_copy(update={"container_digests": pod_ids})
    except KeyboardInterrupt:
        interrupted = True
        summary["result"] = "interrupted"
        raise
    except Exception as exc:
        summary["error"] = f"{type(exc).__name__}: {exc}"
        try:
            _json(directory / "failure-pods.json", kube.get("pods"))
            _json(directory / "failure-deployment.json", runtime.deployment())
            _write(
                directory / "failure-flink.log", kube.run("logs", f"deployment/{runtime.name}", "--tail=160")
            )
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            pass
    finally:
        if process and process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        try:
            runtime.cleanup()
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            summary["cleanup_error"] = type(exc).__name__
            summary["result"] = "failed"
        _json(directory / "summary.json", summary)
        success = summary["result"] in {"pass", "check_pass", "profile_complete"}
        write_manifest(
            directory / "manifest.json",
            manifest.model_copy(
                update={
                    "finished_at": utc_now(),
                    "status": (
                        RunStatus.INCOMPLETE
                        if interrupted
                        else RunStatus.COMPLETE
                        if success
                        else RunStatus.FAILED
                    ),
                }
            ),
        )
        if not interrupted:
            write_atomic_json(
                directory / "sha256.json",
                {
                    path.relative_to(directory).as_posix(): sha256_file(path)
                    for path in sorted(directory.rglob("*"))
                    if path.is_file()
                },
            )
    return summary


def _image_ids(runtime: FlinkEpisode) -> dict[str, str]:
    rows = runtime.kube.get("pods")["items"]
    return {
        f"{pod['metadata']['name']}/{row['name']}": row["imageID"]
        for pod in rows
        for row in pod["status"].get("containerStatuses", [])
        if row.get("imageID")
    }


def _monitor(
    runtime: FlinkEpisode,
    config: EpisodeConfig,
    directory: Path,
    start: datetime,
    trace: list[EventRecord],
    process: subprocess.Popen,
    model: StudyModel | None,
    provider: CompatibleProvider | None,
    opening_sample: dict | None = None,
) -> dict[str, Any]:
    clock = ReplayClock(round(start.timestamp() * 1000), config.replay_speed)
    end_offer_ms = clock.wall(trace[-1].event_ms)
    terminal = (time.time() if config.fast_check else end_offer_ms / 1000) + config.clearance_seconds
    offered_rates = Counter(
        (clock.wall(e.event_ms) - clock.origin_ms) // 1000 for e in trace if e.kind != "watermark"
    )
    control = DELAYS.get(config.scenario.value)
    active_delay = 0
    samples = [opening_sample] if opening_sample else []
    decisions = []
    interventions = []
    injection_events = []
    missed_samples = []
    injector_only_keys = {
        "scenario",
        "incident_seconds",
        "warmup_seconds",
        "delay_ms",
        "private_schedule",
        "parameters",
        "starts_at_second",
        "ends_at_second",
    }
    action_future = None
    decision_count = 0
    next_decision_at = 0.0
    deadline = time.monotonic() - 1
    zero_backlog_since = None
    finished_since = None
    finished_stable = False
    guard_recovery = config.split == "held-out" and config.adaptive_rescale
    previous_restarts = None
    stable_since = None
    images = {}
    local_cpu = time.process_time()
    ack_tracker = AcknowledgedInputs(directory / "source.csv", WINDOW_MS[config.query])
    with (
        (directory / "telemetry.jsonl").open("x", encoding="utf-8") as evidence,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        if opening_sample:
            evidence.write(canonical_json(opening_sample) + "\n")
        while time.time() < terminal:
            elapsed = (utc_now() - start).total_seconds()
            enabled = config.warmup_seconds <= elapsed < config.warmup_seconds + config.incident_seconds
            if control and active_delay != (config.delay_ms if enabled else 0):
                active_delay = config.delay_ms if enabled else 0
                runtime.set_delay(control, active_delay)
                injection_events.append(
                    {"at": utc_now().isoformat(), "control": control, "delay_ms": active_delay}
                )
            if process.poll() not in {0, None}:
                raise RuntimeError("Kafka source failed; see source.stderr")
            if action_future and action_future.done():
                detail, outcome = action_future.result()
                decisions.append(detail)
                if outcome:
                    interventions.append(outcome)
                action_future = None
                next_decision_at = time.monotonic() + 60
            if time.monotonic() < deadline:
                time.sleep(0.2)
                continue
            deadline = time.monotonic() + 5
            rate = offered_rates[int(elapsed)]
            try:
                sample = capture(runtime, rate if 0 <= elapsed < config.duration_seconds else 0)
            except (subprocess.TimeoutExpired, KubernetesConnectionError):
                missed = utc_now().isoformat()
                missed_samples.append(missed)
                zero_backlog_since = None
                finished_since = None
                _json(directory / f"sample-timeout-{len(missed_samples):04d}.json", {"captured_at": missed})
                continue
            ack_tracker.observe(sample)
            try:
                images.update(_image_ids(runtime))
            except (subprocess.TimeoutExpired, KubernetesConnectionError) as error:
                sample["errors"].append(f"image_ids: {type(error).__name__}")
            samples.append(sample)
            evidence.write(canonical_json(sample) + "\n")
            evidence.flush()
            if sample["state"] in {"FAILED", "FAILING"}:
                raise RuntimeError("Flink reported a failed job")
            if sample["state"] == "FINISHED" and process.poll() == 0 and not action_future:
                if config.fast_check:
                    break
                finished_since = finished_since or time.monotonic()
                if time.monotonic() - finished_since >= config.stability_seconds:
                    finished_stable = True
                    break
                continue
            finished_since = None
            if (
                process.poll() == 0
                and sample.get("backlog_basis")
                and sample["metrics"]["backlog"] == 0
                and sample["state"] == "RUNNING"
                and sample["lifecycle"] == "STABLE"
            ):
                zero_backlog_since = zero_backlog_since or time.monotonic()
                if not action_future and time.monotonic() - zero_backlog_since >= config.stability_seconds:
                    break
            else:
                zero_backlog_since = None
            if guard_recovery:
                restarts = sample["metrics"].get("restart_count")
                if restarts is None or sample["state"] != "RUNNING" or sample["lifecycle"] != "STABLE":
                    stable_since = None
                elif stable_since is None or restarts != previous_restarts:
                    stable_since = time.monotonic()
                previous_restarts = restarts
            decision_allowed = (
                elapsed >= config.alert_at
                and elapsed < config.duration_seconds
                and sample["state"] == "RUNNING"
                and sample["lifecycle"] == "STABLE"
                and sample["vertices"]
                and (not guard_recovery or (stable_since is not None and time.monotonic() - stable_since >= 60))
            )
            if (
                decision_allowed
                and not action_future
                and (model or config.policy == "profiling")
                and time.monotonic() >= next_decision_at
                and (not decision_count or (config.policy != "profiling" and not guard_recovery))
            ):
                decision_count += 1
                action_future = pool.submit(
                    _intervene,
                    runtime,
                    config,
                    directory,
                    trace,
                    list(samples),
                    model,
                    provider,
                    clock,
                )
                # Cooldown is enforced by the single decision cadence.
    if action_future:
        detail, outcome = action_future.result()
        decisions.append(detail)
        if outcome:
            interventions.append(outcome)
    _verify_public_records(decisions, injector_only_keys)
    end = utc_now()
    _json(directory / "private/injection-events.json", injection_events)
    _json(directory / "decisions.json", decisions)
    _json(directory / "actions.json", interventions)
    sink_text = runtime.sink_records()
    _write(directory / "sink.csv", sink_text)
    outputs = [AuditRecord.parse(line) for line in sink_text.splitlines()]
    source = (directory / "source.csv").read_text(encoding="utf-8")
    delivered = [EventRecord.acknowledged(line) for line in source.splitlines() if line.startswith("SOURCE,")]
    check_acknowledgements(trace, delivered)
    oracle = verify_outputs(config.query, (event for event, _ in delivered), outputs)
    finished = bool(samples and samples[-1]["state"] == "FINISHED" and process.poll() == 0)
    latency_records = [replace(row, eligible_ms=clock.wall(row.eligible_ms)) for row in outputs]
    p99 = _p99(latency_records)
    clear_at = max(end_offer_ms, max((row.arrived_ms for row in outputs), default=0)) / 1000
    processing_complete = (finished and (config.fast_check or finished_stable)) or (
        not finished
        and process.poll() == 0
        and zero_backlog_since is not None
        and time.monotonic() - zero_backlog_since >= config.stability_seconds
        and oracle.status == CorrectnessStatus.PASS
    )
    cleared = processing_complete and end.timestamp() <= terminal and clear_at <= terminal
    if cleared and finished and not config.fast_check:
        cleared = (
            end.timestamp() - clear_at >= config.stability_seconds
            and runtime.deployment()["status"]["jobStatus"]["state"] == "FINISHED"
        )
    after = min(utc_now(), datetime.fromtimestamp(terminal, UTC))
    accounting = integrate(samples, start, after)
    components = accounting["components"]
    cpu = sum(row["requested_cpu"] for row in components.values())
    resource_complete = (
        bool(components)
        and not missed_samples
        and not accounting["coverage_gaps"]
        and accounting["max_sample_gap_seconds"] <= (max(10, config.stability_seconds + 5) if cleared else 10)
    )
    correct = oracle.status == CorrectnessStatus.PASS and bool(delivered)
    slo_pass = p99 is not None and 0 <= p99 <= config.slo_ms
    intervention_failed = any(item["failure_reason"] for item in interventions)
    passed = (
        correct
        and cleared
        and not intervention_failed
        and (config.fast_check or (slo_pass and resource_complete))
    )
    result = ("check_pass" if config.split == "check" else "pass") if passed else "failed"
    if (
        config.policy == "profiling"
        and config.split in {"development", "calibration"}
        and correct
        and processing_complete
    ):
        result = "profile_complete"
    data_events = sum(event.kind != "watermark" for event in trace)
    return {
        "result": result,
        "oracle": asdict(oracle),
        "offered_events": data_events,
        "finished": finished,
        "processing_complete": processing_complete,
        "cleared": cleared,
        "p99_eligible_latency_ms": p99,
        "slo_pass": slo_pass,
        "violation_seconds": _slo_violation_seconds(latency_records, config.slo_ms),
        "backlog_clearance_seconds": max(0, clear_at - end_offer_ms / 1000) if cleared else None,
        "allocated_cpu_core_seconds_per_correct_event": cpu / data_events if result == "pass" else None,
        "accounting": accounting,
        "resource_complete": resource_complete,
        "telemetry_samples": len(samples),
        "missed_telemetry_samples": len(missed_samples),
        "prometheus_samples": sum(bool(row["prometheus_series"]) for row in samples),
        "local_cpu_seconds": time.process_time() - local_cpu,
        "last_checkpoint_seconds": next(
            (
                row["metrics"]["checkpoint_duration_ms"] / 1000
                for row in reversed(samples)
                if "checkpoint_duration_ms" in row["metrics"]
            ),
            None,
        ),
        "decisions": len(decisions),
        "image_ids": images,
        "action_attempts": len(interventions),
    }


def _verify_public_records(records: list[dict[str, Any]], private_keys: set[str]) -> None:
    pending: list[Any] = list(records)
    while pending:
        element = pending.pop()
        if isinstance(element, dict):
            if private_keys.intersection(element):
                raise ValueError("injector-only keys leaked into controller evidence")
            pending.extend(element.values())
        elif isinstance(element, list | tuple):
            pending.extend(element)


def _intervene(
    runtime: FlinkEpisode,
    config: EpisodeConfig,
    directory: Path,
    trace: list[EventRecord],
    samples: list[dict[str, Any]],
    model: StudyModel | None,
    provider: CompatibleProvider | None,
    clock: ReplayClock,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    from .kubernetes import AdaptiveRescaleRuntime, SavepointRuntime
    from .models import PredictedEffects

    sample = samples[-1]
    observation = bounded_observation(samples, uuid4().hex)
    context = FeasibilityContext(
        config.host_cpu_cores,
        config.host_memory_mib,
        slots_per_worker=sample["configuration"]["slots_per_worker"],
        source_parallelism=config.partitions,
        job_parallelism=sample["configuration"]["parallelism"],
    )
    if config.policy == "profiling":
        probe, costs = {}, {}
        for tool in DIAGNOSTICS:
            started, cpu = time.monotonic(), time.thread_time()
            try:
                probe[tool] = collect_diagnostic(runtime, tool, observation.topology.job_id)
            except (OSError, ValueError, RuntimeError, KeyError, subprocess.TimeoutExpired):
                probe[tool] = None
            costs[tool] = {"seconds": time.monotonic() - started, "cpu_seconds": time.thread_time() - cpu}
        detail = {
            "observation": observation.model_dump(mode="json"),
            "profile_tools": probe,
            "tool_costs": costs,
            "action": config.profile_action,
        }
        if provider:
            try:
                hint = provider.interpret(observation, set(probe), {}, 10)
                detail["provider"] = [asdict(hint)]
            except (OSError, RuntimeError, ValueError, TypeError, KeyError) as exc:
                detail["fallback"] = f"provider: {type(exc).__name__}"
        if config.profile_action == "no-change":
            detail.update(execution="no-mutation", alert_elapsed_seconds=config.alert_at)
            _json(directory / f"decision-{observation.observation_id}.json", detail)
            return detail, None
        action = catalogue_by_id()[config.profile_action]
        proposal = ActionProposal(
            proposal_id=uuid4().hex,
            action_id=action.action_id,
            kind=action.kind,
            requested_settings=dict(action.settings),
            catalogue_version=CATALOGUE_VERSION,
            predicted_effects=PredictedEffects(**dict.fromkeys(PredictedEffects.model_fields, 0)),
            predicted_operational_cost=0,
            transition_cost=0,
            preconditions=("profiling assignment",),
            evidence_ids=(observation.observation_id,),
            created_at=utc_now(),
            observation_id=observation.observation_id,
        )
    else:
        assert model is not None
        proposal, detail = decide(
            observation,
            lambda tool: collect_diagnostic(runtime, tool, observation.topology.job_id),
            context,
            model,
            "ecostream" if config.policy == "deterministic-ecostream" else config.policy,
            config.ablation,
            QueryBudget(config.max_queries, config.max_query_delay_seconds),
            config.recovery_limit_seconds,
            provider if config.policy != "deterministic-ecostream" else None,
        )
    detail["alert_elapsed_seconds"] = config.alert_at
    if proposal is None:
        detail["execution"] = "no-mutation"
        _json(directory / f"decision-{observation.observation_id}.json", detail)
        return detail, None
    verifier = LiveVerifier(runtime, config, trace, directory, sample, clock)
    runner = (
        AdaptiveRescaleRuntime(runtime, fresh_checkpoint=config.checkpoint_before_rescale)
        if config.adaptive_rescale
        else SavepointRuntime(runtime)
    )
    executor = GuardedExecutor(runner, verifier)
    outcome = executor.execute(proposal, catalogue_by_id()[proposal.action_id], observation, context)
    detail["proposal_id"] = proposal.proposal_id
    detail["execution"] = (
        "retained"
        if outcome.retained
        else (
            f"rollback-{outcome.rollback.value}" if outcome.rollback.value != "not_required" else "rejected"
        )
    )
    recorded = outcome.model_dump(mode="json")
    _json(directory / f"outcome-{proposal.proposal_id}.json", recorded)
    _json(directory / f"decision-{observation.observation_id}.json", detail)
    return detail, recorded

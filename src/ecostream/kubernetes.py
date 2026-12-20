"""Kubernetes and Flink operations for a single, isolated episode."""

from __future__ import annotations

import copy
import json
import re
import subprocess
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from uuid import uuid4

import requests
import yaml

from .catalogue import ActionSpec
from .models import ActionKind
from .provenance import canonical_json

BROKER = "kafka.ecostream.svc:9092"
JAR = "/opt/flink/usrlib/ecostream-workloads-0.1.0.jar"
NAMESPACE = "ecostream"


class KubernetesConnectionError(RuntimeError):
    """A transient failure to reach the local control plane."""


def wait_for(check: Callable[[], Any], timeout: float, label: str) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = check()
        except (subprocess.TimeoutExpired, KubernetesConnectionError):
            # Readiness polls may time out while the control plane replaces a job.
            # Retry observation within the existing deadline, without repeating the mutation.
            result = None
        if result:
            return result
        time.sleep(1)
    raise TimeoutError(f"timed out waiting for {label}")


class Kube:
    def __init__(self, command: tuple[str, ...], context: str) -> None:
        self.command = (*command, "--context", context, "-n", NAMESPACE)

    def run(self, *args: str, input_text: str | None = None, timeout: float = 20) -> str:
        result = subprocess.run(
            (*self.command, *args),
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
        if result.returncode:
            operation = " ".join(args[:2])
            stderr = result.stderr.strip()[-1200:]
            problem = (
                KubernetesConnectionError
                if "unable to connect to the server" in stderr.lower()
                else RuntimeError
            )
            raise problem(f"kubectl {operation} failed: {stderr}")
        return result.stdout

    def get(self, *args: str, timeout: float = 20) -> Any:
        return json.loads(self._read(*args, "-o", "json", timeout=timeout))

    def raw(self, path: str, timeout: float = 8) -> str:
        return self._read("--raw", path, timeout=timeout)

    def _read(self, *args: str, timeout: float) -> str:
        try:
            return self.run("get", *args, timeout=timeout)
        except KubernetesConnectionError:
            time.sleep(0.75)
            return self.run("get", *args, timeout=timeout)

    def create(self, resource: Mapping[str, Any]) -> None:
        self.run("create", "-f", "-", input_text=canonical_json(resource))


class FlinkEpisode:
    def __init__(self, kube: Kube, name: str, image: str, prometheus_url: str) -> None:
        self.kube = kube
        self.name = name
        self.image = image
        self.prometheus_url = prometheus_url
        self.producer = f"{name}-source"
        self.directory = f"/opt/flink/checkpoints/episodes/{name}"
        self.owned: list[tuple[str, str]] = []
        self.source_parallelism = 1

    def acquire_run_lock(self) -> None:
        name = "ecostream-active-episode"
        self.kube.create(
            {
                "apiVersion": "coordination.k8s.io/v1",
                "kind": "Lease",
                "metadata": {"name": name},
                "spec": {"holderIdentity": self.name},
            }
        )
        self.owned.append(("lease", name))

    def prepare(
        self,
        query: str,
        offsets: list[int],
        template: Path,
        autoscaler: bool,
        parallelism: int,
        *,
        adaptive_rescale: bool = False,
    ) -> None:
        self.source_parallelism = len(offsets)
        self.kube.run(
            "exec",
            "kafka-0",
            "--",
            "/opt/kafka/bin/kafka-topics.sh",
            "--bootstrap-server",
            BROKER,
            "--create",
            "--topic",
            self.name,
            "--partitions",
            str(len(offsets)),
            "--replication-factor",
            "1",
            "--config",
            "retention.ms=86400000",
        )
        self.kube.create(
            {
                "apiVersion": "v1",
                "kind": "Pod",
                "metadata": {"name": self.producer, "labels": {"ecostream-run": self.name}},
                "spec": {
                    "restartPolicy": "Never",
                    "terminationGracePeriodSeconds": 3,
                    "automountServiceAccountToken": False,
                    "containers": [
                        {
                            "name": "producer",
                            "image": self.image,
                            "imagePullPolicy": "Never",
                            "command": ["/bin/sleep", "infinity"],
                            "resources": {
                                "requests": {"cpu": "500m", "memory": "512Mi"},
                                "limits": {"cpu": "1", "memory": "768Mi"},
                            },
                            "volumeMounts": [{"name": "state", "mountPath": "/opt/flink/checkpoints"}],
                        }
                    ],
                    "volumes": [{"name": "state", "persistentVolumeClaim": {"claimName": "flink-state"}}],
                },
            }
        )
        self.owned.append(("pod", self.producer))
        self.kube.run("wait", "--for=condition=Ready", f"pod/{self.producer}", "--timeout=90s", timeout=100)
        self.kube.run("exec", self.producer, "--", "mkdir", "-p", self.directory)
        deployment = yaml.safe_load(template.read_text(encoding="utf-8"))
        deployment["metadata"]["name"] = self.name
        spec = deployment["spec"]
        spec["image"] = self.image
        spec["imagePullPolicy"] = "Never"
        spec["job"].update(
            state="running",
            parallelism=parallelism,
            upgradeMode="savepoint",
            args=[
                "--query",
                query,
                "--kafka-broker",
                BROKER,
                "--kafka-topic",
                self.name,
                "--end-offsets",
                ",".join(map(str, offsets)),
                "--audit-directory",
                self.directory,
            ],
        )
        spec["flinkConfiguration"].update(
            {
                "state.checkpoints.dir": f"file://{self.directory}/checkpoints",
                "execution.checkpointing.savepoint-dir": f"file://{self.directory}/savepoints",
                "job.autoscaler.enabled": str(autoscaler).lower(),
                "job.autoscaler.scaling.enabled": str(autoscaler).lower(),
                "job.autoscaler.metrics.window": "1 min",
                "job.autoscaler.stabilization.interval": "1 min",
                "job.autoscaler.target.utilization": "0.7",
                "job.autoscaler.target.utilization.boundary": "0.1",
                "job.autoscaler.restart.time": "2 min",
                "job.autoscaler.catch-up.duration": "5 min",
                "job.autoscaler.scaling.effectiveness.detection.enabled": "true",
                "job.autoscaler.vertex.min-parallelism": "2",
                "job.autoscaler.vertex.max-parallelism": "8",
                "job.autoscaler.quota.cpu": "12",
                "job.autoscaler.quota.memory": "16g",
            }
        )
        if adaptive_rescale:
            spec["flinkConfiguration"].update(
                {
                    "jobmanager.scheduler": "adaptive",
                    "jobmanager.adaptive-scheduler.resource-stabilization-timeout": "1 s",
                    "jobmanager.adaptive-scheduler.scaling-interval.min": "0 s",
                }
            )
        self.kube.create(deployment)
        self.owned.append(("flinkdeployment", self.name))
        self.wait_ready(150)

    def start_source(self, trace: Path, output: Path, errors: Path) -> subprocess.Popen:
        with trace.open("rb") as stream, output.open("xb") as audit, errors.open("xb") as stderr:
            return subprocess.Popen(
                (
                    *self.kube.command,
                    "exec",
                    "-i",
                    self.producer,
                    "--",
                    "java",
                    "-Xmx256m",
                    "-cp",
                    JAR,
                    "org.ecostream.workloads.EpisodeProducer",
                    BROKER,
                    self.name,
                ),
                stdin=stream,
                stdout=audit,
                stderr=stderr,
            )

    def deployment(self) -> dict[str, Any]:
        return self.kube.get("flinkdeployment", self.name)

    def wait_ready(self, timeout: float, generation: int = 1) -> dict[str, Any]:
        def ready() -> dict[str, Any] | None:
            resource = self.deployment()
            status = resource.get("status", {})
            state = status.get("jobStatus", {}).get("state")
            if state in {"FAILED", "FAILING"} or status.get("error"):
                raise RuntimeError(f"Flink {self.name} reports {state or 'an error'}")
            if (
                status.get("observedGeneration", 0) >= generation
                and status.get("lifecycleState") == "STABLE"
                and state in {"RUNNING", "FINISHED"}
            ):
                return resource
            return None

        return wait_for(ready, timeout, "a stable Flink generation")

    def _rest_url(self, path: str) -> str:
        prefix = f"/api/v1/namespaces/{NAMESPACE}/services/http:{self.name}-rest:8081/proxy"
        return f"{prefix}/{path}"

    def rest(self, path: str) -> Any:
        return json.loads(self.kube.raw(self._rest_url(path)))

    def trigger_checkpoint(self, job_id: str) -> int:
        path = f"jobs/{job_id}/checkpoints"
        response = self.kube.run(
            "create",
            "--raw",
            self._rest_url(path),
            "-f",
            "-",
            input_text='{"checkpointType":"CONFIGURED"}',
            timeout=8,
        )
        trigger = json.loads(response)["request-id"]
        if not isinstance(trigger, str) or not re.fullmatch(r"[a-f0-9]{32}", trigger):
            raise RuntimeError("Flink did not return a valid checkpoint trigger ID")

        def completed() -> int | None:
            result = self.rest(f"{path}/{trigger}")
            if result["status"]["id"] != "COMPLETED":
                return None
            operation = result["operation"]
            checkpoint = operation.get("checkpointId")
            if operation.get("failureCause") is not None or type(checkpoint) is not int or checkpoint < 1:
                raise RuntimeError("Flink failed to complete the pre-rescale checkpoint")
            return checkpoint

        return wait_for(completed, 20, "a new completed checkpoint")

    def update_job_requirements(self, job_id: str, requirements: dict) -> None:
        self.kube.run(
            "replace",
            "--raw",
            self._rest_url(f"jobs/{job_id}/resource-requirements"),
            "-f",
            "-",
            input_text=canonical_json(requirements),
        )

    def metrics(self, query: str) -> Any:
        response = requests.get(f"{self.prometheus_url}/api/v1/query", params={"query": query}, timeout=5)
        response.raise_for_status()
        return response.json()["data"]["result"]

    def patch(self, patch: dict[str, Any]) -> dict[str, Any]:
        reply = self.kube.run(
            "patch",
            "flinkdeployment",
            self.name,
            "--type=merge",
            "--patch",
            canonical_json(patch),
            "-o",
            "json",
        )
        return json.loads(reply)

    def sink_records(self) -> str:
        return self.kube.run(
            "exec",
            self.producer,
            "--",
            "find",
            self.directory,
            "-maxdepth",
            "1",
            "-type",
            "f",
            "-name",
            "sink-*.csv",
            "-exec",
            "cat",
            "{}",
            "+",
        )

    def set_delay(self, control: str, delay_ms: int) -> None:
        if control not in {"sink", "worker", "checkpoint"} or not 0 <= delay_ms <= 5000:
            raise ValueError("unrecognized runtime delay")
        target = f"{self.directory}/{control}-delay-ms"
        self.kube.run("exec", "-i", self.producer, "--", "tee", f"{target}.tmp", input_text=f"{delay_ms}\n")
        self.kube.run("exec", self.producer, "--", "mv", f"{target}.tmp", target)

    def cleanup(self) -> None:
        for kind, name in reversed(self.owned):
            self.kube.run("delete", kind, name, "--ignore-not-found", "--timeout=45s", timeout=50)


class SavepointRuntime:
    """Restricted catalogue operations. Restore uses the exact pre-action savepoint."""

    def __init__(self, episode: FlinkEpisode) -> None:
        self.episode = episode
        self.before: dict[str, Any] | None = None
        self.mutation_attempted = False

    def snapshot(self) -> dict[str, Any]:
        resource = self.episode.deployment()
        if (
            resource["status"].get("lifecycleState") != "STABLE"
            or resource["status"]["jobStatus"]["state"] != "RUNNING"
        ):
            raise RuntimeError("a live stable job is required for an intervention")
        self.mutation_attempted = False
        name = f"{self.episode.name}-rollback-{uuid4().hex[:8]}"
        self.episode.kube.create(
            {
                "apiVersion": "flink.apache.org/v1beta1",
                "kind": "FlinkStateSnapshot",
                "metadata": {"name": name},
                "spec": {
                    "backoffLimit": 0,
                    "jobReference": {"kind": "FlinkDeployment", "name": self.episode.name},
                    "savepoint": {"disposeOnDelete": False},
                },
            }
        )
        self.episode.owned.append(("flinkstatesnapshot", name))

        def new_savepoint() -> str | None:
            status = self.episode.kube.get("flinkstatesnapshot", name).get("status", {})
            state = status.get("state")
            if state in {"FAILED", "ABANDONED"}:
                raise RuntimeError(f"rollback savepoint {state.lower()}")
            return status.get("path") if state == "COMPLETED" else None

        path = wait_for(new_savepoint, 60, "a new rollback savepoint")
        self.before = {"spec": resource["spec"], "savepoint": path}
        return self.before

    def apply(self, action: ActionSpec) -> Mapping[str, Any]:
        if self.before is None:
            raise RuntimeError("an intervention requires a recorded rollback point")
        spec = copy.deepcopy(self.before["spec"])
        if action.kind == ActionKind.SET_PARALLELISM:
            spec["job"]["parallelism"] = action.settings["parallelism"]
        elif action.kind == ActionKind.SET_TASKMANAGER_PROFILE:
            spec["taskManager"]["resource"].update(
                cpu=action.settings["cpu_cores_each"],
                memory=f"{action.settings['memory_mib_each']}m",
            )
            # Native Flink allocates workers from slot demand.
            target = action.settings["taskmanagers"]
            parallelism = max(spec["job"]["parallelism"], self.episode.source_parallelism)
            slots = (parallelism + target - 1) // target
            if (parallelism + slots - 1) // slots != target:
                raise ValueError("worker count cannot be realized at the current job parallelism")
            spec["flinkConfiguration"]["taskmanager.numberOfTaskSlots"] = str(slots)
        elif action.kind == ActionKind.SET_CHECKPOINT_INTERVAL:
            spec["flinkConfiguration"]["execution.checkpointing.interval"] = (
                f"{action.settings['interval_ms']} ms"
            )
        else:
            raise ValueError("unsupported live action")
        current = self.episode.deployment()
        if current["spec"] != self.before["spec"] or current["status"]["jobStatus"]["state"] != "RUNNING":
            raise RuntimeError("live configuration changed since the rollback point was requested")
        self.mutation_attempted = True
        started = time.monotonic()
        patch = self.episode.patch(
            {
                "metadata": {"resourceVersion": current["metadata"]["resourceVersion"]},
                "spec": {
                    "job": spec["job"],
                    "taskManager": spec["taskManager"],
                    "flinkConfiguration": spec["flinkConfiguration"],
                },
            }
        )
        generation = patch["metadata"]["generation"]
        observed = self.episode.wait_ready(action.max_transition_seconds, generation)
        if observed["status"]["jobStatus"]["state"] != "RUNNING":
            raise RuntimeError("job finished before the action could be verified")
        return {**action.settings, "generation": generation, "transition_seconds": time.monotonic() - started}

    def restore(self, snapshot: Mapping[str, Any]) -> Mapping[str, Any]:
        started = time.monotonic()
        previous = snapshot["spec"]
        spec = copy.deepcopy(previous)
        current = self.episode.deployment()
        job = spec["job"]
        status = current["status"]
        if status.get("lifecycleState") != "STABLE" or status.get("jobStatus", {}).get("state") != "RUNNING":
            nonce = current["spec"]["job"].get("savepointRedeployNonce", 0) or 0
            job.update(initialSavepointPath=snapshot["savepoint"], savepointRedeployNonce=nonce + 1)
        response = self.episode.patch(
            {"metadata": {"resourceVersion": current["metadata"]["resourceVersion"]}, "spec": spec}
        )
        generation = response["metadata"]["generation"]
        self.episode.wait_ready(180, generation)
        return {"generation": generation, "rollback_seconds": time.monotonic() - started}


class AdaptiveRescaleRuntime(SavepointRuntime):
    """Probe Flink's live resource requirements API with a guarded rollback point."""

    def __init__(self, episode: FlinkEpisode, *, fresh_checkpoint: bool = False) -> None:
        super().__init__(episode)
        self.fresh_checkpoint = fresh_checkpoint

    def snapshot(self) -> dict[str, Any]:
        snapshot = super().snapshot()
        job_id = self.episode.deployment()["status"]["jobStatus"]["jobId"]
        vertices = self.episode.rest(f"jobs/{job_id}")["vertices"]
        parallelism = {vertex["id"]: vertex["parallelism"] for vertex in vertices}
        sources = {vertex["id"] for vertex in vertices if vertex["name"].startswith("Source: kafka-episode")}
        original = self.episode.rest(f"jobs/{job_id}/resource-requirements")
        if not sources or not (parallelism.keys() - sources) or original.keys() != parallelism.keys():
            raise RuntimeError("cannot identify the complete adaptive job graph and its Kafka source")
        snapshot.update(
            job_id=job_id, original_requirements=original, parallelism=parallelism, sources=sources
        )
        if self.fresh_checkpoint:
            snapshot["pre_rescale_checkpoint"] = self.episode.trigger_checkpoint(job_id)
        return snapshot

    def _wait_parallelism(self, job_id: str, target: dict[str, int], timeout: float) -> None:
        def ready() -> bool:
            job = self.episode.rest(f"jobs/{job_id}")
            if job["state"] in {"FAILED", "CANCELED", "FINISHED"}:
                raise RuntimeError(f"adaptive rescale ended with job state {job['state']}")
            active = {v["id"]: v["parallelism"] for v in job["vertices"] if v["status"] == "RUNNING"}
            return job["state"] == "RUNNING" and active == target

        wait_for(ready, timeout, "adaptive rescale with all vertices running")

    def apply(self, action: ActionSpec) -> Mapping[str, Any]:
        if self.before is None or action.kind != ActionKind.SET_PARALLELISM:
            raise RuntimeError("adaptive rescale needs a saved job graph and a parallelism action")
        current = self.episode.deployment()
        job = current["status"]["jobStatus"]
        if (
            current["spec"] != self.before["spec"]
            or job["state"] != "RUNNING"
            or job["jobId"] != self.before["job_id"]
        ):
            raise RuntimeError("the running job changed since the rollback point")
        job_id = self.before["job_id"]
        original = self.before["parallelism"]
        desired = {
            v: p if v in self.before["sources"] else int(action.settings["parallelism"])
            for v, p in original.items()
        }
        if original == desired:
            raise RuntimeError("adaptive rescale has no target vertex to change")
        requirements = {v: {"parallelism": {"lowerBound": p, "upperBound": p}} for v, p in desired.items()}
        started = time.monotonic()
        self.mutation_attempted = True
        self.episode.update_job_requirements(job_id, requirements)
        self._wait_parallelism(job_id, desired, min(action.max_transition_seconds, 60))
        return {
            **action.settings,
            "job_id": job_id,
            "vertex_parallelism": desired,
            "transition_seconds": time.monotonic() - started,
            **(
                {"pre_rescale_checkpoint": self.before["pre_rescale_checkpoint"]}
                if self.fresh_checkpoint
                else {}
            ),
        }

    def restore(self, snapshot: Mapping[str, Any]) -> Mapping[str, Any]:
        started = time.monotonic()
        job_id = snapshot["job_id"]
        self.episode.update_job_requirements(job_id, snapshot["original_requirements"])
        self._wait_parallelism(job_id, snapshot["parallelism"], 60)
        return {"job_id": job_id, "rollback_seconds": time.monotonic() - started}

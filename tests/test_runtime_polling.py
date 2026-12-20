from subprocess import TimeoutExpired
from unittest.mock import Mock

import pytest

from ecostream.catalogue import catalogue_by_id
from ecostream.kubernetes import (
    AdaptiveRescaleRuntime,
    FlinkEpisode,
    Kube,
    KubernetesConnectionError,
    SavepointRuntime,
    wait_for,
)


def test_wait_for_retries_timed_out_observation(monkeypatch):
    monkeypatch.setattr("ecostream.kubernetes.time.sleep", lambda _: None)
    ready = Mock(side_effect=[TimeoutExpired("kubectl get", 0.5), None, {"generation": 2}])
    assert wait_for(ready, timeout=2, label="stable job") == {"generation": 2}
    assert ready.call_count == 3


def test_wait_for_preserves_terminal_job_failure():
    check = Mock(side_effect=RuntimeError("Flink job failed"))
    with pytest.raises(RuntimeError, match="Flink job failed"):
        wait_for(check, timeout=2, label="stable job")
    assert check.call_count == 1


def test_deployment_patch_works_with_native_windows_kubectl():
    kube = Mock()
    kube.run.return_value = '{"metadata":{"generation":2}}'
    episode = FlinkEpisode(kube, "ec-sample", "workload:study", "http://localhost:9090")
    assert episode.patch({"spec": {"job": {"parallelism": 4}}})["metadata"]["generation"] == 2
    kube.run.assert_called_once_with(
        "patch",
        "flinkdeployment",
        "ec-sample",
        "--type=merge",
        "--patch",
        '{"spec":{"job":{"parallelism":4}}}',
        "-o",
        "json",
    )


def test_local_socket_failure_retries_read(monkeypatch):
    monkeypatch.setattr("ecostream.kubernetes.time.sleep", lambda _: None)
    kube = Kube(("kubectl",), "local")
    mocked = Mock(side_effect=[KubernetesConnectionError("socket full"), '{"items":[]}'])
    monkeypatch.setattr(kube, "run", mocked)
    assert kube.get("pods") == {"items": []}
    assert mocked.call_count == 2


def test_checkpoint_waits_for_configured_snapshot(monkeypatch):
    kube = Mock()
    trigger = "a" * 32
    kube.run.return_value = '{"request-id":"' + trigger + '"}'
    episode = FlinkEpisode(kube, "ec-sample", "workload:study", "http://localhost:9090")
    rest = Mock(
        side_effect=[
            {"status": {"id": "IN_PROGRESS"}},
            {"status": {"id": "COMPLETED"}, "operation": {"checkpointId": 42}},
        ]
    )
    monkeypatch.setattr(episode, "rest", rest)
    monkeypatch.setattr("ecostream.kubernetes.time.sleep", lambda _: None)
    assert episode.trigger_checkpoint("job") == 42
    kube.run.assert_called_once_with(
        "create",
        "--raw",
        "/api/v1/namespaces/ecostream/services/http:ec-sample-rest:8081/proxy/jobs/job/checkpoints",
        "-f",
        "-",
        input_text='{"checkpointType":"CONFIGURED"}',
        timeout=8,
    )
    assert rest.call_count == 2
    rest.assert_called_with(f"jobs/job/checkpoints/{trigger}")


def test_adaptive_rescale_keeps_kafka_source_fixed_and_restores_original_bounds(monkeypatch):
    episode = Mock()
    spec = {"job": {"parallelism": 2}}
    episode.deployment.return_value = {
        "spec": spec,
        "status": {"jobStatus": {"state": "RUNNING", "jobId": "job"}},
    }
    vertices = [
        {
            "id": "source",
            "name": "Source: kafka-episode -> Timestamps/Watermarks -> Filter",
            "parallelism": 4,
        },
        {"id": "worker", "name": "Map", "parallelism": 2},
    ]
    original = {
        "source": {"parallelism": {"lowerBound": 1, "upperBound": 4}},
        "worker": {"parallelism": {"lowerBound": 1, "upperBound": 2}},
    }
    episode.rest.side_effect = [{"vertices": vertices}, original]
    episode.trigger_checkpoint.return_value = 42
    runtime = AdaptiveRescaleRuntime(episode, fresh_checkpoint=True)

    def savepoint(self):
        self.before = {"spec": spec, "savepoint": "rollback-point"}
        return self.before

    monkeypatch.setattr(SavepointRuntime, "snapshot", savepoint)
    wait = Mock()
    monkeypatch.setattr(runtime, "_wait_parallelism", wait)
    snapshot = runtime.snapshot()
    result = runtime.apply(catalogue_by_id()["parallelism-4"])
    assert result["vertex_parallelism"] == {"source": 4, "worker": 4}
    assert result["pre_rescale_checkpoint"] == 42
    episode.trigger_checkpoint.assert_called_once_with("job")
    episode.update_job_requirements.assert_called_once_with(
        "job",
        {v: {"parallelism": {"lowerBound": 4, "upperBound": 4}} for v in ("source", "worker")},
    )
    runtime.restore(snapshot)
    episode.update_job_requirements.assert_called_with("job", original)
    assert wait.call_args.args[:2] == ("job", {"source": 4, "worker": 2})

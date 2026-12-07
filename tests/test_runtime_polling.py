from subprocess import TimeoutExpired
from unittest.mock import Mock

import pytest

from ecostream.kubernetes import FlinkEpisode, Kube, KubernetesConnectionError, wait_for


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

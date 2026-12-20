from datetime import UTC, datetime
from unittest.mock import Mock

from ecostream.batch import run_resumable
from ecostream.episode import EpisodeConfig
from ecostream.provenance import sha256_file, write_atomic_json


def test_resume_preserves_sealed_failure_and_replays_only_interrupted_episode(tmp_path, monkeypatch):
    root = tmp_path / "runs"
    configs = [EpisodeConfig(seed=seed) for seed in (1, 2)]
    jobs = [(config, root / f"ec-{config.seed:016x}") for config in configs]
    assigned = {path.name: config.saved_config() for config, path in jobs}
    kube = Mock(command=("kubectl", "unit-test"))
    kube.get.return_value = {"items": []}
    executed = []

    def episode(config, path, *_args, resource_name):
        executed.append(config.seed)
        owner = {"resource_name": resource_name}
        write_atomic_json(path / "private/runtime.json", owner)
        write_atomic_json(path / "private/config.json", config.saved_config())
        if config.seed == 2 and executed.count(2) == 1:
            kube.run.return_value = '{"spec":{"holderIdentity":"' + resource_name + '"}}'
            return {"result": "failed", "cleanup_error": "power loss"}
        now = datetime.now(UTC).isoformat()
        write_atomic_json(
            path / "manifest.json",
            {
                "run_id": path.name,
                "status": "failed",
                "started_at": now,
                "finished_at": now,
                "source_hash": "a" * 64,
                "config_hash": "b" * 64,
                "container_digests": {},
                "workload": "aggregation",
                "workload_seed": config.seed,
                "scenario": "nominal",
                "policy": "fixed",
                "policy_version": "3",
                "model_provider": "deterministic",
                "model_version": "local-v1",
                "prompt_hashes": {},
                "hardware_manifest": "unit",
                "action_catalogue_version": "unit",
                "calibration_snapshot": "none",
                "evidence_locations": ["summary.json"],
                "split": "check",
                "raw_output_location": str(path),
            },
        )
        summary = {"result": "failed"}
        write_atomic_json(path / "summary.json", summary)
        hashes = {p.relative_to(path).as_posix(): sha256_file(p) for p in path.rglob("*") if p.is_file()}
        write_atomic_json(path / "sha256.json", hashes)
        return summary

    monkeypatch.setattr("ecostream.batch.run_episode", episode)
    monkeypatch.setattr("ecostream.batch._source_hash", lambda: "unit")
    assert run_resumable(jobs, assigned, root, kube, "unit", "http://unit") == 1
    before = sha256_file(jobs[0][1] / "sha256.json")
    assert run_resumable(jobs, assigned, root, kube, "unit", "http://unit") == 1
    assert executed == [1, 2, 2]
    assert sha256_file(jobs[0][1] / "sha256.json") == before
    interrupted = next((root / "_interrupted").iterdir())
    assert (interrupted / "private/runtime.json").is_file()
    assert any(c.args[:3] == ("delete", "lease", "ecostream-active-episode") for c in kube.run.call_args_list)

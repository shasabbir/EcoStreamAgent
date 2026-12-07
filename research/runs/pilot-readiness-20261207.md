# Results of the 24-episode pilot preflight

**Status: blocked.** The six matched pilot blocks are generated and contain 24 assignments. The two healthy join replays passed. Development at the same operating point did not establish two faults favoring different feasible responses. The Hydrogen endpoint returned HTTP 503 `UNAVAILABLE` with a high-demand message on repeated inference requests. The authenticated model lookup succeeded. No labeled Hydrogen responses were available for fitting.

## Fault development

All eight assignments were attempted on the direct Windows Kubernetes client, with the original seeds, six-minute paced traces, aligned markers, no-change and parallelism 2 to 4 assignments, and 1,000 ms whole-episode p99 target. The action transport was corrected after the first direct-client pair. The earlier WSL attempts and setup failures remain in the raw folders.

| Fault | Seed | No-change whole-episode p99 | Rescale whole-episode p99 | Rescale verification and other evidence |
|---|---:|---:|---:|---|
| Sink delay | 610003 | 3,699 ms | 3,678 ms | Windows rejected the patch file path before applying the action. The earlier WSL attempt reached 1,961 ms in the verification window and then timed out during rollback. |
| Sink delay | 610004 | Unavailable | Unavailable | After correcting the Windows patch transport, scaling took 30.8 s. The action verification had an exact oracle match and p99 of 2,027 ms. The rollback verification had p99 of 4,627 ms. A subsequent socket error prevented the whole-episode measurement. The earlier WSL no-change run matched its oracle, cleared, and recorded 3,645 ms p99. |
| Worker slowdown | 610005 | 488 ms | 12,545 ms | Rescale took 31.8 s and was retained. Its verification window passed at 373 ms. The final join oracle matched 4,075 outputs. Allocation coverage was incomplete during transition. |
| Worker slowdown | 610006 | 43,784 ms | 8,105 ms | Rescale took 40.4 s and was retained. Its verification window passed at 346 ms. The final join oracle matched 3,962 outputs. Allocation coverage was incomplete during transition. During no change, the runtime reported a task restart and the oracle detected 344 duplicate outputs. The cause of that restart was not established. |

The action's post-transition verification interval and the episode-wide service target measure different periods. The accepted worker rescalings met the former and failed the latter. The sink action failed its own verification. These profiles do not establish a valid intervention comparator for both fault classes. Keep the 1,000 ms threshold, record transition and rollback delays, and revisit how an intervention can meet the service requirement before collecting the larger calibration matrix.

## Evidence and reproduction

- [Healthy run evidence](healthy-join-20261207.md) records the two passing 481 ms and 467 ms p99 results.
- [Original fault assignments](../../artifacts/raw/aligned-join-development-20261207/order.json), [direct-client execution map](../../artifacts/raw/join-fault-development-native-20261207/execution-map.json), and [verified fault summary](../../artifacts/raw/join-fault-development-native-20261207/verified-fault-summary.json) distinguish attempt, configuration and result. Earlier WSL outputs are under `artifacts/runs/` and `artifacts/raw/join-fault-development-retry-20261207/`.
- [Generated pilot order](../../artifacts/raw/hosted-pilot24-20261207/order.json) has six instances of each policy. None were launched. The preflight reports the missing fitted model at `artifacts/models/development-calibrated.json`.

Use `ecostream observed-checks <run-directory>` to verify stored hashes, exact acknowledgements and oracle output for sealed attempts with complete data. The runner now retries timeouts during readiness polling and retains missed telemetry samples in the evidence. The direct Windows client uses the same k3d API and a verified v1.31.5 Kubectl binary. The temporary kubeconfig was removed after the batch and the cluster was stopped.

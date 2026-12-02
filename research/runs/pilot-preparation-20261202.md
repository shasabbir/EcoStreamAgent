# Supervisor briefing and small-pilot runbook, 2 December 2026

Section IV of [the paper](../../paper/main.pdf) reports a live post-alert diagnostic rehearsal and two earlier guarded checkpoint changes. The study asks when diagnostic investigation improves the agent's eventual intervention on a running stream.

| Live run | Inputs | Exact outputs | Whole-episode p99 | Observed outcome |
| --- | ---: | ---: | ---: | --- |
| Join with 25 s of controlled sink delay, prescribed no change | 260 | 585/585 | 5,711 ms | Backlog cleared. Four of five probes returned a value in 0.58 s total. |
| Aggregation, prescribed 30 to 60 s checkpoint change, 100 s of traffic | 200 | 40/40 | 14,770 ms | Post-change p99 1,211 ms. Restoration lacked fresh output for latency verification. |
| Aggregation, same prescribed change, 165 s of traffic | 330 | 68/68 | 11,921 ms | Post-change p99 1,240 ms. Verified restoration at 816 ms with 52/52 outputs at the verification horizon. |

All three missed the 1,000 ms whole-episode target. The aggregation checks used the same seed, different traffic durations and different verifier revisions. The join observed one worker, which made the between-worker CPU diagnostic unavailable. The small live run held the configuration fixed. Its five calls were profiling probes. These results establish testbed behavior. Comparative agent benefits are an open experimental question.

## Reproduce the evidence

Run from the repository root with the project virtual environment. Raw outputs are local under `artifacts/runs/`. The checked-in [derived record](observed-checks-20261202.json) includes each source revision and checksum-index digest.

```powershell
.\.venv\Scripts\ecostream.exe observed-checks artifacts/runs
.\.venv\Scripts\python.exe -m pytest
```

To repeat the new rehearsal during an available workstation window, start the local runtime, build the study image, run the configuration once, and stop the runtime. The CLI creates a new evidence directory per episode.

```powershell
.\infrastructure\start-local-runtime.ps1
.\infrastructure\build-study-image.ps1 -Image ecostream/workloads:study-r2
.\.venv\Scripts\ecostream.exe episode config/experiments/small-pilot-check.yaml --image ecostream/workloads:study-r2
.\infrastructure\stop-local-runtime.ps1
```

## Comparative pilot

The generated assignments are in [the saved order](../../artifacts/pilot-small-r2/order.json). One join workload, two incidents, three policies and three paired seeds give six matched blocks and 18 episodes. A common alert at 150 s admits supervisory decisions. The deterministic conventional policy takes the cheapest available diagnostic within budget. EcoStream selects by expected intervention value. Use the native autoscaler and the hosted-interpreter comparison in their designated main-study arms.

1. Verify that source and sink sustain the planned rate without injection. Establish in development that the two injected conditions can produce overlapping visible symptoms and some feasible interventions with different outcomes. The rehearsal used four events/s and two partitions. The pilot settings start at 24 events/s and four partitions.
2. Assign disjoint development and calibration seeds before collecting profiles. Keep every attempted profile, including failures. Independently check the operational label against the recorded runtime behavior before adding its directory to the split's JSON map. Each map has the form `{"artifacts/runs/ec-...": "sink_throttling"}`.
3. Check per-action, per-hypothesis counts. With 80% one-sided coverage the implemented finite-sample rank needs at least four calibration assignments for a finite bound in each cell, provided the ranked residual is finite. Seven hypotheses imply at least 28 calibration assignments per changing action. State-conditioned estimates need four usable development profiles per cell plus measured variation in checkpoint size or backlog. A sparse cell falls back to its pooled estimate. Readiness also depends on a supported no-change option and a feasible, bounded alternative.
4. Export and fit the model after the labels are available. The following command inputs under `artifacts/labels` must come from the assigned live profiles.

```powershell
$cli = '.\.venv\Scripts\ecostream.exe'
$modelSettings = 'config/experiments/model-settings.yaml'
& $cli profiles artifacts/labels/development.json $modelSettings artifacts/models/dev-rows.json
& $cli profiles artifacts/labels/calibration.json $modelSettings artifacts/models/cal-rows.json
& $cli fit artifacts/models/dev-rows.json artifacts/models/cal-rows.json $modelSettings artifacts/models/development-calibrated.json
& $cli pilot-readiness config/experiments/pilot-small.yaml config/experiments/pilot-settings.example.yaml
```

The current preflight reports the missing fitted model. After the preflight passes and capacity and baseline checks are complete, execute the saved order in an available window. To regenerate it, run `ecostream plan config/experiments/pilot-small.yaml config/experiments/pilot-settings.example.yaml <new-directory>`. Preserve completed and failed run directories.

```powershell
& $cli run-plan artifacts/pilot-small-r2 --start 0 --count 18 --image ecostream/workloads:study-r2
$order = Get-Content -Raw artifacts/pilot-small-r2/order.json | ConvertFrom-Json
$runs = @($order | ForEach-Object { Join-Path artifacts/runs $_.run_id })
& $cli analyze @runs --contrast deterministic-ecostream conventional-diagnostic --contrast deterministic-ecostream numerical --output artifacts/pilot-small-analysis.json
```

Report constrained success for all assignments and CPU differences on jointly successful pairs with their denominator. Inspect the before/after action recorded for each query. Reuse the join blocks if extending to 36 with exactly the same source, model, settings and seeds. For external replay, freeze the archive slices and pacing before opening the data. The adapter has fixture coverage and a built Java query. The pinned archive and hosted model have no measurements in this release.

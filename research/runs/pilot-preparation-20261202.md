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

## Current comparative pilot

The December 7 protocol starts with six join traces and four policies per trace. Stage two adds six numerical join episodes and 30 stateful-window episodes. Each seed is unique to its workload, fault and state size. The first 24 entries in the expanded order are identical to the first-stage plan. Analyze the six delayed numerical join comparisons as supplemental.

### Offline preparation

From the repository root, generate plans in fresh output directories. These commands only prepare assignments or inspect local evidence.

```powershell
$cli = '.\.venv\Scripts\ecostream.exe'
$dir = 'config/experiments'
& $cli plan "$dir/development-pairs.yaml" "$dir/development-hosted-settings.yaml" artifacts/dev-pairs
& $cli plan "$dir/pilot-60.yaml" "$dir/pilot-hosted-settings.yaml" artifacts/pilot-hosted-60
& $cli pilot-readiness "$dir/pilot-24.yaml" "$dir/pilot-hosted-settings.yaml"
```

The two hosted policies use the same pinned model, low reasoning effort, system prompt, initial observation, approved probe set and 30-second decision budget. The ignored root `.env` supplies `ECOSTREAM_LLM_API_KEY1` to the Gemini endpoint. Select key 2 or 3 manually by setting the process variable `ECOSTREAM_LLM_KEY_NAME` to the corresponding variable name. A process-level `ECOSTREAM_LLM_API_KEY` overrides that selection.

### Development and calibration

The eight join fault assignments have been attempted. The current preflight failed the action-preference check and repeatedly received HTTP 503 from the hosted model. See the [pilot readiness results](pilot-readiness-20261207.md) for the measured outcomes and remaining work.

The two healthy join replays on December 7 passed the 1,000 ms service target at 481 ms and 467 ms p99. The development and pilot settings now use the tested start-of-second progress markers. Use the aligned healthy replays as the healthy profiles and retain the original misses in the development record. [Run evidence](healthy-join-20261207.md).

1. The next join development stage runs entries 2 through 9 of the generated plan. Four fault traces are each run under no change and parallelism 2 to 4. Injection starts at 60 s, the alert arrives at 90 s, injection ends at 300 s and traffic continues to 360 s. Validate the hosted response schema, label the recorded behavior independently, and check outputs, clearance, whole-episode p99 and allocation coverage. If both faults favor the same response, report that outcome and revisit the fault setup before comparing agents.
2. Fit from separate development and calibration seeds. The ten assignments test the operating point. Additional labeled profiles must cover enabled actions and hypotheses, including successful first-call observations from the selected interpreter. Use the same prompt and endpoint for profiling and evaluation. At 80% one-sided coverage, a finite recovery bound needs at least four calibration assignments per action and hypothesis and a finite ranked residual. State-conditioned estimates require four usable development profiles per cell and variation in state. Preserve failed and incomplete assignments. Repeat the operating-point checks for the second workload before its pilot stage.
3. Map each profiling run directory to its independently checked hypothesis in the corresponding split file. Export and fit after collecting live evidence.

```powershell
$modelSettings = "$dir/model-settings.yaml"
& $cli profiles artifacts/labels/development.json $modelSettings artifacts/models/dev-rows.json
& $cli profiles artifacts/labels/calibration.json $modelSettings artifacts/models/cal-rows.json
& $cli fit artifacts/models/dev-rows.json artifacts/models/cal-rows.json $modelSettings artifacts/models/development-calibrated.json
& $cli pilot-readiness "$dir/pilot-24.yaml" "$dir/pilot-hosted-settings.yaml"
```

### Execution and reporting

After the live hold is lifted and development checks pass, the first 24 entries of the expanded plan form the initial pilot. Use a workload image built from the recorded source revision. After reviewing stage one, check readiness against `pilot-60.yaml` before running entries 24 through 59. Preserve the source, model snapshot and original assignments to combine stages. A changed model or source defines a new comparison.

For stage-one reporting, generate the 24-assignment plan and reconcile its manifest with the evidence root. An interrupted attempt counts against constrained success. Unstarted assignments remain visible. CPU differences use only jointly passing pairs. Report the number of such pairs alongside the estimate.

```powershell
& $cli plan "$dir/pilot-24.yaml" "$dir/pilot-hosted-settings.yaml" artifacts/pilot-hosted-24
& $cli analyze --plan artifacts/pilot-hosted-24 --runs-root artifacts/runs --contrast ecostream conventional-diagnostic --contrast ecostream deterministic-ecostream --contrast ecostream flink-autoscaler --output artifacts/pilot-hosted-24-analysis.json
```

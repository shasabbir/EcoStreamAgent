# EcoStream study plan for local Gemma

Both LLM policies use **Google Gemma 4 12B Instruct**, the official quantization-aware **4-bit Q4_0 GGUF**, served locally on the RTX 4090 with CUDA llama.cpp `b12005`. The model is shared by conventional diagnosis and EcoStream. The fixed, Flink autoscaler, numerical, and deterministic interpretation policies make no LLM calls. Both LLM arms use the same prompt, sampling settings, two-probe limit and 30-second decision budget.

The checkpoint is pinned at [Google's model revision](https://huggingface.co/google/gemma-4-12B-it-qat-q4_0-gguf/tree/29d097773436b69ff9feafd636ab4cf873786537). The served model ID is `gemma-4-12b-it-qat-q4_0-93567e57`. The weights SHA-256 is `93567e57a8fe10b23569b9d9ec38cd005deedf71e29477c421a4b83f418a538b`. The server uses one 8,192-token context, all GPU layers, reasoning off, temperature zero and a 256-token response limit. Study decisions use the existing schema, evidence interface and action guard.

## Sequence

| Step | Runs | What it establishes |
|---|---:|---|
| Local development and calibration | 6 + 6 new profiles | Refit Gemma interpretation likelihoods and the no-change model on independent fresh observations. |
| Repeat feasibility pilot | 24 | Four policies on six Kafka–Flink join traces. Report correctness, service passes, p99, probes, valid LLM calls and timing. Use the same pilot traces as the prior backend to preserve comparability. |
| First intervention readiness check | 8 | Compare hold against checkpoint-interval changes and worker rescaling on fresh matched development traces under the existing 1 s p99 target. |
| Nominal workload coverage | 12 | Measure latency, output correctness, resource coverage, and checkpoint sizes on each of the three workloads at both candidate state sizes using two fresh seeds per cell. |
| Adaptive rescale development check | 4 | Compare holding steady with an in-place Flink parallelism request under worker slowdown, using two fresh matched seeds and the existing 1 s whole-episode p99 target. |
| Idempotent sink rescale check | 4 | Repeat the adaptive check using an output sink that publishes each logical record atomically. Record replay attempts separately from delivered output. |
| Stronger worker-pressure check | 4 | Compare holding steady and adaptive rescale under a 90 ms worker delay on two new matched seeds. |
| Fixed baseline tuning | 12 new | Compare parallelism 2 and 4 on the same nominal traces at 128 keys for each workload, using the same Adaptive Scheduler and atomic sink for both. |
| Six-scenario development sweep | 12 | Record one matched hold-versus-rescale pair under each main scenario on independent development seeds. |
| Intermediate worker pressure | 4 | Run one matched hold-versus-rescale pair at each of 80 and 85 ms of worker delay, with fresh development seeds and the same throughput and latency target as the 90 ms check. At 24 records/s, the two delays bracket the nominal per-worker processing budget at parallelism two. Use these exploratory checks to identify candidates for independent calibration. |
| Repeat 85 ms worker pressure | 4 | Preserve the two original Kafka failures and repeat the same operating point with two fresh matched development traces. |
| Deadline diagnostic comparison | 24 | Compare EcoStream and conventional diagnosis on twelve new matched traces. Both use the pinned local Gemma model and hold-steady action model. Run two seeds per cell across three workloads and both pilot disturbances. Report paired probe counts where both agents produced decisions, and report service outcomes over all assigned runs. This evaluates diagnosis. |
| Main action development | 16 | Collect four matched hold-versus-rescale traces per candidate ablation scenario, divided across the two state-size settings. Use the candidate main study's rate, incident duration, alert, and latency target. Keep these traces separate from future calibration and held-out seeds. |
| 16-key readiness repeat | 4 | Repeat the checkpoint-pressure and worker-degradation action pairs on fresh traces after adding an allocation sample during post-finish verification. Keep the original coverage and latency limits and retain both versions of the engineering evidence. |
| Checkpoint action calibration | 8 | Collect four independent pairs under checkpoint pressure, two per key count. Use the native Kubernetes client and the same adaptive Flink action and verification thresholds as the transport check. This supplies checkpoint recovery observations while broader action and state-size validation is still pending. |
| Worker degradation native-client readiness | 4 | Recheck holding versus rescaling at 16 keys on two fresh development traces. Use the transport and telemetry path exercised during checkpoint calibration. Confirm the original p99, output, clearance and allocation limits before scheduling independent calibration for this case. |
| Worker action calibration | 8 | Collect four seed-disjoint pairs under worker degradation across both key counts. Use the same native-client runtime configuration and evidence checks as checkpoint calibration. |
| Native-client readiness across other disturbances | 12 | Compare hold and rescale under nominal, traffic burst and load skew at both key counts. Use one fresh development pair per cell and the native Kubernetes client. Treat the resulting profiles as readiness evidence. |
| Nominal and burst action calibration | 16 | Collect four fresh action pairs for each of nominal traffic and traffic burst, with two per key count. These are the two conditions whose hold and rescale pairs passed at both key counts in native-client readiness. |
| 16-key load-skew readiness | 4 | Test two fresh 16-key pairs against the same service limits. The first 16-key rescale restored the prior settings after missing the latency target, while both assignments at 128 keys passed. Retain each development outcome before deciding whether to collect new load-skew calibration profiles. |
| Load-skew action calibration | 8 | Collect four independent hold/rescale pairs, two per key count, after the development repeat observed both exact-output retained rescale runs and variable whole-episode p99. Keep all calibration outcomes as assigned. |
| Main Part 1 | 306 provisional | Finish 54 complete matched core blocks with the selected ablation assignments. Includes every workload, fault scenario and state-size level. |
| Main Part 2 | 306 provisional | Run the remaining independent matched blocks. Combine the two parts for formal paired estimates and uncertainty. |

Fresh raw paths and seed-disjoint profile runs keep the new pilot separate from the earlier Flash-Lite pilot. The fresh pilot's feasibility model supports hold steady. Evidence for intervention effectiveness starts with safe, independently checked changing actions. Before the main run, validate distinct action preferences and calibration coverage, confirm the offered rate and actual separation between the state-size levels, freeze the fixed baseline's parallelism and seeds, and save the fitted evaluation model. Keep the draft schedule provisional until those checks pass.

The 80% recovery bound needs at least four observed calibration outcomes in each supported action–hypothesis cell. The state-dependent estimator also needs at least four eligible development profiles per cell and variation in checkpoint size or backlog. Use the readiness checks to shortlist viable actions before collecting these profiles. Record failed or unobserved recovery as such. External replay and hardware transfer use separate held-out runs and are outside the two-part synthetic matrix and its timing estimate.

The eight intervention checks found two distinct failure modes. The two checkpoint-interval changes retained exact output and reached 301 and 352 ms p99 in their post-change verification windows. The full-episode p99 values were 13,245 and 5,409 ms after transitions lasting 39 and 31 seconds. The failed rescale startup recorded a JVM segmentation fault, also present in three startup failures during the Gemma calibration and pilot. Keep these failures in the evidence. Review reconfiguration latency and JVM startup stability separately. Run live episodes sequentially on the shared Kafka, Flink, and Prometheus testbed. Run lightweight analysis of sealed evidence alongside them.

## Main matrix and four-day checkpoint

Both parts use the five core policies. The reduced matrix retains deterministic interpretation and pooled transition estimates on two development-qualified scenario strata. The original 936-run draft remains in the study record.

Part 1 takes **51–61 live hours** at 10–12 minutes per episode under the reduced design. Re-estimate from the first main blocks. For a supervisor update on **15 December 2026**, use the pilot and all verified, fully completed matched blocks available by then. Keep interim results descriptive and use both parts for formal inference.

## Deadline on 20 December 2026

Plan against the end of 20 December in Dhaka unless an earlier submission time is specified. At 10 minutes per episode, 936 episodes take 156 live hours and must start by midday on 14 December. At the 24-run pilot median of about 8 minutes 16 seconds, they take about 129 live hours and must start by mid-afternoon on 15 December. Those are runtime scenarios based on one machine and exclude validation, calibration, unscheduled interruptions, and paper preparation. The 468-run first part covers every primary experimental factor in complete matched groups and takes about 78 live hours at 10 minutes per episode.

The faster intervention uses Flink's resource-requirements API on this study's development jobs. All four checks use the Adaptive Scheduler, including the hold-steady controls. The rescale preserves Kafka source parallelism and records the transition, exact output, rollback outcome, and whole-episode p99. Retain the existing service threshold and keep engineering checks separate from held-out analysis. [Flink 1.20 REST API](https://nightlies.apache.org/flink/flink-docs-release-1.20/docs/ops/rest_api/#jobs-jobid-resource-requirements-1)

### Reduced scope for the deadline

Keep all 540 core policy runs across three workloads, six scenarios, two state-size settings, three seeds, and five policies. Add 36 deterministic-interpretation and 36 pooled-transition runs on two development-qualified scenarios. A dry run with checkpoint pressure and worker degradation yielded 612 assignments split into 306 per part, with every core matched block intact. These candidate scenarios require development qualification before freeze. This design estimates the interpretation and state-conditioning effects in the selected scenarios. An average of 10–12 minutes per episode gives 102–122.4 live hours for 612 runs. The 540 core runs alone take 90–108 hours at that pace. Generate the reduced draft with `prepare-gemma-study.py draft-deadline`. Protocol freeze still depends on the intervention calibration.

For completion by the end of 18 December in Dhaka, a 102-hour batch must start by 18:00 on 14 December. A 122.4-hour batch must start by approximately 21:35 on 13 December. These estimates assume uninterrupted execution after launch. Keep the verified diagnostic results and the manuscript available for the deadline while the intervention study is in preparation.

## Resume after a shutdown

The [queue coordinator](run-gemma-queue.ps1) follows any running dispatcher, completes the 24-run diagnostic comparison, runs the 16 action profiles and their four-run readiness repeat, and waits for the calibrated main plan. After freeze it validates the saved plan and runs both main-study parts. It records the current stage in `progress/queue-state.json` and gives each retry its own log. Restart the coordinator from the repository after an interruption.

```powershell
& ./research/runs/run-gemma-queue.ps1
```

The stage wrapper opens WSL/Kafka/Flink, Prometheus and the pinned local Gemma server. An OS lock prevents two dispatchers from writing to the same batch. The runner checks the original plan, source and calibration hashes, verifies the evidence of each sealed assignment, and skips those assignments even when their measured outcome was a failure. An unfinished episode is archived and replayed from its trace start. Only its own orphaned Flink resources and lease are recovered. Completed matched groups and sealed episodes remain on disk. The coordinator can also follow manually started stages.

```powershell
& ./research/runs/run-gemma-study.ps1 -Stage Pilot
& ./research/runs/run-gemma-study.ps1 -Stage Readiness
& ./research/runs/run-gemma-study.ps1 -Stage Nominal
& ./research/runs/run-gemma-study.ps1 -Stage Adaptive
& ./research/runs/run-gemma-study.ps1 -Stage Idempotent
& ./research/runs/run-gemma-study.ps1 -Stage Stress
& ./research/runs/run-gemma-study.ps1 -Stage Tune
& ./research/runs/run-gemma-study.ps1 -Stage Sweep
& ./research/runs/run-gemma-study.ps1 -Stage Bracket
& ./research/runs/run-gemma-study.ps1 -Stage RepeatPressure
& ./research/runs/run-gemma-study.ps1 -Stage DeadlineDiagnostic
& ./research/runs/run-gemma-study.ps1 -Stage ActionProfiles
& ./research/runs/run-gemma-study.ps1 -Stage ActionReadinessRepeat
& ./research/runs/run-gemma-study.ps1 -Stage CheckpointCalibration
& ./research/runs/run-gemma-study.ps1 -Stage WorkerNativeReadiness
& ./research/runs/run-gemma-study.ps1 -Stage WorkerCalibration
& ./research/runs/run-gemma-study.ps1 -Stage NativeCoverageReadiness
```

Once the readiness evidence supports freezing the main protocol, fill the [candidate main settings](../../config/experiments/main-gemma-settings.example.yaml) from the confirmed operating point, fitted intervention model and tuned fixed baseline. Generate the frozen plan at `artifacts/raw/gemma-study-20261211/main` and use the same resume behavior for both parts:

```powershell
& ./.venv/Scripts/python.exe research/runs/prepare-gemma-study.py freeze-main --settings <calibrated-settings.yaml>
```

The main wrapper uses the same idempotent workload image as the action profiles, writes the verified Part 1 summary, and proceeds to Part 2. Both summaries keep operational passes, latency, probes and model-call timing visible. Keep local inference time and GPU use alongside the pipeline's CPU allocation and service metrics.

If Part 1 is still running at the supervisor checkpoint, generate a descriptive snapshot of the complete matched groups:

```powershell
& ./.venv/Scripts/python.exe research/runs/prepare-gemma-study.py report-main --part 1 --interim
```

## Parallel execution

The current cluster runs one live episode at a time. The Kubernetes lease protects shared infrastructure and the telemetry used for service and resource comparisons. Evidence checks and report generation can read sealed runs during a live episode.

The planner already produces two balanced parts of 306 assignments. Each part has 54 complete matched blocks and covers all 36 workload, disturbance, and state-size combinations. An independent testbed can run one whole part using the same source, container image, calibration snapshot, and inference settings. Keep the two dispatcher receipts in separate output roots. Record where each block ran and verify complete, disjoint run IDs before combining the sealed evidence. On two equally fast testbeds, each part takes about 51–61 live hours after freeze.

A second cluster on the same PC needs a separate Kubernetes context, Kafka broker, Flink state volume, Prometheus endpoint and output root. It still shares host CPU, storage and GPU capacity. Before using either cluster for the held-out runs, compare representative development blocks under solo and overlapping execution. Check p99 latency, backlog clearance, allocation coverage and Gemma call latency using the study's normal measurements. Record the concurrency setup before protocol freeze.

The second cluster on this PC uses `k3d-ecostream-lane-b` and a loopback Prometheus endpoint at port 19092. [Provisioning](start-second-testbed.ps1) pins the same Flink operator settings, broker and workload image, with an eight-CPU and 14 GiB container limit for the second node. The [end-to-end smoke check](check-second-testbed.ps1) records the primary lease at its start and finish so any shared-host overlap is visible. The queue then runs a [paced comparison](compare-parallel-testbeds.ps1) after the already scheduled batches. It replays the same diagnostic trace alone on each cluster and with both clusters active, keeping all four runs in separate evidence roots. Review the measured effects of overlap before using this setup in the main study.

## Live progress and evidence

The dispatcher starts the [study tracker](track-gemma-study.py) alongside the live batch. The tracker checks for newly sealed evidence every 30 seconds and writes `progress/study-progress.md` and `progress/study-ledger.json` inside the campaign directory. The progress report counts verified runs, service passes, complete matched groups, and unsealed assignments separately. The ledger links each run to its evidence and records timings, model and calibration identity, measured outcomes, and preserved interrupted attempts. Nominal development records include observed checkpoint bytes. Use the complete pilot and part reports for supervisor comparisons, with interim main-study comparisons restricted to complete matched groups.

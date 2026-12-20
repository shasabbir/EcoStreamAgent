# EcoStream-Agent for selective investigation and guarded rescaling of stateful data streams

Interim manuscript, 15 December 2026. Author names and affiliations pending.

## Abstract

Stateful stream controllers face a trade-off between spending time on diagnosis and changing configurations that may disrupt service. EcoStream-Agent uses a language model to interpret bounded telemetry and a numerical rule to estimate whether an extra probe could change a feasible intervention. Its executor prepares a fresh checkpoint before rescaling Flink. The held-out Kafka–Flink study schedules 612 episodes across three workloads, six scenarios, five core policies, and two scoped ablations. At the interim cutoff, 317 episodes had verified terminal records and 298 passed the joint service checks. On 57 matched traces with decision audits from both agents, EcoStream made zero additional probes and 57 model calls. The conventional diagnostic agent made 104 probes and 113 calls. EcoStream's median paired decision time was 1.59 seconds shorter. All recorded supervisory decisions retained the running configuration. The current results quantify diagnostic overhead under hold decisions. The operational benefit of agent-selected rescaling remains unresolved.

## 1. Introduction

Kafka and Flink can continuously join, aggregate, and window records, but changing a stateful job's parallelism can require checkpoint restoration and replay. An intervention that eventually produces the correct output can still miss its latency objective or leave a backlog. Load skew, sink delay, slow workers, and checkpoint pressure can cause similar symptoms. Acquiring evidence helps distinguish those conditions and consumes time during the episode.

EcoStream values a probe by the expected reduction in the cost of the best feasible action after seeing the probe result, less the cost of collection and delay. This formulation connects diagnosis to the stateful system the agent controls. The evaluation asks when selective evidence collection changes the intervention, whether observed state helps estimate transition costs, and how the resulting policy compares with fixed provisioning and native autoscaling. The full LaTeX manuscript situates the method alongside recovery-aware autoscaling, distributed stream configuration, and tool-assisted diagnosis. [Literature review](sections/literature-review.tex)

## 2. Method

The frozen protocol schedules 108 trace blocks. Each workload–scenario–key-count cell has three independent seeds, and all policies in each block receive the same traffic and injection schedule. The workload families are windowed join, keyed aggregation, and stateful window. The six scenarios are nominal operation, traffic burst, load skew, sink throttling, checkpoint pressure, and worker degradation. The two key counts are 16 and 128. They define workload conditions and can change output fan-out. The transition estimator uses observed checkpoint bytes and backlog. [Frozen protocol](../artifacts/raw/gemma-study-20261211/main-protocol.yaml)

The fixed configuration, Flink autoscaler, constrained numerical policy, conventional diagnostic agent, and EcoStream each have 108 assignments. Deterministic interpretation and pooled transition estimates each add 36 assignments in the checkpoint-pressure and worker-degradation strata. The 612 assignments are divided into two parts of 306 on separate Kubernetes clusters sharing one physical host. A matched block stays on one testbed. Both language-model supervisors use the same pinned Gemma 4 12B Instruct Q4_0 interpreter, initial evidence, tools, numerical action selector, executor, and budget of two additional probes within 30 seconds per decision. The conventional agent lets the interpreter select another probe. EcoStream uses the estimated effect of each probe on the best feasible action. [Implementation methodology](sections/proposed-methodology.tex)

The nominal input rate is 24 events per second across four Kafka partitions. Episodes use a 120-second warm-up and a 300-second incident window, with a common alert at 150 seconds. The burst triples the input rate during the incident. The release sink delay is 1 ms at 16 keys and 8 ms at 128 keys. The runner permits at most one supervisory decision after 60 seconds of continuous stability. The action catalogue permits hold and a guarded downstream rescale from two to four instances. For rescale, the executor creates a rollback savepoint, waits for a new regular checkpoint, and requests the adaptive change with Kafka source parallelism kept at four. [Release method](../artifacts/raw/gemma-study-20261211/progress/main-release-method.md)

A joint service pass requires exact, nonempty output, whole-episode p99 eligible-output latency of at most one second, verified backlog clearance, complete resource accounting, and no failed intervention. Latency starts when each output becomes semantically eligible. The resource outcome divides requested CPU core-seconds for instrumented cluster components by non-marker offered input events and is reported for passing episodes. Model requests, tokens, probe counts, and decision time are recorded separately.

## 3. Development and calibration results

The first local diagnostic pilot had 9 passes in 24 assignments, with zero extra probes for EcoStream and 51 for the conventional agent. In a hold-only follow-up over 12 new matched traces, EcoStream used zero extra probes and the conventional agent used 92. Eight of 24 assignments passed. EcoStream passed five of six worker assignments and the conventional agent passed three. Neither agent passed its six sink assignments. Independent replay reproduced output and latency for 22 of the 24 episodes. That follow-up allowed multiple decision opportunities. [First pilot](../artifacts/raw/gemma-study-20261211/pilot/supervisor-pilot.md) · [Matched follow-up](../artifacts/raw/gemma-study-20261211/deadline-diagnostic/supervisor-deadline-diagnostic.md)

Checkpoint-first execution restored a selected failed worker trace at 491 ms whole-episode p99, compared with 8,909 ms in its original run. Four fresh worker and four fresh load-skew hold–rescale pairs passed all 16 assignments. Each of the eight prescribed rescales was retained. All eight independent sink calibration assignments passed at the release delays. The two release profiling batches recorded 51 service passes across 52 assignments. One development deployment failed before starting traffic. The frozen fitted model links 30 development and 48 calibration profiles. These profiles are separate from held-out episodes. [Worker calibration](../artifacts/raw/gemma-study-20261211/worker-checkpoint-calibration/observed-checks.json) · [Load-skew calibration](../artifacts/raw/gemma-study-20261211/load-skew-checkpoint-calibration/observed-checks.json) · [Frozen fit status](../artifacts/raw/gemma-study-20261211/progress/main-fit-status.json)

## 4. Interim held-out results

The snapshot was taken at **16:07:58 Bangladesh time (UTC+6) on 15 December 2026**. It includes 317 of 612 scheduled assignments and 58 of 108 complete matched blocks. Part 1 had 157 passes among 159 sealed assignments. Part 2 had 141 passes among 158. All 204 join episodes were sealed, along with 113 aggregation episodes. The stateful-window episodes had yet to reach the cutoff. Only blocks with every scheduled policy record are used in the paired comparisons. [Frozen evidence snapshot](../artifacts/raw/gemma-study-20261211/progress/manuscript/interim-main-results-20261215.json)

### Service by workload and scenario

Values are **passes / sealed / scheduled**.

| Scenario | Join | Aggregation | Stateful window |
| --- | ---: | ---: | ---: |
| Nominal | 30/30/30 | 30/30/30 | 0/0/30 |
| Traffic burst | 25/30/30 | 30/30/30 | 0/0/30 |
| Load skew | 16/30/30 | 30/30/30 | 0/0/30 |
| Sink throttling | 30/30/30 | 23/23/30 | 0/0/30 |
| Checkpoint pressure | 42/42/42 | 0/0/42 | 0/0/42 |
| Worker degradation | 42/42/42 | 0/0/42 | 0/0/42 |
| **Total** | **185/204/204** | **113/113/204** | **0/0/204** |

Overall, **298 of 317 sealed episodes (94.0%) passed**. All 310 episodes with a terminal oracle record produced exact, nonempty output and cleared backlog. They covered 3,960,000 offered input events and 15,102,872 output records, counting each policy's replay separately. Their episode p99 ranged from 355 to 953 ms, with a median of 465 ms. Join median p99 was 909 ms under sink throttling and 721 ms under skew, based on 30 and 25 measured episodes respectively.

All 19 failures occurred in join, with 14 under skew and five under burst. Twelve runs had correct output, cleared backlog, and met the latency target, but had incomplete resource accounting. Six timed out collecting sink output. One timed out waiting for a stable Flink generation. Those seven did not yield terminal correctness or latency measurements. Seventeen failures occurred on Part 2's testbed. The episode mix and shared host limit attribution of this difference to the testbed itself.

### Service and resources by policy

The p99 column reports the median of episode p99 values and its coverage. CPU values are medians among joint service passes and are measured in requested core-seconds per offered input event.

| Policy | Passed / sealed / scheduled | Median p99 (ms), measured episodes | Median CPU per input event |
| --- | ---: | ---: | ---: |
| Fixed | 55/59/108 | 444.0, 56 | 0.4426 |
| Flink autoscaler | 55/59/108 | 474.0, 59 | 0.4426 |
| Numerical | 55/58/108 | 465.5, 58 | 0.4421 |
| Conventional diagnosis | 54/58/108 | 468.0, 55 | 0.4422 |
| EcoStream | 55/59/108 | 464.0, 58 | 0.4423 |
| Deterministic EcoStream | 12/12/36 | 469.5, 12 | 0.4462 |
| Pooled-cost EcoStream | 12/12/36 | 460.0, 12 | 0.4424 |

### Diagnostic effort and decisions

| Agent policy | Audited decisions | Extra probes | Model attempts | Reported tokens | Median decision time (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Conventional diagnosis | 57 | 104 | 113 | 66,432 | 3.04 |
| EcoStream | 59 | 0 | 59 | 34,230 | 1.49 |
| Deterministic EcoStream | 12 | 0 | 0 | 0 | <0.01 |
| Pooled-cost EcoStream | 12 | 0 | 12 | 6,978 | 1.45 |

In the 57 complete trace pairs with both audits, EcoStream made 57 model calls and zero extra probes. Conventional diagnosis made 113 model attempts and 104 probes. Two conventional model attempts failed. Median paired decision time was 1.59 seconds shorter with EcoStream. All 316 decisions recorded across the seven arms retained the initial hold selection. The decision log records no attempted supervisory configuration mutation. The native Flink autoscaler has its own control loop.

### Paired service and resource outcomes

The table gives median paired differences in p99 and CPU per input event, calculated on jointly passing traces in complete blocks. Positive values indicate higher values for EcoStream. The ablations have 12 complete paired blocks each, all in join.

| EcoStream compared with | Joint passes / complete blocks | Median p99 difference (ms) | Median relative CPU difference |
| --- | ---: | ---: | ---: |
| Fixed | 54/58 | +60.5 | −0.26% |
| Flink autoscaler | 53/58 | +6.0 | −0.37% |
| Numerical | 54/58 | +2.0 | +0.19% |
| Conventional diagnosis | 53/58 | +1.0 | −0.02% |
| Deterministic EcoStream | 12/12 | −13.0 | −0.41% |
| Pooled-cost EcoStream | 12/12 | +7.0 | +0.02% |

For EcoStream and conventional diagnosis, one pair passed only under EcoStream and one passed only under conventional diagnosis. Three failed under both. EcoStream used a state-conditioned rescale estimate for at least one hypothesis in 24 of 59 audited decisions. All those decisions selected hold, leaving the intervention benefit of that estimator unresolved.

## 5. Discussion and conclusion

The interim results show that selective stopping can cut diagnostic work under matched conditions where the selected action is hold, even when the action catalogue includes a calibrated rescale. They also show the operational importance of measurement integrity. Accounting gaps and collection failures explain all 19 failed service checks in this prefix. The checkpoint-first calibration demonstrates feasibility when a change is prescribed. Evidence that better diagnosis changes a live intervention and improves resource or service outcomes remains pending. The episode prefix has incomplete workload coverage and the CPU comparison is conditional on paired success. Both testbeds share one host, and the model, offered load, and intervention catalogue are fixed for the study.

The 612-assignment analysis will cover all three workloads and report where the policies selected different actions, alongside the full paired outcome comparisons. The main reproducible snapshot links every included run to its sealed evidence and preserves seven missing terminal measurements as failures. [Snapshot script](../research/runs/snapshot-main-results.py) · [LaTeX manuscript](main.tex) · [Bibliography](references.bib)

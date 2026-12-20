# EcoStream-Agent for Selective Diagnosis in Stateful Data Streams

Sabbir Hossain, Faiza Binte Zaman, Raihan Parvez, and Muhammad Hasibur Rashid Chayon

Department of Computer Science, American International University-Bangladesh

[Full manuscript](main.pdf) | [LaTeX source](EcoStream-Agent-source.zip) | [Supplementary PDF](supplement.pdf)

## Abstract

An agent can gather more evidence about a slow stream even when every plausible cause favors keeping the current configuration. EcoStream-Agent uses a language model to interpret telemetry and a numerical rule to decide whether a diagnostic probe could improve the choice between holding and rescaling enough to justify its cost. We ran live Kafka–Flink jobs on synthetic inputs in 612 policy assignments across 108 matched blocks. Within each block, the policies replayed the same input and incident schedule. Across the 107 blocks with logs from both language-model agents, EcoStream made 107 calls and no extra probes. Conventional diagnosis made 213 calls and 204 probes. EcoStream reached its supervisory decision sooner in 106 pairs, with a median saving of 1.49 s. Fitted costs favored holding under all six hypotheses in every EcoStream decision. Replacing language-model interpretation with deterministic rules preserved the action in 36 matched comparisons and shortened decision time by a median of 1.50 s. Each language-model policy passed the output correctness, latency, backlog clearance, and resource-accounting checks in 104 of 108 assignments. The confidence interval for their paired difference in requested CPU allocation included zero. These results quantify investigation overhead when the fitted action stays fixed. The benefit of agent-selected rescaling remains unmeasured.

## 1. Introduction

Continuous streams support time-sensitive analytics such as monitoring online activity and updating service metrics. When a stateful job falls behind its input, the operator must weigh investigation against the costs of reconfiguration and recovery.

In the testbed Kafka delivers events, Flink processes them, and a sink records the outputs. In the study's join, Flink keeps impressions and clicks of the same key during a ten-second window so it can emit matching pairs. The retained records are job state. Rescaling changes the number of parallel operator instances and can involve checkpoint recovery or replay.

A slow sink can reduce the rate at which upstream operators send results, a condition called backpressure. An operator seeing a backlog must decide whether to gather more evidence, rescale, or hold the configuration. EcoStream uses the language model to rank causes and a numerical layer to choose the action. It values a probe by the expected improvement in that choice after allowing for collection and delay. [Literature review](sections/literature-review.tex)

## 2. Method

The frozen protocol assigned 108 trace blocks. Each workload–scenario–key-count cell has three independent seeds, and all policies in each block receive the same traffic and injection schedule. The workload families are a ten-second impression–click join, a ten-second count per key, and a thirty-second sum of event IDs per key. The six scenarios are nominal operation, traffic burst, load skew, sink throttling, checkpoint pressure, and worker degradation. The two key counts are 16 and 128. They define workload conditions and can change output fan-out. The transition estimator uses observed checkpoint bytes and backlog. [Frozen protocol](../artifacts/raw/gemma-study-20261211/main-protocol.yaml)

The fixed configuration, Flink autoscaler, constrained numerical policy, conventional diagnostic agent, and EcoStream each have 108 assignments. Deterministic interpretation and pooled transition estimates each add 36 assignments in the checkpoint-pressure and worker-degradation strata. The 612 assignments were divided into two parts of 306 on separate Kubernetes clusters sharing one physical host. A matched block stays on one testbed. Both language-model supervisors use the same pinned Gemma 4 12B Instruct Q4_0 interpreter, telemetry interface, tools, numerical action selector, executor, and budget of two additional probes within 30 seconds per decision. Both policies use an initial interpretation to update the hypothesis probabilities. The conventional agent lets the interpreter choose another probe or stop. EcoStream stops if the same action minimizes fitted cost under all hypotheses with positive probability. Otherwise it scores the remaining eligible probes by expected decision value. [Implementation methodology](sections/proposed-methodology.tex)

The nominal input rate is 24 events per second across four Kafka partitions. Episodes use a 120-second warm-up and a 300-second incident window, with a common alert at 150 seconds. The burst triples the input rate during the incident. The skew generator directs 85% of its event choices to key zero and samples keys uniformly otherwise. Worker degradation adds 50 ms per record at the first worker subtask. Checkpoint pressure adds 50 ms per worker-state snapshot. The release sink delay is 1 ms at 16 keys and 8 ms at 128 keys. The runner permits at most one supervisory decision after a 60-second interval of observed stable operation without a restart. The metric adapter separately summarizes the last 60 seconds of telemetry. The action catalogue permits hold and a guarded downstream rescale from two to four instances. For rescale, the executor creates a rollback savepoint, waits for a new regular checkpoint, and requests the adaptive change with Kafka source parallelism kept at four. [Release method](../artifacts/raw/gemma-study-20261211/progress/main-release-method.md)

A joint service pass requires exact, nonempty output, whole-episode p99 eligible-output latency of at most one second, verified backlog clearance, complete resource accounting, and no failed intervention. Output latency runs from the window end plus one second to the result's arrival at the audit sink. Episode p99 is the 99th percentile over these output delays. Decision time runs from the start of supervisory selection to the recorded action. The supervisory action recovery limit is 180 seconds. The verification window is 20 seconds, and observed clearance requires a 15-second stable period within the 480-second clearance timeout. The resource outcome integrates requested CPU for the instrumented cluster components and divides it by the number of non-marker offered input events among passing episodes. Model requests, tokens, probe counts, and decision time are recorded separately.

The [supplement](supplement.pdf) documents the detailed diagnostic interfaces and execution safeguards.

## 3. Results

### 3.1 Held-out results

All 612 assignments reached a terminal state in 43.16 hours. The median episode lasted 8.38 minutes. All 604 episodes with terminal measurements produced exact nonempty output, cleared the backlog, and met the one-second latency target. The median episode p99 was 462 ms (range 355 to 953 ms). Twelve of these episodes lacked complete allocation accounting. The joint pass rate was 592/612 (96.7%). Testbed 1 recorded 304 joint passes and one allocation accounting gap in 306 assignments. Testbed 2 recorded 288 joint passes and 11 allocation accounting gaps in 306 assignments.

#### Diagnostic effort

| Policy | Audited decisions | Extra probes | Model attempts | Recorded tokens | Median seconds |
|---|---:|---:|---:|---:|---:|
| Conventional diagnosis | 107 | 204 | 213 | 125,407 | 3.00 |
| EcoStream | 108 | 0 | 108 | 62,867 | 1.49 |
| Deterministic interpretation | 36 | 0 | 0 | 0 | <0.01 |
| Pooled transition cost | 36 | 0 | 36 | 21,014 | 1.48 |

A conventional startup timeout left 107 traces with logs from both agents. On this matched subset EcoStream made 107 calls versus 213, a 49.8% reduction. EcoStream was faster on 106 traces. The median paired saving was 1.49 s (interquartile range 1.28 to 1.70 s, post hoc 95% bootstrap interval 1.41 to 1.59 s). The median paired first-call difference was 0.008 s, with EcoStream slower. The conventional agent spent a median of 1.29 s on calls after the first and 0.21 s on tools, counting zero when the component was absent. That agent used both probes on 98 of 107 paired traces. Median savings by scenario ranged from 1.44 s for load skew to 1.59 s for checkpoint pressure.

![Decision time, fitted action costs, conventional probe outcomes, and requested CPU](figures/paired-results.png)

Panel (a) shows conventional decision time minus EcoStream. Panel (b) shows median fitted cost differences, where positive values favor hold. Panel (c) shows the change in Brier score after conventional probes against the scenario proxy. Panel (d) shows EcoStream-minus-control mean CPU differences with 95% bootstrap intervals for jointly passing pairs.

#### Why holding remained preferable in the fitted model

The post hoc audit compared each of 108 decisions before and after interpretation. The leading hypothesis changed 79 times. The release mapping treats nominal as unknown and bursts as capacity pressure. The other labels name the injected disturbance. Agreement with these scenario labels rose from 18/108 to 21/108. The Brier score worsened from 0.837 to 0.852 and log loss from 1.802 to 1.836. The labels describe injected conditions and may differ from the actual bottleneck.

A post hoc audit compared the conventional agent's probabilities after its first interpretation and after the last probe outcome in 106 traces. The leading hypothesis changed three times. Agreement with injected scenario labels rose from 22/106 to 25/106, and the mean Brier score fell from 0.842 to 0.815. Every logged probe left the selected action at hold. The [per-trace audit](conventional-probe-audit.csv) reports the fitted probabilities and action flags.

All 648 fitted rescale-minus-hold costs were positive (0.509 to 0.994). Changing only the probabilities assigned to the six hypotheses could never reverse the ranking. Each of the 540 logged probe values equaled the negative collection cost. All 108 held-out EcoStream decisions stopped at the common-action check. At one quarter of the recovery weight the ranking still held everywhere. With zero weight only capacity pressure favored rescaling, and the recorded posterior still favored hold in all decisions. This sensitivity analysis used the saved decisions. It provides no observed outcomes under a different intervention.

#### Where failures occurred

| Scenario | Join | Aggregation | Stateful window |
|---|---:|---:|---:|
| Nominal | 30/30 | 30/30 | 30/30 |
| Traffic burst | 25/30 | 30/30 | 30/30 |
| Load skew | 16/30 | 30/30 | 30/30 |
| Sink throttling | 30/30 | 30/30 | 30/30 |
| Checkpoint pressure | 42/42 | 42/42 | 42/42 |
| Worker degradation | 42/42 | 42/42 | 41/42 |
| Total | 185/204 | 204/204 | 203/204 |

The eight missing terminal measurements arose from six sink collection timeouts, one startup timeout, and one Kubernetes API connection refusal. All 20 unsuccessful assignments remain in the denominator. Join accounted for 19 of them. The two 42-assignment scenarios include both ablations.

#### Policy outcomes

The p99 column gives the median of measured episode p99 values, followed by measurement count. CPU is median requested core-seconds per offered event among joint passes.

| Policy | Passed | p99 in ms (n) | CPU |
|---|---:|---:|---:|
| Fixed | 103/108 | 453 (104) | 0.4437 |
| Flink autoscaler | 104/108 | 467 (108) | 0.4434 |
| Numerical | 105/108 | 462 (108) | 0.4429 |
| Conventional diagnosis | 104/108 | 464 (105) | 0.4425 |
| EcoStream | 104/108 | 464 (107) | 0.4428 |
| Deterministic interpretation | 36/36 | 462.5 (36) | 0.4458 |
| Pooled transition cost | 36/36 | 459.5 (36) | 0.4449 |

#### Paired comparisons

The latency difference is a median in ms. The CPU difference is a mean in requested core-ms per input event. Both use jointly passing pairs. Against conventional diagnosis, the median p99 difference was +1 ms among the 103 jointly passing pairs and the same among the 104 pairs with both latency measurements. The percentile intervals use 2,000 bootstrap resamples, and the six Holm-adjusted sign-flip tests of CPU differences yielded p-values from 0.711 to 1.000.

| Control | Joint passes | p99 difference | CPU difference [95% interval] |
|---|---:|---:|---:|
| Fixed | 103/108 | +20 | -0.49 [-1.70, 0.66] |
| Flink autoscaler | 103/108 | +2 | -0.86 [-1.95, 0.24] |
| Numerical | 104/108 | +5 | -1.13 [-3.35, 0.65] |
| Conventional diagnosis | 103/108 | +1 | +0.17 [-0.92, 1.27] |
| Deterministic interpretation | 36/36 | +1 | -1.56 [-3.54, 0.29] |
| Pooled transition cost | 36/36 | 0 | -1.11 [-3.01, 0.76] |

### 3.2 Development and calibration

The first local diagnostic pilot had 9 passes in 24 assignments, with zero extra probes for EcoStream and 51 for the conventional agent. In a hold-only follow-up over 12 new matched traces, EcoStream used zero extra probes and the conventional agent used 92. Eight of 24 assignments passed. EcoStream passed five of six worker assignments and the conventional agent passed three. Neither agent passed its six sink assignments. Independent replay reproduced output and latency for 22 of the 24 episodes. That follow-up allowed multiple decision opportunities. [First pilot](../artifacts/raw/gemma-study-20261211/pilot/supervisor-pilot.md) · [Matched follow-up](../artifacts/raw/gemma-study-20261211/deadline-diagnostic/supervisor-deadline-diagnostic.md)

Independent checkpoint-first calibration covered four worker and four load-skew hold–rescale pairs. All 16 assignments passed and all eight prescribed rescales were retained. Compared with hold, the paired median change in whole-episode p99 was −40 ms under worker degradation and +35.5 ms under skew. A selected development replay of a previously failed worker trace reached 491 ms whole-episode p99, compared with 8,909 ms in its original run. All eight independent sink calibration assignments passed at the release delays. The two release profiling batches recorded 51 service passes across 52 assignments. One development deployment failed before starting traffic. The frozen fitted model links 30 development and 48 calibration profiles. These profiles are separate from held-out episodes. [Worker calibration](../artifacts/raw/gemma-study-20261211/worker-checkpoint-calibration/observed-checks.json) · [Load-skew calibration](../artifacts/raw/gemma-study-20261211/load-skew-checkpoint-calibration/observed-checks.json) · [Frozen fit status](../artifacts/raw/gemma-study-20261211/progress/main-fit-status.json)

## 4. Discussion and conclusion

Both agents passed 104 of 108 assignments. The two agents passed together on 103 traces, each passed alone on one trace, and both failed on three. The paired pass-rate difference was zero percentage points (95% bootstrap interval -2.78 to +2.78). All CPU intervals included zero. In all 108 native autoscaler episodes, sampled running-job telemetry showed constant operator parallelism within each episode. The CPU contrasts describe this observed regime.

The deterministic variant chose the same action and reached a decision a median of 1.50 seconds sooner in its 36 matched blocks. The state-conditioned estimator applied in 26 of 108 decisions and 10 of the 36 pooled-cost pairs. Every state-conditioned rescale estimate was for checkpoint pressure, the single rescale hypothesis with four usable development profiles. Both estimators favored holding in all 36 pooled-cost pairs.

EcoStream reduced diagnostic work against the conventional agent when every modeled cause favored holding. Calibration demonstrated that the executor could retain a prescribed rescale. The held-out supervisor never selected one. The resulting evidence cannot establish a benefit from agent-selected rescaling. Two clusters shared a host, the nominal rate was 24 events/s, and all traces were synthetic. Fresh matched experiments where different hypotheses favor different actions would be needed to estimate intervention benefit.

[Final snapshot](../artifacts/raw/gemma-study-20261211/main/final-results.json) | [Paired analysis](../artifacts/raw/gemma-study-20261211/main/analysis-part-2.json) | [Supplementary evidence](supplement.md) | [Audit and build instructions](README.md)

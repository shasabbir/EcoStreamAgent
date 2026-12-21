# EcoStream-Agent presentation script
Group 1 · 8:00 total, including handoffs

| Presenter | Slides | Clock | Time |
|---|---:|---:|---:|
| Faiza Binte Zaman | 1–5 | 0:00–2:50 | 2:50 |
| Raihan Parvez | 6–7 | 2:50–4:20 | 1:30 |
| Sabbir Hossain (main presenter) | 8–14 | 4:20–8:00 | 3:40 |

Use the clock times as slide-change cues. On the results tables, point to the highlighted row instead of reading every number.

## 1. EcoStream-Agent
**Faiza, 0:00–0:20**

Good morning. We’re Group 1. Imagine a streaming job starts falling behind. You could investigate further, keep it running, or rescale it. Our project asks when more diagnosis is worth the time. We call our approach EcoStream-Agent.

## 2. One symptom can have several causes
**Faiza, 0:20–0:58**

A stateful stream processes events as they arrive and remembers earlier events. For instance, it keeps an impression long enough to match it to a click. When events pile up, we may have too few workers, uneven demand, or a slow output destination. Adding workers can help with a capacity problem, but rescaling can also mean moving state and replaying events. That is why the supervisor considers both the likely cause and the cost of acting.

## 3. How EcoStream relates to prior work
**Faiza, 0:58–1:33**

Phoebe, Demeter, and Scarf focus on tuning stream configurations. Demeter already decides when to profile configurations. RCAgent uses tools to investigate cloud faults, and ORACL uses telemetry to recommend resources for microservices. The active feature acquisition survey describes when buying information can improve a prediction. EcoStream applies that trade-off to stream control. It asks whether an extra diagnostic check could change an intervention enough to justify the cost.

## 4. Can more evidence improve the action?
**Faiza, 1:33–2:02**

Our objective is to see when another observation helps the supervisor choose what to do. We contribute a rule that weighs the expected improvement against the cost of the probe, along with a design that connects diagnosis to checked execution. We evaluate that design by replaying the same traces under different policies.

## 5. From system signals to a guarded action
**Faiza, 2:02–2:50**

EcoStream first reads basic system signals, including the backlog, pressure from a slow downstream stage, and restarts. A language model interprets that evidence. The numerical controller uses the interpretation to update the estimated probabilities of possible causes. It then scores the feasible actions. We account for the resources required and the work of recovering saved state if the job is rescaled. Checkpoint size and current backlog help estimate that work. If a change is selected, a separate guard checks whether it can be carried out safely and verifies the result. Raihan will explain how EcoStream decides whether to gather more evidence.

## 6. When is another probe worth running?
**Raihan, 2:50–3:45**

Thanks, Faiza. A probe is an extra check, such as testing whether the output is slow. EcoStream compares the best action now with the best action after each possible probe result. It averages the expected improvement and subtracts the cost of the probe, including the delay. If holding has the lowest fitted cost for every plausible cause, the probe cannot improve the action, so EcoStream stops. When a probe can improve the decision enough to justify its cost, EcoStream chooses the eligible probe with the highest net benefit.

## 7. The policies faced the same traces
**Raihan, 3:45–4:20**

We replayed the same inputs and incident conditions across policies within each block. The study used live Kafka and Flink jobs with synthetic join, aggregation, and stateful-window workloads. Five core policies and two ablations produced 612 held-out assignments. The closest comparison gives both LLM agents the same tools and action selector. Their main difference is how they decide whether to probe. We had 107 blocks with decision logs from both. Sabbir will take us through the results.

## 8. EcoStream cut diagnostic effort
**Sabbir, 4:20–4:45**

Thanks, Raihan. The chart compares 107 traces with logs from both agents. EcoStream used 107 model calls and zero extra probes. Conventional diagnosis used 213 calls and 204 probes. EcoStream decided faster in 106 of 107 pairs, saving a median of 1.49 seconds. Table II shows where that saving came from.

## 9. Table II shows where diagnostic effort fell
**Sabbir, 4:45–5:15**

Look at the first two rows. EcoStream logged one initial model call per audited decision and took no extra probes. The two rows cover 108 and 107 audits, respectively. The previous chart uses only the 107 matched pairs. The deterministic ablation also chose hold and was a median 1.50 seconds faster than EcoStream in its 36 pairs.

## 10. Probes changed diagnoses while hold still won
**Sabbir, 5:15–5:45**

Why did EcoStream stop probing? Conventional probes improved agreement with the scenario label from 22 to 25 of 106 traces. The probability score also improved. Those labels approximate the actual bottleneck. All 648 fitted cost comparisons in EcoStream favored hold, so a better diagnosis left the preferred action unchanged.

## 11. The two LLM agents each passed 104 of 108
**Sabbir, 5:45–6:15**

Next, we checked how the stream performed. Across all policies, 604 of 612 assignments had terminal measurements and met the service checks, which cover correct output, tail latency, and backlog clearance. Of those, 592 also passed resource accounting. Each LLM agent passed 104 of its 108 assignments. Table V compares EcoStream with each control on traces that passed under both.

## 12. Table V puts service and CPU in context
**Sabbir, 6:15–6:55**

Focus on conventional diagnosis. Both agents passed 103 of the 108 matched traces. On those traces, EcoStream’s median paired difference in tail latency was one millisecond. Its mean requested CPU difference was plus 0.17 core-milliseconds per input event, and the 95 percent interval included zero. All six CPU intervals span zero. Taken together, Compared with conventional diagnosis, EcoStream used fewer probes and calls, and the observed tail-latency difference was small. CPU differences remain inconclusive.

## 13. The next test needs a real action choice
**Sabbir, 6:55–7:35**

The evaluation used one streaming stack, one language model, synthetic traffic, and a narrow action set. The supervisor chose hold throughout the held-out runs, so we still do not know how often it would choose a beneficial rescale. Separate calibration completed all eight prescribed rescales under the test conditions. Next, we would test incidents where different plausible causes favor different actions, then check whether the probe changes the decision and improves service.

## 14. Diagnose only as far as the decision requires
**Sabbir, 7:35–8:00**

EcoStream decides whether another check can improve the action enough to justify its cost. In this study it avoided 204 probes and saved a median of 1.49 seconds per paired decision. The next test is whether probing helps under conditions that favor different interventions. Thank you.

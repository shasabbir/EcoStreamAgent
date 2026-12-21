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

Good morning. We’re Group 1. Imagine a streaming job starts falling behind. Should you run another diagnostic check, keep the setup, or add capacity? EcoStream-Agent helps a streaming system decide when it has enough information to act.

## 2. One symptom can have several causes
**Faiza, 0:20–0:58**

A stateful stream remembers earlier events. For example, it keeps an impression so it can match it to a later click. If events pile up, the cause could be too few workers, uneven work, or a slow output. Adding workers can help with capacity, but it can also mean moving saved state and replaying events. So both the cause and the cost of acting matter.

## 3. How EcoStream relates to prior work
**Faiza, 0:58–1:33**

Previous work tackles different parts of this problem. Phoebe, Demeter, and Scarf tune stream configurations. RCAgent investigates cloud faults, and ORACL recommends resources for microservices. Research on feature acquisition asks whether extra information is worth its cost. We apply that idea to a live stream. Could an extra check change what the supervisor should do?

## 4. Can more evidence improve the action?
**Faiza, 1:33–2:02**

We wanted to see whether the system could do less diagnostic work while still making a useful decision. Our contribution is the rule for when to probe and the design that connects it to safe action. We tested it by giving different policies the same workloads and incidents.

## 5. From system signals to a guarded action
**Faiza, 2:02–2:50**

EcoStream starts with signals like the backlog and recent restarts. A language model suggests likely causes. The controller then estimates the cost of keeping the setup or rescaling it. The amount of saved state and the backlog help estimate the work of recovering after a change. If a change is selected, the guard checks it before execution and verifies the result afterward. Raihan will explain how the controller decides whether to run another check.

## 6. When is another probe worth running?
**Raihan, 2:50–3:45**

Thanks, Faiza. A probe is an extra check, such as testing whether the output is slow. Follow the branches in the diagram. If the same action is best for every likely cause, EcoStream stops probing. Otherwise, it asks whether a probe could improve the choice enough to cover its cost, including the delay. If the answer is yes, it runs the best eligible probe and updates what it knows.

## 7. The policies faced the same traces
**Raihan, 3:45–4:20**

We used Kafka and Flink as the testbed. Each policy saw the same input and incident in a matched run. There were 612 assignments in total. The two language-model agents used the same tools and action selector. The main difference was when they ran an extra check. Sabbir will show what that changed.

## 8. EcoStream cut diagnostic effort
**Sabbir, 4:20–4:45**

Thanks, Raihan. This chart uses the 107 runs with logs from both agents. EcoStream took zero extra probes, versus 204 for conventional diagnosis. It decided faster in 106 pairs and saved a median of 1.49 seconds per decision. Table II shows the work each policy did.

## 9. Table II shows where diagnostic effort fell
**Sabbir, 4:45–5:15**

Focus on the highlighted row. EcoStream made one initial model call per logged decision and took no extra probes. It used about half as many tokens overall. This table includes all available logs: 108 for EcoStream and 107 for conventional diagnosis. The chart before it shows only the matched pairs. So the call counts differ by one for EcoStream.

## 10. Probes changed diagnoses while hold still won
**Sabbir, 5:15–5:45**

The conventional probes gave some useful information. The top diagnosis matched the incident label in 22 traces before probing and 25 afterward. Those labels give us an approximate answer. In the fitted cost model, keeping the setup was cheaper for every possible cause. That is why EcoStream could stop early.

## 11. The two LLM agents each passed 104 of 108
**Sabbir, 5:45–6:15**

Did fewer probes come with worse service? Out of 612 assignments, 604 met the checks for correct output, tail latency, and backlog clearance. Of those, 592 also had complete resource measurements. Each language-model agent passed 104 of 108. To compare their latency and CPU fairly, Table V uses the runs that passed under both policies.

## 12. Table V puts service and CPU in context
**Sabbir, 6:15–6:55**

Look at the highlighted conventional diagnosis row. Both agents passed 103 of the same runs. On those runs, the median difference in p99 latency was one millisecond higher for EcoStream. P99 measures the delay just below the slowest one percent of outputs. Every requested CPU interval includes zero, so we can’t conclude that EcoStream saved requested CPU. Read this with Table II: the clear gain was less diagnostic work, with a small observed latency difference against conventional diagnosis.

## 13. The next test needs a real action choice
**Sabbir, 6:55–7:35**

We tested with one streaming stack, one language model, synthetic traffic, and a small set of actions. The supervisors kept the setup throughout the main evaluation. All eight planned rescales completed in a separate test, showing that the mechanism could carry out those changes. Next, we’ll test incidents where different causes favor different actions. Then we can see whether a probe leads to a better change.

## 14. Diagnose only as far as the decision requires
**Sabbir, 7:35–8:00**

In our study, EcoStream avoided 204 probes and saved a median of 1.49 seconds per decision. That matters when the same action is already best for every likely cause. The next test is when a probe could change that action. Thank you.

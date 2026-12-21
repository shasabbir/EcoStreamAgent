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

Follow the diagram from left to right. The observer collects signals such as backlog and restarts, and the language model suggests possible causes. The decision engine estimates the cost of holding or rescaling. Saved state and backlog help estimate recovery work. The guard checks and verifies any change. Runtime measurements feed back into the observer. Raihan will explain when EcoStream asks for another probe.

## 6. When is another probe worth running?
**Raihan, 2:50–3:45**

Thanks, Faiza. A probe is an extra check, such as testing whether the output is slow. If the same action is best for every likely cause, EcoStream selects it. Otherwise, it scores the available probes. If the expected improvement outweighs the cost, including delay, it runs the best probe, updates the probabilities and checks again. If no probe is worth running, it selects the current best action.

## 7. The policies faced the same traces
**Raihan, 3:45–4:20**

Three workloads, six scenarios, and repeated traces gave us 108 matched blocks. Five main policies replayed each block. Two smaller ablations brought our total to 612 assignments. Both LLM agents used the same model, tools and action selector. Their main difference was when to probe. Sabbir will explain what changed.

## 8. EcoStream cut diagnostic effort
**Sabbir, 4:20–4:45**

Thanks, Raihan. Across 107 matched traces, EcoStream made 107 model attempts and took no extra probes. Conventional diagnosis made 213 attempts and 204 probes. EcoStream decided faster in 106 pairs, saving a median of 1.49 seconds. Table II gives the full comparison.

## 9. Table II shows where diagnostic effort fell
**Sabbir, 4:45–5:15**

Table II includes all available decision logs. EcoStream has 108 audits, one more than the 107 matched pairs. It used about half as many model calls and tokens. The deterministic version used no model calls and was faster in its 36 ablation runs.

## 10. Probes changed diagnoses while hold still won
**Sabbir, 5:15–5:45**

Conventional probes improved agreement with the incident labels from 22 to 25 of 106 traces. The lower Brier score also means the probabilities agreed more closely with these approximate labels. Yet all 648 fitted cost comparisons favored hold. That explains why extra evidence did not change the chosen action.

## 11. The two LLM agents each passed 104 of 108
**Sabbir, 5:45–6:15**

Did less diagnosis affect service? Of the 612 assignments, 604 met the checks for correct output, latency and backlog clearance. Of these, 592 also had complete resource measurements. Each LLM agent passed 104 of 108 assignments. Table V compares the matched runs passing under both policies.

## 12. Table V puts service and CPU in context
**Sabbir, 6:15–6:55**

Look at the conventional diagnosis row. Both agents passed 103 of the same traces. EcoStream's median paired p99 was one millisecond higher. P99 is the delay that 99 percent of outputs stay within. Every CPU confidence interval includes zero, so CPU savings remain inconclusive. Tables II and V show less diagnostic work with a small observed latency difference.

## 13. The next test needs a real action choice
**Sabbir, 6:55–7:35**

We used one streaming stack, one model, synthetic traffic and limited actions. Every held-out decision selected hold. Separate calibration completed all eight prescribed rescales, demonstrating that the execution mechanism worked in those tests. Next we need incidents where different causes favor different actions, to see whether probing improves the selected intervention.

## 14. Diagnose only as far as the decision requires
**Sabbir, 7:35–8:00**

EcoStream shows how a stream supervisor can stop investigating when the fitted action choice is the same across likely causes. It avoided 204 probes and saved a median of 1.49 seconds per decision. Thank you.

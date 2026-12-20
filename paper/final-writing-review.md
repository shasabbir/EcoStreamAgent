# Final writing review

Review of the revised manuscript, with emphasis on the first page. The audit uses the included manuscript sections, supplement, frozen evidence, and local source. The PDF and submission archive were left intact.

## First page

**Major editorial improvement.** Start with why this problem matters to a big-data system. The current first sentence introduces Kafka and Flink directly. The opening would be stronger if it first explained that live event streams continuously feed time-sensitive computations, that overload can delay outputs, and that changing a stateful computation may interrupt processing. The existing join example can follow immediately.

Suggested opening, using the manuscript's existing stream-processing foundation citations:

> Continuous data streams support time-sensitive tasks such as monitoring online activity and updating service metrics. A stream-processing system must produce timely, correct results while retaining the information needed by future events. When processing cannot keep up with incoming data, an operator must decide whether to investigate the cause, change resource allocation, or leave the job running. In a stateful system, changing the configuration can itself incur recovery and replay costs. This makes the value of additional diagnostic evidence an operational question.

Follow this paragraph with the current Kafka–Flink join example, removing repeated discussion of backlog and reconfiguration. Explain that Kafka buffers and delivers records from producers, Flink performs the computation, and the sink records outputs. In the actual study the join emits every matching impression–click pair sharing the same key and window. The key is a synthetic grouping identifier.

| Source location | Assessment | Suggested repair |
|---|---|---|
| [Title](main.tex:18) | Suitable. Selective diagnosis is defined in the abstract. | Keep the title. |
| [Abstract](main.tex:33) | Quantitatively grounded. The passing CPU comparison and the meaning of an episode are compressed. | Clarify that the 612 episodes are policy assignments across 108 matched blocks. Use “median supervisory decision time” and identify probe calls separately from output latency. |
| [Opening](main.tex:42) | The stream example explains state and checkpoints. The application motivation is missing before it. | Use the suggested opening and say that the example is drawn from this experiment. |
| [Operational problem](main.tex:44) | Good explanation of similar symptoms and reconfiguration costs. | Define backlog on its first occurrence as unprocessed input. A short concrete example of why a slow sink and inadequate processing capacity can favor different actions would reinforce the connection to diagnosis. |
| [Prior approaches and gap](main.tex:46) | The central question is clear, but the sentence asking how much work can be avoided already assumes the same action. | Explain how the controller can determine whether another observation could change the selected intervention, and that the study measures overhead when the fitted ranking is invariant. Avoid broad novelty or superiority claims. |
| [Proposed method](main.tex:48) | Good separation of language interpretation, numerical selection, and guarded execution. | Say explicitly that both agents share the same action selector. Conventional diagnosis decides whether to gather more evidence through its interpreter, while EcoStream evaluates the expected operational value of another probe. |
| [RQ1–RQ3](main.tex:51) | The three questions map to the reported timing, state-cost ablation, and service/CPU comparisons. | Replace “how much work” with the actual measures (calls, probes, and decision time). Add “fitted” where action estimates are discussed. |
| [Contributions](main.tex:58) | The three entries distinguish rule, implementation, and evaluation. | State that the rule adapts a value-of-information principle to a stateful action catalogue. Add the finding that the held-out comparison characterizes common-action stopping and the assigned calibration tests exercise the alternative execution path. |

## Remaining methods and results details

| Source location | Priority | Finding | Repair from existing records |
|---|---|---|---|
| [Incident injection](sections/proposed-methodology.tex:138) | High | Worker degradation and checkpoint pressure are named, but their actual control settings are omitted. | State that worker degradation injects a 50-ms per-record delay on subtask zero of the worker map, and checkpoint pressure adds a 50-ms delay to checkpoint snapshot calls. Mention that skew routes 85% of the injected event-selection decisions to key zero, with the remaining draw uniform; nominal has no injection. |
| [Policy comparison](sections/proposed-methodology.tex:143) | High | “Share the initial interpretation” could indicate reuse of one model output across both runs. The initial call happens separately. | Say that the two agents use the same interpreter, prompt, input schema, and action selector, with separately measured calls. |
| [Action-effect model](sections/proposed-methodology.tex:88) | High | Recovery bounds are described without the numeric limit or the full calibration procedure. | State the verified supervisor recovery limit of 180 s and specify the actual residual order statistic used to construct each bound. Report the calibration count per action-hypothesis cell. |
| [Outcomes](sections/proposed-methodology.tex:173) | High | The backlog threshold and clearance stability window remain qualitative. | Describe both observed completion paths. A completed source with a stable running job and zero measured backlog for 15 s must also satisfy the output oracle. A finished job must remain in the finished state through the 15-s window. The verification window is 20 s and the 480-s timeout is a separate endpoint. |
| [Related Work](sections/literature-review.tex:50) | Medium | The paragraph on diagnostic systems shifts into a catalogue of names. | Shorten the broad examples and strengthen the closing connection from diagnostic accuracy to the value of information for action selection. The ten-work comparison table already helps orient readers. |
| [Results](sections/held-out-results.tex:44) | Medium | “Little improvement” is imprecise because the top-rank match count rises while both probability scores worsen. | Say that top-rank agreement increased slightly, while the Brier score and log loss worsened against scenario labels. |
| [Discussion](sections/held-out-results.tex:153) | Medium | The restrictions are listed, but the limited action catalogue deserves a direct link to the all-hold outcome. | Explain that the tested rescale could add parallel instances but could not directly remove a sink bottleneck or redistribute a dominant key. Diagnosis can change without opening up a feasible response. |
| [Conclusion](sections/held-out-results.tex:159) | Low | The conclusion is concise and consistent with the measurements. | Keep the median decision-time saving and the condition that the fitted action is invariant. |

The incident settings and time windows above were checked against the frozen per-run private configurations in the existing artifacts. The injection mechanisms are defined in [WorkerEffects.java](../workloads/src/main/java/org/ecostream/workloads/WorkerEffects.java), the generated keys in [workload.py](../src/ecostream/workload.py), and the clearance/decision gates in [episode.py](../src/ecostream/episode.py). Recovery bounds are calculated by [study_model.py](../src/ecostream/study_model.py).

## Submission assessment

The paper is a readable, evidence-backed draft with a coherent scope. The first-page revisions and the missing incident and measurement details are the remaining priority writing patches. The compiled source/PDF pair should be rebuilt after those changes.

The target journal still determines final formatting, corresponding-author metadata, author declarations, and the materials to release. The repository's reference notes document outstanding final-version and publication-notice checks. No additional simulations or implementation changes are needed for this set of writing and documentation improvements. Scientific claims of better intervention selection remain outside the measured study.

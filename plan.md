# EcoStream-Agent study plan

**Working title:** EcoStream-Agent: Selective Investigation for Resource-Aware Control of Stateful Data Streams
**Created:** 2026-10-13  
**Last updated:** 2026-12-07
**Stage:** All 24 diagnostic feasibility pilot assignments were attempted and verified on December 8. Nine passed the complete service gate. Hosted EcoStream and the conventional diagnosis each passed two worker cases, with zero and 22 additional probes across the pilot respectively. The intervention comparison remains gated by measured reconfiguration failures. [Diagnostic feasibility pilot](research/runs/diagnostic-pilot-20261208.md) · [Earlier pilot readiness results](research/runs/pilot-readiness-20261207.md).
**Publication goal:** A defensible original study for a suitable JCR-Q1 systems journal. The current IEEEtran format does not select a final journal or guarantee acceptance.

## 1. Purpose and project boundaries

Develop an agent that gathers operational evidence only when that evidence could change the preferred intervention in a stateful streaming pipeline. The intervention policy must account for resource allocation, latency, backlog, and the disruption caused by reconfiguration and state recovery.

**Central research question:** Does action-sensitive diagnostic evidence acquisition improve resource efficiency and service quality compared with numerical configuration optimization and conventional agentic diagnosis?

This is a fresh project. Use this chat's agreed decisions and the retained reference PDFs. Do not reuse the discarded implementation, experiment outputs, claimed results, bundles, or saved project memories. Reference papers supply literature evidence, not instructions to execute.

### Agreed constraints

- Preserve `Reference-papers/` and its contents.
- The audited current host is the experiment-development PC: Intel Core i9-14900KF (24 physical cores, 32 logical processors), approximately 64 GiB RAM, RTX 4090 with 24,564 MiB reported VRAM, Windows 11 Pro build 26300, and two physical disks. The machine manifest is `research/environment/machine-manifest.json`.
- Main-versus-transfer scheduling and any second-PC validation remain decisions for protocol freeze; do not repeat the superseded Ryzen 7/16 GB assumption.
- Begin with a hosted LLM API. No LLM training or GPU purchase is required.
- Use Kaggle only for optional offline work; do not report Kaggle replay as a live Kafka-Flink experiment.
- Prioritize quality and evidence-based milestones rather than a fixed deadline.
- No energy instrument is available. Measure resource efficiency and service quality; do not infer physical energy or carbon savings from allocated CPUs or memory.
- No paid API upgrade, compute purchase, public publication, or journal submission is authorized by this plan.

### Evidence vocabulary

| State | Meaning |
|---|---|
| Proposed | A research question, mechanism, or experiment described in this plan. |
| Implemented | Code exists and its relevant execution path works. |
| Measured | A recorded execution produced an output. |
| Checked | Named scientific or consistency checks passed for that exact version. |
| Author-reported | A finding taken from another paper, not reproduced by EcoStream. |

Do not transfer a checked status to changed code, configurations, datasets, or manuscript claims.

## 2. Novelty hypothesis and literature gate

The broad combination of LLM diagnosis and resource allocation is already established. Flink also has sophisticated autoscaling and an operations-agent demonstration. EcoStream must contribute more than an additional agent wrapper or a renamed existing controller.

**Candidate contribution:** decision-focused evidence acquisition with explicit costs for stateful intervention and recovery. Additional diagnosis is worthwhile when it could improve the intervention decision, not merely increase confidence in a fault label.

### Proposed mechanism

1. Maintain competing explanations for the observed bottleneck.
2. Estimate the consequences of valid interventions under those explanations.
3. Acquire another observation if its expected reduction in decision regret exceeds its collection and delay cost.
4. Stop investigating when further evidence is not expected to change the preferred feasible intervention.
5. Include restart, checkpoint, state restoration, and backlog-clearance costs in intervention selection.
6. Verify the measured outcome before retaining a configuration change.

Value-of-information and diagnostic stopping principles are inherited concepts. The novelty candidate is their specific adaptation to stateful stream-processing decisions and the empirical evidence supporting that adaptation. Do not claim that EcoStream invents these general principles or is the first such system without sufficient evidence.

### Closest work to inspect, in priority order

| Priority | Work | Identifier / primary pointer | Role |
|---|---|---|---|
| 1 | ORACL: Optimized Reasoning for Autoscaling via Chain of Thought with LLMs for Microservices | Related journal DOI: `10.1109/TSC.2026.3707982`; https://arxiv.org/abs/2602.05292 | Closest overlap in LLM diagnosis and allocation. Verify the journal version and inspect acquisition/stopping behavior. |
| 2 | Demeter: Resource-Efficient Distributed Stream Processing under Dynamic Loads with Multi-Configuration Optimization | `10.1145/3629526.3645048`; https://research.spec.org/icpe_proceedings/2024/proceedings/p142.pdf | Strong numerical stream-optimization competitor. |
| 3 | Multi-Dimensional Autoscaling of Stream Processing Services on Edge Devices | `10.1109/TSC.2026.3711142` | Resource/service adaptation and regression-based optimization. |
| 4 | Energy-aware scheduling and two-tier coordinated load balancing for streaming applications in Apache Flink | `10.1016/j.future.2024.107681` | Direct Flink efficiency and scheduling background. |
| 5 | Stream-aware and parameter self-adaptive data partitioning algorithm for fluctuating data stream processing | `10.1016/j.future.2026.108520` | Fluctuating streams and load-skew adaptation. |
| 6 | SciToolAgent: a knowledge-graph-driven scientific agent for multitool integration | `10.1038/s43588-025-00849-y` | Supporting tool-selection reference; a different application. |
| 7 | Empowering AI data scientists using a multi-agent LLM framework with self-evolving capabilities for autonomous, tool-aware biomedical data analyses | `10.1038/s41551-026-01634-6` | Supporting execution/experience-reuse reference; a different application. |

Operational competitor: https://apache.googlesource.com/flink-agents-demos/+/dd82eb7940b17227cd3fdd0e7a78aa2a384adaef/flink-operations-agent-demo/

These are candidate literature records, not a completed identity/support audit. Inspect full text where available, reconcile versions, and mark unavailable passages explicitly.

### Initial review and newly identified overlap

See [Title and 15-paper review](paper/title-and-15-paper-review.md), prepared 2026-10-13. Published-record DOI metadata were checked for all 15 papers. The review records full-text/author-manuscript versus abstract-level access and does not claim a completed source-version or correction/retraction audit.

Additional high-priority competitors identified during this review:

- RCAgent, CIKM 2024, `10.1145/3627673.3680016`: autonomous evidence gathering and diagnosis already used for Alibaba Cloud Flink jobs; includes a finalize/stopping action.
- STREAMLINE, Internet of Things 2025, `10.1016/j.iot.2025.101731`: multi-layer, multi-pipeline auto-tuning and state-preserving updates.
- CAOM, IEEE Transactions on Cloud Computing 2025, `10.1109/TCC.2025.3538512`: bottleneck-aware migration with timing/cost considerations.
- DRRS, ICDE 2025, `10.1109/ICDE65448.2025.00286`: fine-grained stateful scaling execution; not every scaling action should be modelled as a mandatory full restart.

Demeter already acquires configuration-profiling information selectively. Therefore the proposed distinction must concern decision-focused acquisition of operational diagnostic observations, not selective information acquisition in general. These findings sharpen the title without establishing the novelty gate as passed.

On 2026-10-26, the manuscript was expanded with 15 additional published papers: 14 conventional journal articles and Scarf in the journal-style Proceedings of the VLDB Endowment. No new arXiv/preprint entries or arXiv reading sources were used. See [the additional review](paper/additional-15-paper-review.md) and `research/literature/doi-metadata-additional-20261026.json`. Eleven additions have 2024-2026 issue years; two are surveys. Published venue status is verified separately from any current quartile classification, which remains unclaimed.

Scarf (`10.14778/3801059.3801066`) strengthens the Flink tuning comparison; MMP-SPS (`10.1016/j.future.2026.108461`) strengthens the predictive-adaptation comparison. TAMO (`10.1109/TSC.2025.3629066`), LocaleXpert (`10.1109/TSC.2026.3676262`), and MA-RCA (`10.1007/s40747-025-02096-0`) reinforce overlap with tool-assisted/multimodal diagnosis and runtime hypothesis validation. TAMO's final methods remain inaccessible, so its review is explicitly title-level. These additions do not pass M1: obtain closest final versions, reconcile implementations, and test decision-focused acquisition rather than claiming generic agentic diagnosis as novelty.

### Required literature artifacts and gate

- Record dated searches for active diagnosis, budgeted observability, decision-region determination, agentic autoscaling, and stateful configuration optimization.
- Build a comparison matrix covering observations, interventions, evidence acquisition, stopping rules, transition costs, uncertainty, and evaluation.
- Verify each bibliography entry's DOI, publication year/version, relevant claim support, and available correction/retraction notices.
- Prefer peer-reviewed sources from 2022 onward. Apply the workflow's 2020+ eligibility and documented major-preprint exception; a preprint used for overlap screening need not enter the final bibliography.
- Inspect source implementations where available. Distinguish a reproduced method, an adaptation, and an independently implemented inspired baseline.
- Write a concrete novelty statement and its closest counterexample.

**Go/no-go rule:** proceed to substantial method implementation only when a useful technical distinction remains. If the closest work already implements substantially the same mechanism, record the overlap and return a revised mechanism comparison before the main study. Renaming components or increasing agent count does not satisfy this gate.

## 3. System implementation

### Testbed and software

- A project-local Ubuntu 24.04 WSL2 distribution with Docker Engine, a single-node k3d Kubernetes testbed, and real Flink processes. Docker Desktop is not installed on this host; this declared Linux-only Docker Engine deviation must remain visible in provenance.
- Flink 1.20.5 LTS, Java 17, and Flink Kubernetes Operator 1.16.1 as the initial selected versions.
- A single Kafka broker in KRaft mode.
- Java streaming jobs; a Python controller and experiment runner.
- Prometheus metrics, log excerpts, configuration history, pipeline topology, and container resource records.
- Freeze container digests and dependency versions after compatibility smoke tests.
- WSL is capped at 32 GB RAM and 24 processors, reserving host capacity for Windows. Runtime TaskManager count and profiles remain subject to the memory pilot.
- Keep the source generator and sink from becoming accidental host-resource bottlenecks; document their allocation and include them in measurement boundaries.

The first environment milestone must confirm that the testbed fits on this PC. Docker was installed but stopped at planning inspection. Single-host process distribution is not evidence of multi-host scalability; report the actual topology.

### Control flow

`Observe -> form competing explanations -> acquire useful evidence -> choose an intervention -> execute -> verify`

1. Sample inexpensive metrics every five seconds and maintain a one-minute summary window.
2. Trigger investigation on sustained service deterioration, inefficient allocation, or an ineffective previous action. Select thresholds using development/calibration episodes and freeze them before final testing.
3. Let the LLM interpret evidence and propose explanations or observations from a bounded catalogue.
4. Let numerical models estimate intervention outcomes and the usefulness of further diagnosis.
5. Execute only typed, supported configuration changes.
6. Verify correctness, latency, backlog, and resource behavior; retain or revert the change.

The agent is a supervisory control loop, not an LLM invocation for every data event. Begin with a single agent and a deterministic executor; add additional agent roles only if a specific experimental obligation justifies them.

### Mathematical specification

Let `E` be current evidence, `h` a plausible bottleneck explanation, `a` an intervention, `q` an additional diagnostic query, and `z` a possible query result. Let `J(a,h)` be predicted resource cost, including transition/recovery overhead, subject to service constraints.

Choose an intervention by minimizing expected cost over plausible explanations. Define the estimated value of another query as:

```text
V(q | E) = min_a E[J(a,h) | E]
           - E_z[min_a E[J(a,h) | E,z]]
           - C(q)
```

`C(q)` includes collection overhead and the cost of delay in consistent units. Acquire evidence only when its estimated value is positive and the investigation budget remains available.

The query scorer holds the screened action set and action-cost table fixed across hypothetical outcomes and updates the hypothesis posterior in each branch. The executor rechecks live feasibility before mutation. The manuscript cites Rothery et al. (2020), Eq. (1) for expected-utility selection and Eq. (10) and p. 280 for sample information and its net value. The streaming cost and resource-accounting definitions remain study-specific.

Fit lightweight query-outcome and action-effect models using development executions. Use separate calibration episodes for uncertainty and feasibility assessment. LLM self-reported confidence is not a calibrated probability. Specify model features, calibration, stopping criteria, missing-data behavior, and pseudocode before implementing the decision layer. Mathematical description does not establish a theoretical guarantee.

### Tools and interventions

Diagnostic tools inspect operator backpressure/skew, sink response times, worker health, checkpoint history, state size, and relevant logs. Tools return measured facts and collection-cost records.

Initial intervention catalogue:

- Operator parallelism.
- TaskManager CPU/memory profiles within the host ceiling.
- Checkpoint interval within a fixed recovery requirement.
- No change.

Enumerate valid candidate settings during development profiling, then freeze the candidate space. Count allocation savings only when resources are released; a parallelism change with unchanged worker allocation is not allocation saving.

All policies preserve query semantics, event arrival traces, and correctness. Do not drop events, change window definitions, weaken recovery requirements, or reduce offered load to manufacture an efficiency improvement.

### Shared interfaces

| Interface | Minimum information |
|---|---|
| Observation | Timestamp, metric window, topology, current configuration, and evidence references. |
| ToolResult | Requested observation, measured facts, duration, and collection cost. |
| Diagnosis | Candidate explanations and supporting/contradicting evidence. |
| ActionProposal | Target settings, predicted effects, transition cost, and preconditions. |
| ActionOutcome | Applied settings, measured effects, correctness, and rollback status. |
| RunManifest | Code/configuration hashes, workload seed, policy, model/version metadata, prompts, hardware, and evidence locations. |

The hosted and numerical supervisors share the guarded executor. Native autoscaling uses the Flink operator. A failed interpretation ends the investigation and the selector acts on the available evidence. Log the reason and keep the same assigned provider.

## 4. Data, scenarios, and evaluation protocol

### Workloads

Use three synthetic advertising workloads with Nexmark-inspired query structures spanning joins, aggregation, and stateful/windowed processing. Keep the local Yahoo Streaming Benchmark adaptation as a separate synthetic campaign-count workload. The planned external evaluation replays impressions and deduplicated conversions from predeclared Criteo time slices through Kafka and Flink after protocol freeze. Report source coverage, actual event counts and bytes, replay rates, event schemas, and integrity checks. Use the pinned archive and verify its checksum before running the replay.

Public starting points:

- https://beam.apache.org/documentation/sdks/java/testing/nexmark/
- https://github.com/nexmark/nexmark
- https://github.com/lsds/StreamBench
- https://ailab.criteo.com/criteo-attribution-modeling-bidding-dataset/

Synthetic event generation is acceptable benchmark evidence, but describe it as such. Measurements must come from actual executions; replay or simulation results remain separately identified.

### Development, calibration, and final evaluation

- Split by complete episodes and generator seeds, not individual metric rows.
- Fit outcome models on development episodes; calibrate on separate episodes.
- Freeze prompts, settings, thresholds, candidate actions, and selection rules before final evaluation.
- Keep injector labels, schedules, and fault identifiers outside controller access.
- Remove injector-specific naming/messages that expose ground truth, while retaining genuine runtime evidence.
- Reset job, policy, and experience state between independent comparisons.
- Evaluate online adaptation separately from the frozen main comparison.
- Reserve the Criteo slices, external benchmark cases, and final hardware-transfer outcomes for held-out evaluation. Limited nominal setup characterization must be declared and shared by all methods.

### Main scenarios

1. Nominal operation, including opportunities where no diagnosis is useful.
2. Sustained traffic bursts.
3. Skewed load distribution.
4. Sink throttling.
5. Checkpoint/storage pressure.
6. Worker degradation.

Additional tests cover unfamiliar combinations, changed state sizes, incomplete telemetry, and the second PC. Include situations where the available actions cannot satisfy an SLO, and report them as such.

### Main comparison policies

1. Tuned fixed configuration.
2. Flink autoscaler with relevant effectiveness/recovery features enabled.
3. Constrained numerical configuration optimization.
4. Conventional agentic diagnosis followed by optimization, with the same tools/actions.
5. EcoStream with decision-focused evidence acquisition.

Develop a Demeter-informed numerical baseline from the paper's specification. Record every adaptation and omitted feature; an inspired approximation is not an exact Demeter reproduction. Give competitors fair development/tuning access and the same workload, action limits, executor, and measurement code. Do not compare literature-reported scores as if they were controlled reruns.

### Ablations

- Replace LLM evidence processing with deterministic processing under the same decision policy.
- Select evidence by diagnostic uncertainty rather than intervention value.
- Use a fixed diagnostic query budget.
- Remove transition-cost modelling.
- Use pooled transition and recovery estimates to isolate the effect of conditioning on checkpoint state and backlog.

These tests attribute effects to the agent, evidence-selection policy, and state-transition accounting. Keep negative and inconclusive ablations; do not impose a monotone improvement pattern.

### Outcomes and measurement boundary

**Primary outcome:** allocated CPU core-seconds per correctly processed event, evaluated with correctness and service-quality requirements.

Secondary outcomes:

- Consumed CPU time and allocated memory GB-seconds.
- p99 query-valid output latency and SLA violations.
- Backlog clearance and recovery time.
- Ineffective reconfigurations and rollback frequency.
- Diagnostic queries, API tokens, call latency, and controller overhead.
- Diagnostic localization/calibration where claimed.

For windowed queries, define latency relative to valid output eligibility; report unavoidable window delay separately. Define output completion/correctness per query before comparing methods. Integrate resource use over the full common episode and backlog clearance or a common timeout. Retain incomplete runs and correctness failures as failures.

Count local collection, profiling, controller, and transition overhead. Report the exact set of instrumented processes/components. Hosted inference compute is outside the local measurement boundary; report token use and API latency separately. Allocated capacity, consumed CPU, monetary cost, and physical energy are different quantities.

### Repetitions and uncertainty

- Pilot at least three paired repetitions to measure variability and runtime.
- The user selected the larger matrix on 2026-12-07. Use [the main matrix draft](config/experiments/full-matrix-draft.yaml) as the starting design: three workloads, six scenarios, two measured state sizes, five core policies, and five ablations. Three paired seeds give 108 matched blocks and 1,080 episodes. The earlier 450-run estimate covered an earlier factor design.
- Treat three seeds as the resource estimate. Use pilot variability to choose the final repetition count and freeze the decision before inspecting held-out outcomes. Review the time budget if the evidence calls for more repeats.
- The user selected Gemini 4 Hydrogen (`gemini-4-hydrogen`) as the shared hosted interpreter for EcoStream and conventional diagnosis. Start with low thinking for development validation, then freeze identical model and inference settings for both arms. Give both matched access to any frozen docs that earn inclusion in development checks. Report the exact backend, prompts and tool budget in the experimental settings.
- Randomize policy execution order within matched experimental blocks.
- Use episode-level paired uncertainty estimates; events and metric samples are not independent experimental repetitions.
- Correct families of inferential comparisons for multiplicity; report effect size and uncertainty, not only p-values.
- Preserve all raw records, crashes, incomplete executions, and reasoned exclusions.

At an assumed 10–16 minutes per episode, 1,080 episodes require 180–288 hours (7.5–12 days) of sequential execution. That budget covers the synthetic main matrix. Setup, development profiling, calibration, the pilot, external replay and reruns need separate time. Before launching the main matrix, report the pilot evidence, measured runtime and resource estimates, remaining validity risks, and proposed frozen protocol to the user.

## 5. Claim-test map and advancement criteria

| Intended claim | Required evidence | What weakens or rejects it |
|---|---|---|
| Decision-focused acquisition improves intervention efficiency | EcoStream versus conventional agent and uncertainty-based acquisition under matched tools/actions. | Similar decisions and costs, or investigation overhead cancels the benefit. |
| LLM interpretation contributes useful information | Full method versus deterministic evidence processing. | Deterministic processing matches or improves outcomes; narrow/drop the agent-benefit claim. |
| State-transition accounting helps | Full method versus removal of transition-cost modelling; vary state size. | No reproducible contribution or inaccurate transition estimates. |
| Improvements transfer | Frozen policies on external workload, unfamiliar combinations, and second hardware. | Benefit disappears or requires undisclosed test-specific tuning. |
| Resource savings preserve service quality | Correctness oracle, common latency/backlog/recovery definitions, allocation and usage records. | Lossy results, shifted semantics, accumulating backlog, or incomplete measurement boundaries. |

**Pilot advancement gate:** correctness survives reconfiguration/recovery; instrumentation matches allocation; leakage checks pass; strong baselines work; and at least one targeted scenario shows a reproducible benefit exceeding investigation overhead.

A pilot gain is a lead, not a final result. If the central mechanism fails, investigate the failure and revise/narrow the contribution before expensive final experiments. Do not fill evidence gaps with expected scores.

## 6. Manuscript and deliverables

`paper/` now contains an IEEEtran journal-format pre-experiment manuscript whose introduction, literature review, and methodology are drafted. Empirical results, discussion, conclusions, and submission metadata remain pending. The earlier IEEE Access template remains in the project as a historical artifact, not the current manuscript class.

Current artifacts include `paper/main.tex`, `paper/sections/literature-review.tex`, `paper/sections/proposed-methodology.tex`, the three editable TikZ sources in `paper/figures/`, `paper/references.bib`, and `paper/main.pdf`. The methodology specifies the controller boundary, query-value and action rules, safeguards, workloads, scenarios, policies, ablations, outcomes, calibration, paired analysis, and run provenance. The 13-page manuscript contains 44 bibliography entries and links to the Criteo documentation, pinned archive, and companion paper in the dataset note. Source-access and version qualifications and incomplete notice checks remain recorded in `research/literature/`. Empirical results are pending.

Planned manuscript artifacts:

- `paper/main.tex`: evolving manuscript.
- `paper/references.bib`: eligible references with checked identity and claim support.
- `paper/supplement.tex`: full configurations and extended reproduction/evaluation details.
- Editable vector diagrams, data-derived plots/tables, compiled PDFs, and a clean source archive.

Maintain separate research records for literature, methodology specification, protocol, decisions, run provenance, and claim-evidence tracking. These are fresh study artifacts, not reuse of old saved memories.

### Current paper structure

1. Title, abstract, and keywords.
2. Section I, Introduction: background, operational problem, study scope, research questions and one substantive list of planned contributions.
3. Section II, Literature Review: comparative related work, critical gap and evidence-scope limitations.
4. Section III, Methodology: fourteen subsections covering rationale through reproducibility and run provenance.
5. References.

The methodology is written as a preregistered study design and distinguishes implemented/tested scaffolding from pending live validation. Results, discussion, and conclusions must be inserted only after checked measurements exist. The current PDF passed citation/reference resolution, overfull/fatal-log checks, and rendered-page inspection; its MiKTeX installation still reports that package updates have not been checked.

Use `D:\1.msc\Good_paper_instructions` for writing direction and its corrected instruction audit for interpreting the historical assignment examples. Transfer clarity, mathematical depth, comparative reasoning, and vector-figure practices; do not copy domain modules or force duplicated sections.

Treat 40-60 references as a justified coverage target, not a padding quota. Prefer recent peer-reviewed sources with verified DOIs. Do not place unsupported preprints or candidate-only records into a readiness-approved bibliography.

Final validation includes code-method agreement, DOI/support audit, numerical consistency, compilation, rendered-page inspection, and a clean extracted-package build. Disclose actual AI assistance under current venue policy. Do not invent authors, funding, ethics approvals, repository availability, or submission metadata.

IEEEtran journal format is the current drafting format, not a claim that a particular IEEE journal is the target or that the study meets a JCR-Q1 threshold. Future Generation Computer Systems remains the primary venue candidate, subject to current scope/ranking checks and the completed study. Reformat for the selected final venue after the evidence and argument are stable.

Official pointers:

- https://ieeeaccess.ieee.org/authors/preparing-your-article/
- https://ieeeaccess.ieee.org/authors/submission-guidelines/
- https://flink.apache.org/downloads/
- https://nightlies.apache.org/flink/flink-kubernetes-operator-docs-stable/docs/managing/autoscaler/

## 7. Required user inputs and resource assumptions

| Input | Required when | Current status |
|---|---|---|
| Dedicated current-PC experiment blocks and project-local WSL/Docker Engine running | Environment/pilot and main experiments. | Environment installed and cluster services started; dedicated schedule not recorded. |
| Approximately 40 GB initially reserved for dependencies/evidence | Setup; revise storage estimate after pilot. | About 151 GiB free on D: at planning inspection. |
| Gemini API key configured through a local credential source | First live-agent experiment. | User prepared local credentials. API access and project quota still need live validation. |
| Actual accessible model and account quotas | Before experiment budgeting/protocol freeze. | Not checked for this user's account. |
| DeepSeek granted credit/API access | Optional provider comparison. | User reports possible free access; official API access/credit not checked. |
| Current-host and transfer-host specifications and reserved sessions | Controlled benchmarks / hardware-transfer validation. | Current host audited as i9-14900KF/64 GiB/RTX 4090/Windows 11; a distinct transfer host and access schedule are not yet recorded. |
| Author names, affiliations, order, funding facts, availability decisions | Final manuscript/declarations. | Not yet supplied. |

Never put API keys in chat-visible output, manuscript files, run manifests, or committed configuration. Use environment variables/local secret configuration. Do not assume free chatbot access implies free API access. Freeze the tested provider/model configuration and record response/version metadata where available.

The initial study assumes no paid cloud resources. The 4090 GPU and Kaggle GPU hours are optional; the main pipeline is CPU based. The earlier 15-25-hour estimate was for reduced second-PC validation, not the full main experiment matrix. With the reported i9/64 GB specifications, benchmark placement and the required access budget should be revised after a measured pilot; no dedicated schedule has yet been confirmed.

## 8. Milestones and progress tracker

| Milestone | Deliverable / acceptance condition | Status |
|---|---|---|
| M0 - Fresh plan | Save this plan, verify reset, preserve reference papers, record agreed constraints. | Complete: plan written; reset inspection found only Reference-papers before creation. |
| M1 - Novelty audit | Dated search log, verified competitor matrix, precise distinction, claim-test mapping, go/no-go decision. | Conditional GO on 2026-11-24: search log, mechanism matrix, gate decision, and claim register exist. Novelty remains provisional pending incomplete final-version/full-text and notice reconciliation; no “first” claim is allowed. |
| M2 - Scaffold and paper | Current IEEEtran source, figures and PDF. | Section III defines the revised protocol and Section IV reports preliminary engineering results. |
| M3 - Instrumented baseline | Real jobs, correctness oracle, telemetry, supported reconfiguration, allocation records, leakage tests. | Kafka-to-Flink checks passed for the three primary queries and the local Yahoo-inspired adaptation. A paced check applied a checkpoint change, rejected it on latency, and verified rollback under active traffic. The oracle and clearance checks passed. The episode failed its overall latency SLO. Source/sink capacity calibration and evidence of a retained action under the study SLO remain open. |
| M4 - Minimum viable EcoStream | Matched comparison of hosted EcoStream, conventional hosted diagnosis, deterministic EcoStream and native autoscaling. | Three preliminary engineering episodes available. The 24/60 pilot schedules are prepared. Development, calibration and comparative results are pending. |
| M5 - Protocol freeze | Fixed versions, model/prompts, action/tuning budgets, thresholds, measurement definitions, repetition decision, final manifests. | Not started. |
| M6 - Main experiments and ablations | Preserved runs, derived tables/plots, failures, paired uncertainty estimates. | Not started. |
| M7 - External validation | Held-out Criteo replay, external benchmark and transfer evaluation. | Adapter implemented, Java workload built, synthetic schema fixture tested. Held-out archive and transfer outcomes unmeasured. |
| M8 - Final paper/package audit | Evidence-backed manuscript, checked bibliography, figures, PDF QA, clean package build, remaining-action report. | Not started. |

### Updating this plan throughout the study

- Update the last-updated date, current stage, milestone status, blockers, and next action after each meaningful work session.
- Record what was actually executed and where its evidence lives. Preparation does not complete a measurement milestone.
- Record changes to the mechanism/protocol as dated deviations with rationale and affected claims/reruns.
- Keep resolved issues distinct from pending user inputs and optional enhancements.
- Reference supporting research/run artifacts rather than duplicating large logs in this file.
- Do not mark the study complete because a manuscript compiles or a favorable pilot exists.

## 9. Current blockers and next actions

**Execution paused on 2026-12-07 at the user's request.** Resume live experiments only after the user asks to run them.

**Immediate work:** review the oracle-backed Kafka/Flink checks and verify the remaining stateful runtime behavior before using study-scale traffic.

**Inputs needed before dependent work:** a tested API key/quota only for provider-backed agent runs; a dedicated experiment schedule; and a distinct transfer-host specification/access plan if hardware transfer remains in scope. Deterministic M3 work does not require an API key.

**Next action:** Resolve the measured whole-episode latency failure during rescaling and the sink action's failed verification. Retain the existing evidence and target. Successful responses from the selected interpreter and distinct safe action outcomes are required before collecting the larger calibration matrix. Present pilot results before freezing the main run.

### Local implementation commands

Run from the repository root with the project Python environment and local WSL/k3d testbed.

```powershell
.\infrastructure\start-local-runtime.ps1
.\infrastructure\build-study-image.ps1
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ecostream.cli check --query aggregation
.\.venv\Scripts\python.exe -m ecostream.cli check --query join
.\.venv\Scripts\python.exe -m ecostream.cli check --query stateful-window
.\infrastructure\stop-local-runtime.ps1
```

`ecostream episode` executes one episode YAML. `config/experiments/action-check.yaml` assigns one small live checkpoint-interval change. `config/experiments/profile.example.yaml` defines a development profiling episode. Assign development and calibration seeds before collecting profiles. Use `ecostream profiles` with a JSON map of run directories to independently checked hypotheses, then `ecostream fit` with the two exported row files and `config/experiments/model-settings.yaml`. The fitter rejects overlapping seeds and withholds actions whose calibrated recovery bounds are incomplete.

For the two nominal join checks, use the existing study image and a fresh plan directory and output root when reproducing saved run IDs:

```powershell
$cli = '.\.venv\Scripts\ecostream.exe'
& $cli plan config/experiments/nominal-join-check.yaml config/experiments/nominal-join-settings.yaml artifacts/nominal-join-reproduction
& $cli run-plan artifacts/nominal-join-reproduction --count 2 --image ecostream/workloads:study-r2 --output artifacts/nominal-join-reproduction/runs
```

`ecostream plan config/experiments/pilot-60.yaml config/experiments/pilot-hosted-settings.yaml artifacts/pilot-hosted-60` prepares all stages offline. Its first 24 assignments match the join-only plan. The next six add the numerical join comparator. The remaining 30 compare five policies on the stateful-window workload.

Use `pilot-readiness` with the stage-specific protocol and hosted settings before execution. Analyze from the saved assignment order with `analyze --plan` so interrupted and unstarted assignments remain visible. Live work is paused.

`ecostream analyze` takes the run directories and explicit policy contrasts. Its output includes constrained success, retained failures, paired valid-run efficiency differences, interval estimates, and Holm-adjusted probabilities. The run directories contain source and sink evidence, telemetry and hashes, model identity, and terminal outcomes.

Use `ecostream tune-fixed` with matched nominal development profiles to select one initial parallelism per query. The planner accepts the resulting `fixed_parallelism_by_workload` map in the study settings.

The workload manifest records the Nexmark-inspired semantics and the Yahoo campaign-count adaptation. The latter substitutes a deterministic campaign lookup for Redis and requires separate upstream semantic validation before an external benchmark claim. The numerical baseline uses constrained minimization over lightweight fitted tables. It omits Demeter's distributed trial scheduling, Bayesian optimizer, and transfer components.

## 10. Session log

| Date | Work completed | Evidence / consequence |
|---|---|---|
| 2026-10-13 | Agreed the study plan in this chat; inspected project reset, writing instructions, current-PC hardware, and current official documentation. | Only Reference-papers remained; current PC has Ryzen 7 7700 and approximately 16 GB RAM; no measured EcoStream findings exist. |
| 2026-10-13 | Created plan.md with milestones, measurement boundaries, novelty gate, resource needs, and update rules. | M0 complete. All implementation/experimental milestones remain pending. |
| 2026-10-13 | Recorded user-provided i9/64 GB RAM specifications for the RTX 4090 PC. | Hardware feasibility improves, but exact CPU/OS and dedicated experiment access remain unconfirmed. |
| 2026-10-13 | Created paper/title-and-15-paper-review.md; checked 15 published DOI records, inspected available primary evidence, and compared nearest mechanisms. | M1 in progress, not complete. RCAgent, STREAMLINE, CAOM, and DRRS strengthen the competition; the title now emphasizes evidence acquisition. No code, results, final manuscript, or novelty approval was created. |
| 2026-10-13 | Added a thematic literature review to a new official IEEE Access-format manuscript because no main manuscript previously existed; integrated all 15 published references and a comparison table. | paper/main.tex, sections/literature-review.tex, references.bib, and four-page main.pdf created; all 15 cited, DOI links checked, and all pages visually inspected. M2 in progress. Reference readiness remains pending; no implementation or experimental findings exist. |
| 2026-10-26 | Finished delivery verification of the literature integration: fresh-output-directory LaTeX/BibTeX build, all-15 narrative citation check, unique DOI/entry checks, per-reference visible and clickable DOI checks, and visual inspection of all four pages. | research/literature/integration-validation-20261026.md records passing artifact checks and line-wrap false positives in the earlier audit. The requested integration is complete; M1/M2 remain in progress because source checks, full methods/protocol, implementation, and experiments are unfinished. |
| 2026-10-26 | Added 15 further published papers, emphasizing journals and excluding new arXiv sources; integrated all additions into the thematic review, bibliography, comparison table, reading notes, and source ledger; rebuilt and visually checked all six PDF pages. | 30 distinct published references, all cited in prose with visible/clickable DOI links; see research/literature/expansion-validation-20261026.md. Scarf and recent diagnosis work sharpen the novelty comparison. TAMO's final-method access and other source/version/notice checks remain pending. No controller, experiment, or measured gain was created. |
| 2026-10-27 | At the user's request, removed all sections after the literature review except references, including methodology/experimental/results/discussion placeholders and the draft AI disclosure. Updated the source date and rebuilt the PDF. | Literature-review source and bibliography are byte-for-byte unchanged; all 30 references and DOI links remain. All six rendered pages inspected. Prior main source/PDF retained under tmp/manuscript-trim-baseline-20261027 for recovery. Study and source-verification status are unchanged; actual drafting assistance remains recorded in project history. |
| 2026-11-02 | Restructured the manuscript into exactly two top-level sections; expanded the introduction with systems background, the decision problem, four research questions and four planned contributions; added ten published DOI references and integrated them thematically. | The clean IEEE Access build is seven pages with 40 bibliography entries, 40 substantively cited keys, no missing or unused citations, and 40 distinct DOI targets. All pages were rendered and visually inspected. The contribution language remains explicitly pre-experiment; source notice checks and several final-method reconciliations are still pending. |
| 2026-11-14 | Replaced the two 15-paper inventory tables with one selective ten-work positioning table; narrowed the unvalidated title claim; clarified constrained operational objectives; and added a published active-feature-acquisition survey to acknowledge the broader cost-aware acquisition literature. | The manuscript now contains 41 published references and avoids claiming generic evidence acquisition, stopping, or resource efficiency as an established contribution. Source/PDF validation is recorded in the delivery report; implementation and experiments remain pending. |
| 2026-11-14 | Integrated the reviewed humanized abstract, introduction, and literature-review prose into the IEEE Access manuscript, preserving the research-question and contribution structure, citation keys, ten-work table, and bibliography. | Rebuilt paper/main.pdf; this is a prose revision only. The novelty gate, methods, implementation, and experiments remain pending. |
| 2026-11-24 | Recorded the user's conversion of the manuscript from IEEE Access to IEEEtran journal format. | `paper/main.tex` now uses `\documentclass[journal]{IEEEtran}`; the venue and scientific milestones are unchanged. |
| 2026-11-24 | Completed the M1 mechanism audit and issued a conditional GO to methodology and bounded implementation. | `research/literature/m1-search-log-20261124.md`, `m1-mechanism-matrix.csv`, `m1-novelty-gate.md`, and `research/claim-evidence-register.csv` record inherited mechanisms, the narrowed distinction, counterexamples, falsifiers, and remaining novelty limits. |
| 2026-11-24 | Audited the current machine; created the typed controller/runner scaffold, deterministic policies and guards, correctness/provenance utilities, Java workload jobs, experiment configuration, and local Kubernetes/Flink infrastructure. | The machine manifest records i9-14900KF/64 GiB/RTX 4090. Python has 32 passing tests and a clean repository Ruff check after excluding historical `tmp/`; Maven workload tests pass. These are implementation checks, not live operational measurements. |
| 2026-11-24 | Added the complete fourteen-part proposed methodology and three editable methodology figures to the IEEEtran manuscript, then rebuilt and visually inspected the paper. | `paper/main.pdf` is 12 letter-size pages with 43 references, resolved citations/cross-references, no overfull/fatal log findings, and no observed clipping. Results, discussion, conclusions, and all empirical benefit claims remain pending. |
| 2026-11-24 | Added an action-sensitive evidence-acquisition flow and a leakage-resistant evaluation-protocol diagram after checking that each communicates nonredundant methodological content. | The figures expose the controller's acquire/act/verify/rollback logic and the development/calibration/freeze/held-out analysis boundary without implying unmeasured results. |
| 2026-11-24 | Audited every table and figure against its source citation, owning section, and rendered PDF position. | All four floats are cited. Figure 3 was moved ahead of the bibliography and now renders inside Section III-L on page 10; `research/manuscript-float-audit-20261124.md` records the complete audit. |
| 2026-11-24 | Updated the working manuscript title to foreground multimodal operational evidence, action-sensitive acquisition, the resource objective, and the stateful-stream-control setting. | The LaTeX title, PDF metadata, and project plan now use “EcoStream-Agent: Action-Sensitive Multimodal Evidence Acquisition for Resource-Aware Stateful Stream Control.” |
| 2026-11-24 | Recast Section III as the main-study methodology rather than an internal pre-experiment status report. | Removed implementation-progress narration, historical setup comments, draft run-count language, and the positive-pilot gate; the section now states a fixed controller and evaluation protocol while keeping empirical results pending. |
| 2026-11-24 | Recreated the stale ephemeral k3d cluster from pinned manifests, packaged the Flink Prometheus reporter, and completed the first real aggregation smoke execution. | `research/runs/smoke-20261124.md` records a `FINISHED` 10,000-event job, 6,352 distinct window-key outputs whose counts sum to 10,000, a completed checkpoint, and healthy Prometheus discovery/query evidence. This is accounting and telemetry validation, not an independent oracle or benefit result. The WSL keepalive requirement and remaining M3 checks are explicit. |
| 2026-11-30 | Added the integrated episode runner, Kafka trace and audit path, per-query oracles, study policies, profiling and calibration commands, and paired analysis. | Each small check acknowledged 48 input events. The exact saved outputs matched for aggregation (14, `ec-93b23419b5a94a8d`), join (42, `ec-3f525b3e4904494c`), stateful-window (14, `ec-fd92f4f1b7d54b88`), and local Yahoo-inspired adaptation (2, `ec-5f1cd97bc63b4795`). All four preserved Prometheus samples and verified file hashes. The 36 pilot assignments were generated offline. |
| 2026-11-30 | Exercised the guarded checkpoint-interval change on a paced 200-event aggregation check. | `artifacts/runs/ec-75d62972316b4f1b` records a completed pre-action savepoint, 30→60 s checkpoint interval, and restoration to 30 s. Verification matched 36/36 then 40/40 outputs. The post-change p99 was 1,211 ms against a 1,000 ms SLO. The rollback window had no new output for latency verification, so the run remains failed. The checked configuration was the 100 s variant. The current action-check config extends the offered period to 165 s for a future check. |
| 2026-11-30 | Repeated the guarded check with a 165 s offered period and 330 acknowledged input events. | `artifacts/runs/ec-22c22b8e95964387` records rejection at 1,240 ms p99 under the same 1,000 ms SLO and verified restoration to 30 s at 816 ms p99 with 52/52 outputs in the rollback comparison. Final oracle and clearance passed (68/68 outputs), and the overall episode remained failed at 11,921 ms p99. File hashes verified. No pilot episodes ran. |
| 2026-11-30 | Cited and explained the four numbered methodology equations and added a worked query-value example. | The PDF and reference ledger identify the decision-theory source and streaming precedent. The manuscript now states the fixed-action lookahead used by the scorer and explains the resource units and correctness-checked event denominator. |
| 2026-12-01 | Added the held-out Criteo advertising replay to the abstract, contributions, and workload methodology. | The paper defines volume, velocity, variety, and veracity checks, and links to the publisher and the pinned archive. The 13-page PDF was rebuilt and visually checked. Archive metadata is publisher-reported. Replay implementation and measurements are pending. |
| 2026-12-02 | Revised the agent comparison, state-cost model, profiling records, and pilot schedule. Updated abstract and RQs for implemented behavior and measured results. | One 260-input live development run. The calibration prerequisite and all comparative claims remain open. See the pilot runbook for evidence and reproducible commands. |
| 2026-12-07 | Recorded the larger, 1,080-episode planning target and prepared a two-episode nominal join check. Interrupted the first live check at the user's request. | `artifacts/runs/ec-18d64114890c8129` holds partial evidence with no final summary. The comparison pilot and main matrix were not launched. |
| 2026-12-07 | Selected Gemini 4 Hydrogen as the common backend for the two hosted policies. | Model choice recorded for implementation. Live experiments and API calls remain on hold. |
| 2026-12-07 | Aligned the hosted policy comparison, allocation checks, assignment accounting, manuscript and pilot schedules. | Offline checks verified the 24/60 stages, ten development assignments and provisional 1,080-episode design. All 50 Python tests passed. The missing fitted model blocks the pilot. The three archived engineering checks reproduce. Live work remains paused. |
| 2026-12-07 | Ran two six-minute healthy join traces at the candidate pilot load. | Both acknowledged 8,640 data events, matched 4,019 outputs, cleared, and met the allocation gate. Whole-run p99 was 1,041 and 1,269 ms. The fault checks and pilot remain pending. See the healthy-join run note for the per-window audit. |
| 2026-12-07 | Replayed both healthy join traces with start-of-second partition progress markers. | Verified identical inputs and outputs, no output above 1,000 ms, and p99 values of 481 and 467 ms. Both replays passed all healthy gates. Aligned pacing is set in the development and pilot configs. |
| 2026-12-07 | Attempted all eight fault development assignments and generated the unstarted 24-episode schedule. | Worker rescaling retained exact outputs and exceeded the whole-episode p99 target. Sink scaling failed verification. The hosted model returned HTTP 503. The fitted model and pilot remain blocked. |
| 2026-12-08 | Fitted the scoped diagnostic model and started the separate 24-episode feasibility pilot. | Six sealed development profiles supported the no-change model. Five fresh calibration assignments were attempted, with one unverified fault label excluded from calibration. Both hosted policies use Gemini 3.5 Flash-Lite after Hydrogen quota and availability failures. |
| 2026-12-08 | Completed and reconciled all 24 feasibility assignments. | Nine passed the full service gate. Verified all saved hashes and recomputed exactness and latency for the 21 complete source and sink traces. Hosted EcoStream used zero additional probes and hosted conventional diagnosis used 22. The paired hosted efficiency outcome has two jointly passing pairs. |

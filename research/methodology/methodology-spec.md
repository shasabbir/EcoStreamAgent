# EcoStream-Agent methodology specification

**Version:** 0.1.0, 2026-11-24
**Status:** Proposed specification. Individual components become implemented or checked only when the linked code path and tests exist. No empirical benefit is claimed.

## 1. Design rationale and problem formulation

EcoStream controls a stateful Flink job during a finite episode. At decision time it receives cheap telemetry and a bounded set of plausible bottleneck explanations. It may collect an additional supported observation, select a feasible intervention, or make no change/escalate. Query semantics, event trace, offered load, correctness rule and service-level objectives (SLOs) are invariant across policies.

Let (E) denote evidence available now, (h \in H(E)) a bottleneck explanation, (a \in A_f(E)) a feasible action, (q \in Q_f(E)) a supported diagnostic query, and (z \in Z_q) a possible result. The numerical layer predicts the normalized operational cost

\[
J(a,h)=J_{alloc}+J_{service}+J_{transition}+J_{recovery}+J_{backlog}+J_{failure}
=\sum_k w_k\,x_k(a,h)/s_k.
\]

Here (x_k) is a predicted effect, (s_k) is its positive reference scale, and (w_k) is its nonnegative weight. Correctness and hard recovery limits are feasibility constraints. Applying the expected-utility rule of [Rothery et al. (2020), Eq. (1)](https://doi.org/10.1016/j.jval.2020.01.004) with utility (-J) gives the action chosen without another query.

\[
a^*(E)=\arg\min_{a\in A_f(E)}\sum_h p(h\mid E)J(a,h).
\]

The net value of query (q) applies the expected value of sample information and deducts collection and delay costs. [Rothery et al. (2020), Eq. (10) and p. 280](https://doi.org/10.1016/j.jval.2020.01.004)

\[
V(q\mid E)=\min_{a\in A_f(E)} \mathbb{E}[J(a,h)\mid E]
-\mathbb{E}_{z\mid E,q}\left[\min_{a\in A_f(E)} \mathbb{E}[J(a,h)\mid E,q,z]\right]-C(q).
\]

The scorer uses the same screened actions and cost estimates for every hypothetical outcome, updating the hypothesis probabilities for each. EcoStream acquires the supported query with the largest positive value when the count and delay budgets permit. Otherwise it stops and proceeds to guarded action selection or escalation.

The primary outcome is allocated CPU core-seconds per correctly processed event over a common episode plus backlog-clearance interval or common timeout, conditional on correctness, latency-SLO and clearance requirements. Consumed CPU, allocated memory GB-seconds, query-valid p99 output latency, violations, recovery/clearance time, ineffective changes, rollbacks, controller time, diagnostic calls and hosted-model tokens/latency are secondary outcomes.

## 2. System architecture and execution environment

The target environment is Windows 11 with Docker Desktop/WSL2, a single-node k3d cluster, Flink 1.20.5, Java 17, Flink Kubernetes Operator 1.16.1, Kafka in KRaft mode and Prometheus-compatible metrics. The topology is single-host and must not be described as multi-host scale evidence.

The controller is outside the data plane. It polls five-second cheap metrics and forms one-minute summaries. Components are:

1. **Episode runner:** fixes workload seed, scenario schedule, policy order and run manifest.
2. **Observation adapter:** exposes only controller-permitted evidence; injector labels and schedules are isolated.
3. **Diagnostic tools:** return typed facts, duration, local resource cost and provenance.
4. **Evidence interpreter:** deterministic or provider-backed interpretation into supported hypotheses; it cannot invent tools or actions.
5. **Query-outcome model:** estimates (p(z\mid E,q)) and the posterior (p(h\mid E,z)).
6. **Action-effect model:** estimates resource, service and transition outcomes for each feasible action/hypothesis pair.
7. **Decision engine:** evaluates query value, stopping and action choice.
8. **Shared executor:** applies only catalogue actions after precondition checks.
9. **Verifier/rollback:** checks job health, correctness, SLO, backlog and resource release, then retains or reverts.
10. **Evidence store:** writes immutable raw responses and append-only decision/run records; analysis is derived separately.

## 3. Observation and diagnostic-tool model

`Observation` contains an event-time timestamp, metric-window bounds, topology/configuration snapshots and references to raw evidence. Cheap telemetry includes input/output rates, busy/backpressured/idle time, CPU/memory allocation and consumption, checkpoint state, restart count, watermark/output eligibility and backlog.

Every diagnostic tool has a stable identifier, supported hypotheses, result schema, timeout, maximum freshness age and declared collection scope. `ToolResult` records the requested observation, facts, start/end times, duration, local CPU/memory accounting when available, API/token accounting when applicable, status and raw-evidence reference. Tool failures are observations about availability, not favorable evidence for any bottleneck.

Initial tools are bounded to operator backpressure/skew, sink responsiveness, worker health, checkpoint history/state size and relevant log summaries. A query is unsupported if its adapter, schema, outcome model or collection-cost model is absent. Unsupported queries are excluded before value calculation.

## 4. Competing bottleneck hypotheses

The initial finite set is:

- `capacity_pressure`: operator capacity is inadequate for offered load;
- `load_skew`: one or more partitions/subtasks dominate while aggregate capacity is not the sole cause;
- `sink_throttling`: downstream service limits output and propagates backpressure;
- `checkpoint_pressure`: checkpoint/storage behavior interferes with processing;
- `worker_degradation`: one worker is slow or unstable;
- `transition_recovery`: current degradation is dominated by an ongoing/recent transition or backlog clearance;
- `unsupported_or_unknown`: available observations/actions cannot safely resolve the incident.

The interpreter must cite supporting and contradicting evidence identifiers for every retained hypothesis. The posterior is produced by a calibrated numerical model or deterministic likelihood table. LLM self-reported confidence is logged, if available, but never used as (p(h\mid E)).

## 5. Action catalogue and feasibility constraints

The shared catalogue initially contains:

- operator parallelism from a frozen tested set;
- TaskManager CPU/memory profile from a frozen host-safe set;
- checkpoint interval from a frozen set satisfying the recovery requirement;
- no change;
- escalation for unsupported incidents.

Feasibility checks include action bounds, available host capacity, Flink/operator support, freshness of preconditions, recovery requirement, rate limit/cooldown, current transition state and rollback availability. Policies cannot bypass this catalogue. Allocation savings count only after the corresponding capacity is actually released and observed.

Each injected incident must map to at least one supported action or explicitly to no-change/escalation. Skew detection alone is not a repair if no shared action addresses skew. Executor behavior and measurement are identical across policies.

## 6. Action-effect and transition-cost models

For each ((a,h)), the development model predicts a vector: allocated CPU/memory trajectory, consumed CPU, query-valid output latency, violation duration, backlog/clearance, checkpoint/restart time, correctness risk, action failure probability and rollback time. Models may be monotone tables or lightweight regressors; their version, features and training episodes are recorded.

Terms in (J) are normalized to dimensionless cost using declared development-set reference scales. Hard correctness and recovery breaches make an action infeasible. The soft terms include the following.

- allocated CPU core-seconds and memory GB-seconds integrated over the common horizon;
- service penalty from latency excess and uncleared backlog;
- local collection/controller overhead;
- transition, restoration, replay and rollback overhead;
- a conservative failure penalty estimated from development outcomes.

Weights are selected on development episodes, declared before held-out evaluation and sensitivity-tested. Hosted-model tokens and latency are reported separately because remote inference compute is outside the host boundary; its decision delay is still charged to service cost.

Transition estimates are action-path specific. Parallelism changes may use operator-supported savepoint/restart or another measured path; no universal restart constant is assumed. State size, checkpoint age, available spare capacity and recent recovery measurements are features. Prediction intervals or conformal residual bounds are used to reject actions whose upper risk bound violates a hard constraint.

## 7. Action-sensitive evidence acquisition and stopping

### Estimating the terms

1. `p(h|E)`: calibrated from separate calibration episodes using deterministic likelihoods or multinomial/logistic scores; quality is checked with Brier/log loss and reliability bins at the episode decision level.
2. `p(z|E,q)` is the posterior-weighted average of `p(z|h,q)`. The likelihoods are fitted on development episodes with smoothing. Continuous results are discretized using frozen thresholds.
3. `p(h|E,q,z)` is the Bayes update for outcomes with positive predictive probability. Missing or unusable results are scored as `unavailable`.
4. `J(a,h)`: action-effect and transition model described above, evaluated only for feasible actions.
5. `C(q)` is the profiled mean of normalized elapsed time plus normalized local CPU time. The longest profiled duration is used in the query-time budget check. Hosted API latency and tokens are recorded separately.

### Normalization and tests

All costs use reference scales frozen from development data. Query value is tested with unit cases where: both outcomes retain the same action; outcomes switch actions; collection cost reverses the decision; budget is exhausted; posterior mass is unnormalized; evidence is stale; and a result is unavailable. Calibration is evaluated separately from decision quality. Sensitivity analysis varies cost weights, posterior temperature and transition estimates without selecting on held-out outcomes.

### Stopping

Stop when: the best supported query has (V\le 0); no supported query remains; the query/count/time budget is exhausted; a safety-critical action must be taken immediately; evidence/model state is invalid and deterministic fallback is invoked; or all hypotheses imply the same feasible action. Ties are resolved deterministically by lower collection cost, then stable query identifier.

## 8. Guarded execution, verification and rollback

The executor revalidates proposal schema, catalogue membership, bounds, preconditions, cooldown and rollback point immediately before mutation. A stale proposal is rejected and re-observed. The executor records requested versus applied settings and exact timestamps.

Verification uses a fixed post-action window and checks: job running state, output/correctness oracle, input-output accounting, query-valid latency, backlog direction, checkpoint health, observed allocation and scenario timeout. An action is ineffective if it completes but fails the declared operational criterion. It is unsafe if correctness or a hard requirement fails.

Unsafe actions trigger rollback when the rollback preconditions remain valid. Rollback is verified with the same oracle. Failure to rollback becomes an explicit failed outcome and escalation; it is never silently excluded. Tool, API or interpreter failure invokes the deterministic policy using evidence already available and logs the fallback reason/provider metadata.

## 9. Workloads, scenarios and incident injection

Three synthetic advertising workloads use Nexmark-inspired query structures for a join, an aggregation and stateful/windowed processing. The separate Yahoo Streaming Benchmark adaptation also uses generated events and requires a semantic comparison with the pinned upstream version before an external benchmark claim. Query semantics are frozen in workload manifests.

The held-out real-data workload uses Criteo AI Lab's [Criteo Attribution Modeling for Bidding Dataset](https://ailab.criteo.com/criteo-attribution-modeling-bidding-dataset/), an anonymized, subsampled display-ad archive published under CC BY-NC-SA 4.0. The publisher reports 30 days, approximately 16.5 million impressions, and 45,000 conversions for the archive. The [pinned archive](https://huggingface.co/datasets/criteo/criteo-attribution-dataset/blob/904188a63cbad78bee43cd26ff5ee4ac77903986/criteo_attribution_dataset.tsv.gz) lists SHA-256 `94ac7a465564349bc7ba008602211d5990a3c53cc133abc0aadef61ea2391a98`. Verify the checksum against the downloaded file before use.

Predeclare disjoint chronological slices within the impression timestamp range. Preprocess source rows into impression events identified by row position and conversion events deduplicated by conversion ID. Validate keys and timestamps, exclude malformed or conflicting records with logged reasons, and select events by their own timestamp. Historical click and attribution labels attached to impressions are excluded from the input. Preserve event-time intervals while pacing Kafka delivery at declared rates. In Flink, count impressions per campaign and conversions in total for each event-time window and compare against an independent batch oracle over emitted events. Volume is tracked as replayed event counts and serialized bytes, velocity as offered, acknowledged and processed rates alongside latency and backlog, and variety as the two event types from one source. Veracity checks cover provenance, validation, deduplication, and output reconciliation.

Sources use controlled episode seeds and record emitted identifiers/event times. Sinks record output identifiers, eligibility time and arrival time. Source and sink allocations are explicit and checked not to dominate. Initial scenarios are nominal, sustained burst, load skew, sink throttling, checkpoint/storage pressure and worker degradation. Injector processes write private schedules to an evidence location inaccessible to controller adapters; only genuine runtime consequences are visible.

## 10. Comparison policies and ablations

Matched policies are: tuned fixed configuration; Flink autoscaler with relevant effectiveness/recovery features; constrained numerical optimizer; conventional agentic diagnosis followed by numerical optimization; and EcoStream. The Demeter-informed policy is an adaptation unless the published implementation is faithfully reproduced, and all omissions are recorded.

Ablations replace LLM interpretation with deterministic interpretation, acquire by diagnostic uncertainty rather than intervention value, use a fixed query budget, and omit transition-cost modelling. Every method receives the same initial evidence and uses the same adapters, catalogue, executor, verifier, event trace and measurement code. Development/tuning budgets are reported and matched where scientifically meaningful.

## 11. Outcomes, measurement boundaries and correctness oracle

An episode begins before the controlled disturbance and ends after backlog clearance and its stability window or at a common timeout. Allocated resource use is the time integral of requested container CPU and memory across the instrumented components, including the source, Kafka, Flink with its sink, and monitoring. The collector holds each sample constant until the next sample and clips the interval to the episode. Container limits, observed consumption, and local controller CPU time are recorded separately. The CPU-per-event denominator uses the number of broker-acknowledged input data events in an episode that passes the correctness and service checks.

For windowed queries, latency starts at the time an output becomes semantically eligible, not at window creation; unavoidable window delay is reported separately. Correctness compares deterministic keyed/windowed output summaries and event identifiers against an oracle for the exact trace. Missing, duplicate or semantically shifted outputs fail the episode. Incomplete runs remain failures with preserved raw evidence.

## 12. Development, calibration and held-out evaluation protocol

Independent units are complete episodes. Generator seeds, scenario parameters and state sizes are partitioned into development, calibration and held-out manifests before model fitting. Development selects action bounds, thresholds, weights and policy hyperparameters. Calibration fits probability/interval calibration. The Criteo slices, external benchmark cases, unfamiliar combinations and hardware transfer are reserved for held-out evaluation after protocol freeze. Report real-data replay outcomes separately from synthetic workload outcomes.

Policy state, agent memory and job state reset between independent comparisons. Within matched blocks, policies receive the same trace seed and scenario, and execution order is randomized. Only limited nominal compatibility checks may touch held-out infrastructure, must not expose incident outcomes, and must be shared by all policies.

## 13. Repetitions, paired uncertainty and statistical analysis

The minimum pilot uses three paired repetitions per condition and treats episodes, not events or metric rows, as independent. The planned 36-run decision-quality pilot covers sink throttling and worker degradation with strong numerical, deterministic and conventional-agent comparators in randomized matched blocks. Exact policy/condition arithmetic is frozen in the pilot manifest before execution.

Primary comparisons use paired episode-level differences with effect sizes and confidence intervals. Small pilots emphasize raw paired differences and bootstrap or randomization intervals rather than asymptotic p-values. Families of main inferential comparisons receive a declared multiplicity correction. A failed correctness/SLO episode is not converted into an apparently favorable efficiency value; constrained success and failure rates are reported first.

The initial 450-run main matrix is not authorized by a smoke test or by this specification. Repetition count and runtime/storage budget are revised from live pilot variability before protocol freeze.

## 14. Reproducibility and run provenance

Every run writes a `RunManifest` with source/config/container hashes, workload/scenario/seed, policy and ablation, model/provider/version, prompt hashes, hardware/environment manifest, action catalogue version, calibration snapshot, start/end timestamps, evidence locations and completion/failure status. Real-data manifests also record the archive revision and verified checksum, preprocessing version, slice boundaries, pacing and ordering rules, and source and emitted counts by event type. Secrets are referenced only by environment-variable name and never serialized.

Raw telemetry, tool responses, source/sink records, executor logs and manifests are immutable after run completion. Derived tables and figures are regenerated by versioned scripts into a separate directory. A deviation log records date, rationale, affected runs/claims and rerun requirement. Git revision alone is insufficient when the working tree is dirty; content hashes are recorded.

## Advancement criteria

Protocol freeze requires: the M1 distinction remains viable; real jobs and oracles work; allocation/consumption accounting reconciles; leakage tests pass; strong baselines are operational; and at least one targeted live condition shows a reproducible decision benefit exceeding investigation overhead. A favorable pilot is preliminary. An unfavorable pilot triggers mechanism diagnosis, revision, narrower claims or no-go.

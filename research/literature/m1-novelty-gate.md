# M1 novelty and mechanism gate

**Decision date:** 2026-11-24
**Decision:** **GO to methodology and bounded implementation; novelty remains provisional.**

## Inherited

- Cost-aware information acquisition, value of information and stopping.
- Agent-selected diagnostic tools, multimodal evidence, SOP retrieval and diagnostic finalization.
- Numerical workload forecasting, multi-objective configuration optimization and learned Flink tuning.
- Recovery-aware configuration constraints, migration timing, savepoint/restart, state-preserving update and fine-grained scaling execution.
- Guarded or bounded execution of supported resource actions.

## Adapted

- Active acquisition is restricted to a finite catalogue of operational diagnostic queries.
- Hypotheses are bottleneck explanations relevant to the available shared action catalogue.
- Numerical action-effect models and transition/recovery estimates are conditioned on the deployed Flink execution path.
- The conventional agent, numerical controller and EcoStream use the same initial evidence, tools, actions, executor, verifier and measurement boundary.

## Proposed as new

EcoStream proposes to acquire an operational observation only when the expected outcomes of that observation could reduce the cost of the preferred **feasible intervention** enough to pay for collection and decision delay, with state transition, recovery and backlog clearance included in the action cost. This is narrower than generic value of information, diagnostic confidence, LLM tool use, selective configuration profiling, or transition-aware scaling.

## Closest counterexample

Demeter is the closest acquisition counterexample because it uses Bayesian acquisition to decide which extra configuration profiles to run and can skip profiling. RCAgent and the Apache Flink operations-agent demo are the closest diagnostic counterexamples because they select tools, stop diagnosis, and connect diagnosis to remediation. ORACL is the closest diagnosis-to-allocation counterexample. None of the inspected mechanisms combines these into the same action-sensitive operational-query rule, but incomplete final-version and access checks prevent a “first” claim.

## Falsifier

The mechanism distinction or its usefulness is rejected or narrowed if any of the following occurs:

1. a reconciled prior system implements materially the same intervention-value query rule with stateful transition/recovery cost;
2. under matched tools/actions, EcoStream and a conventional agent or uncertainty-acquisition policy choose the same actions at similar or lower cost;
3. investigation changes actions but the operational benefit does not exceed collection and delay overhead;
4. cheap telemetry or a deterministic policy already determines the best feasible action;
5. query-outcome or action-effect models cannot be calibrated well enough to make the stopping rule reliable.

## Gate consequence

Proceed with the detailed specification, typed scaffold, deterministic tests and instrumented baseline preparation. Do not claim empirical benefit, run the 450-run matrix, or freeze the protocol. Reopen M1 if a closer final paper or implementation is found.

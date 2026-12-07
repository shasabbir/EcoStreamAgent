# Diagnostic feasibility pilot, 8 December 2026

This pilot uses the six previously assigned fault traces and the four policy roles in the 24-run matrix. The healthy baseline passed at the candidate load. Development rescaling preserved correctness on two worker-fault traces and exceeded the whole-episode 1,000 ms target. Sink rescaling failed its verification. The diagnostic feasibility model therefore admits no change for the three supervisors. Flink's native autoscaler retains its own control loop.

Both hosted arms use one pinned `gemini-3.5-flash-lite` backend. Hydrogen returned a valid response during preflight, then the default project reported its 20-request free-tier daily quota exhausted and a supplied backup returned a high-demand 503. The diagnostic pilot uses the same endpoint, prompt, live tool interface and call budget in both hosted arms. It changes the backend for this pilot only.

The diagnostic model uses six sealed no-change development profiles that cover nominal operation, sink throttling and worker slowdown. Hosted first-call diagnoses are collected on the recorded, blinded development observations. Calibration uses five new six-minute profiles with distinct seeds, covering one nominal run and two runs per fault. Both splits are disjoint from the six pilot seeds. The original intervention preflight remains separately gated.

The pilot reports service feasibility, correctness, clearance, allocation coverage, diagnostic probes, hosted-call completion, timing and token counts. The pilot cannot establish benefits from EcoStream-selected remediation because the three supervisors lack a supported mutation. The native autoscaler's outcomes remain an operational reference for this testbed.

- [Pilot settings](../../config/experiments/pilot-diagnostic-settings.yaml)
- [Calibration assignments](../../artifacts/raw/pilot24-calibration-20261208/order.json)
- [Pilot assignments](../../artifacts/raw/pilot24-diagnostic-20261208/order.json)
- [Earlier rescale checks](pilot-readiness-20261207.md)

## First matched block

Seed 720001 completed all four assignments. Each policy acknowledged the same data trace, emitted 4,849 of 4,849 expected outputs, cleared its backlog and passed the allocation check. The raw evidence passed hash verification.

| Policy | Whole-episode p99 | Extra probes | Valid / attempted hosted calls |
|---|---:|---:|---:|
| EcoStream + Flash-Lite | 3,773 ms | 0 | 4 / 4 |
| Conventional + Flash-Lite | 3,716 ms | 3 | 6 / 7 |
| Deterministic EcoStream | 3,790 ms | 0 | 0 / 0 |
| Flink autoscaler | 3,799 ms | 0 | 0 / 0 |

All four exceeded the 1,000 ms latency target under this sink fault. The result is a single paired trace. It shows what each agent did when its fitted safe action was to hold steady.

## Completed 24-run results

All 24 assignments were attempted and sealed. Nine passed the combined correctness, clearance, allocation and 1,000 ms p99 checks. Three attempts ended without a complete latency measurement. Twenty-one had complete source and sink records. Their input acknowledgements, exact join output and p99 were independently recomputed, and all 24 evidence indexes verified. The six workload seeds match across arms wherever the complete trace is available.

| Policy | Sink throttling passes | Worker slowdown passes | Extra probes | Valid / attempted hosted calls | Reported tokens |
|---|---:|---:|---:|---:|---:|
| EcoStream + Flash-Lite | 0 / 3 | 2 / 3 | 0 | 21 / 21 | 11,619 |
| Conventional + Flash-Lite | 0 / 3 | 2 / 3 | 22 | 43 / 47 | 24,075 |
| Deterministic EcoStream | 0 / 3 | 3 / 3 | 0 | 0 / 0 | 0 |
| Flink autoscaler | 0 / 3 | 2 / 3 | 0 | 0 / 0 | 0 |

Ten sink runs produced a latency measurement. Every measured sink p99 exceeded 1,000 ms. The hosted EcoStream and conventional arms both passed two worker-slowdown traces, with two jointly passing pairs. EcoStream stopped without collecting probes under its no-change action set. The conventional agent collected 22 probes across recorded decisions. One hosted EcoStream attempt failed during startup, before the agent made a call. Reported token totals cover the successful responses with usage data. Transport retries and failed episodes remain in the dataset.

These results support a descriptive comparison of diagnostic overhead when the supervisory policies hold the configuration steady. With two jointly passing hosted pairs, the pilot provides too little evidence for an efficiency claim. Evidence about intervention selection requires a calibrated mutating action that meets the service constraints.

- [Supervisor results table](../../artifacts/raw/pilot24-diagnostic-20261208/supervisor-results.md)
- [Assignment ledger and paired analysis](../../artifacts/raw/pilot24-diagnostic-20261208/analysis.json)
- [Independent check totals](../../artifacts/raw/pilot24-diagnostic-20261208/verified-run-totals.json)
- [Fitted diagnostic model](../../artifacts/models/pilot-diagnostic-20261208.json)

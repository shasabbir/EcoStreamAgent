# Diagnostic feasibility pilot, 8 December 2026

This pilot uses the six previously assigned fault traces and the four policy roles in the 24-run matrix. The healthy baseline passed at the candidate load. Development rescaling preserved correctness on two worker-fault traces and exceeded the whole-episode 1,000 ms target. Sink rescaling failed its verification. The diagnostic feasibility model therefore admits no change for the three supervisors. Flink's native autoscaler retains its own control loop.

Both hosted arms use one pinned `gemini-3.5-flash-lite` backend. Hydrogen returned a valid response during preflight, then the default project reported its 20-request free-tier daily quota exhausted and a supplied backup returned a high-demand 503. The diagnostic pilot uses the same endpoint, prompt, live tool interface and call budget in both hosted arms. It changes the backend for this pilot only.

The diagnostic model uses six sealed no-change development profiles that cover nominal operation, sink throttling and worker slowdown. Hosted first-call diagnoses are collected on the recorded, blinded development observations. Calibration uses five new six-minute profiles with distinct seeds, covering one nominal run and two runs per fault. Both splits are disjoint from the six pilot seeds. The original intervention preflight remains separately gated.

The pilot reports service feasibility, correctness, clearance, allocation coverage, diagnostic probes, hosted-call completion, timing and token counts. The pilot cannot establish benefits from EcoStream-selected remediation because the three supervisors lack a supported mutation. The native autoscaler's outcomes remain an operational reference for this testbed.

- [Pilot settings](../../config/experiments/pilot-diagnostic-settings.yaml)
- [Calibration assignments](../../artifacts/raw/pilot24-calibration-20261208/order.json)
- [Pilot assignments](../../artifacts/raw/pilot24-diagnostic-20261208/order.json)
- [Earlier rescale checks](pilot-readiness-20261207.md)

# Supplementary evidence for EcoStream-Agent

This supplement uses saved records from the completed Kafka–Flink study. The [decision table](paired-decision-evidence.csv) is the per-trace evidence behind the matched diagnostic comparison. The [main manuscript](main.pdf) reports the resource and service analysis. The [supplement PDF](supplement.pdf) includes the diagnostic schemas, execution safeguards, complete development record, and verified interpretation prompt.

## Decision table

Each row represents one of 108 matched core blocks. The conventional agent's startup timeout accounts for the single blank conventional audit. Pass flags include that assignment. The six rescale-minus-hold columns give normalized fitted costs for EcoStream at the recorded observation, under each hypothesis. Positive differences favor holding under the fitted model.

Durations are seconds. Later model time sums attempted model calls after the first. Probe time sums recorded tool durations. A zero indicates that the corresponding work was absent from an available audit. The component medians use the 107 pairs with both audits. Native autoscaler coverage was checked separately by collecting vertex names and parallelism from all saved running-job samples. Every native assignment had a populated sample and exactly one observed signature.

The local [decision audit](decision-audit.py) checks the fitted scores against the logged decisions. The [repository notes](README.md) give the paths to the frozen [protocol](../artifacts/raw/gemma-study-20261211/main-protocol.yaml), [study snapshot](../artifacts/raw/gemma-study-20261211/main/final-results.json), and sealed run records. The CSV contains derived measurements and synthetic trace identifiers.

## Prescribed rescale calibration

The policy choice was assigned by the calibration protocol. Every listed episode passed the joint checks. The latency measure is whole-episode p99, and the difference subtracts hold from rescale.

| Scenario | Trace seed | Hold (ms) | Rescale (ms) | Difference (ms) |
|---|---:|---:|---:|---:|
| Worker degradation | 641001 | 554 | 467 | -87 |
| Worker degradation | 641002 | 473 | 459 | -14 |
| Worker degradation | 641003 | 444 | 458 | +14 |
| Worker degradation | 641004 | 536 | 470 | -66 |
| Load skew | 641005 | 691 | 733 | +42 |
| Load skew | 641006 | 717 | 741 | +24 |
| Load skew | 641007 | 704 | 733 | +29 |
| Load skew | 641008 | 707 | 903 | +196 |

## Frozen study identifiers

| Item | Identifier |
|---|---|
| Protocol file SHA-256 | `6cf426ddfe0e49c5fcb643f20374b459a4df0f91af80d4e71eab1fcc5855a50d` |
| Assignment order SHA-256 | `97fdb72d9cd2bf4a9a05cb9586c98acd4bd3d26bbc2177853cc0e77018a91805` |
| Fitted study model SHA-256 | `5e4ff12faf15b868c3f729fc7f02c78c8e53090dbb91371bb367fde4a774ca70` |
| Interpreter build | `gemma-4-12b-it-qat-q4_0-93567e57` |
| Interpretation prompt SHA-256 | `ac00109fa5aa9ff2b3c4879880f8b10d646c1f8fa7e959910b8f759645faaa99` |
| Recorded source hash | `1e476200cd85093a693456e00bdcd8e4b9c1779d270a274c8e0b2c006891c114` |

## Additional reviewer files

The [conventional probe audit](conventional-probe-audit.csv) records the two posterior distributions, proxy-label agreement, multiclass Brier scores, and action changes across 106 conventional traces with at least one recorded probe.

The [612-episode table](held-out-episode-evidence.csv), [paired resource analysis](paired-resource-analysis.json), [frozen protocol](frozen-protocol.yaml), and [interpreter prompt](interpreter-prompt.txt) travel with the submission archive. The archive uses derived data. The authors retain the execution code and sealed run records in the project repository.

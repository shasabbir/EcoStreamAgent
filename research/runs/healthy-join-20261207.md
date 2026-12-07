# Healthy join development checks, 7 December 2026

These checks tested the operating point for the first pilot. Each six-minute trace offered 24 data events/s across four Kafka partitions and 128 keys. Flink used initial job parallelism two and kept that configuration. The runs used the join workload image `ecostream/workloads:study-r2` and deterministic profiling. Both finished before the fault-check stage. No fault was injected and no hosted call was made.

| Run | Seed | Acknowledged data events | Observed / expected outputs | p99 | Outputs over 1,000 ms | Backlog cleared | Allocation coverage |
|---|---:|---:|---:|---:|---:|---|---|
| [ec-a75e463abfb560d8](../../artifacts/runs/ec-a75e463abfb560d8/summary.json) | 610001 | 8,640 | 4,019 / 4,019 | 1,041 ms | 171 (4.25%) | Yes | Complete |
| [ec-6f07882373521dc9](../../artifacts/runs/ec-6f07882373521dc9/summary.json) | 610002 | 8,640 | 4,019 / 4,019 | 1,269 ms | 216 (5.37%) | Yes | Complete |

The healthy baseline failed the 1,000 ms p99 gate on both traces. The runner status `profile_complete` records trace completion and an exact oracle match. The explicit `slo_pass` field records the latency result. Wall time from manifest start to finish was about 7 minutes 16 seconds per run, including setup and final checks.

### Tail latency

Every output above the limit came from two windows per trace. In those four windows, the last partition's first record at or past output eligibility was scheduled 666–999 ms after eligibility. The audit confirms broker delivery and offsets. It records scheduled event times, so the individual delays from producer pacing, Kafka transport and Flink processing remain unresolved. The samples taken at the test rate showed zero Kafka pending records and zero Flink backpressure, with a recorded peak of 3 ms/s for the maximum task-busy metric. The records point toward partition progress and watermark propagation as the next place to investigate.

### Start-of-second progress markers

The follow-up moved each generated partition marker from the end to the start of its second. Each replay used the same relative data timestamps, keys, partitions, Flink image, event-time windows, eligibility rule and 1,000 ms target as its original run. Each sent the same 1,444 progress markers. These marker records carry event-time progress and are filtered before the join.

| Seed | Original p99 | Aligned-marker p99 | Observed / expected outputs | Outputs over 1,000 ms |
|---|---:|---:|---:|---:|
| 610001 | 1,041 ms | [481 ms](../../artifacts/runs/ec-59511f527e77e8a7/summary.json) | 4,019 / 4,019 | 0 |
| 610002 | 1,269 ms | [467 ms](../../artifacts/runs/ec-3179b4fb592fdca2/summary.json) | 4,019 / 4,019 | 0 |

Both replays acknowledged all 8,640 data records and passed the correctness, clearance and allocation gates. The audit compared relative-time input signatures and output multisets, which matched their original runs exactly. The comparison is a development check on two traces, with both original runs preceding the replays. The healthy join operating point passed. The follow-up keeps the aligned marker schedule common across policies during the fault checks and pilot.

### Reproduce the audit

From the repository root:

```powershell
$cli = '.\.venv\Scripts\ecostream.exe'
& $cli observed-checks artifacts/runs/ec-a75e463abfb560d8
& $cli observed-checks artifacts/runs/ec-6f07882373521dc9
& $cli observed-checks artifacts/runs/ec-59511f527e77e8a7
& $cli observed-checks artifacts/runs/ec-3179b4fb592fdca2
```

The verifier checks the sealed evidence hashes, reconciles broker acknowledgements against the offered trace, and recomputes the exact join and p99. The [original assignment order](../../artifacts/raw/healthy-join-20261207/order.json), [replay assignment order](../../artifacts/raw/aligned-healthy-join-20261207/order.json) and [verified comparison](../../artifacts/raw/aligned-healthy-join-20261207/verified-comparison.json) record the configurations, source revisions, evidence digests, tail counts and allocation coverage.

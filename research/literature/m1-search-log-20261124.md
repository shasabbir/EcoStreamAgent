# M1 novelty and mechanism search log

**Search date:** 2026-11-24
**Purpose:** test whether EcoStream's candidate mechanism is already implemented, not to prove exhaustive novelty.

## Search scope

Searches covered action-sensitive and decision-sensitive evidence acquisition, active feature acquisition, agentic autoscaling, Flink diagnosis agents, selective profiling, stateful configuration optimization, transition-aware scaling, and recovery-aware action choice. Known DOI queries and official/publisher records were preferred. Public source repositories were shallow-cloned outside the project and inspected at the commits recorded below.

| Work | Primary evidence inspected | Access scope | Implementation evidence |
|---|---|---|---|
| ORACL | IEEE journal identity `10.1109/TSC.2026.3707982`; author manuscript `arXiv:2602.05292` | Journal metadata plus full author manuscript; final journal text not reconciled line by line | No public implementation located in the dated search |
| RCAgent | CIKM DOI `10.1145/3627673.3680016`; full author manuscript | Full author manuscript carrying the published DOI; final ACM typesetting not compared line by line | No public implementation located in the dated search |
| Demeter | Published ICPE paper `10.1145/3629526.3645048`; `dos-group/demeter` | Published paper and public repository | Repository commit `8ae535abfe91e5e309b991cf523b6ccff5cbf931` |
| Scarf | PVLDB paper `10.14778/3801059.3801066`; `ZJU-DAILY/Scarf` | Final paper and public repository | Repository commit `1d169d133f9acad9d4bf09619bcaca614c503917` |
| STREAMLINE | Publisher article `10.1016/j.iot.2025.101731`; `UIBK-DPS-DC/Streamline` | Open publisher record/full-text surface and public repository | Repository commit `d65baecfd19ee7f06e181e36056b8aab8cc427c0` |
| CAOM | IEEE article `10.1109/TCC.2025.3538512` | Published abstract, outline and metadata; full implementation unavailable | No public implementation located |
| DRRS | ICDE record `10.1109/ICDE65448.2025.00286`; author manuscript; `floudk/DRRS` | Published identity, full author manuscript and public prototype | Repository commit `2d7d3674b5f5f6cab4adb01770d971b72dd1b817` |
| TAMO | IEEE article `10.1109/TSC.2025.3629066`; author manuscript `arXiv:2504.20462` | Published abstract and full author manuscript; final methods not reconciled line by line | No public implementation located |
| Flink operations-agent demo | Apache Git repository commit `dd82eb7940b17227cd3fdd0e7a78aa2a384adaef` | Source, prompts, tool registry and remedy path inspected | Apache demo source at the named commit |

## Search terms and primary pointers

- `action-sensitive evidence acquisition intervention decision operational diagnosis`
- `decision-focused active feature acquisition value of information action selection`
- DOI/title queries for ORACL, RCAgent, Demeter, Scarf, STREAMLINE, CAOM, DRRS and TAMO
- Apache Flink operations-agent demonstration README, prompts, diagnosis tools and remedy executor
- Public repositories: `github.com/dos-group/demeter`, `github.com/ZJU-DAILY/Scarf`, `github.com/UIBK-DPS-DC/Streamline`, `github.com/floudk/DRRS`, and `apache.googlesource.com/flink-agents-demos`

## Findings that constrain the contribution

- Cost-aware observation and stopping are inherited from active feature acquisition and value-of-information work.
- Demeter already acquires additional configuration profiles selectively with multi-objective Bayesian acquisition; EcoStream therefore cannot claim selective information acquisition in general.
- RCAgent and the Apache demo already allow an LLM agent to select diagnostic tools, terminate diagnosis, and proceed to a repair path.
- ORACL already separates telemetry interpretation/root-cause reasoning from forecasting and guarded resource actions.
- CAOM, DRRS, Scarf and STREAMLINE already model or implement important configuration, migration, state-preserving update, or recovery effects.
- The Apache demo's prompt discourages redundant tool calls, but the inspected source does not estimate whether possible tool outcomes change the preferred feasible action, charge delay in the action objective, or verify/rollback an action against a shared correctness oracle.

## Search limits

This is a targeted novelty audit, not a systematic review. ORACL and TAMO final journal text was not reconciled line by line with the accessible author manuscripts, CAOM full text/code was not available, and correction/retraction notice checks remain incomplete. These limits prohibit a universal or “first” claim.

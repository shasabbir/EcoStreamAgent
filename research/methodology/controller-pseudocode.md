# EcoStream controller pseudocode

```text
INPUT: episode_config, catalogue, models, budgets, provider
STATE: E = empty evidence set; acquired = empty set; transitions = none

observe():
    cheap = observation_adapter.read_bounded_window()
    if cheap is stale or schema-invalid:
        return deterministic_fallback("invalid initial observation")
    E <- E union cheap

investigate_and_act():
    wait for common alert and stable job
    observation <- observe()
    H <- calibrated_posterior(observation.metrics)
    actions <- guarded_catalogue_and_fitted_costs(E)
    if actions is empty: return record(escalation)
    if hosted interpretation is assigned and decision time remains:
        initial <- interpret(observation, eligible_queries, empty_tool_results)
        record attempt, elapsed time, reported tokens and validation status
        if initial failed: go to selection
        H <- update_from_fitted_first_rank_likelihood(H, initial)
        suggested_query <- initial.next_query

    while count and time budgets permit:
        candidates <- supported, unacquired probes fitting the remaining time
        if candidates is empty: break
        if policy is conventional hosted diagnosis:
            q <- suggested_query
        else:
            for q in candidates:
                V[q] <- minimum_expected_cost(actions, H)
                        - sum_z p(z|H,q) * minimum_expected_cost(actions, posterior(H,q,z))
                        - profiled_collection_cost(q)
            q <- highest positive value, breaking ties by cost then identifier
        if q is absent or no longer eligible: break
        result <- collect(q)
        record result, status, elapsed time, local CPU and preferred action before/after update
        H <- update_from_observed_value_or_unavailable(H, q, result)
        acquired.add(q)
        if result is unavailable: break
        if policy is conventional hosted diagnosis and another probe fits:
            reply <- interpret(observation, remaining_candidates, observed_tool_results)
            record attempt, elapsed time, reported tokens and validation status
            if reply failed: break
            suggested_query <- reply.next_query

    selection:
        action <- minimize_expected_cost(actions, H)
        if action is no-change: return record(no change)
        return execute_verify_or_rollback(action)

execute_verify_or_rollback(proposal):
    if proposal schema-invalid, unsupported, infeasible, stale, or lacks preconditions:
        replacement <- deterministic_policy.propose(fresh_observation(), catalogue)
        if replacement also invalid:
            return record(no_change_or_escalate, reason="invalid proposal")
        proposal <- replacement

    pre_state <- verifier.snapshot()
    rollback_point <- executor.prepare_rollback(pre_state, proposal)
    if rollback preparation fails for a mutating action:
        return record(no_change_or_escalate, reason="rollback unavailable")

    outcome <- executor.apply(proposal)
    persist requested/applied settings and transition timestamps
    if tool/executor failure:
        if mutation may have occurred: attempt rollback
        return record(failed outcome and rollback status)

    verification <- verifier.check(
        correctness, job health, latency, backlog, checkpoint health,
        observed allocation, action effectiveness, common timeout)

    if verification passes:
        return record(retained action, measurements, provenance)

    rollback <- executor.rollback(rollback_point)
    rollback_verification <- verifier.check_same_oracle()
    if rollback and rollback_verification pass:
        return record(rolled_back, failed verification, preserved evidence)
    return record(escalation, unsafe_or_failed_rollback, preserved evidence)
```

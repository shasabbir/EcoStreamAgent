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
    diagnosis <- interpreter.interpret(observation, E)
    if provider/API fails or diagnosis is invalid:
        log fallback reason and provider metadata
        proposal <- deterministic_policy.propose(E, catalogue)
        return execute_verify_or_rollback(proposal)

    H <- calibrated_hypothesis_model(diagnosis, E)
    if H is invalid, unnormalizable, or unsupported:
        proposal <- deterministic_policy.propose(E, catalogue)
        return execute_verify_or_rollback(proposal)

    loop:
        feasible_actions <- catalogue.feasible(E, current_state)
        if feasible_actions is empty:
            return record(no_change_or_escalate, reason="no feasible action")

        action_costs <- build_cost_table(feasible_actions, H, E.checkpoint_bytes, E.backlog)
        log pooled/local basis and preferred action before each diagnostic
        current_action, current_min_expected_J <- minimize_expected_cost(action_costs, H)
        candidates <- supported_queries(E, H) - acquired

        if urgent_safety_constraint(E):
            break
        if candidates is empty or budgets.exhausted():
            break

        for q in candidates:
            if q adapter/model/cost model is missing:
                mark q unsupported; continue
            outcomes <- query_outcome_model(q, E)
            if outcomes invalid:
                mark q unavailable; continue
            V[q] <- current_min_expected_J
                    - sum_z p(z|E,q) * min_expected_cost(action_costs, posterior(H, q, z))
                    - measured_or_conservative_query_cost(q)

        q_star <- deterministic_argmax(V)
        if q_star absent or V[q_star] <= 0:
            break

        result <- tool_runner.run(q_star, timeout=q_star.timeout)
        charge duration, local overhead, API tokens and delay
        persist raw result regardless of success
        acquired.add(q_star)

        if result timed out, failed, stale, or schema-invalid:
            E <- E union explicit unavailable(q_star)
        else:
            E <- E union result

        if budgets now exceeded:
            break

        diagnosis <- interpreter.update(diagnosis, result)
        if update/provider/API fails or proposal is invalid:
            log fallback
            proposal <- deterministic_policy.propose(E, catalogue)
            return execute_verify_or_rollback(proposal)
        H <- calibrated_hypothesis_model(diagnosis, E)

    proposal <- action_model.propose(current_action, E, H)
    return execute_verify_or_rollback(proposal)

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

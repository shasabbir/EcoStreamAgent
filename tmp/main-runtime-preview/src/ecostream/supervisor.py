"""Run a bounded decision using a frozen model, with documented deterministic fallback."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict
from typing import Any
from uuid import uuid4

from .catalogue import CATALOGUE_VERSION, FeasibilityContext, feasible_actions
from .decision import QueryBudget, QueryModel, choose_action, posterior_after, query_value, uncertainty_score
from .interpretation import CompatibleProvider
from .models import (
    ActionProposal,
    CandidateExplanation,
    Diagnosis,
    Observation,
    PredictedEffects,
    ToolStatus,
    utc_now,
)
from .study_model import DIAGNOSTICS, StudyModel
from .tools import DiagnosticRegistry, ToolSpec


def _expected_uncertainty(posterior: dict[str, float], query: QueryModel) -> float:
    total = 0.0
    for outcome in query.outcomes():
        updated, probability = posterior_after(posterior, query, outcome)
        total += probability * uncertainty_score(updated)
    return total


def decide(
    observation: Observation,
    diagnostic: Callable[[str], float | None],
    context: FeasibilityContext,
    model: StudyModel,
    policy: str,
    ablation: str | None,
    budget: QueryBudget,
    recovery_limit: float,
    provider: CompatibleProvider | None = None,
) -> tuple[ActionProposal | None, dict[str, Any]]:
    started = time.monotonic()
    posterior = model.posterior(observation.metrics)
    feasible = {action.action_id: action for action in feasible_actions(observation, context)}
    effects = model.effects(observation.metrics, pooled=ablation == "average_transition_cost")
    costs = model.costs(
        set(feasible),
        posterior,
        recovery_limit,
        omit_transition=ablation == "no_transition_cost",
        effects=effects,
    )
    audit: dict[str, Any] = {
        "observation": observation.model_dump(mode="json"),
        "policy": policy,
        "initial_posterior": posterior,
        "tools": [],
        "provider": [],
        "provider_attempts": [],
        "fallback": None,
        "initial_action": choose_action(posterior, costs)[0] if costs else "escalate",
        "query_steps": [],
        "effect_basis": {a: {h: cell["basis"] for h, cell in effects[a].items()} for a in costs},
    }
    if not costs:
        audit["action"] = "escalate"
        audit["reason"] = "no action has a complete fitted effect table"
        return None, audit
    queries = model.queries()
    registry = DiagnosticRegistry(
        tuple(
            ToolSpec(
                tool,
                (),
                10,
                70,
                queries[tool].collection_cost,
                lambda _, name=tool: {"value": diagnostic(name)},
            )
            for tool in DIAGNOSTICS
            if tool in queries
        )
    )
    acquired: set[str] = set()
    facts: dict[str, Any] = {}
    fallback = False
    audit["stop_reason"] = "policy_uses_initial_observation"
    while policy not in {"fixed", "flink-autoscaler", "numerical"}:
        remaining = budget.max_delay_seconds - (time.monotonic() - started)
        available = {
            key: query
            for key, query in queries.items()
            if key not in acquired
            and registry.supported(key)
            and query.supported
            and budget.permits(query)
            and remaining > 0
            and query.expected_delay_seconds <= remaining
        }
        first_call = provider is not None and not audit["provider_attempts"]
        can_interpret = first_call or (policy == "conventional-diagnostic" and bool(available))
        if fallback or remaining <= 0:
            audit["stop_reason"] = "unavailable_observation" if fallback else "delay_budget_exhausted"
            break
        interpretation = None
        if provider and can_interpret:
            call_start = time.monotonic()
            attempt = {"status": "failed", "tokens": None}
            audit["provider_attempts"].append(attempt)
            try:
                interpretation = provider.interpret(observation, set(available), facts, remaining)
                audit["provider"].append(asdict(interpretation))
                attempt.update(status="ok", tokens=interpretation.tokens)
                if first_call and model.bundle.get("provider_likelihoods"):
                    likelihoods = model.bundle["provider_likelihoods"]
                    weights = {
                        h: p * likelihoods[h][interpretation.hypotheses[0]] for h, p in posterior.items()
                    }
                    posterior = {h: value / sum(weights.values()) for h, value in weights.items()}
                    audit["interpreted_posterior"] = posterior
            except (RuntimeError, ValueError, TypeError, KeyError, IndexError, OSError) as exc:
                attempt["tokens"] = getattr(exc, "tokens", None)
                audit["fallback"] = f"provider: {type(exc).__name__}"
                audit["stop_reason"] = "provider_failure"
                break
            finally:
                attempt["elapsed_seconds"] = time.monotonic() - call_start
            remaining = budget.max_delay_seconds - (time.monotonic() - started)
            available = {key: q for key, q in available.items() if q.expected_delay_seconds <= remaining}
        if not available:
            audit["stop_reason"] = "no_eligible_query_or_budget"
            break
        if (
            policy == "ecostream"
            and all(
                choose_action({name: float(name == h) for name in posterior}, costs)[0]
                == choose_action(posterior, costs)[0]
                for h, probability in posterior.items()
                if probability > 0
            )
            and ablation not in {"fixed_query_budget", "uncertainty_acquisition"}
        ):
            audit["stop_reason"] = "all_hypotheses_prefer_same_action"
            audit["terminal_query_values"] = [
                asdict(query_value(posterior, costs, q)) for q in available.values()
            ]
            break
        values = {k: query_value(posterior, costs, q) for k, q in available.items()}
        if policy == "conventional-diagnostic" and interpretation is not None:
            selected = interpretation.next_query if interpretation.next_query in available else None
        elif policy == "conventional-diagnostic" or ablation == "fixed_query_budget":
            selected = min(available, key=lambda key: (available[key].collection_cost, key))
        elif ablation == "uncertainty_acquisition":
            expected, _, selected = min(
                (_expected_uncertainty(posterior, query), query.collection_cost, key)
                for key, query in available.items()
            )
            if expected >= uncertainty_score(posterior):
                selected = None
        else:
            best = min(values.values(), key=lambda q: (-q.value, q.collection_cost, q.query_id))
            selected = best.query_id if best.value > 0 else None
            if selected:
                audit.setdefault("query_values", []).append(asdict(best))
        if selected is None or time.monotonic() - started >= budget.max_delay_seconds:
            audit["stop_reason"] = "policy_stopped" if selected is None else "delay_budget_exhausted"
            audit["terminal_query_values"] = [asdict(v) for v in values.values()]
            break
        before = choose_action(posterior, costs)[0]
        tool = registry.collect(selected, observation)
        audit["tools"].append(tool.model_dump(mode="json"))
        acquired.add(selected)
        budget = budget.charge(tool.duration_ms / 1000)
        value = tool.facts.get("value") if tool.status == ToolStatus.OK else None
        facts[selected] = value
        posterior = model.update(posterior, selected, value)
        audit["query_steps"].append(
            {
                "tool": selected,
                "before": before,
                "after": choose_action(posterior, costs)[0],
                "status": tool.status.value,
                "duration_ms": tool.duration_ms,
                "candidate_values": [asdict(v) for v in values.values()],
            }
        )
        fallback = value is None
        if fallback:
            audit["fallback"] = f"diagnostic {selected}: unavailable"

    action_id, cost = choose_action(posterior, costs)
    if policy in {"fixed", "flink-autoscaler"}:
        action_id = "no-change"
    audit.update(action=action_id, posterior=posterior, elapsed_seconds=time.monotonic() - started)
    reference_ids = tuple(ref.evidence_id for ref in observation.evidence)
    diagnosis = Diagnosis(
        diagnosis_id=uuid4().hex,
        observation_id=observation.observation_id,
        interpreter="provider-assisted-numerical" if audit["provider"] else "deterministic-numerical",
        interpreter_version=provider.model if audit["provider"] and provider else "1",
        candidates=tuple(
            CandidateExplanation(
                hypothesis=h,
                probability=p,
                supporting_evidence=reference_ids + tuple(sorted(facts))
                if p >= audit["initial_posterior"][h]
                else (),
                contradicting_evidence=tuple(sorted(facts)) if p < audit["initial_posterior"][h] else (),
            )
            for h, p in sorted(posterior.items())
        ),
    )
    audit["diagnosis"] = diagnosis.model_dump(mode="json")
    if action_id == "no-change":
        return None, audit
    predicted = {
        field: sum(posterior[h] * effects[action_id][h]["estimate"][field] for h in posterior)
        for field in PredictedEffects.model_fields
    }
    spec = feasible[action_id]
    proposal = ActionProposal(
        proposal_id=uuid4().hex,
        action_id=action_id,
        kind=spec.kind,
        requested_settings=dict(spec.settings),
        predicted_effects=PredictedEffects(**predicted),
        predicted_operational_cost=cost,
        transition_cost=predicted["transition_seconds"] + predicted["recovery_seconds"],
        preconditions=("job healthy", "catalogue feasible", "verified rollback point"),
        evidence_ids=tuple(item.evidence_id for item in observation.evidence) + tuple(sorted(acquired)),
        catalogue_version=CATALOGUE_VERSION,
        created_at=utc_now(),
        observation_id=observation.observation_id,
    )
    return proposal, audit

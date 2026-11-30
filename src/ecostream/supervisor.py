"""Run a bounded decision using a frozen model, with documented deterministic fallback."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict
from typing import Any
from uuid import uuid4

from .catalogue import CATALOGUE_VERSION, FeasibilityContext, feasible_actions
from .decision import QueryBudget, QueryModel, choose_action, posterior_after, select_query, uncertainty_score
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
    costs = model.costs(
        set(feasible), posterior, recovery_limit, omit_transition=ablation == "no_transition_cost"
    )
    audit: dict[str, Any] = {
        "observation": observation.model_dump(mode="json"),
        "policy": policy,
        "initial_posterior": posterior,
        "tools": [],
        "provider": [],
        "fallback": None,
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
        if not available or fallback:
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
            break
        interpretation = None
        if provider:
            try:
                interpretation = provider.interpret(observation, set(available), facts, max(0.1, remaining))
                audit["provider"].append(asdict(interpretation))
                if len(audit["provider"]) == 1 and model.bundle.get("provider_likelihoods"):
                    likelihoods = model.bundle["provider_likelihoods"]
                    weights = {
                        h: p * likelihoods[h][interpretation.hypotheses[0]] for h, p in posterior.items()
                    }
                    posterior = {h: value / sum(weights.values()) for h, value in weights.items()}
            except (RuntimeError, ValueError, TypeError, KeyError, IndexError, OSError) as exc:
                audit["fallback"] = f"provider: {type(exc).__name__}"
                break
        if policy == "conventional-diagnostic" and interpretation is not None:
            selected = interpretation.next_query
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
            recommendation = select_query(posterior, costs, available, budget)
            selected = recommendation.query_id if recommendation else None
            if recommendation:
                audit.setdefault("query_values", []).append(asdict(recommendation))
        if selected is None or time.monotonic() - started >= budget.max_delay_seconds:
            break
        tool = registry.collect(selected, observation)
        audit["tools"].append(tool.model_dump(mode="json"))
        acquired.add(selected)
        budget = budget.charge(tool.duration_ms / 1000)
        value = tool.facts.get("value") if tool.status == ToolStatus.OK else None
        facts[selected] = value
        posterior = model.update(posterior, selected, value)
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
    effects = model.bundle["effects"][action_id]
    predicted = {
        field: sum(posterior[h] * effects[h]["estimate"][field] for h in posterior)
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

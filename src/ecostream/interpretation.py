"""Constrain optional provider output to the same hypotheses and tools as local policies."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

import requests

from .models import Observation
from .study_model import HYPOTHESES

INSTRUCTIONS = (
    "Interpret the observed operational metrics. Return one JSON object with hypotheses (an ordered list "
    "of supported hypotheses), evidence (IDs taken only from the provided evidence), and next_query "
    "(one available tool ID or null). Use null when no further diagnostic is useful. "
    "Do not propose settings or commands. Do not estimate probabilities."
)


@dataclass(frozen=True)
class Interpretation:
    hypotheses: tuple[str, ...]
    evidence: tuple[str, ...]
    next_query: str | None
    tokens: int = 0
    elapsed_seconds: float = 0


class CompatibleProvider:
    def __init__(self, url: str, model: str) -> None:
        if not url.startswith("https://") or not model:
            raise ValueError("a hosted provider requires an HTTPS chat-completions URL and a model")
        self.url, self.model = url, model

    def interpret(
        self,
        observation: Observation,
        queries: set[str],
        facts: dict,
        timeout: float,
    ) -> Interpretation:
        key = os.environ.get("ECOSTREAM_LLM_API_KEY")
        if not key:
            raise RuntimeError("ECOSTREAM_LLM_API_KEY is missing")
        evidence_ids = {item.evidence_id for item in observation.evidence} | set(facts)
        evidence = {
            "evidence": sorted(evidence_ids),
            "metrics": observation.metrics,
            "tool_facts": facts,
            "supported_hypotheses": HYPOTHESES,
            "available_queries": sorted(queries),
        }
        started = time.monotonic()
        response = requests.post(
            self.url,
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": self.model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": INSTRUCTIONS},
                    {"role": "user", "content": json.dumps(evidence)},
                ],
            },
            timeout=timeout,
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise RuntimeError(f"provider returned HTTP {response.status_code}")
        data = response.json()
        result = json.loads(data["choices"][0]["message"]["content"])
        hypotheses, references, query = result["hypotheses"], result["evidence"], result.get("next_query")
        if (
            not isinstance(hypotheses, list)
            or not hypotheses
            or set(hypotheses) - set(HYPOTHESES)
            or not isinstance(references, list)
            or not references
            or set(references) - evidence_ids
            or (query is not None and query not in queries)
        ):
            raise ValueError("provider returned unsupported output")
        return Interpretation(
            tuple(dict.fromkeys(hypotheses)),
            tuple(references),
            query,
            int(data.get("usage", {}).get("total_tokens", 0)),
            time.monotonic() - started,
        )

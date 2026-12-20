"""Constrain optional provider output to the same hypotheses and tools as local policies."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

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
    tokens: int | None = None
    elapsed_seconds: float = 0


GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


def local_endpoint(url: str) -> bool:
    parsed = urlsplit(url)
    return (
        parsed.scheme == "http"
        and parsed.netloc == f"127.0.0.1:{parsed.port}"
        and parsed.port is not None
        and parsed.path == "/v1/chat/completions"
        and not (parsed.query or parsed.fragment)
    )


def api_key(url: str, env_file: Path | None = None) -> str:
    if local_endpoint(url):
        return ""
    key = os.environ.get("ECOSTREAM_LLM_API_KEY")
    if key:
        return key
    if url == GEMINI_ENDPOINT:
        name = os.getenv("ECOSTREAM_LLM_KEY_NAME", "ECOSTREAM_LLM_API_KEY1")
        if name not in {f"ECOSTREAM_LLM_API_KEY{i}" for i in (1, 2, 3)}:
            raise ValueError("invalid numbered Gemini key selection")
        key = os.getenv(name)
        if key:
            return key
        path = env_file or Path(__file__).resolve().parents[2] / ".env"
        if path.is_file():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                field, sep, value = line.partition("=")
                if sep and field.strip() == name:
                    key = value.strip().strip("\"'")
                    if key:
                        return key
    raise RuntimeError("hosted interpreter credential is missing")


class InvalidInterpretation(ValueError):
    def __init__(self, tokens: int | None):
        super().__init__("provider returned unsupported output")
        self.tokens = tokens


class CompatibleProvider:
    def __init__(self, url: str, model: str) -> None:
        self.local = local_endpoint(url)
        if not (self.local or url.startswith("https://")) or not model:
            raise ValueError("an interpreter requires HTTPS or a loopback chat-completions URL and a model")
        self.url, self.model = url, model

    def interpret(
        self,
        observation: Observation,
        queries: set[str],
        facts: dict,
        timeout: float,
    ) -> Interpretation:
        key = api_key(self.url)
        evidence_ids = {item.evidence_id for item in observation.evidence} | set(facts)
        evidence = {
            "evidence": sorted(evidence_ids),
            "metrics": observation.metrics,
            "tool_facts": facts,
            "supported_hypotheses": HYPOTHESES,
            "available_queries": sorted(queries),
        }
        started = time.monotonic()
        payload = {
            "model": self.model,
            **({"reasoning_effort": "low"} if self.model == "gemini-4-hydrogen" else {"temperature": 0}),
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": json.dumps(evidence)},
            ],
        }
        if self.local:
            payload.update(max_tokens=256, chat_template_kwargs={"enable_thinking": False})
            with requests.Session() as session:
                session.trust_env = False
                response = session.post(self.url, json=payload, timeout=timeout, allow_redirects=False)
        else:
            response = requests.post(
                self.url,
                headers={"Authorization": f"Bearer {key}"},
                json=payload,
                timeout=timeout,
                allow_redirects=False,
            )
        if response.status_code != 200:
            raise RuntimeError(f"provider returned HTTP {response.status_code}")
        data = response.json()
        usage = data.get("usage") if isinstance(data, dict) else None
        tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
        if type(tokens) is not int or tokens < 0:
            tokens = None
        try:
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
        except (ValueError, IndexError, KeyError, TypeError, AttributeError) as exc:
            raise InvalidInterpretation(tokens) from exc
        return Interpretation(
            tuple(dict.fromkeys(hypotheses)),
            tuple(references),
            query,
            tokens,
            time.monotonic() - started,
        )

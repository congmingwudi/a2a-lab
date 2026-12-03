"""OpenAI Decisions predicate client for the supplier-disruption gate evaluation (D125).

This is an evaluation client, not an agent or a live fan-out gate. One request
asks the same three unit questions as the Jev experiment and records a trace hop.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

import httpx

from interop.trace import Hop

API_KEY_ENV = "OPENAI_API_KEY"
DEFAULT_BASE_URL = "https://api.openai.com"
DEFAULT_MODEL = "gpt-6-luna"
TRACE_TARGET = "openai-decisions"


class DecisionsError(RuntimeError):
    """A request did not return a complete set of predicate probabilities."""


@dataclass
class DecisionsResult:
    model: str
    probabilities: dict[str, float]
    usage: dict
    latency_ms: int


class DecisionsClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        timeout_s: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else os.environ.get(API_KEY_ENV, "")
        self._base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._timeout_s = timeout_s
        self._transport = transport

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    async def ask(
        self,
        situation: str,
        questions: dict[str, str],
        *,
        trace_id: str,
        source: str,
    ) -> DecisionsResult:
        if not self.configured:
            raise DecisionsError(f"{API_KEY_ENV} is not set — no Decisions call made")
        if not questions:
            raise ValueError("at least one question is required")
        body = {
            "model": DEFAULT_MODEL,
            "input": situation,
            "questions": [
                {"type": "predicate", "name": name, "instructions": instructions}
                for name, instructions in questions.items()
            ],
        }
        with Hop(
            trace_id,
            source=source,
            target=TRACE_TARGET,
            protocol="rest",
            transport_detail="POST /v1/decisions (gate eval)",
            request_payload=body,
        ) as hop:
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout_s, transport=self._transport
                ) as http:
                    response = await http.post(
                        f"{self._base_url}/v1/decisions",
                        json=body,
                        headers={"Authorization": f"Bearer {self._api_key}"},
                    )
            except (httpx.HTTPError, ImportError) as exc:
                raise DecisionsError(f"{type(exc).__name__}: {exc}"[:200]) from exc
            hop.response_payload = response.text
            if response.status_code >= 400:
                raise DecisionsError(f"HTTP {response.status_code}: {response.text[:200]}")
            try:
                data = response.json()
            except ValueError as exc:
                raise DecisionsError("non-JSON Decisions response") from exc
            answers = data.get("answers") if isinstance(data, dict) else None
            if not isinstance(answers, list):
                raise DecisionsError("Decisions response has no answers array")
            probabilities: dict[str, float] = {}
            for answer in answers:
                if not isinstance(answer, dict) or answer.get("name") not in questions:
                    raise DecisionsError("unexpected Decisions answer")
                name = answer["name"]
                p = answer.get("probability")
                if (
                    name in probabilities
                    or answer.get("type") != "predicate"
                    or isinstance(p, bool)
                    or not isinstance(p, (int, float))
                    or not math.isfinite(p)
                    or not 0 <= p <= 1
                ):
                    raise DecisionsError(f"invalid predicate answer for {name}")
                probabilities[name] = float(p)
            if set(probabilities) != set(questions):
                raise DecisionsError("Decisions response omitted or refused a question")
            usage = data.get("usage")
            if usage is not None and not isinstance(usage, dict):
                raise DecisionsError("invalid Decisions usage")
        return DecisionsResult(
            model=str(data.get("model") or DEFAULT_MODEL),
            probabilities=probabilities,
            usage=usage or {},
            latency_ms=hop.event.latency_ms or 0,
        )

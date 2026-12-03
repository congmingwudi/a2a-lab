"""OpenAI Decisions supplier-disruption evaluation, with no external API calls."""

from __future__ import annotations

import json
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from orchestration.legs import LEGS
from platforms.openai.decisions import DecisionsClient, DecisionsError

_SPEC = importlib.util.spec_from_file_location(
    "jev_gate_eval", Path(__file__).resolve().parents[2] / "scripts" / "jev_gate_eval.py"
)
jev_gate_eval = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(jev_gate_eval)


def _client(handler):
    return DecisionsClient(
        "test-key", base_url="https://decisions.test", transport=httpx.MockTransport(handler)
    )


def _answer(p=0.8):
    return httpx.Response(
        200,
        json={
            "model": "gpt-6-luna",
            "answers": [{"type": "predicate", "name": "exposure", "probability": p}],
            "usage": {"input_tokens": 42},
        },
    )


async def test_client_sends_named_predicates_and_records_trace(isolated_traces):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return _answer()

    result = await _client(handler).ask(
        "Port strike", {"exposure": "Does Logistics need to act?"}, trace_id="d1", source="test"
    )
    assert seen == {
        "url": "https://decisions.test/v1/decisions",
        "auth": "Bearer test-key",
        "body": {
            "model": "gpt-6-luna",
            "input": "Port strike",
            "questions": [
                {
                    "type": "predicate",
                    "name": "exposure",
                    "instructions": "Does Logistics need to act?",
                }
            ],
        },
    }
    assert result.probabilities == {"exposure": 0.8}
    assert result.usage["input_tokens"] == 42
    events = [
        json.loads(line)
        for file in isolated_traces.glob("*.jsonl")
        for line in file.read_text().splitlines()
    ]
    hop = next(event for event in events if event["trace_id"] == "d1")
    assert hop["target"] == "openai-decisions" and hop["status"] == "ok"
    assert "test-key" not in json.dumps(hop)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503, text="unavailable"),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"answers": []}),
        httpx.Response(200, json={"answers": [{"type": "refusal", "name": "exposure"}]}),
        httpx.Response(
            200,
            text='{"answers":[{"type":"predicate","name":"exposure","probability":NaN}]}',
        ),
        _answer(1.1),
        httpx.Response(
            200,
            json={
                "answers": [
                    {"type": "predicate", "name": "exposure", "probability": 0.8},
                    {"type": "predicate", "name": "exposure", "probability": 0.7},
                ]
            },
        ),
    ],
)
async def test_bad_response_is_not_scored_and_records_error(response, isolated_traces):
    with pytest.raises(DecisionsError):
        await _client(lambda request: response).ask(
            "s", {"exposure": "question"}, trace_id="bad", source="test"
        )
    events = [
        json.loads(line)
        for file in isolated_traces.glob("*.jsonl")
        for line in file.read_text().splitlines()
    ]
    assert any(e["trace_id"] == "bad" and e["status"] == "error" for e in events)


async def test_eval_uses_existing_unit_questions_and_skips_failed_situations(monkeypatch):
    seen = []

    class FakeClient:
        configured = True

        async def ask(self, situation, questions, *, trace_id, source):
            seen.append((situation, questions, trace_id, source))
            if situation == "bad":
                raise DecisionsError("refusal")
            return SimpleNamespace(
                model="gpt-6-luna",
                probabilities={leg.role: 0.5 for leg in LEGS},
                usage={"input_tokens": 9},
                latency_ms=2,
            )

    monkeypatch.setattr(jev_gate_eval, "DecisionsClient", FakeClient)
    situations = [SimpleNamespace(id="good", text="good"), SimpleNamespace(id="bad", text="bad")]
    name, probs, usage, latency = await jev_gate_eval._decisions(situations, LEGS, "trace")
    assert name == "OpenAI Decisions gpt-6-luna"
    assert list(probs) == ["good"]
    assert set(probs["good"]) == {leg.role for leg in LEGS}
    assert usage == {"input_tokens": 9} and latency == [2]
    assert all(leg.question in seen[0][1][leg.role] for leg in LEGS)


def _args(provider="jev", compare="none"):
    return SimpleNamespace(provider=provider, compare=compare)


@pytest.mark.parametrize(
    ("args", "env", "missing"),
    [
        (_args(compare="decisions"), {"TYPESAFE_API_KEY": "k"}, ["OPENAI_API_KEY"]),
        (_args(compare="decisions"), {"OPENAI_API_KEY": "k"}, ["TYPESAFE_API_KEY"]),
        (_args(provider="decisions"), {"OPENAI_API_KEY": "k"}, []),
        (
            _args(compare="all"),
            {"TYPESAFE_API_KEY": "k", "OPENAI_API_KEY": "k"},
            ["ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN"],
        ),
    ],
)
def test_every_needed_key_is_checked_before_any_call(monkeypatch, args, env, missing):
    for key in ("TYPESAFE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert jev_gate_eval._missing_keys(args) == missing


async def test_run_fails_before_jev_calls_when_openai_key_missing(monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    async def boom(*_a, **_k):
        raise AssertionError("Jev was called before the key check")

    monkeypatch.setattr(jev_gate_eval, "_jev", boom)
    args = SimpleNamespace(
        provider="jev", compare="decisions", only=None, scenario="supplier-disruption", record=False
    )
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        await jev_gate_eval.run(args)


def test_candidates_are_scored_on_the_situations_all_answered():
    p = {"exposure": 0.5}
    runs = [
        ("A", {"s1": p, "s2": p, "s3": p}, {}, [1]),
        ("B", {"s1": p, "s3": p}, {}, [1]),
        ("C", {}, {}, []),
    ]
    restricted, failed = jev_gate_eval._common(runs)
    assert [sorted(probs) for _, probs, _, _ in restricted] == [["s1", "s3"], ["s1", "s3"], []]
    assert failed == {"B": ["s2"], "C": ["s1", "s2", "s3"]}


def test_matching_candidates_report_no_mismatch():
    p = {"exposure": 0.5}
    runs = [("A", {"s1": p}, {}, [1]), ("B", {"s1": p}, {}, [1])]
    restricted, failed = jev_gate_eval._common(runs)
    assert failed == {} and restricted == runs

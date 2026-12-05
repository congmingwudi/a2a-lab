"""Managed Agents API lifecycle contracts (D123/WS35)."""

from __future__ import annotations

import pytest

from pathlib import Path

from interop.models import AgentRequest
from platforms.openai.agents_api_client import AgentsApiClient, SessionLedger, _answer


@pytest.mark.asyncio
async def test_pending_action_is_counted_and_submitted_once_per_ask(tmp_path, monkeypatch):
    from platforms.openai import agents_api_client as mod

    class Page:
        def __init__(self, rows):
            self.rows = rows

        def __aiter__(self):
            async def rows():
                for row in self.rows:
                    yield row

            return rows()

    class Sessions:
        def __init__(self):
            self.events = self
            self.turns = self
            self.items = self
            self.polls = 0
            self.submissions = 0
            self.cancellations = 0

        async def create(self, *args, **kwargs):
            events = kwargs.get("events") or []
            if events and events[0]["type"] == "agent.session.input.tool_result":
                self.submissions += 1
            if events and events[0]["type"] == "agent.session.input.cancel":
                self.cancellations += 1
            return {"id": "session-1"}

        async def retrieve(self, sid, **kwargs):
            self.polls += 1
            if self.polls <= 6:
                return {
                    "id": sid,
                    "status": "running",
                    "required_actions": [
                        {"type": "function_call", "name": "ask_agentforce", "turn_id": "t1",
                         "call_id": "c1", "arguments": '{"question":"CRM?"}'},
                    ],
                }
            return {"id": sid, "status": "idle", "required_actions": []}

        def list(self, sid, **kwargs):
            if kwargs.get("limit") == 10:
                return Page([{"id": "t1", "status": "completed"}])
            return Page([{"type": "message", "role": "assistant", "turn_id": "t1",
                          "content": "answer"}])

    sessions = Sessions()
    sdk = type("SDK", (), {"beta": type("Beta", (), {
        "agents": type("Agents", (), {"sessions": sessions})(),
    })()})()

    async def fake_tool(self, req, action, deadline):
        return {"success": True, "output": "CRM facts"}

    monkeypatch.setattr(mod.AgentsApiClient, "_run_tool", fake_tool)
    client = AgentsApiClient(agent_id="agent", config_hash="hash", timeout=10,
                             ledger=SessionLedger(tmp_path / "sessions.db"), sdk=sdk)
    response = await client.ask(AgentRequest("question", trace_id="t-pending"))
    assert response.text == "answer"
    assert sessions.polls == 7
    assert sessions.submissions == 1
    assert sessions.cancellations == 0


@pytest.mark.asyncio
async def test_deadline_cancels_and_records_readback(tmp_path, monkeypatch):
    import json
    import os

    from interop import trace as trace_mod

    class Page:
        def __aiter__(self):
            async def rows():
                yield {"id": "turn-1", "status": "cancelled"}

            return rows()

    class Sessions:
        def __init__(self):
            self.events = self
            self.turns = self
            self.cancelled = False

        async def create(self, *args, **kwargs):
            if kwargs.get("events"):
                assert kwargs["events"][0]["type"] == "agent.session.input.cancel"
                self.cancelled = True
            return {"id": "session-1"}

        async def retrieve(self, sid, **kwargs):
            return {"id": sid, "status": "idle" if self.cancelled else "running",
                    "required_actions": []}

        def list(self, *args, **kwargs):
            return Page()

    sessions = Sessions()
    sdk = type("SDK", (), {"beta": type("Beta", (), {
        "agents": type("Agents", (), {"sessions": sessions})(),
    })()})()
    client = AgentsApiClient(agent_id="agent", config_hash="hash", timeout=0.05,
                             ledger=SessionLedger(tmp_path / "sessions.db"), sdk=sdk)
    with pytest.raises(Exception, match="deadline"):
        await client.ask(AgentRequest("question", trace_id="t-cancel"))
    assert sessions.cancelled
    trace_dir = Path(os.environ[trace_mod.TRACE_DIR_ENV])
    events = [json.loads(line) for f in trace_dir.glob("*.jsonl")
              for line in f.read_text().splitlines()]
    confirmation = [e for e in events if e["trace_id"] == "t-cancel"
                    and e["transport_detail"] == "cancel readback"]
    assert len(confirmation) == 1
    assert confirmation[0]["response_payload_raw"]["turn_status"] == "cancelled"
    assert confirmation[0]["response_payload_raw"]["confirmed"] is True


@pytest.mark.asyncio
async def test_tool_result_is_capped_with_explicit_marker(tmp_path, monkeypatch):
    from interop.models import AgentResponse
    from platforms.openai import agents_api_client as mod
    from platforms.agentforce import client as agentforce_mod

    class FakeAgentforce:
        def __init__(self, **kwargs):
            pass

        async def ask(self, request):
            return AgentResponse(text="x" * 300)

        async def aclose(self):
            pass

    for key in ("SF_MY_DOMAIN", "SF_CLIENT_ID_OPENAI", "SF_CLIENT_SECRET_OPENAI",
                "SF_OPENAI_AGENTS_API_AGENT_ID"):
        monkeypatch.setenv(key, "test")
    monkeypatch.setattr(agentforce_mod, "AgentforceClient", FakeAgentforce)
    monkeypatch.setattr(mod, "MAX_TOOL_OUTPUT_BYTES", 200)
    client = AgentsApiClient(agent_id="agent", config_hash="hash",
                             ledger=SessionLedger(tmp_path / "sessions.db"), sdk=object())
    result = await client._run_tool(AgentRequest("question"),
                                    {"name": "ask_agentforce",
                                     "arguments": {"question": "CRM?"}},
                                    deadline=mod.time.monotonic() + 10)
    assert result["success"] is True
    assert result["output"].endswith("[truncated by lab]")
    assert len(result["output"].encode()) <= 200


@pytest.mark.asyncio
async def test_distinct_tool_call_limit_still_cancels(tmp_path, monkeypatch):
    from platforms.openai import agents_api_client as mod

    class Page:
        def __aiter__(self):
            async def rows():
                yield {"id": "turn-1", "status": "cancelled"}

            return rows()

    class Sessions:
        def __init__(self):
            self.events = self
            self.turns = self
            self.submissions = 0
            self.cancelled = False

        async def create(self, *args, **kwargs):
            events = kwargs.get("events") or []
            if events and events[0]["type"] == "agent.session.input.tool_result":
                self.submissions += 1
            if events and events[0]["type"] == "agent.session.input.cancel":
                self.cancelled = True
            return {"id": "session-1"}

        async def retrieve(self, sid, **kwargs):
            return {"id": sid, "status": "running", "required_actions": [
                {"type": "function_call", "name": "ask_agentforce", "turn_id": "turn-1",
                 "call_id": f"call-{i}", "arguments": '{"question":"CRM?"}'}
                for i in range(5)
            ]}

        def list(self, *args, **kwargs):
            return Page()

    sessions = Sessions()
    sdk = type("SDK", (), {"beta": type("Beta", (), {
        "agents": type("Agents", (), {"sessions": sessions})(),
    })()})()

    async def fake_tool(self, req, action, deadline):
        return {"success": True, "output": "CRM facts"}

    monkeypatch.setattr(mod.AgentsApiClient, "_run_tool", fake_tool)
    client = AgentsApiClient(agent_id="agent", config_hash="hash", timeout=10,
                             ledger=SessionLedger(tmp_path / "sessions.db"), sdk=sdk)
    with pytest.raises(Exception, match="tool-call limit"):
        await client.ask(AgentRequest("question", trace_id="t-distinct"))
    assert sessions.submissions == 4
    assert sessions.cancelled


def test_ledger_persists_submission_before_send(tmp_path):
    ledger = SessionLedger(tmp_path / "sessions.db")
    key = ("owner", "scenario", "conversation")
    first = ledger.reserve(*key, "agent", "hash")
    assert first["session_id"] is None
    assert first["idempotency_key"]
    assert ledger.reserve(*key, "agent", "hash") == first
    ledger.bind_session(*key, "session-1")
    assert ledger.reserve(*key, "agent", "hash")["session_id"] == "session-1"
    with pytest.raises(ValueError, match="configuration changed"):
        ledger.reserve(*key, "agent", "different")


def test_foreign_session_is_rejected(tmp_path):
    ledger = SessionLedger(tmp_path / "sessions.db")
    ledger.reserve("alice", "forward", "chat", "agent", "hash")
    ledger.bind_session("alice", "forward", "chat", "session-1")
    with pytest.raises(ValueError, match="session ownership"):
        ledger.authorize("bob", "forward", "chat", "session-1")


def test_lease_blocks_parallel_dispatchers(tmp_path):
    ledger = SessionLedger(tmp_path / "sessions.db")
    ledger.reserve("owner", "forward", "chat", "agent", "hash")
    lease = ledger.claim("owner", "forward", "chat", 10)
    with pytest.raises(RuntimeError, match="leased"):
        SessionLedger(tmp_path / "sessions.db").claim("owner", "forward", "chat", 10)
    ledger.release("owner", "forward", "chat", lease)
    assert ledger.claim("owner", "forward", "chat", 10)


@pytest.mark.asyncio
async def test_reverse_request_never_executes_agentforce_tool(tmp_path):
    client = AgentsApiClient(
        agent_id="agent",
        config_hash="hash",
        timeout=1,
        ledger=SessionLedger(tmp_path / "sessions.db"),
        sdk=object(),
    )
    result = await client._run_tool(
        AgentRequest("research", metadata={"delegation": {"depth": 1}}),
        {"name": "ask_agentforce", "arguments": {"question": "CRM?"}},
        1.0,
    )
    assert result["success"] is False
    assert "delegat" in result["error"].lower()


@pytest.mark.asyncio
async def test_managed_turn_uses_saved_session_and_polls_output(tmp_path):
    class Page:
        def __init__(self, rows):
            self.rows = rows

        def __aiter__(self):
            self.iterator = iter(self.rows)
            return self

        async def __anext__(self):
            try:
                return next(self.iterator)
            except StopIteration:
                raise StopAsyncIteration from None

    class Sessions:
        def __init__(self):
            self.kwargs = None
            self.turns = type(
                "Turns",
                (),
                {"list": lambda _self, *a, **kw: Page([{"id": "turn-1", "status": "completed"}])},
            )()
            self.items = type(
                "Items",
                (),
                {
                    "list": lambda _self, *a, **kw: Page(
                        [
                            {
                                "id": "item-1",
                                "type": "message",
                                "role": "assistant",
                                "turn_id": "turn-1",
                                "phase": "final_answer",
                                "content": [{"type": "output_text", "text": "CRM answer"}],
                            }
                        ]
                    )
                },
            )()

        async def create(self, **kwargs):
            self.kwargs = kwargs
            return {"id": "session-1"}

        async def retrieve(self, sid, **kwargs):
            return {"id": sid, "status": "idle", "required_actions": []}

    sessions = Sessions()
    sdk = type(
        "Sdk",
        (),
        {"beta": type("Beta", (), {"agents": type("Agents", (), {"sessions": sessions})()})()},
    )()
    ledger = SessionLedger(tmp_path / "sessions.db")
    client = AgentsApiClient(
        agent_id="agent", config_hash="hash", timeout=2, ledger=ledger, sdk=sdk
    )
    response = await client.ask(AgentRequest("question", session_id="conversation"))
    assert response.text == "CRM answer"
    assert response.session_id == "conversation"
    assert response.metadata["agent_session_id"] == "session-1"
    assert sessions.kwargs["input"] == "question"
    assert sessions.kwargs["extra_headers"]["Idempotency-Key"]
    assert (
        ledger.reserve("lab-service", "openai-agents-api", "conversation", "agent", "hash")[
            "session_id"
        ]
        == "session-1"
    )


def test_answer_is_limited_to_completed_turn():
    items = [
        {
            "type": "message",
            "role": "assistant",
            "turn_id": "old",
            "phase": "final_answer",
            "content": [{"type": "output_text", "text": "stale Case creation"}],
        },
        {
            "type": "message",
            "role": "assistant",
            "turn_id": "new",
            "phase": "commentary",
            "content": [{"type": "output_text", "text": "working on update"}],
        },
        {
            "type": "message",
            "role": "assistant",
            "turn_id": "new",
            "phase": "final_answer",
            "content": [{"type": "output_text", "text": "Case updated"}],
        },
    ]
    assert _answer(items, turn_id="new") == "Case updated"


async def test_console_to_openai_exchanges_are_recorded_at_the_wire(monkeypatch):
    """The console→OpenAI leg is a real HTTPS exchange from our host, so it is
    traced with its raw bodies — session create, the required_actions poll, the
    tool result and the answer read; empty polls are counted, not recorded."""
    import json as _json
    import os

    import httpx

    from interop import trace as trace_mod
    from platforms.openai import agents_api_client as mod

    state = {"tool_sent": False}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith("/agents/sessions"):
            return httpx.Response(200, json={"id": "sess_1", "status": "running"})
        if request.method == "POST" and path.endswith("/events"):
            state["tool_sent"] = True
            return httpx.Response(200, json={"ok": True})
        if path.endswith("/turns"):
            return httpx.Response(200, json={"data": [{"id": "turn-1", "status": "completed"}]})
        if path.endswith("/items"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "type": "message",
                            "role": "assistant",
                            "turn_id": "turn-1",
                            "phase": "final_answer",
                            "content": "OpenAI answer",
                        }
                    ]
                },
            )
        if not state["tool_sent"]:
            return httpx.Response(
                200,
                json={
                    "id": "sess_1",
                    "status": "running",
                    "required_actions": [
                        {
                            "type": "function_call",
                            "name": "ask_agentforce",
                            "turn_id": "turn-1",
                            "call_id": "c1",
                            "arguments": _json.dumps({"question": "Acme?"}),
                        }
                    ],
                },
            )
        return httpx.Response(200, json={"id": "sess_1", "status": "idle", "required_actions": []})

    hooks = mod._wire_hooks("openai-agents-api")
    wire = httpx.AsyncClient(transport=httpx.MockTransport(handler), event_hooks=hooks)
    token = mod._WIRE.set({"trace_id": "t-wire", "polls": 0, "source": "remote-caller"})
    try:
        r = await wire.post("https://api.openai.com/v1/agents/sessions", json={"input": "question"})
        assert r.json()["id"] == "sess_1"
        await wire.get("https://api.openai.com/v1/agents/sessions/sess_1")  # carries action
        await wire.post(
            "https://api.openai.com/v1/agents/sessions/sess_1/events",
            json={"events": [{"type": "agent.session.input.tool_result"}]},
        )
        await wire.get("https://api.openai.com/v1/agents/sessions/sess_1")  # empty poll
        await wire.get("https://api.openai.com/v1/agents/sessions/sess_1/turns")  # empty poll
        await wire.get("https://api.openai.com/v1/agents/sessions/sess_1/items")
    finally:
        mod._WIRE.reset(token)
    await wire.get("https://api.openai.com/v1/agents/sessions/sess_1")  # no run bound: ignored

    trace_dir = Path(os.environ[trace_mod.TRACE_DIR_ENV])
    events = [
        _json.loads(line) for f in trace_dir.glob("*.jsonl") for line in f.read_text().splitlines()
    ]
    events = [e for e in events if e["trace_id"] == "t-wire"]
    assert [e["transport_detail"] for e in events] == [
        "POST /v1/agents/sessions",
        "GET /v1/agents/sessions/sess_1",
        "POST /v1/agents/sessions/sess_1/events",
        "GET /v1/agents/sessions/sess_1/items · after 2 status poll(s)",
    ]
    assert {(e["source"], e["target"], e["protocol"]) for e in events} == {
        ("remote-caller", "openai-platform", "openai-agents-api")
    }
    assert events[0]["request_payload_raw"] == {"input": "question"}
    assert events[0]["platform_ref"] == "sess_1"
    assert events[1]["response_payload_raw"]["required_actions"][0]["name"] == "ask_agentforce"


async def test_real_sdk_turn_traces_every_flow_leg(monkeypatch):
    """Drive the REAL AsyncOpenAI through the hooked httpx client: the recorded
    hops cover all three flow legs, so none is drawn as an untraced ghost."""
    import json as _json
    import os

    import httpx
    from openai import AsyncOpenAI

    from interop import trace as trace_mod
    from platforms.openai import agents_api_client as mod

    state = {"tool_sent": False}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith("/agents/sessions"):
            return httpx.Response(200, json={"id": "sess_1", "status": "running"})
        if request.method == "POST" and path.endswith("/events"):
            state["tool_sent"] = True
            return httpx.Response(200, json={})
        if path.endswith("/turns"):
            return httpx.Response(
                200, json={"data": [{"id": "turn-1", "status": "completed"}], "has_more": False}
            )
        if path.endswith("/items"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "type": "message",
                            "role": "assistant",
                            "turn_id": "turn-1",
                            "phase": "final_answer",
                            "content": "OpenAI answer",
                        }
                    ]
                },
            )
        if not state["tool_sent"]:
            return httpx.Response(
                200,
                json={
                    "id": "sess_1",
                    "status": "running",
                    "required_actions": [
                        {
                            "type": "function_call",
                            "name": "ask_agentforce",
                            "turn_id": "turn-1",
                            "call_id": "c1",
                            "arguments": _json.dumps({"question": "Acme?"}),
                        }
                    ],
                },
            )
        return httpx.Response(200, json={"id": "sess_1", "status": "idle", "required_actions": []})

    sdk = AsyncOpenAI(
        api_key="sk-test",
        max_retries=0,
        http_client=httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            event_hooks=mod._wire_hooks("openai-agents-api"),
        ),
    )

    async def fake_tool(self, req, action, deadline):
        from interop.trace import Hop

        with Hop(
            req.trace_id,
            source="agentforce-client",
            target="agentforce",
            protocol="agentforce-api",
            transport_detail="POST sessions",
            request_payload={},
        ):
            pass
        return {"success": True, "output": "CRM facts"}

    monkeypatch.setattr(mod.AgentsApiClient, "_run_tool", fake_tool)
    import tempfile

    client = AgentsApiClient(
        agent_id="agent",
        config_hash="hash",
        timeout=5,
        sdk=sdk,
        ledger=SessionLedger(Path(tempfile.mkdtemp()) / "s.db"),
    )
    resp = await client.ask(AgentRequest("question", trace_id="t-sdk"))
    assert resp.text == "OpenAI answer"

    trace_dir = Path(os.environ[trace_mod.TRACE_DIR_ENV])
    events = sorted(
        (
            e
            for f in trace_dir.glob("*.jsonl")
            for line in f.read_text().splitlines()
            if (e := _json.loads(line))["trace_id"] == "t-sdk"
        ),
        key=lambda e: e["hop_seq"],
    )
    legs = [(e["source"], e["target"]) for e in events]
    assert legs[0] == ("remote-caller", "openai-platform")
    assert events[0]["request_payload_raw"]["agent_id"] == "agent"
    assert ("openai-platform", "agentforce-client") in legs
    assert ("agentforce-client", "agentforce") in legs
    assert all("sk-test" not in _json.dumps(e) for e in events)

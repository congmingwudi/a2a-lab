"""Managed Agents API lifecycle contracts (D123/WS35)."""

from __future__ import annotations

import pytest

from interop.models import AgentRequest
from platforms.openai.agents_api_client import AgentsApiClient, SessionLedger, _answer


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
        {"type": "message", "role": "assistant", "turn_id": "old", "phase": "final_answer",
         "content": [{"type": "output_text", "text": "stale Case creation"}]},
        {"type": "message", "role": "assistant", "turn_id": "new", "phase": "commentary",
         "content": [{"type": "output_text", "text": "working on update"}]},
        {"type": "message", "role": "assistant", "turn_id": "new", "phase": "final_answer",
         "content": [{"type": "output_text", "text": "Case updated"}]},
    ]
    assert _answer(items, turn_id="new") == "Case updated"

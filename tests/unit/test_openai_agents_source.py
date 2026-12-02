"""Managed session harvesting uses the existing obs tables (D123)."""

from __future__ import annotations

from types import SimpleNamespace

from observability.openai_agents_source import OpenAIAgentsSource
from observability.store import ObsStore


def test_harvest_is_idempotent_and_keeps_nullable_usage(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_AGENTS_API_AGENT_ID", "agent-1")
    monkeypatch.setenv("OPENAI_AGENTS_API_HARVEST_KEY", "test-only")
    monkeypatch.setenv("A2ALAB_STATE_DIR", str(tmp_path / "state"))

    class Collection:
        def __init__(self, rows):
            self.rows = rows

        def list(self, *args, **kwargs):
            return self.rows

    sessions = SimpleNamespace(
        list=lambda **kwargs: [{"id": "session-1", "status": "idle", "agent": {"name": "test"}}],
        items=Collection([{"id": "item-1", "type": "message", "created_at": 1}]),
        turns=Collection([{"id": "turn-1", "status": "completed", "usage": None}]),
        traces=Collection(
            [
                {
                    "id": "trace-1",
                    "otlp": {
                        "resourceSpans": [
                            {
                                "scopeSpans": [
                                    {
                                        "spans": [
                                            {
                                                "spanId": "span-1",
                                                "name": "turn",
                                                "startTimeUnixNano": "1000000000",
                                                "endTimeUnixNano": "2000000000",
                                            }
                                        ]
                                    }
                                ]
                            }
                        ]
                    },
                }
            ]
        ),
    )
    sdk = SimpleNamespace(beta=SimpleNamespace(agents=SimpleNamespace(sessions=sessions)))
    source = OpenAIAgentsSource(sdk=sdk)
    store = ObsStore(tmp_path / "obs.db")
    first = source.harvest(store)
    second = source.harvest(store)
    assert first.status == second.status == "ok"
    assert first.coverage == {"history": "complete", "usage": "pending", "traces": "complete"}
    assert store._conn.execute("SELECT count(*) FROM obs_events").fetchone()[0] == 3
    row = store._conn.execute("SELECT usage_json FROM obs_sessions").fetchone()
    assert row["usage_json"] is None


def test_known_404_becomes_deleted_without_removing_events(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_AGENTS_API_AGENT_ID", "agent-1")
    monkeypatch.setenv("OPENAI_AGENTS_API_HARVEST_KEY", "test-only")
    monkeypatch.setenv("A2ALAB_STATE_DIR", str(tmp_path / "state"))

    class Missing(Exception):
        status_code = 404

    def missing(_sid):
        raise Missing()

    sessions = SimpleNamespace(list=lambda **kw: [], retrieve=missing)
    sdk = SimpleNamespace(beta=SimpleNamespace(agents=SimpleNamespace(sessions=sessions)))
    store = ObsStore(tmp_path / "obs.db")
    store.upsert_session(
        "openai-agents-api",
        "session-1",
        lab_session_id="lab-1",
        title="saved",
        status="idle",
        raw={"agent": "agent-1"},
    )
    store.upsert_event(
        "openai-agents-api", "session-1", "turn:1", event_type="agent.turn.completed"
    )
    result = OpenAIAgentsSource(sdk=sdk).harvest(store)
    assert result.status == "ok"
    row = store._conn.execute("SELECT status, lab_session_id FROM obs_sessions").fetchone()
    assert tuple(row) == ("deleted", "lab-1")
    assert store._conn.execute("SELECT count(*) FROM obs_events").fetchone()[0] == 1


def test_trace_denial_keeps_history_and_reports_forbidden(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_AGENTS_API_AGENT_ID", "agent-1")
    monkeypatch.setenv("OPENAI_AGENTS_API_HARVEST_KEY", "test-only")
    monkeypatch.setenv("A2ALAB_STATE_DIR", str(tmp_path / "state"))

    class Forbidden(Exception):
        status_code = 403

    class Collection:
        def __init__(self, rows=None, error=None):
            self.rows = rows or []
            self.error = error

        def list(self, *args, **kwargs):
            if self.error:
                raise self.error
            return self.rows

    sessions = SimpleNamespace(
        list=lambda **kw: [{"id": "session-1", "status": "idle", "usage": None}],
        items=Collection([{"id": "item-1", "type": "message"}]),
        turns=Collection([{"id": "turn-1", "status": "completed"}]),
        traces=Collection(error=Forbidden()),
    )
    sdk = SimpleNamespace(beta=SimpleNamespace(agents=SimpleNamespace(sessions=sessions)))
    store = ObsStore(tmp_path / "obs.db")
    result = OpenAIAgentsSource(sdk=sdk).harvest(store)
    assert result.status == "ok"
    assert result.coverage == {"history": "complete", "usage": "pending", "traces": "forbidden"}
    assert store._conn.execute("SELECT count(*) FROM obs_events").fetchone()[0] == 2

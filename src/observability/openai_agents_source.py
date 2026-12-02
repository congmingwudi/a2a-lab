"""Harvest saved Agents API sessions, turns, items and OTLP traces (D123)."""

from __future__ import annotations

import os
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from observability.base import HarvestResult, PlatformLogSource
from observability.salesforce_otel_source import parse_spans


def _dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return {}


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (float, int)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    return str(value)


class OpenAIAgentsSource(PlatformLogSource):
    name = "openai-agents-api"

    def __init__(self, sdk: Any = None, *, max_sessions: int | None = None):
        self._sdk = sdk
        self.max_sessions = max_sessions or int(os.getenv("OPENAI_AGENTS_API_HARVEST_LIMIT", "50"))

    def _client(self):
        if self._sdk is None:
            from openai import OpenAI

            self._sdk = OpenAI(api_key=os.environ["OPENAI_AGENTS_API_HARVEST_KEY"], max_retries=2)
        return self._sdk

    def _known_sessions(self) -> dict[str, str | None]:
        path = Path(os.getenv("A2ALAB_STATE_DIR", ".a2alab")) / "agents_api.db"
        if not path.exists():
            return {}
        with sqlite3.connect(path) as db:
            return {
                sid: conversation
                for sid, conversation in db.execute(
                    "SELECT session_id, conversation FROM sessions WHERE session_id IS NOT NULL"
                )
            }

    def harvest(self, store) -> HarvestResult:
        result = HarvestResult(
            self.name,
            "ok",
            coverage={"history": "unknown", "usage": "unknown", "traces": "unknown"},
        )
        if not os.getenv("OPENAI_AGENTS_API_HARVEST_KEY") or not os.getenv(
            "OPENAI_AGENTS_API_AGENT_ID"
        ):
            result.status = "blocked"
            result.detail = "Agents API harvest key or saved agent ID is unset"
            store.set_harvest_status(self.name, result.status, result.detail)
            return result
        try:
            sessions = self._client().beta.agents.sessions
            known = self._known_sessions()
            stored = {
                row["native_id"]: row for row in store.list_sessions(platform=self.name, limit=1000)
            }
            known.update({sid: row.get("lab_session_id") for sid, row in stored.items()})
            selected = {}
            for value in sessions.list(
                agent_id=os.environ["OPENAI_AGENTS_API_AGENT_ID"],
                order="desc",
                limit=min(self.max_sessions, 100),
            ):
                item = _dict(value)
                if item.get("id"):
                    selected[item["id"]] = item
                if len(selected) >= self.max_sessions:
                    result.coverage["history"] = "partial"
                    break
            for sid in known:
                if sid not in selected:
                    try:
                        selected[sid] = _dict(sessions.retrieve(sid))
                    except Exception as exc:  # noqa: BLE001 - known 404 means deleted
                        if getattr(exc, "status_code", None) == 404:
                            old = stored.get(sid) or {}
                            old_raw = old.get("raw_json")
                            if isinstance(old_raw, str):
                                try:
                                    old_raw = json.loads(old_raw)
                                except ValueError:
                                    old_raw = {"unparseable": True}
                            old_usage = old.get("usage_json")
                            if isinstance(old_usage, str):
                                try:
                                    old_usage = json.loads(old_usage)
                                except ValueError:
                                    old_usage = None
                            store.upsert_session(
                                self.name,
                                sid,
                                lab_session_id=known[sid],
                                title=old.get("title"),
                                status="deleted",
                                created_at=old.get("created_at"),
                                updated_at=old.get("updated_at"),
                                usage=old_usage,
                                raw={"id": sid, "deleted": True, "retained_raw": old_raw},
                            )
                            result.sessions += 1
                        else:
                            result.errors.append(f"{sid}: {type(exc).__name__}")
            trace_count = 0
            usage_count = 0
            for sid, session in selected.items():
                agent = session.get("agent") or {}
                metadata = session.get("metadata") or {}
                store.upsert_session(
                    self.name,
                    sid,
                    lab_session_id=known.get(sid) or metadata.get("lab_conversation"),
                    title=agent.get("name") or "OpenAI managed agent",
                    status=session.get("status"),
                    created_at=_iso(session.get("created_at")),
                    updated_at=_iso(session.get("last_active_at")),
                    usage=session.get("usage"),
                    raw=session,
                )
                result.sessions += 1
                usage_count += session.get("usage") is not None
                for kind, collection in (("item", sessions.items), ("turn", sessions.turns)):
                    try:
                        for value in collection.list(sid, limit=100, order="asc"):
                            item = _dict(value)
                            native = item.get("id")
                            if not native:
                                continue
                            store.upsert_event(
                                self.name,
                                sid,
                                f"{kind}:{native}",
                                event_type=f"agent.{kind}.{item.get('type') or item.get('status') or 'record'}",
                                processed_at=_iso(item.get("created_at")),
                                summary=str(item.get("type") or item.get("status") or kind),
                                usage=item.get("usage"),
                                raw=item,
                            )
                            result.events += 1
                    except Exception as exc:  # noqa: BLE001 - one history kind can still succeed
                        code = getattr(exc, "status_code", None)
                        result.coverage["history"] = (
                            "forbidden" if code in (401, 403) else "partial"
                        )
                        result.errors.append(f"{sid}/{kind}: {type(exc).__name__}")
                try:
                    for value in sessions.traces.list(sid, limit=100, order="asc"):
                        trace = _dict(value)
                        for span in parse_spans(trace.get("otlp") or {}):
                            span_id = span.get("span_id")
                            if not span_id:
                                continue
                            raw = {**span, "session_id": sid, "trace_export_id": trace.get("id")}
                            store.upsert_event(
                                self.name,
                                sid,
                                f"span:{trace.get('id')}:{span_id}",
                                event_type=span["type"],
                                processed_at=span["start"],
                                summary=span["summary"],
                                raw=raw,
                            )
                            trace_count += 1
                            result.events += 1
                except Exception as exc:  # noqa: BLE001 - history can succeed while export is denied
                    code = getattr(exc, "status_code", None)
                    if code in (401, 403):
                        result.coverage["traces"] = "forbidden"
                    else:
                        result.coverage["traces"] = "partial"
                        result.errors.append(f"{sid}/traces: {type(exc).__name__}")
            if result.coverage["history"] == "unknown":
                result.coverage["history"] = "complete"
            result.coverage["usage"] = (
                "complete" if result.sessions and usage_count == result.sessions else "pending"
            )
            if result.coverage["traces"] == "unknown":
                result.coverage["traces"] = "complete" if trace_count else "pending"
            if result.errors:
                result.status = "error" if not result.sessions else "ok"
            result.detail = f"{result.sessions} sessions; {trace_count} exported spans"
            if result.errors:
                result.detail += f"; {len(result.errors)} session errors"
            result.detail += "; coverage " + ", ".join(
                f"{signal}={state}" for signal, state in result.coverage.items()
            )
        except Exception as exc:  # noqa: BLE001 - report source failure, do not flatten it to zero
            result.status = "error"
            result.detail = f"{type(exc).__name__}: {exc}"
        store.set_harvest_status(self.name, result.status, result.detail)
        return result

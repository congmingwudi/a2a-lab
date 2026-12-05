"""OpenAI managed Agents API client for the D123 pair.

The saved agent and its session run at OpenAI. This client owns the lab-side
session ledger and executes only the allow-listed Agentforce function.
"""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from interop import delegation
from interop.clients.base import RemoteAgentClient, RemoteAgentError
from interop.models import AgentRequest, AgentResponse, new_trace_id
from interop.trace import Hop

MAX_TOOL_OUTPUT_BYTES = 4_000_000
TOOL_RESULT_RESEND_AFTER_S = 5.0

# The client is cached per target and shared across concurrent console runs, so
# the trace a wire exchange belongs to rides a contextvar (snapshotted per
# asyncio Task), not an attribute on the client.
_WIRE: contextvars.ContextVar[dict | None] = contextvars.ContextVar("agents_api_wire", default=None)


def _body(raw: bytes) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode("utf-8", errors="replace")


def _wire_hooks(target_name: str) -> dict:
    """httpx event hooks recording the console↔OpenAI exchanges as trace hops.

    Every POST (session create, input message, tool result, cancel) is recorded
    with its raw JSON body both ways. GET polls run every 0.5s, so only the ones
    that carry something are recorded: a retrieve returning required_actions
    (the managed agent asking the lab to run ask_agentforce) and the items read
    that fetches the answer. The rest are counted onto the next recorded hop.
    """
    from interop.trace import TraceEvent, get_recorder

    async def on_request(request):
        request.extensions["a2alab_t0"] = time.perf_counter()

    async def on_response(response):
        wire = _WIRE.get()
        if not wire:
            return
        request = response.request
        path = request.url.path
        await response.aread()
        body = _body(response.content)
        if request.method == "GET":
            carries = (isinstance(body, dict) and body.get("required_actions")) or path.endswith(
                "/items"
            )
            if not carries and response.status_code < 400:
                wire["polls"] += 1
                return
        detail = f"{request.method} {path}"
        if wire["polls"]:
            detail += f" · after {wire['polls']} status poll(s)"
            wire["polls"] = 0
        rec = get_recorder()
        sid = body.get("id") if isinstance(body, dict) and path.endswith("/sessions") else None
        rec.record(
            TraceEvent(
                trace_id=wire["trace_id"],
                source=wire["source"],
                target="openai-platform",
                protocol="openai-agents-api",
                transport_detail=detail,
                request_payload_raw=_body(request.content) if request.method != "GET" else None,
                response_payload_raw=body,
                status="ok" if response.status_code < 400 else "error",
                latency_ms=int(
                    (time.perf_counter() - request.extensions.get("a2alab_t0", time.perf_counter()))
                    * 1000
                ),
                hop_seq=rec.next_hop_seq(wire["trace_id"]),
                platform_ref=sid,
            )
        )

    return {"request": [on_request], "response": [on_response]}


def _dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return {}


class SessionLedger:
    """Durable owner binding and idempotency keys for managed sessions."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or Path(os.getenv("A2ALAB_STATE_DIR", ".a2alab")) / "agents_api.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    owner TEXT NOT NULL, scenario TEXT NOT NULL, conversation TEXT NOT NULL,
                    agent_id TEXT NOT NULL, config_hash TEXT NOT NULL, session_id TEXT,
                    idempotency_key TEXT NOT NULL, input_state TEXT NOT NULL,
                    trace_id TEXT, updated_at REAL NOT NULL, input_hash TEXT,
                    lease_owner TEXT, lease_until REAL, last_turn_id TEXT,
                    PRIMARY KEY (owner, scenario, conversation)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS sessions_native ON sessions(session_id);
                CREATE TABLE IF NOT EXISTS tool_results (
                    session_id TEXT NOT NULL, turn_id TEXT NOT NULL, call_id TEXT NOT NULL,
                    result_json TEXT NOT NULL, idempotency_key TEXT NOT NULL,
                    PRIMARY KEY (session_id, turn_id, call_id)
                );
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(sessions)")}
            if "input_hash" not in columns:
                db.execute("ALTER TABLE sessions ADD COLUMN input_hash TEXT")
            if "lease_owner" not in columns:
                db.execute("ALTER TABLE sessions ADD COLUMN lease_owner TEXT")
            if "lease_until" not in columns:
                db.execute("ALTER TABLE sessions ADD COLUMN lease_until REAL")
            if "last_turn_id" not in columns:
                db.execute("ALTER TABLE sessions ADD COLUMN last_turn_id TEXT")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def reserve(
        self,
        owner: str,
        scenario: str,
        conversation: str,
        agent_id: str,
        config_hash: str,
        trace_id: str | None = None,
        input_text: str | None = None,
    ) -> dict[str, Any]:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM sessions WHERE owner=? AND scenario=? AND conversation=?",
                (owner, scenario, conversation),
            ).fetchone()
            if row:
                if row["agent_id"] != agent_id or row["config_hash"] != config_hash:
                    raise ValueError("saved agent configuration changed; start a new conversation")
                return dict(row)
            key = str(uuid.uuid4())
            db.execute(
                "INSERT INTO sessions (owner,scenario,conversation,agent_id,config_hash,session_id,"
                "idempotency_key,input_state,trace_id,updated_at,input_hash) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    owner,
                    scenario,
                    conversation,
                    agent_id,
                    config_hash,
                    None,
                    key,
                    "reserved",
                    trace_id,
                    time.time(),
                    hashlib.sha256(input_text.encode()).hexdigest() if input_text else None,
                ),
            )
            return dict(
                db.execute(
                    "SELECT * FROM sessions WHERE owner=? AND scenario=? AND conversation=?",
                    (owner, scenario, conversation),
                ).fetchone()
            )

    def claim(self, owner: str, scenario: str, conversation: str, seconds: float) -> str:
        lease = str(uuid.uuid4())
        now = time.time()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE sessions SET lease_owner=?, lease_until=? "
                "WHERE owner=? AND scenario=? AND conversation=? "
                "AND (lease_until IS NULL OR lease_until < ?)",
                (lease, now + seconds + 5, owner, scenario, conversation, now),
            )
        if cursor.rowcount != 1:
            raise RemoteAgentError("managed session is already leased by another dispatcher")
        return lease

    def release(self, owner: str, scenario: str, conversation: str, lease: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE sessions SET lease_owner=NULL, lease_until=NULL "
                "WHERE owner=? AND scenario=? AND conversation=? AND lease_owner=?",
                (owner, scenario, conversation, lease),
            )

    def bind_session(self, owner: str, scenario: str, conversation: str, session_id: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE sessions SET session_id=?, input_state='sent', updated_at=? "
                "WHERE owner=? AND scenario=? AND conversation=?",
                (session_id, time.time(), owner, scenario, conversation),
            )

    def authorize(self, owner: str, scenario: str, conversation: str, session_id: str) -> None:
        with self._connect() as db:
            row = db.execute(
                "SELECT session_id FROM sessions WHERE owner=? AND scenario=? AND conversation=?",
                (owner, scenario, conversation),
            ).fetchone()
        if not row or row["session_id"] != session_id:
            raise ValueError("session ownership mismatch")

    def new_input(self, owner: str, scenario: str, conversation: str, message: str) -> str:
        key = str(uuid.uuid4())
        with self._connect() as db:
            db.execute(
                "UPDATE sessions SET idempotency_key=?, input_state='reserved', "
                "input_hash=?, updated_at=? "
                "WHERE owner=? AND scenario=? AND conversation=?",
                (
                    key,
                    hashlib.sha256(message.encode()).hexdigest(),
                    time.time(),
                    owner,
                    scenario,
                    conversation,
                ),
            )
        return key

    def mark_sent(self, owner: str, scenario: str, conversation: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE sessions SET input_state='sent', updated_at=? "
                "WHERE owner=? AND scenario=? AND conversation=?",
                (time.time(), owner, scenario, conversation),
            )

    def mark_completed(self, owner: str, scenario: str, conversation: str, turn_id: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE sessions SET last_turn_id=?, updated_at=? "
                "WHERE owner=? AND scenario=? AND conversation=?",
                (turn_id, time.time(), owner, scenario, conversation),
            )

    def tool_result(self, session_id: str, turn_id: str, call_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT result_json, idempotency_key FROM tool_results "
                "WHERE session_id=? AND turn_id=? AND call_id=?",
                (session_id, turn_id, call_id),
            ).fetchone()
        return (
            {"result": json.loads(row["result_json"]), "key": row["idempotency_key"]}
            if row
            else None
        )

    def save_tool_result(self, session_id: str, turn_id: str, call_id: str, result: dict) -> str:
        key = str(uuid.uuid4())
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO tool_results VALUES (?,?,?,?,?)",
                (session_id, turn_id, call_id, json.dumps(result), key),
            )
        return self.tool_result(session_id, turn_id, call_id)["key"]


class PgSessionLedger:
    """Hosted ledger in existing lab_state, shared by console and bridge tasks."""

    def __init__(self, client: Any = None):
        if client is None:
            from observability.pg import PgClient

            client = PgClient(
                cluster_arn=os.environ["A2ALAB_PG_CLUSTER_ARN"],
                secret_arn=os.environ["A2ALAB_PG_WRITER_SECRET_ARN"],
            )
        self.client = client

    @staticmethod
    def _key(*parts: str) -> str:
        digest = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
        return f"openai-agents-api:{digest}"

    def _read(self, key: str) -> dict | None:
        rows = self.client.execute(
            "SELECT payload::text AS payload FROM lab.lab_state WHERE key=:key", {"key": key}
        )
        if not rows:
            return None
        value = rows[0]["payload"]
        return json.loads(value) if isinstance(value, str) else value

    def _write(self, key: str, payload: dict) -> None:
        self.client.execute(
            "INSERT INTO lab.lab_state (key,payload,updated_at) "
            "VALUES (:key,CAST(:payload AS jsonb),now()) ON CONFLICT (key) "
            "DO UPDATE SET payload=EXCLUDED.payload,updated_at=now()",
            {"key": key, "payload": json.dumps(payload)},
        )

    def reserve(
        self,
        owner: str,
        scenario: str,
        conversation: str,
        agent_id: str,
        config_hash: str,
        trace_id: str | None = None,
        input_text: str | None = None,
    ) -> dict:
        key = self._key(owner, scenario, conversation)
        row = {
            "owner": owner,
            "scenario": scenario,
            "conversation": conversation,
            "agent_id": agent_id,
            "config_hash": config_hash,
            "session_id": None,
            "idempotency_key": str(uuid.uuid4()),
            "input_state": "reserved",
            "trace_id": trace_id,
            "input_hash": hashlib.sha256(input_text.encode()).hexdigest() if input_text else None,
        }
        self.client.execute(
            "INSERT INTO lab.lab_state (key,payload,updated_at) "
            "VALUES (:key,CAST(:payload AS jsonb),now()) ON CONFLICT (key) DO NOTHING",
            {"key": key, "payload": json.dumps(row)},
        )
        saved = self._read(key)
        if saved["agent_id"] != agent_id or saved["config_hash"] != config_hash:
            raise ValueError("saved agent configuration changed; start a new conversation")
        return saved

    def claim(self, owner: str, scenario: str, conversation: str, seconds: float) -> str:
        key = self._key(owner, scenario, conversation)
        lease = str(uuid.uuid4())
        now = time.time()
        row = self._read(key)
        row.update(lease_owner=lease, lease_until=now + seconds + 5)
        rows = self.client.execute(
            "UPDATE lab.lab_state SET payload=CAST(:payload AS jsonb),updated_at=now() "
            "WHERE key=:key AND COALESCE((payload->>'lease_until')::double precision,0)<:now "
            "RETURNING key",
            {"key": key, "payload": json.dumps(row), "now": now},
        )
        if not rows:
            raise RemoteAgentError("managed session is already leased by another dispatcher")
        return lease

    def release(self, owner: str, scenario: str, conversation: str, lease: str) -> None:
        key = self._key(owner, scenario, conversation)
        row = self._read(key)
        if not row:
            return
        row.update(lease_owner=None, lease_until=None)
        self.client.execute(
            "UPDATE lab.lab_state SET payload=CAST(:payload AS jsonb),updated_at=now() "
            "WHERE key=:key AND payload->>'lease_owner'=:lease",
            {"key": key, "payload": json.dumps(row), "lease": lease},
        )

    def bind_session(self, owner: str, scenario: str, conversation: str, session_id: str) -> None:
        key = self._key(owner, scenario, conversation)
        row = self._read(key)
        row.update(session_id=session_id, input_state="sent")
        self._write(key, row)

    def authorize(self, owner: str, scenario: str, conversation: str, session_id: str) -> None:
        row = self._read(self._key(owner, scenario, conversation))
        if not row or row.get("session_id") != session_id:
            raise ValueError("session ownership mismatch")

    def new_input(self, owner: str, scenario: str, conversation: str, message: str) -> str:
        key = self._key(owner, scenario, conversation)
        row = self._read(key)
        row.update(
            idempotency_key=str(uuid.uuid4()),
            input_state="reserved",
            input_hash=hashlib.sha256(message.encode()).hexdigest(),
        )
        self._write(key, row)
        return row["idempotency_key"]

    def mark_sent(self, owner: str, scenario: str, conversation: str) -> None:
        key = self._key(owner, scenario, conversation)
        row = self._read(key)
        row["input_state"] = "sent"
        self._write(key, row)

    def mark_completed(self, owner: str, scenario: str, conversation: str, turn_id: str) -> None:
        key = self._key(owner, scenario, conversation)
        row = self._read(key)
        row["last_turn_id"] = turn_id
        self._write(key, row)

    def tool_result(self, session_id: str, turn_id: str, call_id: str) -> dict | None:
        return self._read(self._key("tool", session_id, turn_id, call_id))

    def save_tool_result(self, session_id: str, turn_id: str, call_id: str, result: dict) -> str:
        key = self._key("tool", session_id, turn_id, call_id)
        payload = {"result": result, "key": str(uuid.uuid4())}
        self.client.execute(
            "INSERT INTO lab.lab_state (key,payload,updated_at) "
            "VALUES (:key,CAST(:payload AS jsonb),now()) ON CONFLICT (key) DO NOTHING",
            {"key": key, "payload": json.dumps(payload)},
        )
        return self._read(key)["key"]


class AgentsApiClient(RemoteAgentClient):
    protocol = "openai-agents-api"

    def __init__(
        self,
        *,
        agent_id: str,
        config_hash: str,
        timeout: float = 75,
        ledger: SessionLedger | PgSessionLedger | None = None,
        sdk: Any = None,
        target_name: str = "openai-agents-api",
        auth: dict | None = None,
    ):
        self.agent_id = agent_id
        self.config_hash = config_hash
        self.timeout = timeout
        self.target_name = target_name
        self.ledger = ledger or (
            PgSessionLedger() if os.getenv("A2ALAB_MODE") == "hosted" else SessionLedger()
        )
        self._sdk = sdk
        self._locks: dict[tuple[str, str, str], asyncio.Lock] = {}

    @classmethod
    def from_target(cls, target: Any) -> "AgentsApiClient":
        return cls(
            agent_id=target.auth.get("agent_id") or os.getenv("OPENAI_AGENTS_API_AGENT_ID", ""),
            config_hash=target.auth.get("config_hash")
            or os.getenv("OPENAI_AGENTS_API_CONFIG_HASH", ""),
            timeout=float(target.options.get("timeout", 75)),
            target_name=target.name,
        )

    def _client(self):
        if self._sdk is None:
            from openai import AsyncOpenAI, DefaultAsyncHttpxClient

            self._sdk = AsyncOpenAI(
                api_key=os.environ["OPENAI_AGENTS_API_KEY"],
                max_retries=0,
                http_client=DefaultAsyncHttpxClient(event_hooks=_wire_hooks(self.target_name)),
            )
        return self._sdk

    async def ask(self, req: AgentRequest) -> AgentResponse:
        if not self.agent_id or not self.config_hash:
            raise RemoteAgentError("Agents API saved agent ID/config hash is not configured")
        meta = req.metadata or {}
        user = meta.get("user_context") or {}
        owner = str(user.get("sub") or meta.get("owner") or "lab-service")
        scenario = str(meta.get("scenario") or self.target_name)
        req.trace_id = req.trace_id or new_trace_id()
        conversation = req.session_id or req.trace_id or str(uuid.uuid4())
        key = (owner, scenario, conversation)
        lock = self._locks.setdefault(key, asyncio.Lock())
        if lock.locked():
            raise RemoteAgentError("managed session already has an active turn")
        async with lock:
            row = self.ledger.reserve(
                *key, self.agent_id, self.config_hash, req.trace_id, req.message
            )
            lease = self.ledger.claim(*key, self.timeout)
            try:
                # The console→OpenAI exchanges are recorded at the wire by the
                # httpx hooks (_wire_hooks); this binds them to the run's trace.
                token = _WIRE.set(
                    {
                        "trace_id": req.trace_id,
                        "polls": 0,
                        # The bridge forwards with a delegation rider (depth
                        # >= 1, the reverse D123 flow's bridge → openai-platform
                        # leg); a console run is the origin caller.
                        "source": "bridge" if delegation.depth_of(req) else "remote-caller",
                    }
                )
                try:
                    return await self._ask_locked(req, key, row)
                finally:
                    _WIRE.reset(token)
            finally:
                self.ledger.release(*key, lease)

    async def _ask_locked(
        self, req: AgentRequest, key: tuple[str, str, str], row: dict[str, Any]
    ) -> AgentResponse:
        deadline = time.monotonic() + self.timeout

        def remaining() -> float:
            left = deadline - time.monotonic()
            if left <= 0:
                raise RemoteAgentError("managed turn exceeded target deadline")
            return left

        owner, scenario, conversation = key
        sessions = self._client().beta.agents.sessions
        sid = row["session_id"]
        previous_turn_id = row.get("last_turn_id")
        if sid:
            self.ledger.authorize(*key, sid)
            current = _dict(await sessions.retrieve(sid, timeout=remaining()))
            if not previous_turn_id:
                previous_turns = [
                    t
                    async for t in sessions.turns.list(
                        sid, limit=1, order="desc", timeout=remaining()
                    )
                ]
                previous_turn_id = _dict(previous_turns[0]).get("id") if previous_turns else None
            recovering = row["input_state"] == "reserved"
            if recovering and row["input_hash"] != hashlib.sha256(req.message.encode()).hexdigest():
                raise RemoteAgentError(
                    "previous input outcome is unresolved for a different message"
                )
            if current.get("status") != "idle" and not recovering:
                raise RemoteAgentError(
                    "managed session is not idle; input would steer an active turn"
                )
            if current.get("status") == "idle":
                idem = (
                    row["idempotency_key"]
                    if recovering
                    else self.ledger.new_input(*key, req.message)
                )
                try:
                    await sessions.events.create(
                        sid,
                        events=[
                            {
                                "type": "agent.session.input.message",
                                "input": [
                                    {
                                        "role": "user",
                                        "content": [{"type": "input_text", "text": req.message}],
                                    }
                                ],
                            }
                        ],
                        idempotency_key=idem,
                        timeout=remaining(),
                    )
                except asyncio.CancelledError:
                    await self._cancel(sid, req.trace_id)
                    raise
                self.ledger.mark_sent(*key)
        else:
            # Create accepts an extra header, while input.message uses the typed
            # idempotency_key argument. The key was committed before either send.
            created = await sessions.create(
                agent_id=self.agent_id,
                environment={"type": "none"},
                input=req.message,
                metadata={
                    "lab_conversation": conversation[:512],
                    "lab_scenario": scenario[:512],
                    "lab_trace": (req.trace_id or "")[:512],
                    "lab_owner_hash": hashlib.sha256(owner.encode()).hexdigest(),
                    "lab_agent_config_hash": self.config_hash,
                },
                extra_headers={"Idempotency-Key": row["idempotency_key"]},
                timeout=remaining(),
            )
            sid = _dict(created).get("id")
            if not sid:
                raise RemoteAgentError("Agents API create returned no session ID")
            self.ledger.bind_session(*key, sid)
        submitted_calls: dict[tuple[str, str], float] = {}
        try:
            while time.monotonic() < deadline:
                session = _dict(await sessions.retrieve(sid, timeout=remaining()))
                actions = session.get("required_actions") or []
                for action in actions:
                    action = _dict(action)
                    if action.get("type") != "function_call":
                        raise RemoteAgentError("unsupported managed required action")
                    turn_id, call_id = action.get("turn_id"), action.get("call_id")
                    if not turn_id or not call_id:
                        raise RemoteAgentError("managed required action lacks turn/call ID")
                    call_key = (turn_id, call_id)
                    last_sent = submitted_calls.get(call_key)
                    if (
                        last_sent is not None
                        and time.monotonic() - last_sent < TOOL_RESULT_RESEND_AFTER_S
                    ):
                        continue
                    if last_sent is None and len(submitted_calls) >= 4:
                        raise RemoteAgentError("managed tool-call limit exceeded")
                    saved = self.ledger.tool_result(sid, turn_id, call_id)
                    if saved is None:
                        # The function runs HERE, on the lab host — record it,
                        # so OpenAI handing the call over is not drawn untraced.
                        with Hop(
                            req.trace_id,
                            source="openai-platform",
                            target="agentforce-client",
                            protocol="internal",
                            transport_detail=f"function_call {action.get('name')} "
                            f"call_id={call_id} (executed by the lab)",
                            request_payload=action.get("arguments"),
                        ) as tool_hop:
                            result = await self._run_tool(req, action, deadline)
                            tool_hop.response_payload = result
                            if not result.get("success"):
                                tool_hop.event.status = "error"
                        idem = self.ledger.save_tool_result(sid, turn_id, call_id, result)
                    else:
                        result, idem = saved["result"], saved["key"]
                    await sessions.events.create(
                        sid,
                        events=[
                            {
                                "type": "agent.session.input.tool_result",
                                "turn_id": turn_id,
                                "call_id": call_id,
                                **result,
                            }
                        ],
                        idempotency_key=idem,
                        timeout=remaining(),
                    )
                    submitted_calls[call_key] = time.monotonic()
                if session.get("status") == "idle":
                    turns = [
                        t
                        async for t in sessions.turns.list(
                            sid, limit=10, order="desc", timeout=remaining()
                        )
                    ]
                    latest = _dict(turns[0]) if turns else {}
                    turn_id = latest.get("id")
                    if not turn_id or turn_id == previous_turn_id:
                        await asyncio.sleep(min(0.5, max(0, deadline - time.monotonic())))
                        continue
                    if latest.get("status") == "failed":
                        raise RemoteAgentError(f"managed turn failed: {latest.get('error')}")
                    if latest.get("status") == "cancelled":
                        raise RemoteAgentError("managed turn cancelled")
                    if latest.get("status") == "completed":
                        items = [
                            i
                            async for i in sessions.items.list(
                                sid, limit=50, order="desc", timeout=remaining()
                            )
                        ]
                        answer = _answer(items, turn_id=turn_id)
                        if not answer:
                            raise RemoteAgentError("managed turn completed without answer text")
                        self.ledger.mark_completed(*key, turn_id)
                        return AgentResponse(
                            text=answer,
                            session_id=conversation,
                            metadata={"agent_session_id": sid, "agent_id": self.agent_id},
                        )
                if session.get("status") in ("failed", "budget_reached"):
                    raise RemoteAgentError(f"managed session {session['status']}")
                await asyncio.sleep(min(0.5, max(0, deadline - time.monotonic())))
            raise RemoteAgentError("managed turn exceeded target deadline")
        except (asyncio.CancelledError, RemoteAgentError):
            await self._cancel(sid, req.trace_id)
            raise

    async def _cancel(self, sid: str, trace_id: str) -> None:
        sessions = self._client().beta.agents.sessions
        try:
            with Hop(
                trace_id,
                source="lab-client",
                target="openai-platform",
                protocol="openai-agents-api",
                transport_detail="cancel readback",
                request_payload={"session_id": sid},
            ) as hop:
                hop.platform_ref = sid
                await sessions.events.create(sid, events=[{"type": "agent.session.input.cancel"}])
                session = _dict(await sessions.retrieve(sid))
                turns = [t async for t in sessions.turns.list(sid, limit=1, order="desc")]
                turn_status = _dict(turns[0]).get("status") if turns else None
                confirmed = session.get("status") == "cancelled" or turn_status == "cancelled"
                hop.response_payload = {
                    "session_status": session.get("status"),
                    "turn_status": turn_status,
                    "confirmed": confirmed,
                }
                if not confirmed:
                    hop.event.status = "pending"
        except Exception:  # noqa: BLE001 - retain original failure; ledger still holds ID
            pass

    async def _run_tool(self, req: AgentRequest, action: dict, deadline: float) -> dict:
        if action.get("name") != "ask_agentforce":
            return {"success": False, "error": "unknown managed function"}
        if not delegation.allowed(req):
            return {"success": False, "error": delegation.refusal("ask_agentforce")}
        args = action.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        question = args.get("question") if isinstance(args, dict) else None
        if not isinstance(question, str) or not question.strip():
            return {"success": False, "error": "ask_agentforce requires a question"}
        from platforms.agentforce.client import AgentforceClient

        client = AgentforceClient(
            my_domain=os.environ["SF_MY_DOMAIN"],
            client_id=os.environ["SF_CLIENT_ID_OPENAI"],
            client_secret=os.environ["SF_CLIENT_SECRET_OPENAI"],
            agent_id=os.environ["SF_OPENAI_AGENTS_API_AGENT_ID"],
        )
        ctx, token = delegation.user_of(req)
        message, metadata = delegation.delegate(
            question,
            caller="openai-agents-api-agent",
            platform="openai",
            inbound_depth=delegation.depth_of(req),
            trace_id=req.trace_id,
            user_context=ctx,
            user_token=token,
        )
        try:
            response = await asyncio.wait_for(
                client.ask(AgentRequest(message, trace_id=req.trace_id, metadata=metadata)),
                timeout=max(0.1, min(35, deadline - time.monotonic() - 3)),
            )
        except Exception as exc:  # noqa: BLE001 - error is returned to managed agent
            return {"success": False, "error": f"Agentforce lookup failed: {type(exc).__name__}"}
        finally:
            await client.aclose()
        output = response.text.encode("utf-8")
        if len(output) > MAX_TOOL_OUTPUT_BYTES:
            output = output[: MAX_TOOL_OUTPUT_BYTES - 100]
            output = output.decode("utf-8", errors="ignore").encode("utf-8")
            return {"success": True, "output": output.decode() + "\n[truncated by lab]"}
        return {"success": True, "output": response.text}

    async def aclose(self) -> None:
        if self._sdk is not None and hasattr(self._sdk, "close"):
            await self._sdk.close()


def _answer(items: list[Any], *, turn_id: str | None = None) -> str:
    for value in items:
        item = _dict(value)
        if item.get("type") != "message" or item.get("role") not in ("assistant", None):
            continue
        if turn_id is not None and item.get("turn_id") != turn_id:
            continue
        if item.get("phase") not in (None, "final_answer"):
            continue
        content = item.get("content") or []
        if isinstance(content, str):
            return content
        parts = [
            p.get("text", "")
            for p in content
            if isinstance(p, dict) and p.get("type") in ("output_text", "text")
        ]
        if any(parts):
            return "\n".join(parts)
    return ""

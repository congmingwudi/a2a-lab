"""Round-1 probe (openai-agents-api-pair, R1-1): a required action that stays pending for
~3 s after its result is submitted must not count as new tool calls. Run from repo root:
A2ALAB_TRACE_DIR=$(mktemp -d) uv run python build-notes/claude/probes/openai_agents_api_pending_action.py
Prints OK when fixed; FAIL "tool-call limit exceeded" reproduces the defect."""
import asyncio, sys
sys.path.insert(0, "src")
from platforms.openai.agents_api_client import AgentsApiClient, SessionLedger
from interop.models import AgentRequest

class Page:
    def __init__(s, items): s.items = items
    def __aiter__(s):
        async def g():
            for i in s.items: yield i
        return g()

class Sessions:
    def __init__(s):
        s.polls = 0; s.submits = 0; s.cancelled = False
        s.events = s; s.turns = s; s.items = s
    async def create(s, *a, **k):
        if "agent_id" in k: return {"id": "sess_1"}
        evs = k.get("events") or []
        if evs and evs[0]["type"] == "agent.session.input.tool_result": s.submits += 1
        if evs and evs[0]["type"] == "agent.session.input.cancel": s.cancelled = True
        return {}
    async def retrieve(s, sid, **k):
        s.polls += 1
        # provider takes ~3 s (6 polls) to clear the pending action after the result lands
        if s.polls <= 6:
            return {"id": sid, "status": "running", "required_actions": [
                {"type": "function_call", "name": "ask_agentforce", "turn_id": "t1", "call_id": "c1",
                 "arguments": "{\"question\":\"q\"}"}]}
        return {"id": sid, "status": "idle", "required_actions": []}
    def list(s, sid, **k):
        return Page([{"id": "t1", "status": "completed"}] if k.get("limit") == 10 else
                    [{"type": "message", "role": "assistant", "turn_id": "t1", "content": "ok"}])

async def main(tmp):
    c = AgentsApiClient(agent_id="a", config_hash="h", timeout=20, ledger=SessionLedger(tmp + "/l.db"), sdk=type("S", (), {})())
    sess = Sessions(); c._sdk.beta = type("B", (), {"agents": type("A", (), {"sessions": sess})()})()
    async def tool(self, req, action, deadline): return {"success": True, "output": "crm"}
    AgentsApiClient._run_tool = tool
    try:
        r = await c.ask(AgentRequest("q", trace_id="tr"))
        print("OK", r.text, "submits", sess.submits)
    except Exception as e:
        print("FAIL", type(e).__name__, e, "| polls", sess.polls, "submits", sess.submits, "cancelled", sess.cancelled)

import tempfile; asyncio.run(main(tempfile.mkdtemp()))

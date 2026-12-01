**Verdict: REQUEST CHANGES**

# openai-agents-api-pair — Claude critique (round 0)

Reviewed: `build-notes/codex/openai-agents-api-pair-plan.md` and the
`sdk-vs-managed-agent-ownership` insight (`config/insights.yaml`) at `07f6cf4`.
Reviewed 2026-12-01 against the source on `main` and the OpenAI Agents API guides
(quickstart, configuration, sessions, functions, tracing), which I re-fetched for
this review.

Baseline evidence: `uv run pytest -q`: **964 passed, 3 skipped, 6 deselected**
(118.9s). No failures to carry forward.

The plan's direction is sound. It keeps the SDK targets intact, adds a dedicated
twin (D25), routes through the D27 guard, keeps a separate source key, treats
trace export as a snapshot, and says usage may be missing rather than zero. Most
of its "verified starting point" checks out against the source. Two things block
settlement. First, the dependency the whole batch rests on is not installable
next to the current lock (F1). Second, the storage design adds two tables the lab
already has a pattern for avoiding (F5). Everything else is a correction or
tightening the implementer needs before batch 1.

## Blocking

### F1. The locked SDK has no `beta.agents`, and upgrading it moves the existing OpenAI backend

- `uv.lock:2312-2313` pins `openai` **2.46.0**. Only two packages pull it in:
  - `openai-agents 0.18.3` (`pyproject.toml:22`, `openai-agents>=0.18.3,<1`),
    which requires `openai<3,>=2.45.0`.
  - `azure-ai-projects 2.3.0`, which requires `openai>=2.8.0`.
- `openai.OpenAI().beta` has no `agents` attribute in 2.46.0 (checked in the
  project venv and again in an isolated install).
- In an isolated `openai==3.61.0` (current PyPI) it does. It exposes
  `beta.agents.{create,retrieve,update,list,delete,sessions,environments,vaults,automations}`
  and `beta.agents.sessions.{events,items,turns,traces,subagents,artifacts,stream,…}`.
- The current `openai-agents` is 0.26.2 and requires `openai>=3.0.0,<4`.

So "verify the installed SDK exposes the necessary namespace and pin a tested
version" (plan §API facts) is not a verification step. It is a decision with
three options:

1. **Bump `openai-agents` to a 3.x-compatible release.** This changes the
   `agents-sdk` backend's runtime (`src/platforms/openai/agents_backend.py:279-301`).
   That backend is Codex's deliverable under D24, and it ships in the faces
   image and the `openai-agentcore` container. A minor-version jump in a
   pre-1.0 framework needs its own regression run of both existing OpenAI
   experiments, and redeploys of both hosts.
2. **Call REST directly with `httpx` and send `OpenAI-Beta: agents=v1` by hand.**
   `openai_source.py:30-37` already does this for Responses. This leaves the SDK
   pair untouched, but the lab then owns the request shapes for a beta API.
3. **Split the extras**, e.g. a new `openai-agents-api` extra. One environment
   cannot hold both `openai<3` and `openai>=3`, so this only works if the two
   paths never share an image. They do (console and bridge).

The plan has to pick one, and say who owns any change to the existing backend
(D24). I recommend option 2 for batch 1–2: no regression surface on the
shipped pair, and the beta is small. Revisit option 1 as a separate item once
`openai-agents` 3.x-compatible is settled. Also confirm `azure-ai-projects`
(Foundry) still works with `openai>=3` if option 1 is chosen.

### F5. Spans fit the existing `obs_events` shape. Justify `obs_spans` and `obs_correlations`, or drop them

- The lab already harvests OTLP JSON without a span table.
  `src/observability/salesforce_otel_source.py:136-160` (`parse_spans`) flattens
  `resourceSpans` and keeps `span_id`, `parent_span_id`, timing, status and the
  raw span. Lines 306-320 upsert them as `obs_events` rows keyed by
  `(platform, event_id)`.
- The PK already gives the idempotent replay the plan asks for (`store.py:39-50`).
- `obs_sessions.lab_session_id` (`store.py:30`) is the existing explicit join.
- Every new table costs four things: twin DDL in `store.py` and `pg.py` (D49
  parity), an owner-run `pg_migrate.py` (D46), new readers in console/MCP, and
  new backfill paths.

Reuse `parse_spans` (extract it to a shared module) and `obs_events` with
`event_type="otel.*"`. Put session/turn/call IDs in the event's `raw_json` and
the session's `lab_session_id`. Add a table only if the plan names a query that
`obs_events` cannot answer.

## Corrections (verified against docs or source)

### F2. Cancellation, idempotency and non-stream polling are documented. Close the open questions

The sessions guide documents three things:

- **Turn cancel:** `POST /v1/agents/sessions/{id}/events` with
  `{"events":[{"type":"agent.session.input.cancel"}]}`.
- **Idempotency:** an `Idempotency-Key` header per logical message submission.
  Persist it with the message, reuse it on retry, and use a new key for each
  distinct submission.
- **Steering:** input sent during an active turn steers that turn.

The functions guide adds:

- Pending calls are read from `session.required_actions`, either from the
  `agent.session.requires_action` event or **by retrieving the session without
  streaming**.
- A result is submitted as `agent.session.input.tool_result` with
  `turn_id`/`call_id` and `success`/`output` (string) or `error`.
- Results must be under 4 MiB.
- A result can be resent with the same IDs while the call is still pending.

The quickstart warns that streams do not replay missed events.

Changes needed:

- §Deadlines currently says "disable unsafe automatic retries … unless
  documented idempotency is verified". Replace that with: use `Idempotency-Key`
  on every `input.message` and on session create (or show that create doesn't
  accept it).
- Replace "the documented turn-cancellation mechanism verified during
  implementation" with the event above, plus a session readback that shows
  `turn.cancelled`.
- Choose **retrieve-and-poll** over streaming for the bridge path. The bridge
  holds one Apex callout open either way, and polling survives a dropped
  connection without a replay gap.
- Add the 4 MiB cap to the Agentforce-result path and truncate with an
  explicit marker.
- The docs say nothing on how long a pending `required_action` survives. Add
  that to the first-probe list.

### F3. Sessions snapshot the saved agent at creation

The configuration guide says a session "copies the saved configuration when you
create it", and that "saved-agent updates apply only to new sessions". So:

- Acceptance item 1 ("saved agent retrieved by ID with expected configuration")
  does not prove what a *session* ran. Record the config hash on the session
  mapping at creation, and have the harvester store the session's own agent
  snapshot (`obs_sessions.raw_json`).
- Session reuse after `setup_openai_agents_api.py` updates the agent runs the
  old instructions. The setup script's drift check should flag live sessions
  created before the update, or the client should not reuse a session across a
  config hash change.

### F4. The registry dispatches by protocol, so name the new protocol and its mode-remap stance

- `src/interop/registry.py:125-135` picks the client class by `target.protocol`
  (`agentforce-api`, `agentcore-http`, `foundry-api`, …). The new target needs
  a protocol value (e.g. `openai-agents-api`) and a branch there. Please name
  it in the plan.
- It has no localhost/hosted twin, so it must be exempt from `modes.hosted`
  the way the `*-agentcore` targets are (D55/D68, `config/targets.yaml:613+`).
  Please say so.
- The 45 s the plan budgets against is the REST/MCP/A2A clients'
  `DEFAULT_TIMEOUT` (`src/interop/clients/rest.py:14`, `mcp.py:20`, `a2a.py:44`).
  It is not a bridge constant. The binding limit is the Agentforce action
  (~85–90 s measured, `plan/03-results.md`) → Apex 110 s chain in `CLAUDE.md`.
  The new client should take its timeout from target `options.timeout`
  (as `config/targets.yaml:221` does), not inherit 45 by accident.

### F6. Identity: name the ECA and the OpenAI key, and add both to the preflight

- **Forward direction.** The host-side `ask_agentforce` needs a Salesforce
  caller. `scripts/identity_preflight.py:73-77` registers `a2a_lab_openai` as
  "used_by: OpenAI AgentCore runtime — ask_agentforce". Either reuse it (and
  update `used_by`, the preflight, and the "who authenticates as what" insight
  and diagram, D37/F6) or provision a new ECA. "Reuse after checking"
  postpones a decision that changes three published artifacts.
- **OpenAI key.** The key needs `api.agents.read/write` + `api.responses.write`
  (+ `api.traces.read` for the harvester). Today `OPENAI_API_KEY` serves both
  the SDK backend and `openai_source.py:33`. Propose a distinct env var
  (e.g. `OPENAI_AGENTS_API_KEY`) in Secrets Manager (D39), so scope changes
  for the new pair can't break the shipped one. Its harvest key should be
  read-only.

### F7. Reverse twin: the existing bundle already violates the no-org-id rule

- The plan is right not to copy `default_agent_user`. Note why:
  `salesforce/force-app/main/default/aiAuthoringBundles/A2ALab_Research_Assistant_OpenAI/A2ALab_Research_Assistant_OpenAI.agent:9`
  carries a literal org-derived username. That is a pre-existing breach of
  the `CLAUDE.md` "no environment identifier" rule (same in the ADK, Foundry,
  Supply Orchestrator and Memory_Native_Flag bundles).
- The new bundle should use the `{{env:SF_…_RUNAS_USER}}` placeholder that
  `scripts/publish_agent.py:5-7,41` renders at publish time.
- The plan should also log the existing breach as a separate item, not fix it
  in this batch.
- Plan §Reverse step 1 also says "omit Case-creation actions". The
  reference bundle's `create_follow_up_case` (`:91-92`) and routing text
  (`:40-41,75`) all mention Case creation, so the copied instructions need
  editing too, not just the action list.

### F8. Pick the model on purpose. It is the comparison's confound

- The SDK pair runs gpt-5-mini (`src/console/app.py:355`). The configuration
  guide's examples use `gpt-6-astra`/`gpt-6-sol`, and it gives no supported-model
  list.
- If the managed agent runs a different model, the SDK-vs-managed comparison
  in the new insight measures model plus hosting together. The lab's own
  `runtime-constant-framework-variable` insight is about holding everything
  but one variable.
- Pin the SDK pair's model if the Agents API accepts it. Otherwise record the
  difference in Details and the insight as a second variable.

## Tightening (non-blocking, but the implementer needs them)

- **F9. Keep `HarvestResult.status` as it is.** Its values are
  `ok|blocked|error|not-built` (`src/observability/base.py:20`), and every
  source and the summary endpoint read it. Add an optional `coverage: dict`
  (history / usage / traces → `complete|pending|partial|forbidden|unknown`)
  and render that, instead of adding statuses every other consumer would have
  to learn.
- **F10. Registration points, by line.** Add the source in all of:
  - `src/observability/lambda_handlers.py:40` (and check
    `default_sweep`, `:89-100`)
  - `scripts/obs_harvest.py:40` (`PLATFORM_SOURCES`)
  - `src/console/app.py:5079` (source map)
  - `src/console/app.py:1128` (`_PLATFORM_TAGS`)
  - `src/console/app.py:1601` (scenario → component map)
  - `src/obs_mcp/tools.py`

  Also decide whether `openai-agents-api` is its own coverage column in
  `/api/obs/summary` or a sub-row of `openai`. The plan says "backend choices"
  without saying which.
- **F11. Console copy to rescope**, by location:
  - `src/console/app.py:351-357` ("OpenAI's trace dashboard is write-only (no
    read API)")
  - `src/console/app.py:1027-1029` (generic traces URL)
  - `src/console/static/index.html:4064` ("there is no list-executions API")
  - `src/console/static/index.html:6876` (diagram node "stored responses, by id
    only") plus its draw.io twin under `docs/diagrams/` (D114).

  Each is true of the SDK/Responses path only.
- **F12. Deleted sessions.** `sessions.delete` exists (quickstart), and
  retention is undocumented. The harvester must treat 404 on a known session
  as `deleted` (keep the stored rows), not as an error or a reason to drop data.
- **F13. Deploy convention.** §Implementation says "load the required AWS skills
  before any AWS deployment". The repo convention is that every AWS deploy
  script sources `deploy/aws_preflight.sh` (`CLAUDE.md`). Cite that instead.
  The console/bridge rebuilds are full rebuilds, because `src/` and `config/`
  change, not `--skip-build`.
- **F14. Numbers.** The next free ADR is **D123** (last is D122) and the next
  workstream is **WS35**. The plan rightly reserves neither. They are listed
  here so settlement is mechanical.
- **F15. Pre-existing, out of scope:** the `chatgpt-to-agentforce` description
  says "AgentCore-hosted in the cloud variant" (`config/scenarios.yaml` ~line
  705). Since D55, hosted mode remaps `openai-rest` to the Fargate faces. The
  plan flags the AWS label; this sentence belongs to the same fix.

## Insight `sdk-vs-managed-agent-ownership`

- `status: hypothesis` is the right tier, and the evidence names the plan
  file as provenance.
- The refs resolve: D24, D26, D27, `plan/05-observability.md`, and the build-notes
  path is within the `/api/docs` whitelist.
- One nit: the committed `plan/08-insights.md` is not a pure export of the
  current `config/insights.yaml`. Rerunning `scripts/export_insights.py` at
  `07f6cf4` rewrites other entries (credential-locality and
  customer-continuity: +16/−8), so an earlier config edit was never
  re-exported. This is not caused by this batch, but whoever exports next will
  carry that diff. I reverted my local regen.

## What would flip this to PASS

1. A stated SDK decision (F1), with ownership of any change to the existing
   backend.
2. Storage reduced to `obs_events`/`obs_sessions`, or a named query that needs a
   new table (F5).
3. F2–F4 and F6–F8 folded into the plan text.

F9–F15 can ride as implementation notes.

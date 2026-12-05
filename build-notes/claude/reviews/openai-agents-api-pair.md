**Verdict: PASS**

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


## Round 1

Reviewed the WS35 build at `cb08cc5` plus its follow-ups on this branch (HEAD
`3eed8be`, which includes the D130 wire-trace hooks in the client). I checked it
against D123 items 1–8, the D124 amendment, and my round-0 findings F1–F15. I did
not start the console, deploy anything, touch credentials, or run live
experiments. Hosted and live claims below are taken from the implementer notes
and `plan/03-results.md`, not re-measured.

### Evidence rerun

- `uv run pytest -q`: **1250 passed, 5 skipped, 6 deselected** (50.6 s), exit 0.
- Focused tests: `tests/unit/test_openai_agents_api_client.py`,
  `test_openai_agents_source.py` and `test_flow_trace_declarations.py`
  give **210 passed**. Ruff is clean on both new modules.
- `scripts/export_insights.py` regenerated `plan/08-insights.md` with **no diff**,
  so the round-0 export-drift nit is closed. I restored the file anyway.
- New probe:
  `build-notes/claude/probes/openai_agents_api_pending_action.py`. It reproduces
  R1-1 and **currently prints FAIL**.
- Honesty checks, done by hand and limited to the claims this batch changed:
  - Insight `sdk-vs-managed-agent-ownership`. It moved from hypothesis to
    observed. That is allowed: D123 lets it move once both directions are
    measured, and both are (`plan/03-results.md` §WS35). It names the
    gpt-6-astra model difference as a second variable (D123 item 7). The
    harvest numbers (10 sessions / 140 events / 44 spans) match
    `plan/03-results.md`, `plan/02-matrix.md:156` and the console copy at
    `index.html:4109`.
  - `config/workstream_status.yaml` has WS35 `complete` (2026-12-01). That is
    consistent with the six ✅ lines in `plan/07-workstreams.md`.
  - `plan/09-deployment-map.md` has the forward and reverse edges and the 75 s
    budget.

### D123 / D124 conformance (verified in code)

| Ruling | State | Where |
|---|---|---|
| 1 SDK via `client.beta.agents`, no hand-rolled REST | ✅ | `agents_api_client.py:465-476` |
| 2 No new tables; spans → `obs_events` `otel.*` via shared `parse_spans` | ✅ | `openai_agents_source.py:13,161-178` |
| 3a Idempotency-Key persisted before send (create + input.message + tool_result) | ✅ | `:165,231,277,568,589,641` |
| 3b Cancel = `agent.session.input.cancel` + readback | ⚠ readback discarded, untested (R1-2) | `:684-690` |
| 3c Retrieve-and-poll, not stream | ✅ | `:598-678` |
| 3d 4 MiB cap + marker | ✅ code, untested (R1-2) | `:733-737` |
| 3e Config-hash pin, no reuse across change | ✅ tested | `:162-163,351-352` |
| 4 Own protocol, registry branch, `options.timeout`, not in `modes.hosted` | ✅ | `registry.py:137`, `targets.yaml:157-164` |
| 5 Dedicated runtime key + read-only harvest key; `a2a_lab_openai` `used_by` + insight | ✅ | `deploy_*:79`, `identity_preflight.py:77`, insights |
| 6 + D124 Twin: `{{env:…}}` run-as user, Case create/update | ✅ bundle; ⚠ D124 validation gaps (R1-3) | `.agent:9`, `A2ALabUpdateCase.cls` |
| 7 Model difference named | ✅ | `scenarios.yaml:721,785`, insight |
| 8 `status` unchanged + `coverage`; 404 → `deleted`, rows kept | ✅ tested | `base.py:25`, source tests |

F1 and F5, the round-0 blockers, are resolved as D123 ruled. The F7 org-literal
follow-up already exists as WS item 24 (D88).

### Blocking

**R1-1. A required action that is still pending is counted again on every poll,
so a slow provider trips the 4-call limit and the turn is cancelled.**
`_ask_locked` (`agents_api_client.py:599-643`) retrieves the session every 0.5 s.
On each pass it walks `required_actions`, increments `calls` and resubmits the
tool result, even when it has already submitted that `(turn_id, call_id)` and
the provider simply has not cleared it yet. The ledger replay stops the
*Agentforce* call from running twice, but not the counter.

My probe holds one action pending for about 3 s (6 polls) after its result is
submitted. The result: 4 resubmits, then `RemoteAgentError: managed tool-call
limit exceeded`, then `_cancel`. The live runs passed because OpenAI cleared
the action within a poll or two. A slower clearance on a cold reverse turn,
which already sits at 46.8 s of the ~85–90 s action budget, would turn a
correct answer into a cancelled turn.

Fix: count distinct `(turn_id, call_id)` and do not resubmit within the same
`ask` an ID you have already submitted, unless it is still pending after a
backoff. Resending with the same IDs is allowed (functions guide, F2) but it
should not happen every 500 ms. Add a regression test. The probe should
print `OK` once this is fixed.

### Requested (D123/D124 said "confirmed" or "validate"; nothing pins it)

**R1-2. Cancel and truncation have no tests, and the cancel readback is thrown
away.**
- D123 item 3 says cancellation is "confirmed by a session readback".
  `_cancel` (`:684-690`) does a `retrieve` but ignores the result, and it
  swallows every exception.
- The implementer table still lists "cancel readback" under *evidence still
  needed*. No cancel run appears in `plan/03-results.md`.

Please do three things:
1. Record the readback status in a trace event or a log, e.g.
   `turn.cancelled` vs. still running.
2. Add unit tests for the deadline → cancel path and for the >4 MiB truncation
   marker.
3. Either record one live cancel readback, or say plainly in WS35 /
   `plan/03-results.md` that cancel is not yet exercised live. Item 1 is
   currently ✅ while including "cancellation".

**R1-3. D124's validation consequence is only partly covered, and the new
`without sharing` path has no test.**
- D124 asks to validate create and update "including permission and
  ambiguous-target failures".
- `A2ALabUpdateCaseTest` covers NOT_FOUND, validation, duplicate and bulk.
  It has no test for a user without access. A `System.runAs` user lacking
  Case edit should get `QUERY_ERROR`/`NOT_FOUND`/`DML_ERROR`, not success.
- `AMBIGUOUS_CASE` is untested. If CaseNumber is unique, say so and drop the
  branch or note it as defensive.
- `CreatedCaseAccessSharer` (`A2ALabCreateFollowUpCase.cls`) is a
  `without sharing` escalation added to a production-org class. It has no test
  in `A2ALabCreateFollowUpCaseTest`, which this batch did not change. Its
  `Database.insert(shares, false)` also drops failures silently.

Please add:
1. A test that a queue-reassigned Case gets exactly one Manual Edit share,
   for the requester only, and only on the Cases just created.
2. Surfacing a failed share in the response, or at least a debug log.

The scoping itself looks right: only `createdIds` from the user-mode insert,
and only for `UserInfo.getUserId()`.

### Nits (non-blocking)

- `agents_api_client.py:467-469`: two separate `from openai import …` lines.
  Merge them.
- `A2ALabCreateFollowUpCase.cls` lost its trailing newline.
- D123 lists two prerequisite probes: how long a pending required action
  lives, and whether the dashboard deep links resolve. Neither is recorded.
  Record them under WS35, or carry them as an open line.
- `plan/02-matrix.md` mentions the Agents API pair only in the findings
  ledger, not in Path C's cell table. Add a row (`openai-agents-api` · native)
  so the matrix shows the cell that `targets.yaml` declares.
- `SessionLedger.reserve` is called twice per `ask` (`:492` and `:524`). It is
  harmless, but the second call exists only to re-read the row. Use a plain read.

### What flips this to PASS

1. R1-1 fixed, with a regression test (the probe prints OK).
2. R1-2: cancel and truncation tests; the readback is recorded; the live-cancel
   claim is made honest.
3. R1-3: an Apex test for the share path and one for the permission-failure
   case. The Apex test run requires operator approval, because it runs in the
   production org.

## Round 2

I reviewed Codex's response at `74b27c2` (code, tests and plan) and `4ef9b91` (the
scoped Apex deploy and test record), plus the response table in
`build-notes/codex/reviews/openai-agents-api-pair.md`. I checked them against
R1-1–R1-3, the round-1 nits, D123 and D124. I did not start the console, deploy,
touch credentials or run live experiments. Round 1's first line was
`REQUEST CHANGES`. It is now `PASS`, for the reasons below.

### Evidence rerun

- `uv run pytest -q` (proxy and `ANTHROPIC_BASE_URL` unset): **1254 passed,
  5 skipped, 6 deselected**. Codex reported the same numbers. Round 1 had 1250;
  the 4 new client tests account for the difference.
- My R1-1 probe, `build-notes/claude/probes/openai_agents_api_pending_action.py`,
  now prints **`OK ok submits 1`**. In round 1 it printed FAIL.
- `ruff check` on `src/platforms/openai/` and the client test: clean.
  `ruff format --check` is **not** clean on `agents_api_client.py` (3 hunks).
  See the nits.
- Apex: I read `/private/tmp/ws35-apex-tests.json` myself. Outcome `Passed`,
  10 ran, 10 passing, 0 failing, 0 skipped, across
  `A2ALabCreateFollowUpCaseTest` and `A2ALabUpdateCaseTest`. That includes
  `sharesOnlyNewlyCreatedQueueCaseWithRequester`,
  `reportsFailedShareForCreatedCase` and `rejectsUpdateByUserWithoutCaseAccess`.
  `plan/03-results.md` reports the same 10/10. It also says correctly that the
  deploy command reported 0 tests, so the separate `sf apex run test` result is
  the test evidence.
- Honesty checks, by hand, limited to the claims this response changed:
  - `config/workstream_status.yaml` has WS35 at `in-progress` (2026-12-04), no
    `completed` date. That matches the new ⏳ item 7 and the round-1 review note
    in `plan/07-workstreams.md`. `test_console.py` was updated to match; the test
    was not loosened.
  - `plan/02-matrix.md` Path C now has both cells. The forward cell is `native`,
    which matches `targets.yaml` `openai-agents-api` `status: native`. The
    reverse cell is `via-bridge`, which is honest because it goes Apex → bridge.
    The 23.9 s and 46.8 s figures match `plan/03-results.md` §WS35. The matrix
    inventory adds both ids and the count goes from 42 to 44. Both are pinned in
    `test_matrix_inventory.py`.
  - `plan/03-results.md` now says that no live cancel, pending-action lifetime
    or dashboard deep link was measured, and that the Python patch is local
    until a hosted smoke. Every live claim is backed or disclaimed.

### Findings

| Finding | Round 2 state | Evidence |
|---|---|---|
| R1-1 pending action recounted | ✅ **Fixed** | `agents_api_client.py:596-650`: `submitted_calls` is keyed by `(turn_id, call_id)`. The 4-call cap counts distinct IDs only. The same ID is resent only after `TOOL_RESULT_RESEND_AFTER_S` = 5 s, with the persisted idempotency key. `test_pending_action_is_counted_and_submitted_once_per_ask` covers 7 polls, 1 submission and 0 cancels. `test_distinct_tool_call_limit_still_cancels` shows the cap still holds. The probe prints OK. |
| R1-2 cancel and truncation untested; readback discarded | ✅ **Fixed** (live cancel honestly unmeasured) | `_cancel` (`:688-717`) now records a `cancel readback` Hop with session status, latest turn status and `confirmed`, and marks the Hop `pending` when the cancel is not confirmed. `test_deadline_cancels_and_records_readback` and `test_tool_result_is_capped_with_explicit_marker` pin both behaviours. Live cancel is disclaimed in `plan/03-results.md` and WS35 item 7. |
| R1-3 D124 permission and share coverage | ✅ **Fixed and org-tested** | Share failures now come back as `SHARE_ERROR` while `isSuccess` stays true. Exceptions are caught; failures are no longer silently dropped. Three new Apex tests cover a single manual Edit share for the requester on the supplied ID only, a failed share, and a Minimum Access user denied with the Case unchanged. All pass 10/10 in the lab org. |
| Nits (imports, newline, double reserve, Path C rows, open probes) | ✅ Closed | Imports merged. Trailing newline restored. `reserve` now runs once and its row is passed in. Path C rows added. Pending-action lifetime and deep links are recorded as unverified. |

### Remaining nits (non-blocking, none gate PASS)

1. **`ruff format` drift.** The response table says "Ruff … pass", but only
   `ruff check` passes. `ruff format --check src/platforms/openai/agents_api_client.py`
   would rewrite 3 hunks, all on lines this response added (`:491`, `:610`,
   `:706`). The pre-response file was formatted. Run `uv run ruff format` on that
   file before commit. 22 other files in the repo also drift, but that predates
   this batch.
2. **`AMBIGUOUS_CASE` (round-1 R1-3 sub-point) was not answered.** CaseNumber
   is an org-unique auto-number, so the branch in `A2ALabUpdateCase.cls:97` is
   defensive. Add a one-line comment saying so, or drop the branch.
3. **The `SHARE_ERROR` mapping in `execute()` is tested only through the
   `@TestVisible` helper.** No test checks that a created Case with a failed
   share returns `isSuccess=true`, `errorType='SHARE_ERROR'` and its
   `caseNumber`. Also check that the twin's instructions do not read a non-null
   `errorType` as "no Case was created". The new description says "failure or
   follow-up access warning". Keep the agent prompt consistent with it.
4. **The resend of the same ID is bounded only by the deadline, with no count
   limit.** At 5 s spacing and a 75 s budget that is at most ~15 resends. That
   is acceptable. If a later live probe shows provider idempotent replay never
   re-delivers, a count limit would be cheap.

### What still has to happen (operator stations, not review blockers)

- The Python response is **not deployed**. The hosted bridge and console still
  run the 2026-12-01 build. A full image rebuild and hosted smoke of both
  directions are needed before WS35 item 7 goes ✅ and WS35 returns to
  `complete`. This is the operator's `deployed` step.
- A live cancel readback and a pending-action lifetime measurement stay open, as
  recorded. Both are honest as written.

PASS. All three round-1 findings are fixed, my own evidence reruns green, and the
Apex run in the lab org covers the D124 permission and share cases.

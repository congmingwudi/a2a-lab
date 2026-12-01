# OpenAI Agents API ↔ Agentforce: experiment and observability proposal

Status: proposed, not implemented or deployed. Written 2026-12-01 after
`git pull --ff-only origin main` reported already up to date at `d2ec2f2`.
Batch: `openai-agents-api-pair`. Workflow: D79 and
`plan/16-joint-agent-workflow.md`; next station is Claude's critique, then
operator settlement with an ADR and numbered workstream items. This document
does not reserve a D/WS number or assert account access.

## Outcome and scope

Add two experiments alongside the existing OpenAI SDK pair:

| Proposed scenario ID | Console title | What the user proves |
|---|---|---|
| `openai-agents-api-to-agentforce` | OpenAI (Agents API) → Agentforce | An OpenAI-managed agent requests CRM assistance from a dedicated Agentforce twin and incorporates the answer. |
| `agentforce-to-openai-agents-api` | Agentforce → OpenAI (Agents API) | That Agentforce twin obtains CRM context, delegates external research to the saved OpenAI agent, and attributes both contributions. |

The same delivery includes session/turn/history harvesting, trace export,
usage accounting, and dashboard drill-down for the new backend. Successful
answers alone do not complete this work.

Keep existing SDK targets and agent IDs intact. First release uses the GA
Agentforce Agent API and the native OpenAI Agents API. MCP and A2A variants,
web search, CRM writes, memory experiments, scheduled agents, and subagent
orchestration are outside this pair's initial scope. Label model-generated
market context as synthetic demo research, as the current reverse experiment
does. A subsequent web-grounded variant can deliberately change that contract.

## Verified starting point

- `config/scenarios.yaml` defines `chatgpt-to-agentforce` with target
  `openai-rest`, and `agentforce-to-chatgpt` with target
  `agentforce-openai-rest`. The latter's twin pins bridge target `openai-rest`.
- `config/targets.yaml` maps `openai-rest` to `openai-rest-hosted` in hosted
  mode, pointing to the faces service. `openai-agentcore` is a separate target.
  The existing AWS label and some Details prose conflate these paths; verify
  the actual invoked deployment before making live hosting claims.
- `src/platforms/openai/core.py` selects only `stub` or `agents-sdk`;
  `agents_backend.py` builds a Python `Agent` and invokes `Runner.run`.
- `src/interop/registry.py` constructs outbound clients by protocol.
  `src/bridge/app.py` already supports a submit/poll dispatch option, but
  `src/orchestration/runner.py` expects the existing task contract. Native
  managed sessions are not automatically compatible with it.
- `src/observability/openai_source.py` retrieves stored Responses by captured
  ID. It treats cached records as immutable. That is not suitable for mutable
  Agents API sessions or delayed usage/trace availability.
- `src/console/app.py` currently presents OpenAI trace retrieval as unavailable
  and links the SDK component to a generic traces URL. Both statements must
  be scoped by API surface. `src/console/static/index.html` also contains an
  observability diagram saying OpenAI has stored responses by ID only.

These are source observations, not a readback of deployed services. No live
cloud or Salesforce configuration was queried for this proposal.

## API facts driving the design

OpenAI manages the agent harness and sessions; the application supplies tools
and chooses an execution environment. Use a saved agent rather than only an
inline session configuration so the lab has an actual reusable platform agent.
The documented flow is `client.beta.agents.create(...)`, then
`client.beta.agents.sessions.create(agent_id=..., ...)`. Choose
`environment={"type": "none"}` for this function-only experiment; a sandbox
is unnecessary. See [overview](https://developers.openai.com/api/docs/guides/agents-api/overview)
and [configuration](https://developers.openai.com/api/docs/guides/agents-api/configuration).

The documented application-key permissions are `api.agents.read`,
`api.agents.write`, and `api.responses.write`. Requests use
`OpenAI-Beta: agents=v1`; supported SDKs add it. Verify the installed SDK exposes
the necessary namespace and pin a tested version. Project access and supported
models remain implementation prerequisites, not assumptions. See
[quickstart](https://developers.openai.com/api/docs/guides/agents-api/quickstart).

Function work is application-executed: inspect current `required_actions`,
handle the named call, and submit `agent.session.input.tool_result` with its
`turn_id` and `call_id`. A historical function-call item is not authority to
execute a call again. See [functions](https://developers.openai.com/api/docs/guides/agents-api/tools/functions).

Turns are asynchronous; new input during an active turn steers it. Serialize
turns within a lab conversation rather than accidentally steering work with a
second user request. See [sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions).

## Architecture and experiment behavior

```mermaid
flowchart LR
  UI[Lab console] --> C[Lab Agents API client]
  C --> O[OpenAI saved agent and managed session]
  O -->|required function action| C
  C -->|GA Agent API| AF[Dedicated Agentforce twin]
  AF -->|research action| B[Existing lab bridge]
  B --> C
  O --> H[Agents API harvester]
  H --> S[Observability store]
  S --> D[Dashboard session and trace views]
```

The diagram shows both directions; D27 permits one delegation per request,
not a circular execution. The lab client lives in the existing console and
bridge application processes. OpenAI owns reasoning/session orchestration.
The client is an API adapter and function dispatcher, not an SDK agent runner.

### OpenAI → Agentforce

1. Console resolves new target `openai-agents-api`, starts or continues an
   owned session against the saved agent, and captures IDs immediately.
2. The managed agent requests `ask_agentforce`. Validate the tool name and
   schema, check deadline/delegation depth, and bind the destination twin in
   server configuration. Model arguments cannot select credentials or targets.
3. The lab executes the existing Agentforce client against proposed
   `SF_OPENAI_AGENTS_API_AGENT_ID`, using the existing delegation and identity
   propagation rules. Use a distinct caller identity label in trace records.
4. Submit the tool outcome and await this turn's terminal result. Show separate
   research and CRM attribution, or an explicit partial/error answer.

### Agentforce → OpenAI

1. Provision a dedicated twin, proposed developer name
   `A2ALab_Research_Assistant_OpenAI_API`, with a research action pinned to
   bridge target `openai-agents-api`. Render org-specific identifiers at deploy
   time. Do not copy the current bundle's literal agent-user value.
2. The twin gathers CRM context and delegates a bounded research question.
   Send only the context needed for the research; do not claim CRM data never
   leaves Salesforce when an answer or tool result contains CRM content.
3. Bridge dispatches through the same new client with delegated depth. Reject
   any attempted callback to Agentforce in code, even if the agent requests it.
4. Return external research within the action deadline and have Agentforce
   synthesize it with CRM context. Do not return a session ID as if it were a
   research answer.

Use the existing twin as a behavioral reference, but omit Case-creation actions
from this new read-only twin. Reuse the appropriate existing service identity
only after checking its permissions and allowed agent access. A separate twin
does not automatically imply a separate OAuth application.

### Deadlines, recovery, and ownership

Start with a native `RemoteAgentClient.ask()` implementation containing a
bounded session loop. Do not label it A2A or enable `bridge_dispatch=submit_poll`
until it explicitly implements that contract. Initial reverse-call budget:
at most 40 seconds inside the documented 45-second bridge budget, subject to
live timing verification; all nested operations share one absolute deadline.
Reserve time for returning a typed error and requesting remote cancellation.

On expiry or user cancellation, use the documented turn-cancellation mechanism
verified during implementation, then read back its outcome. Disconnecting an
HTTP stream is not proof of remote cancellation. Persist unresolved cleanup
and expose it; never silently start a replacement turn after an ambiguous
create/input response. Disable unsafe automatic retries on those operations
unless documented idempotency is verified.

Persist the mapping of authenticated lab owner, scenario, lab conversation,
OpenAI agent/session/turn, and lab trace ID. Reject foreign session handles;
avoid cross-scenario session reuse. Persist function results by session/turn/
call ID before acknowledgment so reconnects can resend an existing result.
Use a per-session lock or lease to prevent concurrent dispatchers. Bound total
tool calls as well as delegation depth. Authorize before retrieving history.

If cold and warm reverse runs cannot reliably meet the action budget, keep
that experiment marked blocked and present a separately reviewed asynchronous
delivery design. The existing bridge's polling loop still holds an Apex callout
open; it does not by itself remove Salesforce's deadline.

## Observability harvesting and storage

### Supported retrieval and prerequisites

The public trace export is
`GET /v1/agents/sessions/{session_id}/traces`, returning paginated OTLP JSON.
Organization trace export must be enabled; a project key needs
`api.traces.read` or `api.agents.read`. Discover sessions using the saved
`agent_id` filter, paginate sessions and each session's traces independently,
and retain separate cursors. Traces are produced after turns end; usage may
arrive later. Trace export is a snapshot, not automatic delivery. Agent spans
include child durations, so summing span durations overcounts elapsed time.
See [tracing](https://developers.openai.com/api/docs/guides/agents-api/tracing).

Retrieve session state, saved items, root turns, and any subagent turns through
the supported public API. Usage is best effort and nullable; root and subagent
work must be attributed separately. The documented dashboard entry is
`https://platform.openai.com/logs?api=agents`. See
[observability](https://developers.openai.com/api/docs/guides/agents-api/observability).

### Proposed harvester contract

Add `src/observability/openai_agents_source.py`, source key `openai-agents-api`.
Keep `openai` for SDK/Responses records. Present both as OpenAI backend choices
in the UI; never merge their native identifiers or imply identical coverage.
Register the new source consistently in CLI, console, and scheduled harvest
entry points. Include it in the normal platform sweep after configuration,
reporting unconfigured/blocked truthfully until then.

Recommended algorithm:

1. Read the configured lab agent allowlist and known emitted session IDs.
   Discover additional sessions filtered by those agents; do not sweep unrelated
   project work. Record project scope without exposing account identifiers.
2. Page through session metadata, items, root/subagent turns, and OTLP export.
   For interactive harvests, enforce an explicit page/time budget and save a
   continuation. A bounded scan reports partial scope, not an exhaustive total.
3. Upsert stable native keys; never append duplicates on replay. Save each page
   transactionally before advancing its cursor. Retry throttling/server failures
   with bounded backoff; preserve the actual auth/export-denied error.
4. Revisit active sessions and recently completed turns for late traces/usage.
   Maintain a configurable reconciliation window plus an explicit historical
   backfill command. A session already present in storage is not finished.
5. Record independent history, usage, and trace-export coverage. Successful
   history with denied traces is partial success with a visible reason. Empty
   export immediately after completion is pending, not proof of no activity.

Storage proposal, implemented in both `store.py` (SQLite) and `pg.py`:

| Record | Proposed storage and key | Purpose |
|---|---|---|
| Sessions | Existing `obs_sessions`, source + native session ID | Status, agent/config snapshot, nullable usage, lab-session link. |
| Items/turn snapshots | Existing `obs_events`, namespaced native item/turn IDs | History and latest turn outcome; explicit record kind. |
| Exported spans | New `obs_spans`, source + project scope + OTLP trace ID + span ID | Parent span, timing, status, attributes, sanitized raw OTLP; include session/turn links when known. |
| Explicit joins | New `obs_correlations`, owner/scenario + lab trace + session/turn/call IDs | Cross-platform navigation; never infer a definitive join from time proximity. |
| Progress/coverage | Extend harvest state or companion checkpoint table | Per-agent/session cursors, reconcile dates, completeness, errors, last successful fetch. |

Keep provider trace IDs distinct from lab trace IDs. Preserve parent/child
relationships and unknown attributes. Missing native join fields remain
unknown; do not manufacture a span-to-call match. Sanitize payloads before
durable storage and enforce existing raw-data access controls. Specify retention
and payload caps in configuration; mark omitted/truncated data explicitly.
Historical synthetic fixtures must remain identifiable as fixtures.

Use session usage as the session-summary source and turn usage for drill-down;
never add session, turn, and generation totals together. Preserve cached input
and reasoning breakdowns when supplied. Estimated model cost needs a dated
price basis and an estimate label; missing usage/pricing is unknown, not zero.
Keep incomplete costs out of claims about complete experiment cost. Session
spend limits are best effort, not hard caps; see
[session management](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

## Dashboard and Details

Console insight drafted at the operator's request: `sdk-vs-managed-agent-ownership`
in `config/insights.yaml`, with generated export in `plan/08-insights.md`.
It pairs the two vendors by operating model, separates tool execution from
harness hosting, and uses `hypothesis` because the new comparison has not run.
This is local editorial content, not a deployed experiment or settled build.
The implementation release must include the insight and its linked proposal
in the console image. The Claude SDK side of the comparison is documented in
[Claude's SDK overview](https://code.claude.com/docs/en/agent-sdk/overview) and
[Managed Agents overview](https://platform.claude.com/docs/en/managed-agents/overview).

Extend the existing Observability canvas rather than introducing an unrelated
page. Provide backend filtering for SDK/Responses versus Agents API, agent and
session selection, and session → turn → span drill-down. Show model, status,
elapsed time, tool outcome, tokens, and lab-hop links where records support them.
Display the span tree/timeline and sanitized raw-record inspector. Keep session
elapsed time separate from aggregate tool/model time.

Show last harvest, last successful trace export, scanned scope, pagination
continuation, and coverage per data type. Distinguish not run, waiting for
export, partially harvested, forbidden, failed, and unknown usage. Adapt
`HarvestResult` and both store summaries so these states reach the UI rather
than being flattened into `ok`.

Add D57 Details documenting the producer, application identity, endpoints,
tables/columns, retention, reconciliation, and limitations. Scope old
"no trace read API" claims to the existing SDK path. Update the observability
diagram and its draw.io twin, capability matrix, and analyst/MCP query surface
so generated analysis can see the new records without double counting.

Experiment Details must distinguish saved agent definition, OpenAI session
logs, and lab integration host. Link to verified platform destinations; show
copyable agent/session IDs when a specific deep link cannot be verified.
Do not promise the dashboard displays a saved definition merely because a
session log exists. Acceptance includes checking the saved agent by API and
its actual dashboard presentation in the correct project.

## Implementation batches: files, validation, deployment

| Batch | Files / changes | Required validation | Deployment |
|---|---|---|---|
| 1. Access and saved agent | New `scripts/setup_openai_agents_api.py`; declarative config under `config/`; `.env.example`; `pyproject.toml` and lockfile if needed | SDK namespace; saved-agent create/readback; drift/dry-run behavior; harmless managed session; export permission probe; supported model selection | Create saved agent only in implementation phase; IDs through environment. |
| 2. Client and lifecycle | New `src/platforms/openai/agents_api_client.py` and tool dispatcher; registry; persistent session/result mapping | Required-action replay, unknown tool, wrong owner, concurrent input, depth refusal, deadline, disconnect recovery, empty/failed/cancelled output | Existing console/bridge packages, full rebuild; no new agent runtime required. |
| 3. Salesforce pair and scenarios | New authoring bundle; publish-script mapping if required; `config/targets.yaml`, `scenarios.yaml`, `agents.yaml`; console twin/component mapping | Dedicated twin/action readback; each direction's correct target and attribution; no callback; existing SDK pair regression | Salesforce metadata validation/tests as applicable, publish new twin; rebuild affected console/bridge images. |
| 4. Harvester and schema | New source; `base.py`, `store.py`, `pg.py`, `lambda_handlers.py`; `scripts/obs_harvest.py`; console source registry; `src/obs_mcp/tools.py` and analyst queries | Multi-page/restart fixtures; repeated upserts; late data; nullable usage; denied export; OTLP hierarchy; SQLite/Postgres parity; scope/cursor isolation | Owner-run schema migration per D46, rebuilt harvest and MCP bundles, deployed readers/writers in compatible order. |
| 5. Dashboard and evidence | `src/console/app.py`, `static/index.html`; observability diagrams/twins; relevant unit/browser tests | Backend filters, trace drill-down, partial/error states, no double counts, link verification; live harvest twice after both experiment runs | Full console rebuild and hosted route smoke, screenshots; verify copied modules/config/docs and dependency extras. |
| 6. Documentation and cross-review | ADR; numbered items in `plan/07-workstreams.md`; `plan/02-matrix.md`, `03-results.md`, `05-observability.md`, `09-deployment-map.md`, runbooks; review artifacts | Claude critique first, operator settlement, independent cross-review, Jira sync dry run, documentation/diagram consistency | Mark live/completed only after deployed readback and acceptance evidence. |

All proposed new filenames are implementation choices to settle during critique.
Confirm existing deploy scripts and runtime packaging before changes; AWS MCP
documentation/skill tools were unavailable in this planning session. Load the
required AWS skills before any AWS deployment or credential operations. No
secret values are needed in the plan, fixtures, or retained evidence.

## Acceptance evidence and release gates

1. Saved OpenAI agent retrieved by ID with expected configuration; selected
   model is supported. Capture configuration hash, not secrets.
2. Forward experiment shows a real required action, the correct Agentforce
   twin response, submitted tool result, and completed OpenAI synthesis.
3. Reverse experiment shows Agentforce's CRM action, bridge target selection,
   managed research turn, and attributed synthesis within the measured budget.
4. Failure probes show no circular delegation, foreign-session access, unsafe
   re-execution, or fabricated success after timeout. Use fake clients for most
   faults; bounded live probes only where needed.
5. Both runs are discoverable by the new harvester. Export contains actual
   provider spans and joins to the appropriate lab records where IDs permit.
   The dashboard exposes the same evidence. Trace-export denial keeps this
   requirement explicitly incomplete rather than substituting response logs.
6. Second harvest is idempotent and can enrich late usage/spans. A multi-page
   fixture proves complete cursor traversal; a capped scan shows partial scope.
7. Existing OpenAI SDK experiments and Responses harvesting still work. Run
   focused unit/browser suites, full required pytest/ruff checks before release,
   hosted smokes, and record exact passes/skips/limits in build notes.

Rollback disables the two new scenarios/source and restores their prior app
revision; preserve captured evidence. Avoid destructive schema rollback or
deleting unrelated agents/sessions. The new twin and saved agent can be retired
by their recorded IDs after evidence retention is satisfied.

No implementation, provisioning, tests of application behavior, or deployment
has occurred in this planning task. Open questions for the first implementation
probe are project/model access, trace-export entitlement, observed latency,
verified dashboard deep links, and the exact supported cancellation semantics.

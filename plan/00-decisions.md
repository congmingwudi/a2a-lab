# Decision log (ADRs)

Running log — newest at the bottom. Each entry: date, decision, why, status.

## 2026-07-09 — D1: Salesforce environment = user's production org
Lab metadata is strictly namespaced `A2ALab*`; a dedicated least-privilege
integration run-as user holds the Agentforce permission set. Consequences:
Apex deploys require test runs with ≥75% coverage (the invocable ships with
`A2ALabInvokeRemoteAgentTest`), and Einstein requests draw on real licensing
(matrix runs stay small; sessions are reused). Fallback: free Agentforce DE org.

## 2026-07-09 — D2: Language = Python everywhere outside Salesforce
Apex/Flow inside the org; `uv`-managed Python 3.11 project for everything else.

## 2026-07-09 — D3: Phase 1 covers both Agentforce↔Claude directions
Path A (Agentforce→Claude) and Path B (Claude→Agentforce) both land before
the OpenAI pair (Path C).

## 2026-07-09 — D4: OpenAI runtime = Bedrock AgentCore Runtime
Framework-agnostic containers, one protocol mode per deployment (HTTP :8080,
MCP :8000, A2A :9000). Accepted cost: 3–4 deployments per agent.

## 2026-07-09 — D5: Local exposure = cloudflared named tunnel
Enterprise subdomain zone `lab.agenticthings.com`, NS-delegated from GoDaddy
(GoDaddy stays primary DNS for the apex). Ingress in deploy/tunnel/config.yml.

## 2026-07-09 — D6: Demo scenario = research assistant
Agentforce fields the end-user question and delegates open-ended research/
summarization; transcripts make each agent's contribution obvious.

## 2026-07-09 — D7: Wire visibility is a core requirement
Every hop records a TraceEvent with the raw wire payloads; the lab console
(:8200) shows per-hop protocol badges and side-by-side raw request/response
with SSE live tail.

## 2026-07-09 — D8: Bridge for Path A, shims for Path B
Agentforce's GA outbound is REST-only → thin FastAPI bridge keeps the
MCP/A2A comparison alive (cells recorded **via-bridge**). Agentforce has no
GA MCP/A2A inbound → thin proxy shims over the Agent API (cells recorded
**via-shim**). Native SF MCP actions stay **blocked-beta** until access lands.

## 2026-07-09 — D9 (revised): Claude hosting = Anthropic Managed Agents (beta) first
Originally the self-hosted Claude Agent SDK was primary and Managed Agents an
optional late variant. **Revised at user request**: Managed Agents (beta) is
now the *default* Claude backend (`CLAUDE_BACKEND=managed`) — it's a piece the
lab explicitly wants to exercise. The self-hosted SDK backend remains fully
supported (`CLAUDE_BACKEND=sdk`) as (a) the fallback, (b) the AgentCore
containerization path (M8 — Managed Agents can't be self-deployed), and
(c) the latency comparison cell: managed sessions provision a per-session
container, so first-turn latency vs. the warm SDK server is itself a lab
finding that matters for the Agentforce action-timeout budget (~60s, to be
measured). Both backends sit behind the same `AgentAdapter`; nothing else in
the stack knows which one is running.
Path B symmetry: under `managed`, `ask_agentforce` is a CMA **custom tool**
handled host-side by our orchestrator (Salesforce credentials never enter
the sandbox); under `sdk` it's an in-process SDK MCP tool.

## 2026-07-09 — D10: Salesforce build/deploy tooling = Salesforce MCP servers
**At user request**: the Agentforce agent and all supporting `A2ALab*`
metadata are built and deployed using Salesforce's official MCP servers
rather than hand-run `sf` CLI commands. `.mcp.json` at the repo root
registers the DX MCP server (`@salesforce/mcp`, toolsets orgs/metadata/data/
testing/users) so Claude Code drives org auth checks, `salesforce/` metadata
deploys, and Apex test runs through MCP tools. The raw `sf` CLI remains the
documented fallback in plan/04-runbooks.md. Agent build/publish still happens
in Agent Builder where no MCP/CLI surface exists yet.

## 2026-07-09 — D11: Streaming out of scope for v1
Apex callouts are buffered request/response. One A2A SSE demo ships as a
capability comparison only (M2 verify step).

## 2026-07-10 — D12: Agentforce demo grounding = instruction-embedded fictional dataset
The agent's three original topics all invoked
`EmployeeCopilot__AnswerQuestionsWithKnowledge`, but the org has no Knowledge
base (`knowledgeActionEnabled=false`), so every question died with a
"missing resource" apology — the Path B cells "worked" at the protocol layer
while the agent itself never answered. **Fix**: topics are now
instruction-only (no actions), and a new `Customer account status` topic
carries a small FICTIONAL book of accounts (Omega, Inc.; Acme Corp;
Northwind Traders) embedded in its instructions. Chosen over real CRM
records + a query flow because the lab teaches protocol interop, not CRM
setup: deterministic answers, zero org-data dependencies, no extra
permission surface in a production org, and the agent is instructed to
disclose the dataset is fictional demo data when asked. The console's
default prompt ("Tell me what you know about account Omega, Inc.") targets
this topic; scripts/matrix.py keeps its protocol-comparison utterance for
the all-cells sweep.

## 2026-07-10 — D12 (revised): Agentforce demo grounding = real CRM records + Apex action
**Revised at user request** ("this is easy enough to not fake"): the
instruction-embedded dataset is gone. The Customer account status topic now
calls a real agent action — GenAiFunction `A2ALab_Get_Account_Summary`
wrapping Apex invocable `A2ALabGetAccountSummary` (SOQL over Account + open
Opportunities + open Cases) — and answers only from what the action returns.
Demo records: Acme Corp and Northwind Traders were seeded; "Omega, Inc."
already existed in the demo org with its own opportunities/cases, which the
agent now reports faithfully. Deployment gotchas recorded for reuse:
(1) GenAiFunction bundles need the org's canonical shape — developerName /
localDeveloperName / isIncludeInProgressIndicator in the meta plus
`lightning__objectType` + `copilotAction:` annotations in input/output
schema.json (retrieve an existing function as the template); (2) topic
changes only take effect after redeploying the GenAiPlannerBundle with the
agent deactivated, then reactivating; (3) actions run as the bot user —
permission set `A2ALab_Agent_Actions` grants the Apex class + object read
(no View All: the Einstein Agent license forbids it), and the class is
`without sharing` because the bot user sits outside the role hierarchy and
would otherwise see zero child records.

## 2026-07-10 — D13: Trace persistence = pluggable TraceSink; DynamoDB for cloud
The JSONL-file trace store only works locally: on AWS the container
filesystem is ephemeral (traces lost on every redeploy) and per-service
(each container would write a private traces/ the console can't read).
`TraceRecorder` now fans events out to pluggable `TraceSink`s selected by
`A2ALAB_TRACE_SINK` (comma list): `jsonl` (default, unchanged local dev) and
`dynamodb` (`A2ALAB_TRACE_TABLE`, default a2alab-traces; PK trace_id, SK
ts#hop_seq, GSI day-index, TTL expires_at via A2ALAB_TRACE_TTL_DAYS=14;
payloads stored as JSON strings — DynamoDB rejects floats/empty strings and
Data 360 maps scalars cleanly). `jsonl,dynamodb` tees to both. Sink failures
are contained to a stderr warning — tracing must never break the hop it
observes. boto3 ships as the `aws` extra (`uv sync --extra aws`).
DynamoDB over CloudWatch/S3 because it matches the console's access patterns
(group-by-trace, list-recent, poll) AND the M10 reporting path below.
Still open (M8): a console read path from DynamoDB — the viewer currently
reads only the JSONL files.

## 2026-07-10 — M10 (later phase): Data 360 zero-copy → TableauNext reporting
The DynamoDB trace table is the integration point for Salesforce-side
analytics: connect Data 360 (in the lab org) to it with the zero-copy
AWS DynamoDB connector
(https://developer.salesforce.com/docs/data/data-cloud-int/guide/c360-a-awsdynamodb-connector.html)
so trace telemetry (hops, protocols, latencies, statuses) lands in Data 360
without ETL, then build TableauNext reports on cross-platform agent traffic.
Prereqs: M8 AWS deploy writing `A2ALAB_TRACE_SINK=dynamodb`; an IAM role for
the connector with read access to the table + day-index GSI. The flat scalar
item shape (D13) was chosen so connector field mapping is trivial.

## 2026-07-10 — D14: Agentforce agent re-implemented in Agent Script
**At user request**: the builder-made legacy agent (Bot + GenAiPlugin +
GenAiPlannerBundle metadata) is replaced by an **Agent Script** authoring
bundle — `salesforce/force-app/main/default/aiAuthoringBundles/
A2ALab_Research_Assistant_Script/` is now the source of truth for the agent.
Workflow: `sf agent generate authoring-bundle` (seeded from
specs/a2alabResearchAssistant.yaml) → edit the .agent script →
`sf agent validate authoring-bundle` → `sf agent publish authoring-bundle`
→ `sf agent activate`. Publishing creates a NEW agent
(A2ALab_Research_Assistant_Script, 0XxKB000000xdmP0AQ) — legacy agents can't
be converted in place; the old agent (0XxKB000000xdlb0AA) is deactivated and
`SF_AGENT_ID` now points at the script agent. Its superseded legacy metadata
still sits under force-app (bots/A2ALab_Research_Assistant, genAiPlugins/,
genAiPlannerBundles/, genAiFunctions/) — safe to delete from the repo.
Grammar notes (server-side compiler, iterate via validate): custom actions
are declared INSIDE a subagent under `actions:` as a mapping —
`name: {label, description, target: "apex://Class", inputs/outputs as
`param: type` with nested label/description/is_required}` — and exposed to
the LLM via `reasoning.actions: name: @actions.name`; `run @actions.x
with p=@variables.y` executes deterministically in before_reasoning hooks.
The script keeps the same grounding behavior (get_account_summary →
A2ALabGetAccountSummary Apex) and reuses the same agent user + permission
set (A2ALab_Agent_Actions). Verified live post-switch: direct Agent API and
the full Claude → Agentforce scenario both answer from CRM records.

## 2026-07-11 — D15: Experiments must enter through the real platform agent
**At user request**: every experiment's call path starts by invoking the
designated agent on its own platform exactly as a true API caller or human
would — it is then that platform's job to initiate the cross-platform hop
(through the bridge where needed). The console may never simulate a
platform's leg. Audit result: Claude → Agentforce already complied;
**Agentforce → Claude did not** (the console POSTed straight to the bridge,
faking the Salesforce entry) and was re-architected as a true collaboration:
the console now drives the GA Agent API (target `agentforce-rest`), the
agent answers the account question from its own CRM via
`get_account_summary`, then delegates outside-in market research to Claude
via a new `ask_external_researcher` action (Apex `A2ALabInvokeRemoteAgent`
→ Named Credential → tunnel → bridge → `claude-rest`), replying in two
attributed sections ("From our CRM" / "External market research"). Wired
live: External/Named Credential + updated `A2ALab_Agent_Actions` permset
(class access + credential principal access) deployed; `BridgeToken` set on
`A2ALabPrincipal` via Connect API; agent republished as **version 2**.
Interim transport: a TryCloudflare quick tunnel (no Cloudflare login
needed) fronts the bridge — its hostname changes per restart and lives in
the Named Credential URL; M6's named tunnel replaces it with
`bridge-lab.agenticthings.com`. Trace note: the Salesforce-internal legs
mint their own trace id (Apex generates one per callout), so a scenario run
produces two correlated-by-time traces — the Agent API turn and the Apex →
bridge → Claude leg. Measured e2e: 35.9s wall for the full collaboration
(Agent API turn incl. both actions), within the ~60s action budget.
Metadata gotchas recorded: NamedCredential Metadata API shape has no
calloutOptions wrapper (allowMergeFieldsInBody/Header +
generateAuthorizationHeader are top-level) and HttpHeader parameters
require sequenceNumber.

## 2026-07-12 — D16: Two delegation patterns — sync (proven) + async (what CMA is for)
**At user request**, the Agentforce → Claude path splits into two experiments:
- **Sync** (`agentforce-to-claude`, unchanged mechanics, retitled): one-turn
  collaboration inside the action-timeout chain (~60s action → Apex 110s →
  bridge 45s). Kept deliberately as the protocol proof + response-time
  measurement; the chain is also why synchronous research can't go deep.
- **Async** (`account-brief-async`, new): the architecture Anthropic
  positions Managed Agents for — long-running, scheduled, stateful work.
  An Anthropic **scheduled deployment** (platform-native cron, daily,
  `scripts/setup_brief_agent.py`, ids in `.a2alab/brief.json`) fires a
  research session on a dedicated managed agent ("A2ALab Account
  Intelligence Researcher", `CLAUDE_BRIEF_MODEL` default sonnet-tier —
  quality over latency since no timeout budget applies). The session does
  multi-source web research (news, competitor moves, government/regulatory,
  geopolitics — each web_search/web_fetch recorded as a trace hop), then
  delivers via a `save_account_brief` custom tool executed HOST-SIDE
  (`src/briefs/`): (1) insert `A2ALab_Account_Brief__c` — long-text
  `Brief__c` linked to the Account, `Brief_Date__c`, `Source__c`,
  `Research_Session_Id__c`; (2) log a completed Task on the Account
  crediting the Claude managed agent; (3) fire the `A2ALab_Brief_Alert`
  in-app custom notification (best-effort). Salesforce credentials stay
  host-side (same boundary as ask_agentforce).
  **Consumption path**: `Brief__c` is the corpus Data 360 vector-indexes
  (M10) so the Agentforce agent grounds account answers and sales plays in
  the freshest research at retrieval time instead of researching
  mid-conversation.
  **Servicing**: cron-fired sessions idle at the custom tool until the lab
  host's `python -m briefs --watch` (in run_local.sh) picks up the
  deployment run — nothing is lost if the host was down; the session waits.
  Console "Run" fires the same job ad-hoc via a background task; /api/run
  acks immediately and the hops stream into the turn's trace.
  Ops notes: daily firings bill real multi-minute sessions — pause with
  `client.beta.deployments.pause(<deployment_id>)`; in-app alert recipients
  default to active System Administrators (`SF_ALERT_USERNAME` overrides).

## 2026-07-12 — D17: Brief consumption surfaces in Salesforce + Apple demo account
Follow-through on D16 — the brief must be *usable* where account teams live:
- **Account record page** (`SDO_Account_Default`, the org default): new
  "Account Briefs" tab with LWC `a2alabAccountBriefs` — latest brief
  rendered from markdown in a scrollable pane (source, date, session id,
  open-record link) with a past-briefs list beneath. The standard
  Related List – Single component renders empty for custom related lists
  not on the page layout, so the list lives in the LWC
  (`lightning/uiRelatedListApi`).
- **Brief record page**: new FlexiPage `A2ALab_Account_Brief_Record_Page`
  (LWC `a2alabBriefViewer` main, details sidebar) activated as org default
  via CustomObject actionOverrides (View → Flexipage, Large+Small) — every
  entry path (past-briefs list, Task link, in-app alert) lands on a page
  that shows the brief. Shared renderer in service module `a2alabMarkdown`.
- **Task link**: the delivery Task's description now carries the Lightning
  URL to the brief (record ids are not human-usable).
- **Cite scrubbing**: web_search `<cite>` markers leaked into briefs —
  scrubbed at delivery (BriefWriter), forbidden in the agent prompt (agent
  v2), and stripped at render for legacy records.
- **Apple Inc. demo account** (`001KB00000BLXHSYA5`, apple.com/AAPL, real
  firmographics + 3 opportunities + 3 open cases): the async scenario and
  the daily deployment now research **Apple Inc.**, so briefs carry real,
  current intel (verified live: earnings catalysts, Apple v. OpenAI suit,
  DMA ruling, tariff/Taiwan risk). Deployments are immutable — the Omega
  deployment was archived and replaced (`depl_01C6Vv2bQJAhQjSK8NfTF8h4`).
  Gotcha logged: values with spaces in `.env` must be quoted — run_local
  workflows `source` it.

## 2026-07-17 — D18: Observability = its own console category, harvest-and-join
New left-nav category (peer of Scenarios/Targets/Traces) showing each
*platform's interior view* of the executions the lab drove, joined to our
wire traces — full plan in plan/05-observability.md (M11). Research-verified
pull surfaces: Salesforce Session Tracing DMOs + Einstein GenAI audit DMOs
via Data Cloud Query API v2 (richest; needs Data Cloud + setup toggles);
Anthropic Managed Agents `GET /v1/sessions/{id}/events` (deepest per-session
detail, but **no list-sessions API** — we must persist every CMA session id
we create); OpenAI traces are ingestion-only/UI-only (no read API), so on
that side our own trace layer stays the system of record and M9 must tee a
`TracingProcessor` + persist response ids from day one. Design consequence:
**harvest-and-cache** into a local store (platform logs lag, cost credits,
or expire — CMA events die with the session, OpenAI responses in 30 days),
and a new `platform_ref` field on `TraceEvent` records each hop's native
execution id at emit time so the join is never reconstructed after the fact.

## 2026-07-17 — D19: Local trace/observability query store = SQLite (DynamoDB unchanged)
The console needs a query backend (timeline bucketing, platform filters,
trace⋈platform-log joins) that JSONL can't serve. Chosen: a `sqlite`
TraceSink (`traces/lab.db`, default `A2ALAB_TRACE_SINK=jsonl,sqlite`) that
also hosts the harvested observability tables, becoming the console's read
path. JSONL stays the append-only raw archive (rebuildable via
`scripts/trace_import.py`); the DynamoDB sink stays the cloud path — M10's
Data 360 zero-copy → TableauNext reporting is built on that table, so it is
not replaced. Rejected: Postgres (infra burden for a single-user lab, no
M10 story), OTel/ClickHouse stacks (overkill at ~500KB of traces, and they
abstract away the raw payloads the lab exists to show).

## 2026-07-17 — D20: Cloudflare = free plan, whole-zone DNS (Enterprise subdomain delegation dropped)
The M6 runbook assumed an Enterprise account for a `lab.agenticthings.com`
subdomain zone (NS-delegated from GoDaddy). No Enterprise account exists;
subdomain zones are Enterprise-only and partial/CNAME setup is Business.
Chosen: a **free** Cloudflare account onboarding the whole `agenticthings.com`
zone — GoDaddy stays registrar, nameservers move to Cloudflare, existing DNS
records are imported at onboarding. Named tunnels and unlimited hostnames are
free (Zero Trust free plan). One knock-on rename: free Universal SSL covers
only one subdomain level (`*.agenticthings.com`), so the planned two-level
`bridge.lab.…` names fail TLS at the edge — lab hostnames are single-level
`<svc>-lab.agenticthings.com` (`bridge-lab`, `console-lab`, `claude-rest-lab`,
`claude-mcp-lab`, `claude-a2a-lab`); keeping `*.lab.…` would need paid
Advanced Certificate Manager. Also: this network blocks QUIC/UDP egress, so
config.yml pins `protocol: http2`. Stable hostnames matter twice: the `A2ALab_Bridge` Named
Credential is set once (no redeploy per tunnel restart, unlike TryCloudflare),
and M11.4's Anthropic webhooks require a stable public HTTPS endpoint.
Runbook §3 rewritten accordingly.

## 2026-07-17 — D21: AWS runtime account is the work SSO account, not a personal one; a2alab-traces provisioned
Lab AWS runtimes (D13 DynamoDB trace table, later M8 AgentCore) live in the
**work SSO account**, NOT the personal account the machine's `default` profile
points at. `.env` — gitignored — carries which one: `AWS_PROFILE`,
`AWS_REGION=us-east-1`, and `A2ALAB_AWS_ACCOUNT_ID`. Account ids and the SSO
profile name are deliberately absent from this repo; the mapping lives in
`.a2alab/accounts.md` (also gitignored).

The distinction is load-bearing rather than administrative: the two accounts
have different budgets, different org SCPs (D23's Function-URL denial is one),
and only one of them is appropriate for lab spend. **A deploy that silently
lands in the wrong account creates real, billable, wrongly-placed
infrastructure and stays quiet about it** — so since 2026-07-27 every AWS
deploy script sources `deploy/aws_preflight.sh`, which resolves the session's
account with `sts get-caller-identity` and refuses to continue when it does not
match `A2ALAB_AWS_ACCOUNT_ID`.

The `a2alab-traces` table (runbook §6 schema: PK trace_id, SK sk, GSI
day-index, PAY_PER_REQUEST, TTL on expires_at) is created in us-east-1.
Gotcha: SSO tokens expire — rerun `aws sso login` when boto3/CLI report an
expired token. Second gotcha, which has now cost three components: the SSO
home region differs from the deploy region, and an ambient
`AWS_DEFAULT_REGION` beats `AWS_REGION` in boto3 — the preflight pins both.

## 2026-07-17 — D22: Observability = deterministic ETL below, agent analysis above
Harvesting platform logs stays pure ETL (scripts/obs_harvest.py, later cron
or M11.4 webhook-triggered) — no LLM in the pull loop: it's deterministic
API paging + upserts where an agent adds only cost and nondeterminism. The
agent-shaped job sits one layer up: **M11.5** (plan/05-observability.md), a
scheduled CMA deployment that reads traces/lab.db through a host-side
custom tool and writes an interpretive nightly brief (failures, token
anomalies, cross-platform comparisons). Deferred until the store holds real
multi-platform data — STDM/GenAI toggles were enabled 2026-07-17, DMOs
materializing; revisit after the first live Salesforce harvest.

## 2026-07-17 — D23: Hosted obs analyst = Aurora Postgres store + MCP front + scheduled deployment (no driver loop)
Direction decided for the hosted phase; the D22/D19 local design stays as
the working prototype until then. Constraint forcing the fork: CMA **custom
tools are pull-serviced** — `agent.custom_tool_use` arrives on an outbound
SSE stream a local driver holds open (`analyst.py:_drive`); with no driver
attached the tool call parks until the session times out. Fine on a laptop
(D16's `--watch` exists for exactly this), disqualifying for a hosted,
cron-fired analyst. Rule extracted: **a scheduled/hosted agent may only use
tools servable without a client attached** — custom tools are the one tool
type that blocks on one.

**Store = Aurora PostgreSQL Serverless v2** (scale-to-zero, the lab's account
per D21, us-east-1) — one store for all five consumers: trace hops (new
`postgres` TraceSink), harvested obs tables (obs_harvest writes here),
hosted console reads, the analyst's ad-hoc SQL, and M10 reporting.
Considered and rejected: DynamoDB-only (no joins/aggregates — kills the
analyst workload, whose entire value is ad-hoc SQL over
trace_events⋈obs_sessions); DynamoDB+Athena two-tier (was the leading
option while DynamoDB held the only Data 360 zero-copy path, but Data 360's
**AWS Aurora PostgreSQL connector is GA for Zero Copy query federation**,
so Postgres now serves M10 too and the second tier buys nothing);
Timestream (dead-ended), OpenSearch/CloudWatch (hide the raw payloads the
lab exists to show). Payloads land as **jsonb** — strictly better than the
JSON-strings-because-DynamoDB-rejects-floats shape of D13. Retention via
pg_cron/partition drops replaces TTL. **Supersedes**: D13's dynamodb sink
is no longer the cloud path (code stays; a2alab-traces decommissionable)
and M10 rebuilds on the Aurora connector instead of the DynamoDB one.

Connector-driven design constraints (verified against the setup doc):
federation reaches the cluster endpoint (`*.rds.amazonaws.com`) with
username/password, scoped to one database+schema, from Salesforce IP
ranges — so the cluster needs a reachable endpoint with a tight
security-group allowlist (Salesforce IPs + the MCP server) and TLS
required; auth is a dedicated schema-scoped **read-only role** shared in
kind (not in credential) with the analyst path. Roles: `lab_writer` for
sinks/harvest, `lab_reader` for Data 360 and the analyst MCP server, with
statement_timeout and row caps enforced in DB grants/settings — the
server-side successor to `_run_readonly_sql`'s app-level guard.

Analyst wiring, three pieces: (1) **harvest** = obs_harvest.py as hosted
cron writing Aurora (keeps SF/Anthropic creds; stays our code);
(2) **access** = thin remote MCP server (Streamable HTTP) exposing
`query_obs_store` backed by `lab_reader`; declared on the agent via
`mcp_servers` + `mcp_toolset`, token in a vault attached by `vault_ids`
(credentials never enter the sandbox) — data access becomes
server-to-server, no session driving needed; (3) **schedule** = CMA
scheduled deployment (the D16 pattern), but unlike D16 firings complete
with **no watcher process** since every tool is server-servable. Brief
delivery: `/mnt/session/outputs/` fetched via Files API on a
`session.status_idled` webhook (D20's stable hostname prereq), or a
`save_brief` MCP tool writing back into Aurora — preferred, since it keeps
the analyst observable by the thing it analyzes. Env note: if the agent's
environment uses `limited` networking, set `allow_mcp_servers: true` or
list the MCP host, else tool calls fail silently.

## 2026-07-18 — D24: Path C = OpenAI Agents SDK on AgentCore; interior built by Codex; ChatGPT cell is manual-only
Refines D4 with three calls. (1) **Runtime vs model**: AgentCore hosts the
container; the brain is the **OpenAI Agents SDK calling the real OpenAI
API** — not gpt-oss-on-Bedrock — because M9's observability column
(TracingProcessor tee, response-id capture) only exists on OpenAI's
platform. SCP preflight passed 2026-07-18: `bedrock-agentcore-control`
responds in the lab's account (tonight's D23 lesson: preflight org SCPs before
committing to an AWS service). (2) **Build split, at user request**: the
lab side (adapter/backend seam, stub backend, protocol servers, ports
8011/8012/8013, targets.yaml cells, AgentCore Dockerfile, tests) is built
here; the agent interior (`AgentsSdkBackend`) is handed to **OpenAI
Codex** against the written contract in plan/06-openai-codex-handoff.md —
on-brand for a cross-vendor lab (each vendor's coding agent builds its own
platform's integration) with the seam kept convention-safe on our side.
(3) **ChatGPT-native paths**: "Agentforce Sales in ChatGPT" (Salesforce's
app, open beta) is a closed surface — can't host our agent, no trace API,
not API-drivable, so it fails D15; a custom GPT with an Action pointed at
the bridge IS wire-traceable our side and becomes a **manual demo cell**
(interior dark, not automatable — recorded honestly in the matrix), not
the primary Path C.

## 2026-07-18 — D25: Per-platform Agentforce twins keep cross-platform experiments closed systems
**At user request**, after the accept-4 trace showed the OpenAI→Agentforce
experiment silently becoming a THREE-platform chain (the shared Agentforce
agent's external-research action delegated to Claude mid-answer): each
counterpart platform now gets its own Agentforce twin so every experiment
is a closed two-platform system with attributable contributions. New Agent
Script bundle `A2ALab_Research_Assistant_OpenAI` (agent
0XxKB000000xdn30AA, published+activated v1) — behaviorally identical to
the Claude-paired agent except its `ask_external_researcher` action
targets **openai-rest**, pinned three ways: a required `target` action
input ("ALWAYS pass exactly: openai-rest"), the input description, and the
STEP 2 instruction. **No Apex change / no prod class deploy**: the D15
invocable already takes `target`; the twin reuses the same agent user,
permission set, and Named Credential. Lab wiring: `SF_OPENAI_AGENT_ID`
(the OpenAI backend's ask_agentforce targets the twin),
`agentforce-openai-rest` target, both OpenAI scenarios flipped live
(mirroring the Claude pair's flows), openai servers added to run_local.
Live-verified both directions with wire proof: Agentforce→OpenAI 20.9s
(apex→bridge→openai-rest, no Claude hop), OpenAI→Agentforce 20.1s (CRM
attributed, nested research loop bounded). The symmetric self-loop
(openai→AF-twin→openai) is intentional — it mirrors claude→AF→claude, so
"the same two experiments" holds exactly across platforms.

## 2026-07-19 — D26: Claude sdk twin on AgentCore, scripted deploys, and the local/hosted mode switch
The Managed-Agents Claude cell and the self-hosted OpenAI Agents SDK cell
are different architectural species (managed platform runtime vs BYO
container), so the cross-vendor comparison gets an apples-to-apples peer:
the Claude **sdk backend** (already the M8 containerization path) deploys
to Bedrock AgentCore Runtime exactly like the OpenAI agent — same image
contract (`POST /invocations` + `GET /ping`), same IAM-only data plane,
same twin rules (its `ask_agentforce` targets `SF_AGENT_ID`, the
Claude-paired Agentforce twin, per D25). The Managed cell **stays** — the
lab now runs the same Claude adapter both ways, making managed-vs-
self-hosted itself a measured comparison (cold start, credential locality,
observability access, ops burden), alongside the cross-vendor pair on
identical runtime. Mechanics: `AgentCoreClient` lifted to
`interop/clients/agentcore.py` (platform-generic; the openai module is
gone), `claude-agentcore` target added, Claude image gains `--extra aws`
(boto3 for the PG TraceSink — without it container hops drop silently),
and the M9 hand-deploy is replaced by `deploy/agentcore/deploy.sh
<claude|openai>` (ECR build/push arm64, create-or-update runtime, role
copied from the existing a2alab_* runtime, env written back to .env).
Dev↔hosted switching: `A2ALAB_MODE=hosted` remaps `claude-rest`/
`openai-rest` to the agentcore targets at client resolution (bridge,
custom tools, console runs) via a `modes:` block in targets.yaml — one
env flip, no Salesforce or scenario changes; `scripts/matrix.py` resolves
exact names so matrix cells always measure the target they name. Roadmap
context in plan/07-workstreams.md (WS1); CrewAI and Pydantic AI are
flagged as candidate future platforms, **user decision pending**.

## 2026-07-19 — D27: Delegation guard — standard rider + depth limit at every delegation seam
The paired experiments intentionally wire both directions of each platform
pair, which makes circular execution possible by construction
(claude→agentforce→claude...). Loops previously terminated only by
starvation (stacked timeouts + per-agent turn caps) — surfacing as
timeouts and max-turns errors, not clean stops. None of REST/MCP/A2A
defines TTL/max-forwards semantics (networking solved this with IP TTL and
SIP Max-Forwards; agent protocols haven't — recorded as an insight), so
the lab adds its own convention in `interop/delegation.py`, enforced at
every delegation seam (the three ask_agentforce tool paths — sdk, managed
host-side, openai — and the bridge): (1) every delegated request carries a
standard parseable **rider** block naming caller, platform, and
delegation-depth, with a do-not-call-back directive — the prompt-level
guard and the only channel into text-only platform APIs (Agentforce Agent
API); (2) the same context rides `AgentRequest.metadata["delegation"]` on
lab protocols; (3) seams forward only while depth <
`A2ALAB_MAX_DELEGATION_DEPTH` (default 1: a delegated-to agent answers
itself, delegates no further) and otherwise return a standard wire-visible
refusal. Known bound: depth cannot survive *through* the Agentforce
platform (its model composes fresh action inputs), so an ignored rider
costs at most one extra leg before the next lab seam re-stamps depth 1 and
the chain stops — claude→AF→claude(refused tool, answers directly).
Optional follow-up (not done): add rider-honoring instructions to the
Agent Script twins so Agentforce also stops at the prompt level.

## 2026-07-19 — D28: Hosted Agentforce A2A shim + the operator-selectable Agentforce channel
Two moves that finish decoupling the experiments from the laptop and turn
protocol choice into a demo control. (1) **The A2A shim now runs in AWS**:
the same `create_a2a_app(AgentforceProxyAdapter())` app, wrapped with
Mangum on Lambda (`a2alab-af-shim`, arm64 py3.12, 11MB vendored bundle via
deploy/shim/build_zip.sh) behind an API Gateway HTTP API (SCP blocks
Function URLs — same D23 pattern; app-layer x-lab-token auth; card
well-known stays exempt). Any cloud container (AgentCore, Agent Engine)
can now reach Agentforce over A2A with no local dependency. Found and
worked around: WireTapMiddleware hangs under Mangum's single-shot ASGI
body semantics — the hosted shim runs `wiretap=False` (adapter-level Hops
still record; uvicorn-hosted servers keep the wiretap). Lambda cap note:
API Gateway's 29s ceiling fits the twin's guarded (CRM-only) answers;
full two-step answers flirt with it. (2) **Agentforce channel toggle**:
every self-hosted backend (claude sdk, openai, adk) now exposes
`ask_agentforce_a2a` (A2A via the hosted shim, `interop/af_channel.py`)
next to `ask_agentforce` (GA Agent API, the default). The console's
per-run radio injects a standard `[A2A-LAB ROUTING]` block after the
prompt suffix — the entry agent honors it, so one conversation can be
re-run across intermediate protocols. Riders (D27) apply on both
channels. Also this session: all three Agentforce twins' Agent Scripts
gained the rider-honoring DELEGATION GUARD (v2 active) — the D27
"optional follow-up" is done platform-wide; delegated-to twins answer
CRM-only with an explicit skip note instead of nesting delegations.

## 2026-07-19 — D29: WS2 platform decisions — ADK on Agent Engine, preview-A2A workarounds, scale-to-zero economics
The Google column runs the ADK 1.x surface the A2A-on-Agent-Engine docs
target (google-adk pinned <2), a Gemini flash-lite brain (ADK_MODEL;
3.x-family needs a location workaround — deferred), and Vertex AI Agent
Engine as the runtime because its native A2A serving is the lab's first
platform-native cell. Deploy shape (deploy/adk/deploy_adk.py):
cloudpickled A2aAgent + extra_packages as RELATIVE paths (absolute paths
break unpickling), min_instances=0 + 1cpu/2Gi on the personal GCP account
(default-size warm instance ≈ $250/mo; scale-to-zero idles at $0, cold
starts ~34s are lab data the warm-up panel manages). Preview-A2A
workarounds, recorded honestly (native-a2a-young insight): the public
card route 404s → the lab client pins transport http+json and builds a
minimal card locally (A2AClient gained card_path/transport options and
refreshing google-adc auth); create/update calls fail transiently with
bare INTERNAL errors → retry. Sessions are InMemory v1 (contextId →
session within a warm instance); VertexAiSessionService is the durable
follow-up. Twin: A2ALab_Research_Assistant_ADK per D25. Observability:
Cloud Logging harvested (request-level; no session/turn API on the
preview surface) — the fourth column of the fragmentation comparison.

## 2026-07-20 — D30: Direct platform-to-platform route (Apex → Agent Engine A2A) + operator route radio

The Agentforce→ADK experiment gains an operator-selectable outbound route,
the reverse-direction sibling of D28's channel radio: **via bridge**
(default — the twin's Apex hits the lab bridge, every hop recorded) or
**direct A2A** (Apex calls Vertex AI Agent Engine's platform-native
endpoint itself — no lab component in the path, and therefore a leg the lab
cannot trace; that visibility gap is the experiment). Mechanics:

- **Auth without exported keys:** a Salesforce self-signed certificate
  (`A2ALab_GCP_JWT`) signs an OAuth 2.0 JWT-bearer assertion; the cert's
  PUBLIC key is uploaded as a key on the GCP service account
  `a2alab-sf-caller@<gcp-project>` (`roles/aiplatform.user`). External
  credential `A2ALab_GCP` exchanges it at Google's token endpoint; named
  credential `A2ALab_AgentEngine` carries the token. No Google private key
  exists outside GCP; no Salesforce key leaves the org. Field learnings:
  the `sub` claim must be OMITTED (Google treats it as a Workspace
  impersonation target → `invalid_grant: account not found`), and claim
  parameterValues are raw strings except URLs, which the validator demands
  JSON-quoted (`aud`) — quoting `iss` breaks the exchange the same way.
- **Apex A2A client** (`A2ALabInvokeAgentEngine`): speaks the HTTP+JSON
  binding `POST {engine}/a2a/message:send` and MUST send `a2a-version:
  1.0` — the handler rejects the implied 0.3 default with
  `VERSION_NOT_SUPPORTED` (live A2A version negotiation, observed on
  Agent Engine; WS3 expects the same on Foundry). As a delegation seam with
  no bridge behind it, the class stamps the D27 rider + metadata itself.
- **Route selection** rides the same `[A2A-LAB ROUTING]` block as D28
  (`agentforce-route: direct|bridge`); the ADK twin's Agent Script v3
  branches between `ask_external_researcher` (bridge invocable) and
  `ask_external_researcher_direct`.
- Live 2026-07-20: direct round trip 35s, CRM + external sections, rider
  honored (no callback), external section built on the ADK agent's new
  synthetic `search_industry_news` signals.

Sibling fixes shipped with it: hosted runtimes carry the shim credential as
`AF_SHIM_TOKEN` (setting `A2ALAB_TOKEN` in a runtime flips on inbound
bearer auth that `invoke_agent_runtime` cannot satisfy — every invoke
401s), the shim Lambda writes its interior hops to the Aurora store which
the console now merges into the live trace view (real shim legs instead of
ghosts, same trace id end-to-end), and the A2A client forwards full request
metadata (the D28 twin-routing regression fix).

## 2026-07-20 — D31: GCP obs column upgraded — Cloud Monitoring rollup (tokens, billing meters, est. cost)

The ADK harvest (`adk_source.py`) now pulls a Cloud Monitoring rollup
alongside Cloud Logging entries, using the same ADC credentials
(cloud-platform scope) and plain REST — no new client libraries:

- `reasoning_engine/request_count` + `request_latencies` (per engine, by
  response code) and the **literal billing meters**:
  `cpu/allocation_time` (vCPU-s) and `memory/allocation_time` (GiB-s) —
  Agent Engine bills allocated compute, not tokens.
- `publisher/online_serving/token_count` — real Gemini token counts per
  model, input/output split. Caveat recorded honestly: project+model
  granularity, not per-engine (the lab project runs only the ADK agent, so
  it is effectively that agent's usage).
- An **estimated daily cost** computed from documented list prices
  (constants in the source, labeled estimates, never billing truth):
  compute + token components.

Where it lands: the engine session's `usage_json` (the coverage tile's
token count works generically), a new optional `est_cost_usd` rollup in
the store summary → an "est. 24h cost" cell on any platform's tile that
reports one, and a daily `metrics-rollup` obs event so the hosted analyst
(D23) can query the cost/compute picture over SQL. First live harvest:
41.9k tokens ≈ $0.05/day.

Also catalogued from the newly-enabled APIs: `observability.googleapis.com`
/ `telemetry.googleapis.com` power Google's unified o11y UI and OTLP
ingest (nothing extra to harvest), Cloud Trace spans remain the "not yet
harvested" future item (needs enable_tracing on the deployment),
`agentregistry.googleapis.com` is future discovery-insight material, and
`modelarmor.googleapis.com` is the GCP counterpart to the Einstein Trust
Layer — prime material for the trust-boundary security cell.

Insight updated: observability-fragmentation now records the punchline
that GCP is the inverse shape — no session/turn API, but the only platform
handing over token counts AND its actual billing meters, making the GCP
agent the only one the lab can price per day.

## 2026-07-23 — D32: Warm-up coverage & the serverless split — what colds, what doesn't

The console's warm-up panel covers exactly the targets backed by
**scale-to-zero containers** — the runtimes that pay a measured cold
start (warm figures from plan/03-results.md):

| runtime | cold | warm p50 |
|---|---|---|
| claude-agentcore (Bedrock AgentCore) | ~56s | 8.4s |
| openai-agentcore (Bedrock AgentCore) | ~31s | 10.3s |
| google-adk-a2a (Vertex AI Agent Engine, min-instances=0) | ~34s | 2.6s |

**Foundry is deliberately absent**: prompt agents are serverless on the
platform's always-on model pool (billed per token) — measured cold ≈ warm
(10–17s either way), nothing of ours to wake. Same class as Anthropic
Managed Agents (whose ~5–10s first-turn cost is session provisioning,
not a runtime cold start). The split matters architecturally:
container-backed serverless (AgentCore, Agent Engine) trades idle cost
for cold starts; token-serverless prompt platforms (Foundry, CMA) trade
runtime control for no-cold-start serving.

The Foundry **direction** still has a cold element — not the agent, the
**hosted shim leg**: Lambda init ~2s + a fresh Salesforce session + the
twin's first account turn (~20–27s) straddles API Gateway's hard 29s
ceiling, and third-party callers (Foundry's A2A tool) don't retry.
Mitigations, layered: the FoundryClient one-retry (rides the warmed
session) and — this decision — **warm-the-shim as a first-class panel
entry**: `agentforce-a2a-shim` is now a real target (cell + warm-up), and
its warm-up ping is composed as a *delegated* request
(`options.warmup_delegated_platform: foundry`) so it pre-creates the
platform-keyed twin session the next real call will ride; the D27 rider
on the ping keeps the twin's answer fast (no external-research step).

## 2026-07-23 — D33: Console navigation & naming overhaul (Control Panel, vendor-qualified chips, models on the path)

With five platform pairs live, the console's demo ergonomics got a pass:

- **Control Panel drawer**: the left nav is a collapsible drawer, closed
  on first visit — the landing canvas is the whole first impression, with
  a labeled edge tab (☰ + vertical "Control Panel") to open it; landing
  navigation (experiment tiles, protocol-call links) auto-opens it.
  First-open defaults: Experiments/Observability/Insights expanded,
  platform groups collapsed, Protocol calls + Traces closed. State
  persists per browser.
- **Vendor-qualified chips** (display labels only — raw ids stay as
  config/CSS keys): adk → google-adk, foundry → ms-foundry, gemini →
  google-gemini; the warm-up shim row reads **aws-shim** (what's being
  warmed is the Lambda + twin session, not Agentforce).
- **Models visible on every call path** (gpt-5-mini, claude-haiku-4-5,
  gemini-2.5-flash-lite) — as ghost node names where no real hop
  constrains naming, as detail text where one does. The Agentforce twins'
  reasoning model is deliberately NOT shown (a reasoning-model
  comparison — OpenAI vs Claude models inside Agentforce — is reserved
  as a future experiment).
- **Sequence-diagram honesty rules**: inbound-to-Agentforce flows no
  longer show the twin's interior Apex/action execution (its business,
  not the experiment's — the lab-built outbound action stays visible in
  Agentforce→X directions where its bridge hop is a real traced event);
  the hosted shim renders as an explicit network node.

## 2026-07-23 — D34: lab-trace rider line — text-level trace propagation into platform logs

**Decision.** Extend the D27 delegation rider with a `lab-trace: <trace_id>`
line, stamped by `delegation.delegate(..., trace_id=...)` at every
delegation seam (the three ask_agentforce tool paths, the bridge, the ADK
agent's outbound tools, the OpenAI backend, and the Apex direct invocable
`A2ALabInvokeAgentEngine.withRider`). The observability harvester
regex-extracts the id back out of each platform's raw logs
(`ObsStore.session_lab_traces()`), and the console's executions table shows
it as an "Experiment" column linking a platform's private session log to
the lab run that caused it.

**Why text, not protocol.** Protocol-level correlation already exists
(X-Trace-Id header on REST, tool argument on MCP, metadata.trace_id on A2A)
but dies at platform boundaries — the D28 incident proved at least one A2A
client silently drops metadata, and no platform propagates a foreign header
into its own execution logs. The message text is the only channel every
platform preserves AND logs, so the trace id travels the same way the
caller identity does: as words in the prompt.

**Honest limits.**
- Foundry's outbound rider is composed into static agent instructions
  (PromptAgentDefinition), so it self-identifies (`caller-platform:
  foundry`) but cannot carry a per-run id — its column can be joined by
  response id (platform_ref) instead.
- The id only appears in the logs of platforms that RECEIVED a delegated
  turn; direct (non-delegated) runs still join via platform_ref only.
- Salesforce session logs lag harvest by minutes-to-hours; the link
  appears when the platform's own pipeline catches up.

**Also in this change-set:** obs platform key renamed `anthropic` →
`claude` (sessions/events/harvest rows migrated in sqlite + Aurora);
executions table gains Experiment / Model / Tokens in-out columns (the
common fields the five platforms' logs actually share: input/output tokens
exist for claude, openai, adk, foundry — never salesforce; a model name is
logged only by openai and foundry); insight file-ref chips now open the
rendered doc via the whitelisted `/api/docs/{name}` endpoint (same popover
as decision chips).

## 2026-07-24 — D35: Lab Guide — the console docent, served as a lab agent

**Decision.** Built the Lab Guide (the plan/07 design, scheduled after
WS3): `src/platforms/guide/` — an `AgentAdapter` whose interior is a
direct Anthropic tool-use loop (Haiku-tier, `GUIDE_MODEL` →
`CLAUDE_AGENT_MODEL` fallback) grounded in the lab's own docs.

- **Grounding split by size:** README + 01-architecture + 02-matrix +
  08-insights (~57KB) are stuffed into the system prompt (Anthropic
  prompt caching makes repeat turns cheap); the long tail — the full ADR
  log, results, runbooks, workstreams, config — sits behind read tools
  (`get_decision`, `read_doc` whitelist) so the model pulls only what a
  question needs. The corpus IS the repo's plan/ discipline; there is no
  separate knowledge base.
- **Curated read tools, not a store surface:** `list_briefs`/`read_brief`
  (the hosted analyst's Aurora output, D23), `list_recent_runs` +
  `get_trace` (merged local jsonl + recent Aurora hops, payloads clipped).
  No SQL — that stays the analyst's. All accessors soft-fail honest.
- **Console chat:** `POST /api/guide` streams SSE (delta/tool/done);
  stateless turns with client-held history; the operator's current view
  rides as a second uncached system block so "explain this" resolves.
  Drawer UI in the header (🧭), suggested questions seeded per section.
- **The meta exhibit:** `serve(adapter, protocol, port)` gives the guide
  REST (:8031), MCP (:8032), A2A (:8033) for free — targets guide-rest/
  mcp/a2a, status native. Two MCP shapes on one server, deliberately:
  `ask` (agent-as-a-tool — the LAB's model runs the loop) and the raw
  read tools (`get_decision`, `get_trace`, … — the CLIENT's model
  reasons over lab data). Generic seam change: `create_mcp_server`
  registers an adapter's optional `extra_mcp_tools` (names stripped of
  their `mcp_` prefix).

**Verified live (2026-07-24):** console SSE answers grounded with ADR
citations; a trace question chained list_recent_runs → get_trace on the
real record; guide-rest cell 6.6s via /api/run; MCP tools/list shows all
seven tools. The guide turns the console from an exhibit into a docent —
and is itself a lab agent whose calls are wire-traced.

## 2026-07-24 — D36: Public console auth — persona passwords in, query-string credentials out

**Decision.** The console's browser surface no longer accepts any
credential in a URL. The public surface is exactly three things: the
static landing page, the persona directory (`/api/users`), and the
password-gated login. Everything else — experiments, Control Panel, Lab
Guide, traces, obs — requires the RS256 persona JWT that login mints,
sent as `Authorization: Bearer`.

- **Per-ROLE passwords from .env** (`A2ALAB_OPERATOR_PASSWORD`,
  `A2ALAB_VIEWER_PASSWORD`): hand colleagues the viewer password; the
  raw `A2ALAB_TOKEN` never reaches a browser. Unset password = that
  role cannot sign in (fail closed). Constant-time comparison; one
  generic 401 (no user/password probing).
- **Query-param auth deleted, not just discouraged**: the live tail was
  the one surface that needed `?token=` (EventSource cannot set
  headers) — replaced with fetch-streaming (same SSE wire format,
  hand-parsed like the Lab Guide chat), so `allow_query_param` is gone
  from the console wrap and a correct token in a URL now 401s.
- **Signed-out UX**: landing page as the public exhibit; interaction
  points (experiment tiles, Lab Guide, Control Panel) funnel to the
  sign-in picker.
- **Unchanged**: the shared token remains the header-borne SERVICE
  credential (matrix.py, bridge→servers, shim); U1's JWT acceptance in
  TokenAuthMiddleware is what makes the persona JWT sufficient
  everywhere.

**Honest limits (the U6 seam):** role passwords are shared secrets with
no per-user revocation and no rotation story — the demo-scale trade,
recorded deliberately. A real IdP federation (Cognito/Entra via
OIDC + RFC 8693 token exchange) is a planned WS6 U6 experiment — as a
measured cell, not invisible plumbing.

**Role model addendum (same day, revised):** viewer = insights, the
observability dashboard read-only, the Lab Guide, experiment Details
tabs, AND the wire traces + live tail (the org serves dummy demo data
only — the wire record is the exhibit); runs, warm-ups, and
harvest/analyze are operator-only. Enforced server-side by a role-gate
middleware in the console (the UI hides what a role can't do, but the
403 is the guard); the header-borne service token carries no user and is
unaffected. This is the console half of WS6 U3 — per-user trace scoping
(operators seeing whose run is whose) remains.

## 2026-07-24 — D37: Anti-pattern remediation pass — what the lab fixed on itself

**Decision.** A colleague's "Headless 360 Anti-Patterns" deck — 34 claims
across security, secrets, OAuth, PII, agent design, and guardrails — was
scored claim-by-claim against the lab's five-platform evidence, backed by
two code audits with `file:line` citations. It produced a backlog of eight
validly-flagged debts (F1–F8). All eight shipped the same day — six in the
first pass, and the two identity fixes that evening, once the assumption
that they were org-side click-ops was checked and found wrong (below). The point of recording it as an ADR: the lab is the thing being
audited, so the remediation is itself a measured result — a "practiced,
not preached" line for the readout deck. The six experiments the audit
also proposed (E1–E6) live in plan/07-workstreams.md; the four insights it
drafted are published in config/insights.yaml (`antipattern-lens`,
`remediation-tax`, `text-rider-legitimacy`, `versioning-not-negotiation`).

**Shipped (all eight — six the same day, F3/F6 later that evening):**
- **F1 — hosted credentials → Secrets Manager.** The two AgentCore
  runtimes and the shim Lambda carried API keys, the Salesforce connected-
  app client id/secret, and the lab bearer token as plaintext environment
  variables on the runtime/function config. `interop.secret_env` ports the
  harvest Lambda's loader (D23): one secret per runtime
  (`a2alab/runtime/{claude,openai,shim}`), a JSON object of env vars,
  resolved at container start from `A2ALAB_RUNTIME_SECRET_ARN`. A no-op
  without that ARN, so local development is untouched; a failed fetch
  raises rather than booting a credential-less runtime. Plain config —
  model names, timeouts, twin ids, endpoints — deliberately stays on the
  runtime description, where it helps debugging. Execution roles get
  `secretsmanager:GetSecretValue` on exactly the one ARN, under
  per-platform policy names (the two runtimes share one role, so a single
  policy name would have each deploy revoking the other's access).
- **F2 — credential scrub in the trace/obs sinks.** Regex redaction of
  bearer tokens, `access_token`, `client_secret`, `sk-…` before write.
  Raw-evidence ethos survives for payload *content*; only credentials go.
- **F4 — versioned MCP ask contract.** Declared output schema for
  `AgentResponse` + a contract version, and defensive validation in
  `AgentRequest.from_dict`.
- **F5 — Agent Engine path → Custom Metadata.** The ADK engine's resource
  path was a compiled-in constant in `A2ALabInvokeAgentEngine`, so
  redeploying the engine meant an Apex deploy — which on this production
  org means a test run at ≥75% coverage. It now reads
  `A2ALab_Setting__mdt.Agent_Engine.Engine_Path__c`, keeping the constant
  as a last-known-good fallback so a missing record degrades to "stale
  target" rather than "no target".
- **F7 — versioned rider grammar.** `rider-version:` in the
  `[A2A-LAB DELEGATION]` block, documented as a mini-spec — which reframes
  the seam from "scraping text" to "parsing a versioned text contract"
  (the honest answer to the A2 critique).
- **F8 — batch guard on both Apex invocables.** Each request costs one
  serial callout of up to 110s, so a multi-request batch would stack past
  the Apex 120s cumulative budget. Batches are refused outright — one
  refusal Response per request, zero callouts — not silently split.

**F3 and F6 — the correction, and then they shipped too (2026-07-24,
same day).** Both were first recorded here as "org config no lab script
owns."
That is wrong, and checking it against Salesforce's own skills library
(`forcedotcom/sf-skills`,
`integration-connectivity-connected-app-configure`) is what corrected it:
ECA configuration is source-controlled metadata across six types
(`ExternalClientApplication`, `ExtlClntAppOauthSettings`,
`ExtlClntAppGlobalOauthSettings`, `ExtlClntAppOauthSecuritySettings`,
`ExtlClntAppOauthConfigurablePolicies`, `ExtlClntAppConfigurablePolicies`),
and this org's `a2a_lab_app` retrieves cleanly. So both were deployable,
not click-ops, and both then shipped:

- **F3 — `RefreshToken` dropped; `Api` kept, deliberately.** Scopes were
  `Api, RefreshToken, Chatbot, SFApiPlatform`. `RefreshToken` was dead
  weight: the app enables only the client-credentials and named-user-JWT
  flows, neither of which issues a refresh token, and no lab code reads
  one (the only `refresh_token` strings in the codebase are F2's scrub
  patterns). Dropped and verified — token mint, an `Api`-scoped Data Cloud
  query, and a full Agentforce consult all still pass. **`Api` stays on
  the shared app by decision, not omission**: the M11 harvest reads the
  agent-session DMOs through `/services/data/vXX/query`
  (`observability/salesforce_source.py`) on the same client-credentials
  token, so dropping it would trade the Salesforce observability column —
  the lab's only window into what the org logs about its own agents — for
  a tighter grant on an app that already only serves the lab. The
  observability is worth more.
- **F6 — four per-caller ECAs, which is where the scope diet actually
  landed.** `a2a_lab_claude`, `a2a_lab_openai`, `a2a_lab_shim` (scoped
  `Chatbot, SFApiPlatform`) and `a2a_lab_obs` (scoped `Api`); the shared
  `a2a_lab_app` stays as the local-development identity. The agent callers
  hit `api.salesforce.com/einstein/ai-agent/v1` and need no `Api` scope at
  all — only the harvest does. **That is the finding worth keeping: with
  one shared app, the grant is the UNION of every caller's needs, so the
  scope diet was never really about the scopes. Separating callers is what
  let each grant shrink.** F1 made the wiring nearly free — every hosted
  seam already had its own Secrets Manager secret, so per-caller identity
  is just a different `SF_CLIENT_ID`/`SF_CLIENT_SECRET` pair inside it;
  the deploy scripts take an optional `SF_CLIENT_ID_<SEAM>` from `.env`
  and fall back to the shared app, so no redeploy can silently revert an
  identity. Remaining human step, once per app: the consumer secret cannot
  be read through the Metadata API — it comes from Setup by hand.

  **The day this actually cost (2026-07-25).** F6 shipped "verified" and was
  not: every new app authenticated, appeared in login history, and had every
  Agent API call refused with a bare 404. What made it expensive was not the
  bug but the diagnosis. Three UI remedies were invented from memory and
  handed to the org admin, none of which existed. The vendor's own setup
  guide, read at last, says two useful things: there is **no app-to-agent
  linking step** at all, and a hand-built External Client App must enable
  **JWT-based access tokens** alongside the client-credentials flow. The
  provisioning template in §11 of the runbooks set `isNamedUserJwtEnabled`
  false. Bisected to be sure: enabling that one flag, with least-privilege
  scopes untouched, turned the shim green — so the scope split documented
  here was correct all along and the 404 was never about scopes. Rule
  earned: read the vendor documentation before describing a vendor's UI.

**What is in source (corrected 2026-07-25):** `ExtlClntAppGlobalOauthSettings`
carries the consumer key and is never committed — retrieved when needed,
deleted after. The `ExtlClntAppOauthSettings` scope files are tracked: they
hold no secret, and the per-caller scope split is the finding. An earlier
version of this paragraph said no ECA metadata was committed at all, which
was wrong on both counts — the scope files had already been committed, and
they are the ones worth keeping. The provisioning recipe is
plan/04-runbooks.md §11.

**Verified (2026-07-24).** F5: deployed to the production org,
`A2ALabInvokeAgentEngineTest` 8/8, 99% class coverage. F1: after redeploy,
no credential-bearing key remains in either runtime's
`environmentVariables` or the Lambda's config — only ARNs, twin ids and
tuning; `matrix.py claude-agentcore openai-agentcore` both PASS (7.3s /
9.9s); `chatgpt-to-agentforce` returns real CRM content over both the
agent-api (18.5s) and a2a-shim (20.7s) channels, which is the path that
actually exercises the moved SF credentials on both seams at once.

**The finding worth keeping** (revised once F3/F6 shipped — the first
version of this paragraph is the mistake): the remediation tax was
asymmetric, but not in the direction either the deck or this ADR's first
draft assumed. The code-side fixes (F1/F2/F4/F7) were hours of ordinary
work inside abstractions the lab already had — one loader module, one
middleware pass. The identity fixes (F3/F6) were deferred here as "org
config no lab script owns", and that sentence was the single most
expensive thing in the audit: it was wrong, it went unchecked, and
checking it took one metadata retrieve. Both shipped the same evening. So
the real asymmetry is not code-versus-platform — it is
verified-versus-assumed. The only irreducible manual step left is one per
app: a consumer secret no API will return, read from Setup by hand.

## 2026-07-25 — D38: Insight sign-off — publishing a claim is a named act, in the console

**Decision.** Insights are the one thing the lab says in public in its own
voice, and until now they went from `config/insights.yaml` straight to the
console and the markdown export with no record of whether anyone had read
them. They now carry an optional `review: required`, and the console's
Insights section grows an **Approve / Request changes** control with a
comment box. Decisions land in `config/insight_reviews.yaml` — diffable,
reviewable, in the repo beside the claims they govern.

Three choices worth recording:

- **`reviewer` is a grant of its own, not a role.** `config/users.yaml`
  gets `reviewer: true` on the lab owner alone. It is deliberately NOT
  implied by `operator`: running an experiment and vouching for a published
  claim are different acts, and the org's other operators (Ana) can do the
  first without the second. The console hides the control for everyone
  else; the 403 on POST is the guard (same shape as the D36 role model).
- **The service token can never approve.** Sign-off requires a verified lab
  JWT with a `sub` — the shared token identifies no person, and "the
  service approved it" answers nobody's question about a published claim.
- **An approval is of WORDS, not of an id.** Each record pins a hash of the
  headline, evidence, advisory, status and refs it approved. Edit the
  insight afterwards and its tile reads *changed since approval* rather
  than carrying the sign-off silently forward. This is the same honesty
  rule as the matrix's status column and the insight `status` legend: the
  lab does not let a stale attestation ride on fresh text.

The five insights from the D37 anti-pattern audit (`antipattern-lens`,
`remediation-tax`, `text-rider-legitimacy`, `versioning-not-negotiation`,
`least-privilege-is-identity`) are marked `review: required` and sit
pending. The markdown export is untouched — sign-off governs what the lab
stands behind, not what it renders.

## 2026-07-25 — D39: One human login — service identities for every other platform

**Decision.** **AWS auth (SSO) is the only interactive human login the lab's
runtime path may depend on.** Every other platform credential is a service
identity whose secret lives in a Secrets Manager secret and is fetched with
that AWS auth. Cloud SDK credentials are constructed **explicitly**; the
convenience chains — `DefaultAzureCredential`, ambient
`google.auth.default()` ADC, anything that can resolve to a developer — are
banned in lab code. `src/observability/credentials.py` is the one place that
implements this, and it refuses when unconfigured rather than falling back.
The rule is written into the workstream rules (plan/07) so it binds every
future platform, not just the two that prompted it.

**Why now.** The Foundry observability harvest passed locally and failed
hosted with `InsufficientAccessError` for over a week, and both results were
correct: `DefaultAzureCredential` walks a chain, found Ryan's `az login` on
the laptop and the Entra service principal in Lambda — which had never been
granted `Log Analytics Reader` on the workspace. Nothing was misconfigured
in a way any test could catch, because the green local run was proving that
a *human* had access. The same pass found the hosted harvest had never
registered ADK or Foundry at all, so Aurora held zero rows for two of five
platforms while the local store looked complete.

Three choices worth recording:

- **`override=True`, deliberately opposite to `interop/secret_env.py` (F1).**
  That module's `setdefault` lets an explicitly-set variable win, which is
  right for a hosted runtime an operator may need to poke at. For harvest
  credentials the secret is the single source of truth: a stale value in
  someone's `.env` silently beating the managed one is precisely the drift
  D37 was about.
- **Failures name the principal.** An access denial that does not say WHICH
  identity was refused sends you to re-check the role you already granted on
  the identity you already verified. The client id is not a secret; the
  harvest now reports it on failure.
- **Registering an obs source is half the job.** A source in
  `scripts/obs_harvest.py` with no matching entry in the Lambda's map and no
  client library in `deploy/obs/build_zips.sh` reads as "blocked" hosted
  forever while local looks healthy. The obs rule in plan/07 now says both.

New service identities created under this decision: `a2alab-obs-harvest`
(GCP, `logging.viewer` + `monitoring.viewer`) and `Log Analytics Reader`
scoped to the single `a2a-lab-logs` workspace for the existing Entra SP.
Least privilege by construction, per D37's F3/F6 lesson — the grant follows
the caller, not the union of callers.

Scope note: `.env` remains the *deploy-time* source for these values
(`deploy/obs/deploy_harvest.sh` reads it to populate the secret, and the ADK
container's Entra SP is deployed from it). What changed is the *runtime*
path — no process authenticates as a person.

## 2026-07-26 — D40: Cross-cloud agent identity — federate, never key

**Context.** The ADK fan-out orchestrator (WS8) runs inside a Vertex AI Agent
Engine container and must reach three clouds: another Agent Engine (Google),
Foundry's incoming A2A (Azure), and a Bedrock AgentCore runtime (AWS). The AWS
leg is the hard one and not by accident — AgentCore's data plane is SigV4-only,
with **no public HTTP endpoint**, so unlike the other two there is no
bearer-token path to fall back on. The container has to hold an AWS identity.

**Decision.** No cloud credential is ever placed in an agent container as a
long-lived secret. Outbound identity is obtained one of two ways, and
`src/interop/cloud_auth.py` is the only place either is constructed:

1. **A service principal the platform already scopes** — Azure gets an explicit
   `ClientSecretCredential`, never `DefaultAzureCredential` (D39's rule; a chain
   that can find a developer login proves a human has access, not the service).
2. **Identity federation** where the destination cloud supports it — AWS trusts
   `accounts.google.com` natively, so the container mints a Google-signed OIDC
   token for its own service account and trades it at STS for one-hour
   credentials. No IAM OIDC provider to register, no key to rotate, nothing
   durable in the container.

`deploy/adk/provision_aws_federation.py` creates the AWS half: a role whose
trust policy pins one Google subject and one audience, granting
`bedrock-agentcore:InvokeAgentRuntime` on the two lab runtimes and nothing else.

**Consequences, and the three things that actually cost time.**

- **A target's NAME is not its ADDRESS.** Shipping `A2ALAB_LEG_*_TARGET` to the
  container without the `${VAR}`s those targets expand from produced empty
  endpoints, and an empty endpoint fails as a *network* error. Config absence
  and connectivity failure are indistinguishable downstream; the deploy manifest
  must ship both.
- **Same cloud is not same permission.** The GCP→GCP leg 403'd. Agent Engine
  runs as a Google-*managed* service agent holding
  `reasoningEngineServiceAgent`, which cannot query a sibling reasoning engine.
  "It's all Google" bought nothing; the grant is explicit
  (`roles/aiplatform.user`) like any other.
- **AWS remaps Google's audience claim, and says nothing when you get it
  wrong.** Service-account tokens carry `azp`, and per the IAM condition-keys
  reference that makes `accounts.google.com:aud` match **azp** while the
  audience lands on `accounts.google.com:oaud`. The intuitive policy — pin
  `:aud` to the audience you requested — fails with a bare `AccessDenied` that
  names no key and is indistinguishable from a wrong `sub` or a propagation
  delay. Pin `:oaud` + `:sub`.

**Corollary that generalises past this decision: an error must have a path out
that does not pass through a model.** These failures first reached us through
the orchestrator's synthesiser, which faithfully paraphrased the raw
`AccessDenied` that named the caller's own OIDC claims into *"an
InvalidConfigError related to its CA bundle configuration"* — true,
unactionable, and unfixable. Leg markers now also print to container stdout,
where the raw `AccessDenied` (and its one-line fix) is legible. Anything you
intend to debug from cannot be relayed by an LLM.

Applies to every future platform: a new agent that must call another cloud gets
a federated identity or an explicitly-constructed service principal, added to
`interop/cloud_auth.py`, never an access key in `env_vars`.

---

## 2026-07-26 — D41: The fan-out legs become remote MCP tools, and the model schedules them

**Context.** The CMA fan-out orchestrator's three business units were one
`custom` tool. On Managed Agents that means the HOST executes it, which cost two
things WS7 exists to recover. It needed a laptop attached to the session for the
whole run — the same constraint as the D16 async brief, and the reason WS7 lists
a hosted watcher. And it was not agentic in any load-bearing sense: with a single
tool the model's only decision is *when* to fan out; the order and the
parallelism were `asyncio.gather` in our code. Writing "call unit 1, then unit 2"
is a program with a language model in it.

**Decision.** Each business unit is its own tool on a **remote MCP server**
(`src/fanout_mcp/`, a Lambda behind API Gateway — the D23/D28 pattern, since the
org SCP denies `lambda:AddPermission` and rules out Function URLs). MCP tools
execute on Anthropic's orchestration layer, so the session needs nothing
attached, and the model chooses which units to call, in what order, and whether
to issue them together.

**The host-side variant is kept as a deliberate control, not deprecated.** Same
agent id, two tool inventories selected per run through `agent_with_overrides`
on `sessions.create` — a tool inventory is not something a prompt can change.
One agent rather than two on purpose: two would drift, and the experiment's
claim is that the only difference between the runs is where the tools execute.

**Measured on the first live run** (trace `ede9e3bc`, session `sesn_01VrSn52`):
the model issued **all three units in a single turn** — `parallel — turn 1:
consult_logistics + consult_commercial + consult_customer_operations` — 3/3
units, 50.5s wall, and it reported its own coverage correctly ("Coverage: 3 of
3 units") with every claim attributed to the unit that made it.

That last part was the open question. The host-side tool ends its result with
`[fan-out coverage: n/3]`, computed by code that knows how many legs exist;
three independent tools have no such vantage point, so nothing but the model
knows whether it called all three. We stated the roster in the prompt and asked
it to reconcile — and it did. **Coverage accounting survived being moved from
code into the model, on this model, with the roster stated.** That is a
measurement, not a property to assume, and the exit code checks it rather than
trusting the prose.

**What it costs.** The legs now run inside an HTTP request/response, so they
inherit API Gateway's **29s integration timeout** — not raisable for HTTP APIs
(AWS's >29s support covers Regional and private REST APIs only; a quota request
is filed). Per-leg budget is 25s through this path against 120s host-side. Warm
legs measure 1–13s and fit; a cold platform does not, and is reported unavailable
by the existing partial-failure contract. **Moving a tool from the host to the
orchestration layer imposes a request budget on work that previously had none** —
worth stating plainly, because nothing about the MCP protocol says so.

**Also settled here: AWS→GCP federation** (`interop/cloud_auth.py`). The Lambda
holds no Google key; google-auth signs a `GetCallerIdentity` request with the
function's ambient role, Google replays it at AWS STS, then impersonates a
service account. This is D40 in the mirror, and the asymmetry is the finding:
AWS trusts `accounts.google.com` natively and needs one role, while Google needs
five objects — pool, AWS provider, attribute mapping, attribute condition,
impersonation binding — before it will trust AWS at all. "Keyless federation"
costs very different amounts depending on direction, and Google's side is where
the identity is *shaped* rather than merely accepted.

---

## 2026-07-26 — D42: Chips have two tiers — the vendor tier names who operates the cloud

**Context.** The console's platform chips grew one per tag with no rule about
what a chip *is*, and the inconsistency showed on the vendor tier: `aws`,
`openai`, `ms-foundry` and `google-adk` name companies or their clouds, while
`claude` names a model. It read fine in isolation and wrong in a row.

**Decision.** Two tiers, one rule. **Tier 1 names who operates the cloud** —
`anthropic`, `openai`, `google-adk`, `ms-foundry`, `aws`. **Tier 2 names which
product or model runs on it** — `managed-agents`, `agent-sdk`, `agent-engine`,
`gemini`, `gpt-5-mini`. So the vendor chip reads **anthropic**, not `claude`;
Claude is a model and belongs on the tier where the lab already distinguishes
Managed Agents from the self-hosted SDK.

The argument that settles it is the mirror: picking `claude` for tier 1 commits
you to `gemini` for Google's, which nobody would defend. The same test applies
to marks — **Google ADK and Agent Engine wear the Google Cloud mark, not the
Gemini spark**, because a model's mark on the vendor tier is the same category
error in pictures.

**Scope.** Display only. `claude` remains the tag id in `config/scenarios.yaml`,
the CSS class, and the hue — the rename lives in one `CHIP_LABELS` map, so no
config, no styling and no test moved with it.

**Chips and marks are different instruments, and the subsection headers take
marks.** A chip is a labelled category; a vendor mark is recognition at a
glance. The Experiments group headers ("Claude - Agentforce") get the same
inline marks the experiment cards already use — the pair is legible from the
title itself, so a row of chips restating it was redundant furniture. Marks
follow the same tier rule as labels: the platform name takes the operator's
cloud mark, the model name takes the model's. One exception, by observation
rather than rule: `AWS` earns a mark only in "AWS Strands", never bare — the
"Claude (AWS)" in a scenario title says where the Claude end is hosted, and a
mark there competes with the Anthropic one two words earlier.

**Applies to new platforms.** A new platform contributes a tier-1 chip naming
its operator and tier-2 chips for whatever product and model it runs — not one
chip carrying both.

---

## 2026-07-27 — D43: Environment identity is configuration, not content — and the API is the boundary

**Context.** D39 made AWS SSO the lab's only human login and put every platform
credential in Secrets Manager. One file never complied: `.env` — every
platform's keys, the account ids, the project ids, in plaintext, on one laptop.
Separately, the repo is public and named the employer-provided AWS account, its
SSO profile, and the SSO domain, which is the string that actually identifies
the company.

**Decision.** Four changes, taken together because any one of them alone makes
the others more dangerous.

1. **`.env` moves into Secrets Manager** (`scripts/env_sync.py pull|push|diff`,
   secret from `A2ALAB_ENV_SECRET`). Onboarding is clone → `aws sso login` →
   `pull`. `.env.example` stays the checked-in contract; only values move, and
   only to identities IAM already admits.
2. **No environment identifier is hardcoded anywhere in the repo** — account
   ids, project ids, subscription/resource names, SSO profile names. Explicitly
   including `${VAR:-default}` fallbacks, which are hardcodes that only reveal
   themselves on someone else's machine. Shell uses `${VAR:?set VAR in .env}`.
3. **Every AWS deploy proves its target account** (`deploy/aws_preflight.sh`,
   sourced by every script that calls the AWS CLI). Removing the account label
   makes a wrong-account deploy *easier*, so the guard shipped with the scrub.
4. **The console's public surface publishes no identifiers.**
   `/api/scenarios` and `/api/targets` are unauthenticated and carried vendor
   console deep links containing the Salesforce my-domain, the GCP project and
   an Azure tenant id. Links now resolve for signed-in callers only.

**History was rewritten**, not just HEAD: `git filter-repo` over 10 commits,
then a force-push. That was affordable **only because the repo had one clone, no
forks and no CI** — recorded as a fact about this repository, not a
recommendation. The durable control is the boundary check, which runs over
`git ls-files` and therefore fails before a push, while removing an identifier
is still an edit rather than a rewrite.

**What this cost, honestly.** Four judgment calls, all reversible:
`A2ALab_GCP.externalCredential-meta.xml` is now gitignored (it embeds the
project id in a service-account email and cannot read `.env`), so that
deployable metadata is no longer version-controlled; the GCP project id remains
in git history because only the AWS identifiers were rewritten; component deep
links are invisible to the public landing page; and `.env` now has two homes
that must be kept in step, which `diff` exists to make cheap.

**The distinction worth carrying forward:** the same identifier can be
load-bearing in one place and decoration in another. `?tid=` on a portal URL is
a sign-in hint the browser does not need — stripped. `AZURE_TENANT_ID` in
`.env` authenticates the Entra service principal — kept. The test is whether
anything stops working without it, and answering that is the whole job.

---

## 2026-07-27 — D44: Report consumption in the units the vendor bills, and let the agent explain the movement

**Context.** WS9's telemetry section answered "what did the lab cost to build",
and answered it wrong in a way nothing could catch. The harvest had stored four
token buckets since it was written — uncached input, cache read, cache creation,
output — and `/api/build-telemetry` returned two of them. One harvested day
rendered as *120K input tokens* on a workload that had processed *4.42M prompt
tokens*: a 36x understatement, on exactly the workload shape (long agent
sessions, heavy caching) the section exists to measure. Nothing errored. The
number was smaller than reality and entirely plausible.

**Decision.** Three parts, one principle — *report in the units the vendor
bills, and never in units it does not*.

1. **Four buckets, never one.** The API's unit of account is not "tokens"; it is
   four separately-billed categories. `input_tokens` is the **uncached
   remainder**, not the prompt — the prompt processed is `input + cache_read +
   cache_creation`. They bill at roughly 1x, ~0.1x, and 1.25–2x, so a summed
   "tokens" figure cannot be multiplied by a rate. The console shows four tiles
   and a composition bar; `token_note` travels in the payload so no consumer can
   render them without the reason they are separate.
2. **Cost per unit of work is the engineering number; price per unit is a
   contract.** The dollar column is a client-side estimate at list price, not an
   invoice, and on a subscription it is not money that changed hands. That
   caveat is one constant (`BUILD_TELEMETRY_COST_NOTE`) with two consumers, so
   there is nothing to drift.
3. **WS12's cost sentinel is a scheduled Managed Agent** — the first thing in
   this lab that passes all three of the tests the credential analyst failed
   (D22 postscript): it needs **tools** (the delta is a SQL question against the
   obs store, which already has a hosted MCP server), it can genuinely be
   **scheduled** (collection runs in the harvest Lambda, not on a laptop), and
   it needs **state** (week-over-week comparison). Its job is to explain the
   *movement*, not to report the figure — the tables already do that.

**Consequences.** Briefs share `lab.obs_briefs` with the observability analyst,
separated by a `kind` column rather than a second table — one store, one reader,
one migration; `save_brief` defaults to `observability` so the deployed nightly
agent, whose prompt predates the column, keeps working unchanged. The sentinel
ships **paused**, like every scheduled deployment here, because a firing bills a
real session. The console's Coding Agents Telemetry section gains the Run /
Details tabbar that Credentials established, rather than a third layout.

**The transferable part is not the dashboard.** It is that the honest answer to
"how much will this cost" separates units-per-unit-of-work (measurable,
improvable, ours) from price-per-unit (contractual, timing-dependent, not ours),
and that a number is only decision-grade when its label means what a reader
assumes. `input_tokens` meant something different from "input" and cost this
project a 36x error that no test, log or alert would ever have raised. Written
up for presentation in `build-notes/claude/10-consumption-and-list-price.md`.

**Addendum, 2026-07-30 — moved from weekly-paused to daily-running.** The
shipped cadence was weekly (`0 7 * * 1`) and paused, so in practice no brief ever
fired on the schedule and the console's newest cost brief was the 2026-07-28
manual one — which read as "not provisioned" to a demo viewer even though the
deployment was healthy. It is now **daily** (`0 7 * * *`, America/New_York) and
**resumed**. The trade-off is explicit: one billed session per day rather than
one per week. That is accepted because the point of the panel is a *fresh* read
each morning, and the sentinel's own rules make a quiet day a two-line brief, so
most firings are cheap. The schedule was changed in place via
`deployments.update` (no recreate — the deployment id, vault and run history are
preserved) and the agent prompt was revised to lead with day-over-day rather than
week-over-week (agent v2). Pause/Resume and an ad-hoc Run now live as buttons in
the console's Coding Agents Telemetry section, reading the deployment's live
status so the control reflects reality rather than the local state file.

---

## 2026-07-27 — D45: The credential store covered one file; the other twenty needed a different answer

**Context.** D39 made AWS SSO the only human login and D43 moved `.env` into
Secrets Manager. Both are about `.env`. Neither touched the rest of the lab's
secret-shaped local state: `.a2alab/lab_jwt_private.pem`, the Cloudflare origin
private key, `f6-eca-wiring.md` (four live Salesforce consumer keys), the two
`*_mcp.json` files that carry bearer tokens, and — outside this repo — nine
other projects' `.env` files and the machine's SSH key. All single-copy, on one
laptop. D43's own build note called the same-machine backup script a stopgap
"while a real answer (chezmoi, or a private dotfiles repo) is chosen."

**Decision.** chezmoi, with age encryption, into a private dotfiles repo
(`~/.local/share/chezmoi`); the tooling and the discovery workflow live in a
second private repo, `~/projects/chezmoi-dotfiles-setup`. Secrets are encrypted
at rest in the repo, so a repo compromise is not a credential compromise. A
launchd job re-adds tracked files daily.

**This adds a second root of trust, deliberately.** D39's rule was one human
login; the age private key is a second one, held in 1Password. That is the
price of covering material AWS SSO cannot bootstrap — including the SSH key
used to reach the very repos that would hold it. Nothing moved *out* of Secrets
Manager: `.env` still lives there, and the encrypted mirror is a second copy,
not a replacement.

**What the classification pass found, which is the transferable part.** Deciding
encrypt-vs-plain required reading contents rather than filenames, and filenames
were wrong four times:

| File | Reads as | Actually holds |
|---|---|---|
| `fanout_mcp.json`, `obs_mcp.json` | MCP endpoint config | live bearer tokens |
| `bridge_host.json`, `cloudflare/acm_arn.txt` | hostname / cert reference | ARNs carrying the AWS account id |
| `f6-eca-wiring.md` | wiring notes, header says "Secrets are NOT here" | four production consumer keys |

Each was true-by-its-own-description and misleading in the way that matters for
handling. Fixed at the source: `deploy_fanout.sh` now says the file it writes is
a secret, and `f6-eca-wiring.md`'s header no longer reads as low-sensitivity.

**And the audit reproduced the thing it was auditing.** The findings write-up
stated the AWS account id in full. It sits in `tmp-docs/` — gitignored, so no
exposure — but `tests/unit/test_no_account_identifiers.py` walks `git ls-files`
and structurally could not have flagged it. The guard's scope is tracked files;
the document describing the cleanup was outside it. Redacted, and recorded here
because D43's fourth piece is the same shape one layer out: **a boundary check
only covers the surface it is pointed at.**

**Operational limit, stated because it will bite.** The daily sync runs
`chezmoi re-add`, which picks up *content changes to already-tracked files
only*. A brand-new secret under `.a2alab/` is silently unprotected until someone
runs `chezmoi add --encrypt` once. Nothing in this repo detects that; the
discovery workflow (`chezmoi-tracking/to-track.md`) is the process answer, and
it is a process answer, not a control. Written up in
`build-notes/claude/09-secrets-and-environment-identity.md`.

---

## 2026-07-27 — D46: A build step that produces an artifact must also own shipping it

**Context.** WS12 was recorded as "code-complete, not provisioned" — one setup
script away from done. Provisioning it found three separate gaps between *built*
and *running*, none of which had failed anything:

1. **The obs MCP zip had no deployer.** `deploy/obs/build_zips.sh` built
   `a2alab-obs-mcp.zip`; `expose_mcp.sh` created the API Gateway and never
   pushed code. The function had been running a hand-deployed bundle from
   2026-07-24, so `src/obs_mcp/tools.py` had been writing the briefs `kind`
   column for a day against a deployed function that knew nothing about it.
2. **The schema migration had no execution path at all.** `observability.pg.DDL`
   gained the `kind` ALTER, and `ensure_schema()`'s only caller —
   `pg_backfill.py` — connects as `lab_writer`, while `lab.obs_briefs` is owned
   by the master role. Every DDL statement failed with `must be owner of table`
   (42501), and the caller caught it and printed *"assuming provisioned"*. The
   column existed in the model, in the writer, and in the reader; it never
   existed in Aurora. `pg_backfill.py` had also been unable to write **rows**
   since the reader/writer secret split — it was running `from_env()`, which is
   `lab_reader`.
3. **The PromQL grant was a comment, not a policy.** `lambda_handlers.py` said
   the harvest role "needs cloudwatch:ListMetrics + GetMetricStatistics". The
   role had neither, and the named pair is wrong besides — AWS documents
   `cloudwatch:GetMetricData` + `cloudwatch:ListMetrics` for the PromQL
   `QueryMetrics` operation. Meanwhile the deployed harvest zip predated
   `coding_source.py` entirely. Aurora held **zero** coding rows while the
   console's local view showed the exporters working perfectly.

**The shared failure mode is that each gap reported success.** The zip built.
The backfill printed row counts. The harvest returned `status: blocked` with the
friendly *"no coding metrics yet — switch the exporters on"* detail, which is
what an unauthorized 403 looks like when the caller assumes empty rather than
forbidden. Three green paths over a feature that did not exist end to end.

**Decision.**

1. **Every artifact a build step produces has a script that ships it.** The
   `--code` half of `deploy/obs/expose_mcp.sh` exists now. A `build_*.sh` with no
   corresponding push is an unfinished deploy path, not a convenience.
2. **DDL is owned by `scripts/pg_migrate.py`, which connects as the table
   owner** (`A2ALAB_PG_MASTER_SECRET_ARN`). `pg_backfill.py` moves rows and no
   longer calls `ensure_schema()` at all. The three identities keep the
   privileges they should have — reader reads, writer writes rows, owner
   reshapes tables — and the migration stops depending on the one identity that
   cannot perform it.
3. **A permission a comment claims is a permission a script grants.** The
   `a2alab-obs-promql` role policy is applied by `deploy/obs/deploy_harvest.sh`
   on every mode, because the failure it prevents is silent.
4. **Do not catch a schema error and call it "assuming provisioned".** That line
   is what converted a hard failure into a year-shaped lie. If a migration
   cannot run, it fails.

**Postscript, same day: fixing (1) immediately exposed a fourth instance.** The
first rebuild of the harvest bundle in two days shipped a `foundry_source` that
now reaches `interop.cloud_auth` (the explicit Azure SP credential, D39) —
a module `build_zips.sh` copies no part of, because the packaging list was
written before `cloud_auth` existed. The import is lazy and inside a function,
so the bundle loaded fine and five platforms reported `ok` while Foundry alone
recorded `No module named 'interop.cloud_auth'`. **A hand-curated packaging list
is itself config that rots**, and it rots silently in exactly the direction this
ADR describes: the artifact keeps building, and only the platform that needed
the missing file notices. Worth remembering that the deploy which *found* this
had been unable to find it for two days, because nothing was pushing the zip.

This is D37's rule — *config no script owns is config nobody updates* — reaching
the two places it had not: build artifacts and database schema. The rule holds
for both, and the tell is identical. **The half that runs on someone else's
computer is the half that rots**, because the local half keeps passing.

---

## 2026-07-27 — D47: Fire-then-poll is a first-class client shape, and the runtime decides whether it helps

**Context.** D41 measured the fan-out legs inheriting API Gateway's 29s
integration timeout — 25s per leg against 120s host-side — and the workaround
was to keep legs fast and report the rest as unavailable. WS11 proposed using
A2A's asynchronous half instead: `SendMessage` MUST return immediately, and
processing MAY continue afterwards.

**What building it found first: there was nothing to build on the server.** The
workstream named `AdapterExecutor.execute()` awaiting the adapter inline as the
blocker. That was wrong. The a2a-sdk's `DefaultRequestHandler` already computes
`blocking = not params.configuration.return_immediately` and, when non-blocking,
returns after the first Task event while a tracked background task drains the
event queue into the task store. The executor is its own producer task, so the
inline await never held the response. **The lab had implemented the asynchronous
lifecycle, switched it on, and then never asked for it** — every call left
`return_immediately` unset. That is the published `a2a-async-at-heart` finding
with a sharper edge: the sync default is not a protocol limitation, and it is
not even a server limitation. It is one unset field on the client.

**Decision.**

1. **`submit()` + `poll()` are first-class on `A2AClient`, alongside `ask()`.**
   Not a replacement — `ask()` stays blocking, because every existing leg and
   every matrix latency number would otherwise change meaning silently.
   `tests/e2e/test_a2a_async.py` asserts both: submit must return inside 0.75s
   against a 2s adapter, and `ask()` must still take the full 2s.
2. **The async half is measured per platform, not read off an agent card.**
   `scripts/a2a_async_probe.py` discriminates on `submit / total`. Recorded:
   the hosted shim and both Foundry agents implement it; Agent Engine
   *appeared* submit-only — it returned a task in 826ms that no tried shape read
   back (`GET /tasks/{id}` → *"A2A version '0.3' is not supported by this
   handler"*), recorded at the time as *cause unresolved*.
   **Correction, 2026-08-11 (WS11 item 12):** the cause was ours. Agent Engine's
   managed handler pins protocol 1.0 and reads a *missing* `A2A-Version` header
   as 0.3 (a2a-python's `@validate_version` + `constants`); the a2a-sdk never
   sends the header, so our header-less poll was rejected as a 0.3 call. Pinning
   `options.protocol_version: "1.0"` on the ADK targets — a per-request
   `A2A-Version: 1.0`, scoped so the 0.3 Agentforce shim is untouched — makes
   fire-then-poll work end-to-end against the managed endpoint, verified live.
   So Agent Engine legs run **async** now; only a genuinely submit-only remote
   (or a no-lifecycle one, like the AgentCore comms leg) falls back to `ask()`.
3. **A polling client on a freeze-between-invocations runtime must poll
   steadily, not back off.** On Lambda the background consumer gets CPU only
   while an invocation is in flight. Submitting and staying quiet for 45s left
   the task WORKING past the ~30s the work takes; it completed after 12 further
   polls at t+67.7s, against 31.1s when polled steadily. **Backing off starves
   the work you are waiting for** — the inverse of ordinary polling advice, and
   a trap for any future orchestrator prompt that tells a model to "check back
   later".
4. **Fire-then-poll on Lambda is not production-shaped until the task store is
   durable.** `InMemoryTaskStore` lives in one warm container and nothing routes
   a later poll back to it. The ceiling is genuinely gone; the durability is
   genuinely missing, and the second is not a reason to understate the first.

**The general result.** The protocol's asynchronous half moves the agent's
runtime off the HTTP request, which is what a request/response gateway actually
constrains — 31.1s of work with a 1.18s longest request, under a 29s limit. But
*where* that background work runs decides whether it progresses on its own. An
always-on host (Foundry, the Fargate bridge) computes while nobody is watching;
a scale-to-zero function does not. **The protocol dissolves the request ceiling;
it does not conjure compute.** Same shape as D41's finding that where the tool
runs decides who orchestrates — here, where the *task* runs decides whether
asynchrony buys anything.

## 2026-07-28 — D48: A hosted service that can serve without its credential must refuse to start

**Context.** WS13 item 1 put the console on ECS Fargate behind the bridge's
ALB. The deploy script was written 2026-07-28 from the proven
`deploy/bridge/deploy_bridge.sh` and, per D46, was explicitly recorded as
*written, NOT run*. It ran clean on the first attempt: image pushed, secret
created, listener rule added, service stable, `/healthz` 200 through the ALB
with a Host header. Every check the runbook asked for passed.

The console was nonetheless serving **every** `/api` surface to an
unauthenticated caller, and accepting a deliberately wrong bearer token.

**Why the checks missed it.** Three independent gaps composed, and none of them
is visible from a healthy container:

1. `deploy_console.sh` wrote `a2alab/runtime/console` to Secrets Manager and
   passed `A2ALAB_RUNTIME_SECRET_ARN` on the task definition — but the console,
   unlike the bridge, never called `load_secret_env_and_log`. The secret was
   created, shipped, and never read. A perfect D46 repeat in a new shape: the
   artifact existed, the wiring did not.
2. `TokenAuthMiddleware` treats an absent `A2ALAB_TOKEN` as *auth is off*. That
   is right on a laptop — the alternative is making local development need AWS —
   and catastrophic behind a public load balancer.
3. Verification used a *valid* token and got 200. A valid token proves nothing
   when the failure mode is that all tokens are accepted. **The test that finds
   this is the negative one**, and it costs one extra curl.

**Decision.**

1. **Fail closed on the hosted path.** If `A2ALAB_RUNTIME_SECRET_ARN` is set
   (the container's own statement that it is hosted) and `A2ALAB_TOKEN` is
   still unset after the secret load, the console exits rather than serving.
   The middleware's open-when-unset behaviour is deliberately left alone: the
   fix belongs where "am I hosted?" is knowable, not in the shared middleware.
   `tests/unit/test_console.py` asserts both halves — hosted-without-token
   exits, local-without-token still starts.
2. **Verify auth with the negative case.** A deploy is not verified until an
   unauthenticated request and a wrong-credential request have both been shown
   to fail. Recorded here because the positive test passed on a wide-open
   console and read as success.
3. **Env derivation cannot see through a constant.** The task-definition env is
   derived by scanning `os.environ["LITERAL"]` in `src/`. `observability/pg.py`
   reads `os.environ.get(SECRET_ARN_ENV)`, so `A2ALAB_PG_SECRET_ARN` was never
   shipped and `PgClient.configured()` was False — `/api/obs/briefs` said so
   outright while `/api/traces` just returned `[]`. Aurora vars are now set
   explicitly, as `deploy_bridge.sh` already did. A heuristic that silently
   under-collects needs a loud consumer, not more regex.
4. **Secret-shaped names are excluded by rule, not by list.** The enumerated
   exclusion predated `SF_CLIENT_ID_OBS`, `SF_CLIENT_SECRET_OBS` and
   `A2ALAB_FANOUT_MCP_TOKEN`, so all three landed in cleartext on the task
   definition — the exact exposure the runtime secret exists to prevent, and
   the same defect is still live on the bridge (F1 follow-up). Now any
   `SECRET|TOKEN|KEY|PASSWORD` variable is treated as sensitive unless it ends
   `_ARN`, since an ARN names a secret rather than being one.

**Consequence.** The first hosted run of a component is not a formality that
confirms a written script; it is the first execution of code paths no test
covers, and it should be scheduled as work. D46 said building is not
deploying. This says deploying is not verifying.

## 2026-07-28 — D49: One store for observability, and one place that chooses it

**Context.** Asked why the hosted console's Observability section was empty, the
honest answer was that it had never been reading the store the lab writes to.
Two selectors existed with **opposite defaults**:

- `scripts/obs_harvest.py` chose Postgres only when `A2ALAB_OBS_STORE=postgres`,
  defaulting to sqlite. That variable was commented out in `.env`, so **local**
  harvests filled `traces/lab.db`.
- The hosted harvest Lambda sets it, so **its** harvests filled Aurora.
- The console's `_obs_store()` returned `ObsStore()` — sqlite — unconditionally,
  ignoring the variable entirely.

So the dashboard rendered the laptop's copy (382 sessions) while the
authoritative one filled up unseen (479 sessions), and the two drifted for as
long as both harvests ran. Nothing errored. The numbers were simply the wrong
ones, and no test could see it because the divergence lived in configuration.

Hosting the console turned the silent version loud: a container has no
`traces/lab.db`, so the section was empty rather than stale.

**Decision.**

1. **Postgres is the source of truth** for the observability section — storage,
   the dashboard, and the analysis briefs the Managed Agent writes. `sqlite`
   remains selectable (`A2ALAB_OBS_STORE=sqlite`) for working on a harvested
   snapshot with no AWS session, and remains the fallback when Postgres is not
   configured so a fresh checkout still runs.
2. **One function chooses.** `observability.make_obs_store()` is the only
   selector; the console and `obs_harvest.py` both call it. Two call sites with
   two defaults is what caused this, and the fix is not "set the variable" —
   it is having one place where the question is answered.
3. **`PgObsStore` grew the read side it never had**: `summary`, `list_sessions`,
   `list_events`, `session_callers`, `session_lab_traces`, `lab_traces_for`.
   It had only ever implemented the harvest's write path plus briefs and state,
   which is why `/api/obs/briefs` worked while everything beside it was empty —
   that one endpoint reached for `PgObsStore` directly and bypassed the
   selector.
4. **Two of the six cannot be written the obvious way.** The RDS Data API
   refuses any result over **1 MB**:
   - the rider joins matched ~3.6 MB of `raw_json`, so extraction moved **into
     SQL** (`substring(... from ...)`) and only the short captured value crosses
     the wire. The Postgres and Python patterns are asserted equal by a test,
     because two dialects of one rule is exactly the shape that drifts.
   - one session's events measured **2.43 MB**, so `list_events` pages itself,
     with the page size derived from the widest row in that session rather than
     guessed — payload sizes differ by two orders of magnitude between
     platforms.

**Consequence.** The hosted console now reports 5 platforms, 200 sessions, 35
caller riders and 29 lab-trace riders, all from Aurora. The general lesson is
narrower than "use one store": a fallback that silently succeeds is worse than
one that fails, because it produces a plausible answer from the wrong source.
Both of this decision's fixes are really the same fix — make the choice once,
and make the wrong choice impossible rather than merely unlikely.

## 2026-07-28 — D50: A sign-off is durable or it is not a sign-off

**Context.** Insight approvals were written to `config/insight_reviews.yaml`,
beside the claims they govern, where they are diffable — the right home while
the console ran on a laptop. Hosting it made that file a layer of the container
image: a sign-off made in the deployed console was written to a filesystem that
does not survive a restart, and it never reached the repo. No error, no trace,
and three insights were sitting in `review: required` waiting to be approved.

An approval is a named human act on a public claim (D38). Losing one silently is
the worst available failure for it — worse than refusing to record it, because
the reviewer believes the job is done.

**Decision.** `lab.lab_state` is the store when Aurora is configured; the file
remains the store on a laptop and the diffable artifact in the repo.
`scripts/insight_reviews_sync.py pull|push|diff` moves the record between them —
`pull` after signing off, then commit.

Two details that are the point rather than incidental:

1. **The store write is not wrapped in a swallow-everything.** Every other
   Aurora read in the console soft-fails to a local source, correctly. A write
   must not: a green tick over an unsaved approval is the exact bug this exists
   to fix, so a broken store surfaces as a 500.
2. **An explicit path is never answered from the store.** The sync script
   compares the two copies; if a caller naming a file got the store's answer,
   `diff` would compare the store with itself and always report "in sync".

## 2026-07-28 — D51: Eleven faces, one process, addressed by path

**Context.** Nine cells in `config/targets.yaml` pointed at `localhost:80xx` —
Claude and OpenAI's MCP/A2A servers, the Lab Guide's three, both Agentforce
shims. Inside a container `localhost` is the container, so every one failed from
the hosted console and the lab still needed `run_local.sh` on a laptop to
exercise a protocol comparison. This was the last runtime dependency on the
operator's machine, and the operator's requirement was that there be none.

**Decision.**

1. **One process, not nine services.** Every face is an ASGI app that
   `interop.adapter.build_app()` already returns without running a server, so
   nine Fargate tasks (~$80/month) would have bought nothing over one. It also
   sidesteps ECS's limit of **five target groups per service**, which nine
   separately-addressed faces would have hit — a constraint that would have
   forced two services purely to satisfy the addressing scheme.
2. **Paths, not nine hostnames.** Host-based routing is what the console uses
   and would have worked. But each hostname is a DNS record a person creates by
   hand, so it is nine records and nine listener rules against one of each, for
   no behavioural difference. The faces answer at
   `https://<faces host>/<target-name>/...`, and the mount prefix IS the target
   name so a failing cell maps to a URL without a lookup table.
3. **The hosted twins are the same objects.** Same adapters, same `build_app`,
   same auth middleware — only the address differs. A face that behaved
   differently hosted would make the protocol comparison meaningless, and the
   comparison is the lab's subject.

**What the work actually cost, which was not the mounting.** Starlette's `Mount`
does **not** run a mounted app's lifespan, and FastMCP starts its
streamable-HTTP session manager there. Every MCP face resolved its route
perfectly and then answered `RuntimeError: Task group is not initialized`. The
parent app now enters each sub-app's lifespan explicitly, reaching through two
of our own ASGI middlewares to find the object that owns it. The lesson
generalises past MCP: **mounting an ASGI app moves its routes, not its
startup** — and the failure appears only on a real call, never on a route check.

The A2A cards needed the same kind of care for the opposite reason: they
advertise an *absolute* URL that a client calls back, and a mounted app cannot
infer its own prefix. They are told their public origin through the same
variable `targets.yaml` expands, so the address advertised and the address
clients are sent to cannot drift.

## 2026-07-28 — D52: The watcher is a loop, so it is a service — not the Lambda the plan assumed

**Context.** WS13 item 3 was written as "hosted watcher — EventBridge Lambda
servicing Managed Agents custom tool calls". It was the last runtime dependency
on the operator's laptop: Anthropic's cron fires a brief session autonomously,
the session then **stalls** awaiting the result of a host-side
`save_account_brief` tool (Salesforce credentials never enter the managed
sandbox, D16/D27), and something has to be watching to service it. That
something was `python -m briefs --watch` inside `scripts/run_local.sh`.

**Decision — a small ECS service, reusing the faces image.** The plan's shape
was assumed before anyone looked at the work. Three things argued against the
Lambda:

1. **The work is a poll loop**, not an event. EventBridge would have imposed a
   schedule on something whose natural form is `while True: poll; sleep`.
2. **It would have needed a third zip** carrying the Anthropic SDK, httpx and
   the Salesforce client — another bundle to build, ship and keep in step,
   which is precisely what D46 is about. The faces image already contains this
   code and every dependency it needs.
3. **It serves nothing**, so it needs no ALB, no target group, no listener rule
   and no ingress at all — a security group with egress only. ~$4/month at 0.25
   vCPU.

So the watcher is the faces image with a different command. Recorded because
the plan's guess survived unexamined into three documents, and the cost of
following it would have been a whole packaging path built to satisfy a word.

**The two file dependencies that actually made it laptop-bound**, neither of
which the plan mentioned:

- `.a2alab/brief.json` — the provisioned ids. Configuration rather than secrets,
  so the environment now supplies them and wins over the file.
- `.a2alab/brief_state.json` — **the set of sessions already serviced**. This is
  the one that matters. In a container it dies with the task, and the next poll
  re-delivers every brief still listed in recent deployment runs: duplicate
  `A2ALab_Account_Brief__c` records in a **production org**. It now lives in
  `lab.lab_state` (D50's table), and the write is deliberately not soft-failed —
  a lost write means a double delivery, so it must surface.

**Verified on first run:** the hosted watcher loaded four credentials from
Secrets Manager, attached to deployment `depl_01C6…`, and immediately picked up
a scheduled session that had been idling with no watcher — which is also the
proof of the design's forgiveness: nothing is lost while it is down.

## 2026-07-28 — D53: Excluding a credential is not relocating it, and the issuer holds the key

**Context.** The hosted console rejected every login with "wrong user or
password", for both personas, using the passwords in `.env`. Two independent
faults, and the second was hidden behind the first.

**Fault 1 — the passwords were deleted, not moved.** D48 replaced the deploy
scripts' enumerated secret-exclusion list with a rule: any
`SECRET|TOKEN|KEY|PASSWORD` variable is kept off the task definition. That is
right, and it correctly caught `A2ALAB_OPERATOR_PASSWORD` and
`A2ALAB_VIEWER_PASSWORD` — which no previous list had named. But the *other*
half of the pattern is the secret's `keys = [...]` list, and it was not widened
to match. A credential excluded from the plain environment and added to nothing
simply ceases to exist. The container held no passwords, and
`identity.authenticate` compared the supplied one against `""`.

**Fault 2 — the issuer had no signing key.** `identity.py` had an env route for
the **public** half of the lab JWT keypair and none for the private, on an
explicit and reasonable premise: *containers have no keypair and must never hold
the signing key*. That premise holds for a seam that only **verifies** a token.
It does not hold for the console, which **issues** them at `/api/login`.

With no private key in the environment, `_private_key()` fell through to
`ensure_keypair()`, which generated a fresh RSA pair into the container's own
ephemeral filesystem. The container then signed with that key and verified
against the configured public one. The observable behaviour is the worst
available: **login succeeds and returns a token**, and every subsequent request
401s, with `InvalidSignatureError` swallowed two layers down by a deliberate
never-raise in the auth middleware.

**Decision.**

1. **Both halves of the keypair travel in the runtime secret**, and
   `_private_key()` reads `A2ALAB_JWT_PRIVATE_KEY` first. The rule is now: a
   seam that only verifies gets the public half; **an issuer gets both**.
2. **A pattern-based exclusion must be paired with the relocation.** Whenever
   `is_secret()` starts catching a new variable, that variable belongs in the
   secret's `keys` list in the same change. The two lists are one mechanism.
3. **Failing closed on the credential is better than failing closed on the
   request.** `ensure_keypair()` generating a key for a container is a silent
   substitution of a wrong answer for a missing one. It is left in place for
   local development, where it is correct and convenient, and the hosted path
   now supplies the key explicitly.

**Why it took three attempts to see.** Each fix was deployed with
`--skip-build`, which rewrites the task definition and the secret but **not the
image**. So the environment was right and the code reading it was a build old —
including `PRIVATE_KEY_ENV`, which did not exist in the running image at all.
The diagnosis only landed after running the deployed image locally and finding a
`lab_jwt_private.pem` the container had written for itself. This is now a
convention in CLAUDE.md and a row in plan/10-operations.md: **when a fix does not
take effect, check the image before re-reading the code.**

**Consequence.** `plan/10-operations.md` exists as of this decision — the
procedures for rotating these credentials had no home, and the reason a rotation
needs a redeploy (the per-seam secret is built by the deploy script, not by
`env_sync`) is worth writing down next to the procedure rather than rediscovering.

## 2026-07-29 — D54: The harvest button fires the Lambda that already does the harvest

**Context.** The console's Harvest button reported
`Harvest failed: SyntaxError: Unexpected token '<', "<!DOCTYPE "...`. That is
not a harvest error — it is a browser parsing an HTML page as JSON. Measured
against the load balancer directly: `POST /api/obs/harvest` returned **HTTP 504
in 120.18s**, the ALB's own timeout page. A full sweep takes longer than the
ALB's 120s idle timeout.

Raising the timeout does not fix it. Cloudflare's proxy limit sits below the
ALB's, so the ceiling would simply move to one the lab does not control, and the
same failure would return as a 524. **A request that cannot finish inside the
front door's budget is the wrong shape, not the wrong setting** — the same
conclusion WS11/D47 reached about A2A.

**Decision.** `/api/obs/harvest` invokes the **existing** `a2alab-obs-harvest`
Lambda with `InvocationType: "Event"` and returns `started_at` immediately; the
console polls `lab.obs_harvest` for a `last_harvest_at` newer than that. The
in-process sweep stays for local development, where nothing is timing the
request out.

**Delegating fixed two faults nothing else had caught**, and they are the
better argument than the timeout:

1. **The console harvested four platforms; the Lambda harvests six.** Foundry
   was never in the console's `sources` dict at all — despite the comment above
   it saying "the five agent platforms". The button claimed "harvested from all
   platforms" and never touched Foundry.
2. **ADK could not work from the console at all.** It failed with
   `DefaultCredentialsError`, because the GCP service-account key lives in the
   harvest secret and is materialised by `observability.credentials.prepare()`
   — which the Lambda calls and the console does not. The console container has
   no Google identity for Cloud Logging, so that cell was never going to
   succeed however long the request was allowed to run.

**Consequence.** The button now does less work in the web app, not more: the
console asks the component that owns the job to do it. The general rule is
worth keeping — *when a hosted seam already performs a job on a schedule, a UI
that wants it on demand should invoke that seam, not reimplement it in the
request path.* The reimplementation had silently drifted to two-thirds of the
platforms and one broken credential.

## 2026-07-29 — D55: A mode remap must not change what an experiment IS

**Context.** The operator asked whether the two Claude↔Agentforce experiments
were still using the **Managed Agent**, or had quietly become the self-hosted
AgentCore twin. They had.

`config/targets.yaml` carried `modes.hosted: claude-rest → claude-agentcore`.
That was correct when written: the protocol faces ran only on a laptop, so in
hosted mode AgentCore was the *only* reachable Claude. Hosting the faces (D51)
made it wrong the same day, and nothing failed — which is the problem.

Proven from a trace hop rather than argued: `claude-rest` resolved to
`claude-agentcore (agentcore-http)` and the response carried
`"raw": {"backend": "sdk"}`. So `claude-to-agentforce` (titled *Claude Managed
Agent → Agentforce*) and `claude-aws-to-agentforce` ran **the same backend**,
while the entire purpose of the pair is to compare Managed Agents against
self-hosted. The lab was showing two cells of one thing and calling it a
comparison.

**Decision.**

1. **Hosted mode maps a face to its hosted TWIN, never to a different
   implementation.** `claude-rest → claude-rest-hosted` and
   `openai-rest → openai-rest-hosted`, both served by the faces container,
   which runs `CLAUDE_BACKEND=managed`. The AgentCore cells keep their own
   scenarios and their own names.
2. **A mode entry may change an address. It may not change a backend, a
   platform, or a protocol.** Those are what the experiment *is*; the mode
   switch is about where it runs. A remap that crosses that line converts an
   honest matrix into a false one silently, because every cell still passes.
3. Two tests pin it: hosted mode may not send the Managed Agent cell to the
   self-hosted runtime, and every remap must name targets that exist.

**Verified after the fix:** `claude-rest` reports `backend=managed`,
`claude-agentcore` reports `backend=sdk`.

**The lesson is about timing, not YAML.** This remap was right for three weeks
and wrong from the moment a better option existed. Nothing re-examines a
workaround when the thing it worked around goes away — so when a capability
lands, the compensations made in its absence are part of the change.

## 2026-07-29 — D56: One table, two authors, and the reader must say which one it wants

**Context.** The operator read the Observability section's analysis brief and
asked why it only discussed **coding-agent telemetry** and nothing about the
lab's own experiments. It was not the observability analyst's brief at all. It
was the **cost sentinel's**, and build cost is exactly its subject.

`lab.obs_briefs` is deliberately one table with a `kind` discriminator — WS12
settled that rather than adding a second table and a second migration. The cost
endpoint (`/api/cost-brief`) filtered on `kind='cost'` from the start.
`/api/obs/briefs` called `list_briefs()` with **no kind at all**, so it returned
whatever was newest across both authors. The moment the sentinel wrote a brief,
the Observability panel started showing it.

**Two failures compounded, and the second is the one worth remembering.**

1. The panel rendered another agent's work under its own heading.
2. **It hid the real state.** The observability analyst's last brief was
   **2026-07-18** — eleven days earlier — because the analyst is a *paused*
   deployment with **no cron**, run only on demand. An empty panel would have
   said so. A panel showing somebody else's fresh brief said the opposite.

**Decision.**

1. `/api/obs/briefs` asks for `kind='observability'`, importing the constant
   from `observability.pg` rather than restating the string.
2. **Both panels name their author and their subject in the header**, and each
   says the other exists. When two producers share a store, a heading that says
   only "Analysis brief" is ambiguous by construction — the reader cannot tell
   whether they are seeing the wrong brief or the right one saying something
   surprising.
3. A test pins the filter.

**The wider point, which is why this got its own decision.** A shared table with
a discriminator is a good design and the lab keeps it. What it costs is that
**every reader must be explicit** — an unfiltered read is not a neutral default
but a silent choice to show whatever arrived last. That failure mode is
invisible while only one producer is writing, and appears the day the second
one does, in a place nobody was looking at that moment.

Recorded alongside `plan/09-deployment-map.md` **L5.7**, the inventory of
scheduled and long-running processes, which exists because this is the second
time in two days that something's *state* — paused, unscheduled, or quietly not
running — was invisible until a person asked a direct question about its output.

## 2026-07-29 — D57: The console canvas template — a thing, and what is behind it

**Context.** The console had grown seven canvas types (`experiment`, `obs`,
`insights`, `arch`, `build`, `creds`, `trace`) with two different ideas of
structure. Experiments had it right — a **Run** tab showing the thing and a
**Details** tab explaining the call path, the planned narrative and the real
agent assets. Everywhere else, provenance was either missing or crammed into
the same pane as the content.

That is not a cosmetic problem. This lab's subject is *how these platforms
actually behave*, and a panel that shows a number without saying where the
number came from is the exact failure the honest matrix exists to prevent. Twice
in two days a reader could not tell what they were looking at: a cost brief
rendered under an observability heading (D56), and an empty dashboard that meant
"paused agent" but looked like "no data".

**Decision — every area of the console follows one template.**

1. **Nav → canvas.** A section is reached from the Control Panel sidebar and
   owns the main canvas. One `view.type` per section.
2. **Top tabs name the THINGS in that section**, as peers. Observability is
   `Dashboard | Observability Analysis | Cost Analysis` — not one "briefs" tab
   with kinds nested inside it. If two things are produced by different
   processes, they are peers, because nesting implies one is a facet of the
   other and readers believe it.
3. **Every tab carries a `Details` sub-tab**, the shape experiments already
   used. The canvas shows **the thing**; Details answers **where the thing came
   from**:
   - what produces it (which agent, script, Lambda or schedule — by name),
   - how it reads its inputs and with what identity,
   - where the output is stored (table, column, bucket),
   - what BOUNDS it — the limitation that stops it saying more,
   - and the caveat that must travel with the numbers, if there is one.
4. **Details is markdown**, so `linkifyDecisions` turns `D<n>` and `plan/*.md`
   into chips for free. **Cite real refs** — the mechanism renders only
   references that exist, and an explanation citing nothing produces no chips.
5. **An empty state explains itself.** "No briefs in the last 7 days — the
   analyst is a paused deployment, so it only runs when you press Analyze" is
   information. A blank panel is a bug report waiting to be filed.
6. **A tab opens on its content, never on its Details.** Switching tabs resets
   the sub-tab; Details is a question the reader chooses to ask.
7. **State is `view.type` + a per-section tab + a per-tab sub-tab**, and the
   render cache key includes all three — or switching a sub-tab silently shows
   the previous pane.

**What this is really enforcing.** The lab publishes claims, and a console that
shows results without provenance is asking to be trusted rather than read. The
Details pane is where a visitor finds out that OpenAI has no list-executions
API, that the cost figure is a client-side estimate at list price, that the
analyst has been paused since the 18th. Those are the interesting facts. The
template exists so that adding a section means being asked, structurally,
"and where does this come from?"

**Applies to new work.** A new area of the console starts as: one `view.type`,
peer tabs for its things, a Details pane per tab, and an empty state that says
why. Recorded in CLAUDE.md as the rule to follow rather than a thing to
rediscover.

---

## 2026-07-29 — D58: The board is generated from the plan, one way

**Decision.** The Jira board (`A2A` — a **space** in the current UI, still a
`project` in the REST API and JQL, which is why `JIRA_PROJECT_KEY` reads the way
it does) is **generated** from
`plan/07-workstreams.md` by `scripts/jira_sync.py`, in one direction only. The
plan stays the source of truth for scope; `plan/00-decisions.md` stays the source
of truth for reasoning; Jira is a delivery *view*. Nothing reads Jira back into
the repo, and `plan/11-delivery.md` records the mapping.

**Why one way.** Two-way sync sounds like the generous option and is the
expensive one: it makes a status editable in a place the repo cannot see, and
the console renders the plan, not the board. A workstream marked done in Jira
and nowhere else would show as done to a person looking at the board and open to
everyone looking at the lab — which is the drift this project already spends a
CLAUDE.md rule and a sweep workflow trying to prevent. One direction means the
board can be wrong only by being stale, and the fix for stale is re-running the
importer.

**What the importer refuses to do**, because each refusal was a real temptation:

- **No issue per ADR.** There are 58 of them and a decision is not a unit of
  work. They ride as `adr-D<n>` labels, so a closed story still names the
  decision that justified it.
- **No sprints.** A sprint is a time box, a workstream is a scope box, and
  fourteen one-workstream sprints would describe a cadence that never existed.
- **No stories invented from prose.** The plan records work in two shapes — a
  work-items table (WS13–15) and a statused numbered line (WS1–WS12) — and
  narrative sections are left alone. Eight workstreams therefore import as epics
  with no stories, several of which shipped. Splitting their prose into tickets
  would manufacture granularity the work never had.
- **No epic closed by reading English.** An epic closes only when it has stories
  and all of them are done. "Everything that does not need AWS is done" (WS9)
  and "PROVISIONED … exit criteria are not met yet" (WS12) both contain the word
  *done*, and neither means finished. Shipped-but-narrative workstreams stay
  open, which is the safe direction to be wrong in: an open epic carrying its
  verbatim status invites a read, a wrongly-closed one buries what is left.

**Credential.** A user API token, not the organization admin key that was tried
first — the admin key authenticates to the org admin API rather than Jira's
issue API, and administering an Atlassian organization is far more authority
than writing issues needs. The board records what one person did, so it is
authored as that person (D39: one human login, everything else a service
identity).

**Result 2026-07-29.** 15 epics, 46 stories, 40 closed. The genuinely open work
is one lab item (WS1.5) and the two operator actions in WS14 that need a human
with Entra directory-admin and GCP project-IAM rights — on the board precisely
so they stop being invisible.

## 2026-07-30 — D59: Collect the coding agent's logs for behaviour, not content

**Decision.** Extend the WS9 coding-agent telemetry from metrics to the OTLP
**logs** signal (and later the beta **traces** signal), exported to the same
telemetry CloudWatch account the metrics already reach (a separate account from
the lab's hosting, pinned by `AWS_PROFILE` in `.env`; never named here, D39), and
derive a second class of
insight from them — edit-acceptance rate, tool mix, per-request latency,
reliability, prompt cadence — that the eight aggregate metrics cannot express.
The whole path runs with every content flag **off**: `OTEL_LOG_USER_PROMPTS`,
`OTEL_LOG_TOOL_DETAILS`, `OTEL_LOG_TOOL_CONTENT`, `OTEL_LOG_RAW_API_BODIES` and
`OTEL_LOG_ASSISTANT_RESPONSES` all stay unset. This is WS16.

**Why the metrics are not enough.** The metrics answer *how much, by whom, on
what* (D44 made the four token buckets honest). They cannot answer *what the
collaboration looked like* — how often the human accepted the agent's edits,
which tools and MCP servers actually did the work, how each model's latency
*felt*, what failed and retried. Those live only in the per-event log stream,
and the single most valuable of them — **edit-acceptance rate**, from the
`claude_code.tool_decision` event's `decision` attribute — is not derivable from
any aggregate the metrics expose. "The lab measuring its own construction" (WS9)
is a cost story today; the logs make it a behaviour story.

**Why content-off is a stronger posture than redaction, not a weaker one.** The
temptation was to store prompts and tool content in CloudWatch for private
retrieval and merely decline to *surface* them. Verified against the Claude Code
monitoring docs, that trade-off is unnecessary: the content flags default to off,
and off means the text is **never emitted** — not emitted-then-masked. The event
still carries `prompt_length`, `tool_name`, `decision`, `duration_ms`, the token
counts and `status_code`; it omits the prompt text, file contents, tool
arguments and raw API bodies. **Every insight above is computed from metadata
that ships regardless of the flags**, so the insight set and the content question
are fully independent — the dashboard is complete with nothing sensitive ever
leaving the laptop. CloudWatch Logs *can* mask matched patterns on ingest, but
that is field-masking after the content already crossed the wire, audited users
can unmask it, and it only fires on patterns you predicted. Source-side omission
has nothing to unmask because nothing was sent. Chosen: store none.

**The consequence is that the publish/store division stops being a discipline and
becomes structural.** WS9 keeps a rule that the console shows derived aggregates
and never raw platform payloads. With content-off there is no raw content
*anywhere* in this pipeline — not in CloudWatch, not in `traces/lab.db`, not in
the console — so the harvest ETL cannot leak what was never transmitted. The
division is enforced by the absence of the data, not by remembering to withhold
it.

**Shape follows the existing two layers, and the split is the point.** The
metrics reader (`src/observability/coding_source.py`, D54's harvest Lambda) reads
aggregates back over PromQL and lands them in `lab.db`; the logs reader is its
sibling — deterministic ETL that reads events, computes the aggregates, and
writes **only aggregates** to new tables. The interpretation layer (the obs
analyst D22/D23, the cost sentinel D44/WS12) stays optional and on top: the
dashboard tiles are computed in the ETL and need no agent, and a behavioural
brief ("edit-acceptance fell on Bash edits this week") is the analyst reading
those tables, added last. The metrics/analyst division of D22 holds unchanged.

**What is not yet proven, and gates the build.** Two facts are unverified and
WS16's Phase 0 is a hard gate on them, in the spirit this subsystem was burned by
twice already (the metrics reader that used `ListMetrics` and found nothing; the
Codex path that exported to the wrong signal for days): (1) the CloudWatch OTLP
**logs** ingestion endpoint, where the data lands, and the read-back API — I
could confirm the Claude Code event schema against the docs but not the AWS logs
endpoint; and (2) whether the existing metrics bearer token
(`a2alab/telemetry/cw-metrics-api-key`) authenticates logs at all. The build note
established a metrics token is metrics-only (its "failure #2"), and
`otelHeadersHelper` returns **one** header set for every OTLP signal — so if logs
needs a separate credential, one helper cannot serve both without putting a
static per-signal token on disk, which D39 forbids. Nothing is configured or
coded until a real POST-then-query round-trip against the telemetry account
answers both. **Traces**
(the `claude_code.llm_request` span's `ttft_ms`, the only home for
time-to-first-token, and the `interaction` turn tree) are a separate signal
behind the `CLAUDE_CODE_ENHANCED_TELEMETRY_BETA` flag and are sequenced after
logs for the same one-signal-at-a-time reason.

**Amendment 2026-11-02 — "content off" was assumed, and it was false.** This
decision relied on the `OTEL_LOG_*` content flags *defaulting* off: the wrapper
never set them, so it reasoned there was no content to leak. A corporate Claude
Code rollout set `OTEL_LOG_USER_PROMPTS`, `OTEL_LOG_TOOL_CONTENT` and
`OTEL_LOG_TOOL_DETAILS` to `1` in the operator's **user** `~/.claude/settings.json`;
Claude Code merges `env` across settings layers, so those values applied to
this project too, and every day exported to `/a2alab/coding-agents/otlp` from
2026-10-14 carried prompt, assistant-response and tool text — while the harvest
labelled each run "(content off)". The aggregates in Aurora were never affected
(they are counts and lengths); the exposure was the raw log group, which has no
retention limit. Three changes make the guarantee enforced, not assumed:
`.claude/settings.local.json` pins all three flags to `"0"` (local outranks
user); `scripts/claude_otel.sh` resolves the flags across the same layers and
refuses to attach the logs exporter if any is truthy; and
`coding_logs_source.py` *measures* content per record and reports
`CONTENT PRESENT in N event(s)` instead of a fixed label. The content-bearing
stream was deleted after its aggregates were backfilled. Recorded alongside two
silent failures found the same day — an expired metrics key and an
`event.name` rename that zeroed the logs harvest — in
`build-notes/claude/16-telemetry-silent-failures-2026-11.md`.

## 2026-07-30 — D60: The DevOps project view renders from the repo and only links out to Jira

**Decision.** The console gains a **DevOps** category. Under it sit the
coding-agent telemetry (WS9/WS16) and a new *This A2A Lab Project* section that
surfaces the delivery process — how workstreams and ADRs are authored locally and
generated into the Jira board. That section renders from the **plan and repo**
(`plan/07-workstreams.md`, `plan/00-decisions.md`, `plan/11-delivery.md`,
`build-notes/**` via `/api/docs`) and **only links out to the Jira space; it
never reads the board back into the console.** This is WS17.

**Why, and why it is D58 restated rather than a new idea.** D58 made the board a
one-way delivery *view* generated from the plan, because a status editable in a
place the repo cannot see is drift the console would then render as truth. A
console panel that queried live Jira would reintroduce exactly that: the console
renders the plan, so a board state that disagreed with the plan would put two
different answers in front of one viewer. Rendering the project section from the
same source `jira_sync.py` reads — the plan — means the console, the board and
the importer cannot disagree, because they derive from one file. The Jira link is
a launch point for a human, not a data feed.

**What this refuses, matching D58's list.** No read-back of issue status, no
live counts pulled from the Jira API, no "sync from Jira" button. The board
counts the section shows are computed from the plan the same way the importer
computes them; if they look stale, the fix is re-running `jira_sync.py`, not
teaching the console to read Jira. The one thing that crosses to Atlassian is a
hyperlink built from `JIRA_SITE_URL`.

**Shape.** Both sections follow the canvas template (D57): a thing with a
`Details` sub-tab that names its source docs and states the one-way rule, so a
viewer clicking Details learns that the project view is generated from the repo
and why nothing reads the board back.

## 2026-07-30 — D61: A third supplier orchestrator on Agentforce, which fans out by delegating the fan-out

**Decision.** Build the WS8 supplier-disruption scenario a **third** time, with
the orchestrator an **Agentforce agent authored in Agent Script** (D14):
`salesforce/.../aiAuthoringBundles/A2ALab_Supply_Orchestrator`. It coordinates
the **same three business-unit agents** the Managed Agents and ADK variants use
— Logistics on ADK/Agent Engine (`adk-logistics-a2a`), Commercial/Legal on
Foundry (`foundry-commercial-a2a`), Customer operations on the OpenAI agent on
AgentCore (`openai-agentcore`) — and writes one consolidated brief. The three
orchestrators now span one axis: **who owns the concurrency** — a host tool
(Managed Agents), a declared graph (ADK `ParallelAgent`), and here a **serial
Apex callout budget that constrains it**.

**The topology toggle (`af_topology`), delegated by default.** Agentforce's only
GA outbound is Path A — an Apex callout through the lab bridge — and Apex
callouts are serial, batch-capped at one, inside a single transaction's ~120s
cumulative budget. So the run offers two topologies, picked per run via an
injected `[A2A-LAB ROUTING]` `fanout-topology:` block (the D28 routing-block
pattern, alongside `af_channel`/`af_route`):

- **DELEGATED** (default, and the one that completes): the Agent Script makes
  **one** Apex callout to the bridge's new `fanout:supplier-disruption` route.
  The bridge runs all three legs **concurrently off-platform** — the same
  `orchestration.dispatch()` the Managed Agents host tool runs — and returns the
  three sections plus a coverage line. The orchestrator only synthesises.
- **SERIAL** (the constraint demo): the Agent Script calls its per-leg action
  three times. Two ~110s callouts already threaten the 120s budget; three
  overrun it, so a real three-leg run **degrades by design** — a later leg is
  abandoned mid-turn (HTTP 200, heading present, content silently gone, the
  exact failure measured 2026-07-25). The partial-failure contract reports it as
  an unavailable leg rather than letting a degraded run read as complete.

**Why reuse the three legs rather than build twins.** The trace layer, the D27
delegation rider, and a distinct caller id (`agentforce-orchestrator-via-bridge`)
already separate this orchestrator's runs from the other two in the console and
the native logs. Dedicated twins would triple the cross-cloud deploy surface to
buy only native-log attribution the caller id already provides. So the legs are
shared; only the orchestrator is new.

**Why no new Apex and no new Named Credential.** Both topologies reuse the
existing `A2ALabInvokeRemoteAgent` invocable and the `A2ALab_Bridge` Named
Credential. Delegated is one call with target `fanout:supplier-disruption`;
serial is three calls to the leg targets. The only new server code is the
bridge's `fanout:` verb (`src/bridge/app.py` `_fanout()`), which validates the
scenario, enforces `delegation.allowed()` at the next depth, and dispatches.

**What it measures, and the claim it supports.** That a platform whose native
outbound cannot fan out at all can **still** participate in a 1:many topology —
by delegating the parallelism to a seam that has it — and exactly what the
on-platform serial path costs when it tries to do the fan-out itself. The claim
is WS8's: an enterprise needs one protocol and an honest account of what
crossing platform boundaries costs, here the cost of orchestrating from a
serial-outbound platform. See plan/07-workstreams.md WS8 and plan/09.

## 2026-07-31 — D62: Console usage analytics go through a server-side proxy, not a client-baked key

**Decision.** The console emits three anonymous usage beacons — a **site_visit**
on every load of the main shell (fired *before* any sign-in), a **persona_login**
on a successful sign-in, and a **nav** on each top-level section change — to a
same-origin **`POST /api/track`** proxy. The proxy does two things: it writes one
PII-free row to a new Aurora table **`lab.usage_events`** (as `lab_writer`, D46),
and it **forwards** the event to the operator's existing external AWS logging
service (the custom Lambda + API Gateway the Claude/Codex hooks already use) for
the Slack notification the operator tracks projects by. A new **A2A Lab
Monitoring** section reads the aggregates back through `GET /api/monitoring`
(as `lab_reader`) over a rolling window — day, week, month, year, all.

**Why a proxy and not the mega-demo's client-side call.** The reference
implementation (`tdx26/mega-demo`) fetches its logger straight from the browser,
with the endpoint and API key inlined into the bundle by `VITE_` vars — the key
is public by design there. That is disallowed here twice over: the no-hardcoded-
identifier rule forbids the `execute-api` host and account from reaching a
committed public bundle, and the console is a released public surface behind
Cloudflare. So the logger's URL and key live only in the **server's** environment
(Secrets Manager), and the browser talks to same-origin `/api/track`. The proxy
also lets the server stamp the persona from the **verified JWT** rather than
trusting a client-supplied identity, and it becomes a reusable ingest other parts
of the stack can post to later.

**What it stores, and what it refuses to.** No IP, no name, no request/response
payloads. `country` is Cloudflare's `CF-IPCountry` header — a two-letter code,
not an address; `locale` is the first `Accept-Language` tag; a *visitor* is a
random UUID the browser mints once in `localStorage`, enough to count unique and
returning visitors while tied to no person; `persona`/`role` are null for an
anonymous visit. `occurred_at` is the server's clock, not the client's. Event
names are a **closed set** — an unknown one is dropped, not stored, so the table
cannot fill with typos. Nav counts **top-level sections only**, captured at the
single `pushNav` choke point, so sub-tab and Details switches do not inflate it.

**Failure shape.** The beacon is fire-and-forget on the client (never awaited,
`.catch` swallowed — modelled on the mega-demo's `useLogger`) and the route
returns 204 regardless: a full or unreachable analytics store must never 500 a
beacon or block a render, and the external Slack forward swallows its own errors
after the row is already durable. Off-cluster (a laptop with no Aurora) the proxy
no-ops and the Monitoring section says the store is not configured. `/api/track`
is on the auth-exempt list because an unauthenticated visit must be logged before
any sign-in; it is write-only and discloses nothing. `/api/monitoring` is
signed-in only — the aggregates are lab operating data, not the public exhibit.

**Shape.** The Monitoring section follows the canvas template (D57): peer tabs
(Visitors, Sections) each carrying a timeframe toggle, plus a **Details** tab that
names the proxy, the table and columns, the reader/writer identities, the CF
header, and the anonymity bounds — citing D62 and plan/09. This is WS18. See
plan/07-workstreams.md WS18 and plan/09-deployment-map.md.

## 2026-07-31 — D63: A distinct owner role, so the operator login can be shared

**Decision.** The lab owner (Ryan Cox) moves off the shared `operator` role onto
a role of his own — **`master of the universe`** in `config/users.yaml` — with its
own password env `A2ALAB_MASTER_PASSWORD`. The permission set is **identical** to
operator; the split is purely about *who holds which password*. D36 gave each
role one shared password, so handing a colleague the operator password to run
experiments also hands them the owner's login. Splitting the owner onto a
separate role and password means the operator password can be distributed for
running experiments while the owner's login stays the owner's. `reviewer: true`
stays a per-user grant (never role-implied, D36), so the owner keeps insight
sign-off; the two other `operator` users are unchanged.

**Why an operator-tier set, not a rename.** The gate was two asymmetric checks:
the viewer middleware blocked `role == "viewer"` (so any new role passed), but
the operator checks tested `role == "operator"` (so any new role silently
*lost* the operator-only surfaces — expiry, config, warm-ups, harvest/analyze,
cost brief). Renaming the owner's role would therefore have 403'd the owner on
exactly the surfaces "all the same permissions" is supposed to keep. So the
answer is one source of truth: `identity.OPERATOR_ROLES = {"operator", "master
of the universe"}` and `identity.is_operator_role(role)`, which `_is_operator`
in the console now calls instead of comparing to a string. A future owner-tier
role joins the set in one place. The client already gated on `role !== "viewer"`,
so the full UI follows without change; a regression test asserts the owner role
reaches an operator-only surface.

**Plumbing.** New password rides the same path as the others: `.env` +
`.env.example`, the `deploy_console.sh` secret key list (so it lands in the
`a2alab/runtime/console` Secrets Manager secret — an omitted password is not
"no override", it is a login that fails closed, the SF_CLIENT_ID_OBS lesson),
and `scripts/env_sync.py push`. This is a config change to the hosted console
(a new secret), not a code path change to the image, so once the code that reads
`OPERATOR_ROLES` is in the image the password itself deploys `--skip-build`.
See D36 and plan/07-workstreams.md WS6.

## 2026-07-31 — D64: Cursor is a third coding-telemetry tool, not a new source

**Decision.** Cursor joins Claude Code and the Codex CLI as a build-telemetry
tool inside the existing `coding` harvest source (`src/observability/coding_source.py`),
not as a new harvest key and not as a sixth Observability platform column. It
shares the same CloudWatch managed OTLP metrics endpoint, the same PromQL read
path, and the same `lab.obs_sessions WHERE platform='coding'` rows keyed
`<tool>:<day>`. `coding_source.py` gains a `cursor_` prefix, a `CURSOR_METRICS`
list, and `session_total` in `SESSION_SUFFIX`.

**Its attribution is NOT the same shape — this bit on 2026-07-31.** D64 was
first written assuming Cursor carried the `@resource.tool`/`repo`/`project`
labels the two native exporters use. It does not: cursorscope's Node SDK builds
its resource block from the OTEL `service.*` / `deployment.environment` keys, so
its metrics carry `@resource.service.name` / `@resource.service.namespace` /
`@resource.deployment.environment` and **none** of the three primary labels
`_metric_rows` read (both native exporters were confirmed to carry all three
that day). So the harvest resolves Cursor's tool from `@resource.service.name`,
repo from `@resource.deployment.environment` and project from
`@resource.service.namespace` — fallbacks that fire only when the primary label
is absent, leaving Claude Code and Codex untouched. Without them every Cursor
row landed `unattributed`, which is half of why nothing showed. The other half:
the metric that actually lands first is `cursor_hook_events_total` (one point
per lifecycle hook), which the first `CURSOR_METRICS` list omitted entirely, so
the harvest never queried the one metric that existed. `CURSOR_METRICS` now
covers the full cursorscope family (`cursor_hook_events_total`,
`cursor_session_total`, `cursor_prompt_total`, `cursor_tool_executions_total`,
`cursor_lines_of_code_total`, `cursor_mcp_invocations_total`,
`cursor_attribution_invocations_total`,
`cursor_attributed_context_tokens_total`); the ones a given session does not
emit are simply absent and skipped, the same best-effort treatment as Codex's
names.

**Why it is not symmetric with the other two — two differences that change the
arithmetic.** (1) Cursor ships **no native OTel exporter**. It exposes lifecycle
hooks; the checked-in `.cursor/hooks.json` forwards them to the cursorscope
ingestor, which exports the metrics (`scripts/cursor_otel.sh` provisions it —
build-notes/cursor/01). (2) Cursor's counters are **cumulative**, not the delta
Sums Claude Code and Codex emit — cursorscope's generated `.env` pins
`OTEL_..._TEMPORALITY_PREFERENCE=cumulative` and the names carry the Prometheus
`_total` suffix. So the harvest queries them with `increase()`, gated by a new
`CUMULATIVE_METRICS` set, where the delta metrics use `sum_over_time()`; summing
a cumulative counter adds the running total at every step and over-counts by
orders of magnitude. Like Codex, Cursor publishes **no cost metric** and its
token figures are `gen_ai.*` histograms this surface returns no scalar for, so
Cursor is read for **sessions only** — no cross-tool dollar total is attempted
from it, matching the cost sentinel's existing rule.

**Status: harvest path proven end-to-end; a real session's metrics still
pending.** As of 2026-07-31 the harvest reads `cursor_hook_events_total` from
CloudWatch, attributes it correctly via the service.* fallbacks (tool=cursor,
repo=`<owner>/a2a-lab`, project=a2a-lab), and the writer Lambda wrote a
`cursor:2026-07-31` row into hosted Aurora that surfaces as a `cursor` line item
in the console's Coding Agents Telemetry section. What has NOT yet landed is a
real Agent session: the only datapoints in CloudWatch so far are the
`scripts/cursor_otel.sh --check` flush probe
(`cursor_hook_name=debug.flush_test`), whose `increase()` is 0, so the line item
honestly reads zero sessions until a genuine session emits the session/prompt/
tool counters. That last mile — session counters landing with the intended
labels after a real turn — is the same destination-query bar D39/the
telemetry-config insight set for the other two.
Behavioural **logs** for Cursor are out of scope (the `coding-logs` path stays
Claude Code-only; there is no Cursor logs exporter wired). See
build-notes/cursor/01-coding-agent-telemetry.md, plan/07-workstreams.md WS9, and
the `telemetry-config-is-not-evidence` insight.

## 2026-08-02 — D65: The cost sentinel's brief lives with the numbers it explains, and its controls with the operator

**Decision.** The Coding Agents Telemetry section (`build` canvas, WS9) is
brought to the D57 template and the cost sentinel's brief is consolidated into
it. Three changes, one shape:

1. **One home for the cost brief, beside the numbers it explains.** The daily
   build-cost brief used to render in **two** places: the `obs` canvas as a
   third `Cost Analysis` tab, and inline in `build`. That is the exact D56
   failure — the same row of `lab.obs_briefs` (`kind='cost'`) presented under
   two headings, so a reader cannot tell whether they are two things or one. The
   `obs` `Cost Analysis` tab and its `BRIEF_META.cost` entry are **removed**;
   the brief now lives ONLY in `build` → Cost, beside the tokens and modelled
   cost it interprets. `obs` is now `Dashboard | Observability Analysis`. This
   does not weaken D57's peer-tab principle — the sentinel and the analyst are
   still peers; they are peers of the *telemetry they explain*, not of each
   other, so each sits with its own subject.

2. **Segmented per-tool tiles, because the three tools do not publish the same
   shape (D64).** The top-of-section tiles were a single row that silently read
   as Claude Code's alone. They are now one labelled tile group per tool: Claude
   Code shows cost · tokens · sessions; Codex shows sessions · turns; Cursor
   shows sessions · prompts · tool-calls. A tool that emits no metric this
   window renders an **explained blank** with the config it needs
   (`otel.metrics_exporter` for Codex, `scripts/cursor_otel.sh` for Cursor), not
   a zero that reads as "did no work". The backend already stored the per-tool
   `metrics`/`sessions` in `raw_json`, so this is a read/render change plus a
   named `activity` block on each `by_tool` row — no re-harvest.

3. **Operator controls to the Control Panel; the canvas is read-only.** `Brief
   now` and the schedule pause/resume moved out of the canvas into the Control
   Panel's Coding Agents Telemetry accordion, operator-gated in
   `applyAuthGating` like Harvest/Analyze, matching the obs analyst's Analyze
   button. The canvas is now a read-only display: the latest brief with a full
   `fmtWhen` timestamp and the rolling week as expandable rows, the same shape
   every other brief uses (D56/D57). Feedback from the moved buttons reports to
   a status line beside them in the sidebar (`costSentinelMsg`), since the
   canvas may be on another view when an operator presses one.

**Nothing about the sentinel itself changed** — same Managed Agent, same daily
schedule, same `lab.obs_briefs` `kind='cost'` storage, same obs MCP identity.
This is a console-navigation and honesty change only. See WS9/WS12/D44 (cost
honesty), D64 (Cursor as a third tool), D57 (the canvas template), D56 (one
table, the reader must say which kind it wants).

## 2026-08-03 — D66: The Strands agent is scaffolded lab-side and its backend farmed to Kiro, on Bedrock

**Decision.** WS5 (AWS Strands Agents — the third framework on the identical
Bedrock AgentCore runtime) is built the same way the OpenAI side was (D24): the
lab builds **everything except the agent's model backend**, and the backend is
farmed to an external coding agent behind a standing contract. Here that agent
is **Amazon Kiro** and the contract is `plan/12-strands-kiro-handoff.md`. Kiro
delivers exactly `src/platforms/strands/strands_backend.py` + its tests + a
`strands` dependency extra; the lab owns the adapter, the three protocol faces,
the deterministic stub, the Dockerfile, the deploy case, the targets, the
scenario, the agent-registry entry, this ADR, and the deployment map.

**Two choices that pin the contract:**

1. **Model on Amazon Bedrock via the runtime's IAM role, not an API key.**
   Strands is model-agnostic; running it on Bedrock (rather than Anthropic
   direct) is the cleaner framework-isolation choice — it holds the model cloud
   and family constant against the Claude AgentCore twin, so the *only* variable
   across the Claude / OpenAI / Strands runtimes is the SDK. Consequence: the
   `strands` runtime secret carries **only** the Salesforce credentials (for the
   `ask_agentforce` tool); the execution role gets a `bedrock:InvokeModel` grant
   (added in `deploy/agentcore/deploy.sh`, strands branch only — the claude and
   openai runtimes reach their models with an API key and get no such grant).
   There is deliberately no `STRANDS_API_KEY`.

2. **Built now, live on delivery — the scaffold runs on a stub.** The
   `strands-agentforce` console group flips from an `upcoming` placeholder to a
   live group carrying a `status: coming-soon` scenario (`strands-to-agentforce`),
   and the three faces serve the `[strands-stub]` backend today. The stub needs
   no extra dependency, so it is safe in the faces image now; going live is a
   one-line flip (`status: live`) once Kiro delivers `strands-sdk` and
   `deploy/agentcore/deploy.sh strands` creates the runtime. Until then
   `targets.yaml` marks the `strands-agentcore` cell **blocked-beta** and
   `STRANDS_AGENTCORE_ARN` is unset, so resolving the hosted twin fails loudly
   rather than pretending to run.

**Best-effort side goal:** the handoff asks Kiro to run under the
Kiro→CloudWatch OTel telemetry path (WS9) during the build, so the build's cost
lands in the coding-agent telemetry alongside Claude Code / Codex / Cursor —
contingent on the un-run Kiro OTel probes (`build-notes/kiro/`), and explicitly
NOT a blocker on delivering the agent.

See D24/plan/06 (the OpenAI/Codex precedent this mirrors), D25 (paired
Agentforce twin per experiment), D26 (the AgentCore runtime pair this joins),
D27 (delegation guard), WS5 (plan/07-workstreams.md), and
plan/12-strands-kiro-handoff.md (the contract).

**Update 2026-08-04 — D25 Strands twin provisioned.** The follow-up caveat is
closed: `A2ALab_Research_Assistant_Strands` (agent `0XxKB000000xdwt0AA`,
published + activated v1) is the Strands-paired Agentforce twin — a clone of the
OpenAI twin's authoring bundle with its `ask_external_researcher` action pinned
three ways to bridge target **strands-rest** (required input, input description,
STEP 2 instruction), reusing the same agent user / permission set / Named
Credential (no Apex or prod-class deploy, exactly as D25 established). Lab wiring:
`SF_STRANDS_AGENT_ID` set and pushed to the env store (D39), the `strands`
AgentCore runtime redeployed config-only so `ask_agentforce` targets the twin,
and the hosted bridge rebuilt to carry `strands-rest` in its baked
`config/targets.yaml`. Both directions live-verified with CRM attribution:
Strands runtime → its Agentforce twin, and the twin → strands-rest through the
bridge. The one remaining Strands caveat is `platform_ref` null (SDK 1.50.2, per
D66), unrelated to attribution.

## 2026-08-04 — D67: Strands is observed through AWS's own meters (no vendor session API), and a stateless hook must emit DELTA telemetry

Two observability findings from turning the Strands experiment (D66) live, both
about telemetry that landed as "no data" while looking healthy.

1. **Strands has no vendor session API, so its obs source reads AWS, not a
   platform.** Claude and OpenAI run ON AgentCore but are OBSERVED through their
   vendor APIs (Anthropic Managed Agents sessions, OpenAI Responses) — the
   AgentCore hosting is invisible to the obs layer. Strands has no such API, so
   `observability/strands_source.py` reads the two surfaces AWS does expose:
   **`AWS/Bedrock` model metrics** (`InputTokenCount` / `OutputTokenCount` /
   `Invocations` / `InvocationLatency`, per `ModelId`) for the token/cost
   picture, and the **AgentCore runtime access log**
   (`/aws/bedrock-agentcore/runtimes/<id>-DEFAULT`, `POST /invocations` lines)
   for invocation/error counts. Both over boto3, signed by the one human AWS
   login (D39) — no new credential. The honest shape is **one obs session per
   runtime with a daily rollup**, exactly like ADK/Agent Engine (which also has
   no session API), not one-per-turn. Two caveats travel with the numbers, in
   the capability panel and the source's detail string: the Bedrock meters are
   **per-ModelId, account-wide** (they attribute cleanly only because Strands is
   this account's *only* Bedrock-backed agent — claude-sdk uses the Anthropic
   API, openai OpenAI, adk Vertex, foundry Azure), and `platform_ref` (the
   Bedrock request-id) is **null at this SDK version** (plan/12), so sessions
   correlate to the runtime, not to individual lab traces. It is the lab's sixth
   Observability column but the *first* observed purely through the host cloud's
   meters rather than the agent platform's own API.

   First live harvest (2026-08-05, `obs_harvest.py strands` against Aurora):
   **1 obs session** (the runtime rollup) carrying **6 ok / 0 error invocations**
   from the access log and **~11.7k tokens (≈ $0.02 est.)** from the Bedrock
   meters. The unit that varies is the *invocation* count, not sessions — the
   source hard-sets `sessions = 1` per runtime (`strands_source.py`), so "how
   many Strands sessions" is always 1 by construction and "6" is the invocation
   tally, not a session count.

2. **A stateless fire-and-forget hook must emit DELTA temporality, not
   cumulative.** Kiro telemetry showed "no data" for the whole build session for
   two compounding reasons, neither of which errored. First, `.kiro/hooks/.env`
   was never provisioned, so every hook hit `forward.sh`'s "not configured →
   `exit 0`" guard and emitted nothing — silent by design (a hook must never
   block the agent), so Kiro believed it was exporting. Second, even once
   provisioned, `forward.sh` emitted each event as a **cumulative** counter
   (`aggregationTemporality: 2`) with a constant value of 1 — and a cumulative
   counter that never grows has `increase() == 0`, so the harvest correctly
   computed zero. Cursor works only because cursorscope runs a **persistent
   ingestor** that keeps a real running total; a stateless per-hook curl cannot,
   so it can only ever report "+1 for this event" = **delta**. Fix is
   symmetric: `forward.sh` now emits `aggregationTemporality: 1`, and
   `coding_source.py` moves Kiro OUT of `CUMULATIVE_METRICS` so it is read with
   `sum_over_time` like Claude Code / Codex (the other delta-Sum tools). Verified
   end-to-end: emit → CloudWatch (HTTP 200) → `sum_over_time` → a `kiro` tool-day
   row in the store. The general rule: **temporality must match who holds the
   running total** — a source with persistent state is cumulative, a stateless
   emitter is delta, and mismatching them fails silently as an empty dashboard.

See D66 (the Strands agent), D64 (Cursor as a third coding-telemetry tool — the
persistent-ingestor contrast), D59/WS16 (the behavioural-logs signal), D39 (the
one human AWS login every service read is signed with), and
plan/05-observability.md (the honest capability matrix, now six columns).

## 2026-08-05 — D68: D55 left the REVERSE AgentCore cells describing a remap it deleted — a mode remap cannot reach an AgentCore runtime at all

**Context.** Scoping the reverse Strands experiment (Agentforce → Strands, the
mirror of the live `strands-to-agentforce`), the plan was to copy the existing
`agentforce-to-claude-aws` cell. Reading how that cell actually resolves surfaced
that it does not do what its own scenario text claims — the same class of silent
drift D55 was written to kill, in the direction D55 did not touch.

**What the cell claims vs. what resolves.** `agentforce-to-claude-aws`
(`requires_mode: hosted`, `status: live`) reads: *"the bridge resolves
claude-rest to claude-agentcore and forwards over IAM-authed
invoke_agent_runtime."* But **D55 deleted that remap.** `modes.hosted` now maps
`claude-rest → claude-rest-hosted` — the ECS **faces task** (`protocol=rest`,
`CLAUDE_BACKEND=managed`), not the AgentCore runtime (`agentcore-http`). The
Claude twin's Apex action defaults to `claude-rest` (`A2ALabInvokeRemoteAgent.cls`
`DEFAULT_TARGET`), so in hosted mode the delegation lands on the **managed faces
backend** — the same backend `agentforce-to-claude` uses. Proven, not argued, by
resolving the real config:

```
A2ALAB_MODE=hosted:
  claude-rest   -> claude-rest-hosted    protocol=rest         (faces, backend=managed)
  strands-rest  -> strands-rest-hosted   protocol=rest         (faces, backend=strands-sdk)
  claude-agentcore   protocol=agentcore-http                   (never a remap target)
  strands-agentcore  protocol=agentcore-http
```

So the reverse AgentCore comparison is two cells of one thing again — the exact
D55 failure, mirrored. (The conftest note at tests/conftest.py:20 still describes
the pre-D55 `claude-rest -> claude-agentcore` remap too: the drift is in more
than one place.)

**Why a mode remap can NEVER be the mechanism here — this is the general rule.**
Reaching an AgentCore runtime from a bridge-delegated `*-rest` target would
require remapping `rest → agentcore-http`, which changes the **protocol**. D55
rule #2 forbits exactly that ("a mode entry may change an address; it may not
change a backend, a platform, or a protocol"). The two ideas compose to a hard
constraint: **the deployment-mode seam can move a face to its hosted twin, but it
cannot move a face onto an AgentCore runtime, because the runtime is a different
protocol.** An experiment that must hit the runtime has to *name a target that
resolves there* — it cannot be reached by flipping `A2ALAB_MODE`.

**Decision.**

1. **A cell that must exercise the AgentCore runtime names an AgentCore target
   directly; it does not rely on a hosted remap.** For the reverse experiments
   that means the Agentforce twin's action posts a target that resolves to the
   `*-agentcore` runtime (`agentcore-http`), independent of `A2ALAB_MODE`. The
   forward cells already do this — `strands-to-agentforce` targets
   `strands-agentcore` outright.
2. **The reverse Strands cell (Agentforce → Strands) is built on this
   corrected mechanism**, not by copying `agentforce-to-claude-aws`'s stale
   wiring. It gets its own twin action / bridge target that reaches
   `strands-agentcore`, so it genuinely exercises the IAM `invoke_agent_runtime`
   seam the forward cell does.
3. **`agentforce-to-claude-aws` is a confirmed-stale cell.** This ADR records
   the finding; the fix (repointing or rewording that cell, and correcting the
   conftest note) is tracked but NOT bundled into the Strands reverse build, so
   the Claude correction is verified on its own rather than assumed.

**The lesson, again about timing.** D55 fixed the forward remap and, reasonably,
did not audit the reverse cells or the runtime-reachability question — there was
no reverse-AgentCore cell in flight to force it. The compensation D55 removed
(the `claude-rest → claude-agentcore` remap) had a second consumer nobody
re-examined: the reverse scenario's prose. A capability change is not done when
the thing that changed is fixed; it is done when everything that leaned on the
old shape has been re-read.

See D55 (the forward remap and the "a remap may change an address, not a
backend/platform/protocol" rule this extends), D26 (the AgentCore runtime pair
and the deployment-mode seam), D66/D67 (the Strands agent and its observability),
D25 (one Agentforce twin per platform pair), D27 (the delegation rider stamped on
the reverse leg), and plan/07-workstreams.md WS5 (the experiment this scopes).

## 2026-08-07 — D69: M10 lands on the Aurora Zero Copy connector, and it needs the ONE ingress path the store deliberately never had

**Context.** The lab has always meant to close the loop back onto Salesforce:
D13 (2026-07-10) named the DynamoDB trace table as the Data 360 zero-copy
integration point, and the M10 note the same day scoped "Data 360 zero-copy →
TableauNext reporting on cross-platform agent traffic." D23 then moved the store
to Aurora Postgres and, in doing so, **retargeted M10 onto Data 360's AWS Aurora
PostgreSQL connector** (GA for Zero Copy query federation) — recording that
"Postgres now serves M10 too and the second tier buys nothing," naming the
`lab_reader` role for "Data 360 and the analyst MCP server," and noting the
connector's constraints (cluster endpoint over TLS, Salesforce IP allowlist,
schema-scoped read-only role). `PostgresSink`'s own docstring calls
`lab.trace_events` "the table Data 360's Aurora Postgres zero-copy connector
federates for M10," and payloads were stored as **jsonb scalars** (D13's flat
shape, improved) precisely so connector field-mapping is trivial. WS19 executes
this approved direction; it is a build, not a new decision about *whether*.

**The one thing that IS a new decision.** Everything the hosted store does today
reaches Aurora through the **RDS Data API** — IAM-authed HTTPS — so the cluster's
**5432 ingress stays closed** (`pg.py` documents exactly this: "the cluster's
5432 ingress stays closed to them entirely"). Zero Copy federation cannot use the
Data API: the connector authenticates **username/password to the cluster
endpoint over 5432 from Salesforce's published IP ranges**. So M10 requires the
lab to open the one network path its whole hosted design avoided. That is a real
change to the store's security posture and the reason this gets an ADR rather
than an item line.

**Decision.**

1. **Federate the Aurora obs store directly; do not build an ETL.** "Zero copy"
   is the point — Data 360 queries `lab.trace_events` (and, where useful,
   `lab.obs_sessions`/`obs_events`/`obs_briefs`) live over the connector. No copy
   job, no second schema, no transform. The jsonb payload columns are exposed as
   scalars where Tableau needs to group/filter (protocol, target, status,
   latency_ms are already top-level columns — the flat shape D13 chose is why).
2. **A scoped, TLS-only 5432 path, and nothing wider.** A new security group
   allows 5432 **only** from Salesforce's documented Data Cloud IP ranges (and
   the existing MCP server), TLS required, to the cluster endpoint. The Data API
   remains the path for every lab component; the endpoint ingress exists solely
   for the connector. This is the successor to `pg.py`'s "5432 ingress stays
   closed" note, and that note must be updated in the same change so the code
   does not still claim a posture it no longer has.

   **The ranges, and the topology.** ⚠️ **Superseded on two counts by D70 —
   read this paragraph as what was believed on 2026-08-07, not current fact:**
   (a) the tenant is **eu-central-1** (`CDP2-AWS-PROD3-EUCENTRAL1`), NOT
   ca-central-1 — the ca-central-1 reading below came from a *different* org set
   up by mistake; org and tenant are co-located in the EU, and only the tenant↔store
   hop is cross-region; and (b) the allowlist source is the **Data 360 Services**
   article, not `ip-ranges.salesforce.com`. Original text follows.
   The
   allowlist is region-specific, and this lab spans regions that must
   not be conflated: the core Salesforce org is on instance **EU55** (EU), the
   Aurora obs cluster is **us-east-1**, and the **Data Cloud tenant** — the thing
   that actually originates the federation traffic — is
   **`CDP2-AWS-PROD8-CACENTRAL1`, i.e. AWS ca-central-1**. So the egress CIDRs
   are ca-central-1's, NOT us-east-1's, and the federation is deliberately
   cross-region (ca-central-1 → us-east-1 over the public cluster endpoint). From
   Salesforce's authoritative manifest `https://ip-ranges.salesforce.com/ip-ranges.json`
   (syncToken 1783342800), ca-central-1 is a single IPv4 prefix
   **`155.226.152.0/23`** (+ IPv6 `2a03:5d67:fe58::/45`, relevant only if the
   endpoint is dual-stack — Aurora is IPv4, so IPv4 is the operative rule). The
   SG script pins these from config, re-derivable from the manifest, never
   hardcoded as a magic literal without the provenance comment. The lesson worth
   keeping: **the region that determines the allowlist is the Data Cloud tenant's,
   read from its home-org instance name, not the core org's instance and not
   where the database happens to live.**
3. **`lab_reader`, not a new credential.** The connector authenticates as the
   read-only role D23 already defined for "Data 360 and the analyst MCP server,"
   with `statement_timeout` and row caps enforced in DB grants — so a runaway
   Tableau query cannot pin the cluster. Its password is a Secrets Manager
   value, synced like every other (D39/D45); no new human login.
4. **The connector connection IS API-creatable — verified live 2026-08-07, so
   it is scripted, not an operator click.** The initial scope assumed the Data
   360 connector was UI-only (as the runbook §8 note said). Live discovery
   against the prod org's Data 360 SSOT REST API disproved that:
   `GET /services/data/v66.0/ssot/connectors` lists **`AwsRdsAuroraPostgres`**
   (GA), `GET .../ssot/connectors/AwsRdsAuroraPostgres` returns the create
   schema — `connectionAttributes` = `user`, `password`, `jdbc_connection_url`
   (regex-bound to `*.rds.amazonaws.com[:port]`), `SCHEMA` (default `public` —
   we set `lab`), `database` — and its `features` include
   **`featureType: BYOL`** (`accessCheck: Gater.com.salesforce.cdp.unifiedIngestZeroCopy`,
   `beta: false`) alongside `Batch`. BYOL ("bring your own lake") **is** Zero
   Copy federation, GA and gated by the `unifiedIngestZeroCopy` org perm. So
   `POST /services/data/v66.0/ssot/connections` with that `connectorType` +
   attributes creates the connection programmatically, and WS19 ships a script
   for it (a2a-lab code, `lab_reader` creds from Secrets Manager). **What stays
   UI-only** is downstream: the Zero Copy **method selection is made on the DMO
   mapping / data stream** built on top of the connection (not a connection
   attribute), and Tableau Next authoring has no REST API the lab drives — those
   two are the honest operator-action steps (the M11 precedent), the connection
   itself is not. A caveat that travels with the numbers: the connector's URL
   field is plain `user`/`password` (no TLS toggle in the schema) — TLS is a
   property of the cluster + the 5432 path (item 2), not a connector field.
5. **No account/identifier leaks the repo (D-scrub rules hold).** The Salesforce
   org id, the Data Cloud instance, and the cluster endpoint are `.env`/Secrets
   Manager values; the Salesforce IP ranges are config, not a hardcode. The
   dashboard is a Salesforce-side artifact — nothing about it names the AWS
   account.

**What this deliberately is NOT.** Not a live proxy — Data 360 federates the
store the harvest already fills on a schedule (D18 harvest-and-cache holds; the
connector reads the durable superset, it does not reach the platform APIs). Not a
replacement for the console's Observability section — that stays the lab's own
wire-level view; Tableau Next is the **Salesforce-side, business-analytics** view
of the same rows, and having both *is* a finding (the lab's viewer shows raw
protocol payloads; Data 360 + Tableau shows aggregate cross-platform traffic to a
Salesforce analyst, over the identical table, with no ETL between them).

See D13 (the original zero-copy integration point and the flat scalar shape),
D23 (the Aurora store, the connector retarget, `lab_reader`, and the connector
constraints), D18 (harvest-and-cache), D39/D45 (credentials as service
identities, off-machine), the M10 note (2026-07-10), plan/05-observability.md
(the harvest that fills the store), and plan/07-workstreams.md WS19 (the build).

## 2026-08-08 — D70: the Zero Copy connector egresses from a DIFFERENT Salesforce IP source than D69 pinned, and it is a UI create, not a REST script

**Context.** D69 scoped WS19 with two specifics that the actual build disproved.
Both are corrected here rather than by editing D69, because both cost real
debugging and the wrong belief is worth recording next to the right one. The
connection is now **live in prod** — Data 360 → `A2A_Lab_Obs_Aurora` → the
`lab.*` obs store — so these are settled facts, not open questions.

**Correction 1 — the IP allowlist source. D69 item 2 pinned the WRONG manifest.**
D69 said the connector egresses "from Salesforce's published IP ranges" and item
2 read them from `https://ip-ranges.salesforce.com/ip-ranges.json`, whose only
ca-central-1 prefix is `155.226.152.0/23`. We opened exactly that, and the
connector's **Test Connection failed** — "Could not connect to url provided" /
"Connection failed. Check your credentials" — while every other layer proved
correct: the cluster endpoint resolves to a public IP (`54.88.237.32`), the DB
subnets have a `0.0.0.0/0 → igw` route and `PubliclyAccessible=true`, `force_ssl`
was on, the URL was the documented bare `host:port` (the `jdbc:postgresql://…`
form is rejected as "Invalid Format"), and the `lab_reader` credential
authenticated fine through the RDS Data API (`SELECT current_user` → `lab_reader`,
server-side). The two UI error strings are a generic wrapper over a **TCP reject**;
neither is a real auth or URL error.

The cause, **proven by a temporary VPC flow log** on the cluster: the
connection-test probe arrived from AWS-native **NAT egress** IPs, **REJECTed** by
the security group and **absent** from `ip-ranges.salesforce.com`, but present
verbatim as `/32`s in a **different** Salesforce source — the help article **"IP
Addresses Used by Data 360 Services"** (`data.c360_a_data_cloud_ip_address_allowlist.htm`),
which is the list the Aurora connector's own "Before you begin" links to. The two
manifests are not interchangeable:

- `ip-ranges.salesforce.com/ip-ranges.json` = the Salesforce **core/app-fabric**
  ranges (the `155.226.x` block). The external-database connector does **not**
  egress from it.
- the **"IP Addresses Used by Data 360 Services"** article = the AWS-native
  **Hyperforce NAT egress** IPs Data 360 uses to reach external services (S3,
  Snowflake, SFTP, and the DB connectors) — published as per-region `/32`s, which
  is why they resolve into AWS's own regional EC2 ranges. **This is the
  authoritative source for allowlisting a customer DB.**

**The region twist (the part that cost the most).** The METHOD above was first
proven against the **wrong org**: an operator mistake set the connection up in a
different project's org, whose Data Cloud tenant is in **ca-central-1**. The
flow log there captured `3.98.79.254` / `15.223.107.129` — ca-central-1 NAT
`/32`s — REJECTed, absent from `ip-ranges.json`, present in the article. That
proved the article is the source, but the IPs and region were the wrong org's.
The lab's **actual** tenant (home-org instance `CDP2-AWS-PROD3-EUCENTRAL1`) is in
**eu-central-1** (Frankfurt). After repinning to the article's eu-central-1
`/32`s and applying them, the connection test succeeded and a fresh flow log
captured the real eu-central-1 probe egressing from **`3.64.2.81`** and
**`18.198.9.100`** — both in the pinned set, both **ACCEPTed**, "Connection was
established." So the eu-central-1 `/32`s are now empirically confirmed for this
tenant, not merely documented.

The refinement to D69's lesson has **two** parts: (1) the region must be the
**Data Cloud tenant's** — read from its home-org instance name, not the core
org's instance, not where the Aurora cluster lives — and confirm which org you
are even in before trusting a capture; (2) the **source manifest** must be the
Data 360 Services article, not the app-fabric `ip-ranges.json`.
`config/salesforce_ip_ranges.yaml` is repinned to the article's 12 eu-central-1
`/32`s, the stale `/23` (and the interim ca-central-1 set) revoked, and
`deploy/obs/deploy_datacloud_ingress.sh --verify` — which used to fetch the JSON
manifest and diff it — now checks that every pinned `/32` is actually authorized
on the SG (the article has no machine-readable manifest to diff against; drift is
re-checked by hand).

**Correction 2 — the connection is UI-only, not REST-scriptable. D69 item 4 was
wrong.** D69 item 4 reversed the original "UI-only" scope after live discovery
showed `GET /ssot/connectors/AwsRdsAuroraPostgres` returns a create schema, and
concluded WS19 would ship `scripts/create_datacloud_connection.py` posting to
`POST /ssot/connections`. In the build that path proved a dead end: there is **no
documented request-body wrapper** for this connector, the one external example
(`dc-cli`) uses `credentials[]`/`parameters[]` of `{paramName,value}` that
**contradicts** the org's own `connectionAttributes` schema term, a lone
`connectionName` is rejected, and probing the shape blindly against a **production**
org risks orphaning a real connection. The connector's *documented, supported*
create path is the Setup UI (Data Cloud Setup → External Integrations → Other
Connectors → New → AWS Aurora PostgreSQL Source), which has **two** name fields —
Connection Name (label) and Connection API Name (auto-derived) — explaining the
body rejection. No script was written; the connection was created in the UI. D69
item 4's downstream claims still hold: **Zero Copy vs Batch is chosen at the
data-stream step, not connection-create**, and Tableau Next authoring has no REST
API the lab drives.

**What stands from D69.** The direction (federate, don't ETL), the scoped
TLS-only 5432 path as the store's one deliberate ingress, `lab_reader` as the
identity, and the tenant-region rule are all unchanged and correct. This ADR
narrows two implementation specifics, it does not reopen the decision.

See D69 (the connector decision this corrects), D23 (`lab_reader`, the store),
`config/salesforce_ip_ranges.yaml` and `deploy/obs/deploy_datacloud_ingress.sh`
(the repinned source + reworked verify), and plan/07-workstreams.md WS19 (the
build).

## 2026-08-10 — D72: embedding a Tableau Next dashboard on a non-Salesforce origin took FOUR distinct gates behind a misleading "SDK Initialization Complete" — and the CSP surface is TWO complementary allowlists, not one

**The symptom.** With the JWT-bearer frontdoor flow (the console's `/api/tableau/frontdoor`) working
— token minted, SDK reporting **"SDK Initialization Complete"** — the inline dashboard still failed
to render for the owner. That message is a misleading success: the **Tableau Next Embedding SDK
renders through Lightning Out**, which frames a Salesforce Lightning app in an **iframe** on the host
origin, and every real gate is *downstream* of SDK init. It took four separate fixes, each masking the
next. This ADR records all four because they generalize to **any Tableau Next / Lightning Out embed on
an external site**.

**Gate 1 — the CSP surface is TWO allowlists governing OPPOSITE directions; you need BOTH.** The
browser blocked the iframe:

```
Framing 'https://<my-domain>.my.salesforce.com/' violates the CSP directive:
  "frame-ancestors 'self' *.slack-gov.com *.slack.com" — request blocked.
→ LightningOutError: unable to load the iframe.
```

The trap — and the correction this makes to my own earlier reasoning — is assuming one CSP lever does
the whole job. There are two, on opposite sides of the frame boundary:

- **`frame-ancestors`** — who may *frame the org*. The origin goes in the org's **Trusted Domains for
  Inline Frames** (Setup → Session Settings → Clickjack Protection), tagged **IFrame Type = LightningOut**.
  This is the one that fixed the blocked-iframe error above. **Correction (2026-08-13, architecture-sweep):
  this ships as metadata — it is NOT UI-only.** The list is *not* a field on the `SecuritySettings`
  metadata type (which carries only the clickjack toggles), but it IS carried by a DIFFERENT, dedicated
  type — **`IframeWhiteListUrlSettings`** (entries of `context=LightningOut` + `url`), structurally
  parallel to the `CspTrustedSite` below. Calling it UI-only *because* it wasn't on `SecuritySettings`
  was this repo's own "no Metadata type for X ≠ no API" trap. Retrieved live and validated check-only
  against the org; it ships as
  `salesforce/.../iframeWhiteListUrlSettings/IframeWhiteListUrlSettings.iframeWhiteListUrlSettings`.
- **`frame-src` / `connect-src` / `img-src` / `style-src` / `font-src` / `media-src`** on the
  Lightning Out content — what the *framed dashboard itself* may load (its own iframes, XHR/data
  calls, images, fonts, styles). Populated by a **`CspTrustedSite` with `context = LightningOut`**
  (the six `isApplicableTo*` booleans map one-to-one to these directives). This ships as metadata:
  `salesforce/.../cspTrustedSites/A2A_Lab_Console.cspTrustedSite`.

**The evidence they are complementary, not redundant.** Salesforce's own reference Lightning Out embed
— the built-in **Slack** integration — ships **both**: a `CspTrustedSite` (`*.slack.com`,
`Context=LightningOut`, all six directives) **and** the `*.slack.com`/`*.slack-gov.com` entries in
Trusted Domains for Inline Frames. Our `A2A_Lab_Console` CspTrustedSite is structurally identical to
it. **Earlier in this session I wrongly called the CspTrustedSite "dead" and pulled it** — the reasoning
error was proving only that it doesn't drive `frame-ancestors` (true: `*.slack-gov.com` was in that
header with no matching CspTrustedSite, and our record never appeared there) and over-generalizing that
to "does nothing." In fact it was **active throughout every successful render**, including the one where
the embed finally worked; it governs the *other* directives. It was restored. Removing either allowlist
risks breaking a working embed, and the Slack precedent says keep both.

**Gate 2 — third-party cookies are mandatory.** The framed Salesforce origin is *third-party* to the
console origin, so it can only hold its session if the browser permits third-party cookies. Blocked
(Safari default, Chrome's phase-out) → the iframe can't authenticate and stays blank. This makes the
inline embed **inherently fragile** on locked-down browsers and is the standing reason the deep link +
snapshot remain the durable owner path (D36).

**Gate 3 — a real Salesforce session, minted server-side.** With no session the SDK falls back to
framing bare `www.salesforce.com` (which blocks *itself* via `X-Frame-Options: sameorigin`). The
console mints a session per render via the JWT-bearer → `/singleaccess` frontdoor flow (needs the
`web` scope, which client-credentials never grants — hence JWT-bearer as the run-as user), so this
failure never reaches a signed-in owner. An unauthenticated console session (e.g. incognito, or after
a hard-reload dropped the login) reproduces the `www.salesforce.com` fallback and is a false alarm.

**Gate 4 — the SDK clobbers `style.height`; size via the *attribute*.** Once framing worked the
dashboard rendered, but *tiny*, inside its own `overflow:auto` scroll box, ignoring the host height.
Reading the pinned SDK bundle: the `<analytics-dashboard>` element's `connectedCallback` does
`this.style.height = <stored attribute value>` (default `100%`), **overwriting any inline
`style.height`** on mount. The fix is the element's **`height` attribute** —
`el.setAttribute("height", "1000px")`, the SDK's own sizing API — not an inline style or CSS on the
element, plus growing the container to match.

**What this means going forward.** For an external Tableau Next / Lightning Out embed, THREE org
allowlists are in play, each a different direction — plus browser and sizing:
- **`CorsWhitelistOrigin`** (metadata) — the SDK's `fetch`/XHR calls *out* to the org (why the token
  exchange worked all along).
- **`IframeWhiteListUrlSettings` `context=LightningOut`** (metadata — Trusted Domains for Inline
  Frames) — `frame-ancestors`: who may frame the org. (Earlier called UI-only; corrected above —
  it ships headless.)
- **`CspTrustedSite` `context=LightningOut`** (metadata) — `frame-src`/`connect-src`/etc. on the
  framed content: what the dashboard may load.
Then: the viewer's browser must allow **third-party cookies**; the console must supply a **real
session** (server-minted `web`-scope frontdoor); and the SDK element is sized via its **`height`
attribute**. Same-user proof the data pipeline was healthy the whole time: the dashboard renders fully
in the in-org Lightning app for the exact user the frontdoor runs as.

See D36 (owner-only embed posture), D70/D71 (the UI-only build steps), WS19 (the M10 build), the
`a2a_lab_tab_embed` ECA, the `CorsWhitelistOrigin`, the `A2A_Lab_Console` CspTrustedSite, and
plan/09-deployment-map.md L6.

## 2026-08-12 — D73: build the Agentforce Session Trace OTel path, but keep the DMO harvest LIVE — same data, and only one route can be the coverage column

**Context.** Agentforce shipped a Session Trace OpenTelemetry API
(`GET /services/data/v66.0/einstein/audit/otel/{session-id}`, beta —
https://developer.salesforce.com/docs/ai/agentforce/guide/otel-api.html): a
session's trace returned as an OTLP/JSON `resourceSpans` document — turns,
messages, LLM calls, actions, metric scores, feedback, each a span. The M11
Agentforce harvest today (`src/observability/salesforce_source.py`) assembles
the same picture by hand: `SELECT FIELDS(ALL)` over four STDM DMOs, a manual
interaction→session FK walk, 200-row pages with OFFSET, backfill of referenced
sessions, and field-name heuristics because `ssot__*` column names drift
between orgs. The question was whether to switch the live harvest onto the new
API.

**What the OTel API actually is.** The same Data 360 record, read through a
pre-joined standard view. It is NOT a new data source and NOT more data — the
Agentforce docs describe it as a projection of the same Session Tracing / Gen
AI Audit store the DMOs expose. So switching would not change a single number
on the dashboard or in the analysis; it changes only the *retrieval mechanism*.

**What the retrieval mechanism buys, on that same data.** The join is the
server's — no manual FK walk, so the entire orphan bug class disappears (the
DMO path once stranded 823 events in Aurora by mis-joining step rows on a
`NOT_SET` FK). A stable OTLP schema replaces the drift-prone column heuristics.
And it is one round trip per session instead of paged `FIELDS(ALL)` across four
DMOs. Real wins — but on retrieval, not on truth.

**What ruled out switching the live path.** Three beta limits, each fatal to
the coverage sweep the DMO path serves: (1) **single-session only** — the
endpoint takes ONE session id; there is no bulk read, so a "harvest every
Agentforce session in the store" pass would be N GETs behind an id
enumerator, versus one paged `FIELDS(ALL)`; (2) **72h lookback** — it cannot
reconstruct history the DMOs still hold; (3) **beta** — not a foundation for
the live "harvested from all platforms" claim. The DMO path's bulk read is
exactly the property the coverage column needs.

**Decision.** Build the OTel source now
(`src/observability/salesforce_otel_source.py`) so the capability exists and is
tested, but ship it under its OWN platform name (`salesforce-otel`), reachable
by name in `obs_harvest.py` and NEVER in the unqualified sweep — so it neither
doubles the Agentforce column nor redefines "all platforms," and never clobbers
the live `salesforce` rows. The live harvest stays on the DMO path. When the
API leaves beta and grows a bulk read, promoting it is a one-line change in
`PLATFORM_SOURCES`, not a rewrite — which is the whole reason to build it now.
This is the same trust-under-pressure move as the cost sentinel refusing a
comparison it can't back (D44): capability without overclaiming that it
replaces the measured path. Captured as a field insight
(`agentforce-otel-same-data-standard-route`) and an in-flight What's Next tile;
tracked as WS23.

See WS23 (plan/07-workstreams.md), M11 (plan/05-observability.md), D37 (the
F6 a2a_lab_obs caller identity the source reuses), D44 (refusing an unbacked
claim), and `src/observability/salesforce_source.py` (the live DMO path).

## 2026-08-12 — D74: the fan-out MCP server gets bespoke `submit_<unit>`/`check_task` tools that MIMIC the A2A task lifecycle in MCP — not the native MCP Tasks extension, which we could not verify the client supports

**Context.** WS11 items 8–10 made fire-then-poll a run-time choice on the
*host-side* fan-out ("tool" variant): our own code is the A2A client, so it can
`submit` each leg and poll to done. The "mcp" variant — the same Managed Agent
with three remote MCP tools on our Lambda, where the MODEL schedules the units —
had no async path: its `consult_<unit>` tools each run one blocking `run_one`
inside an API Gateway request, so a cold platform leg (Agent Engine ~34s,
AgentCore 31–56s) times out against the 29s integration ceiling D41 measured.
The remaining WS11 items 6–7 were to give the mcp variant its own async path.

**The fork.** MCP has since gained a native long-running-task shape — an
`io.modelcontextprotocol/tasks` extension where a tool call returns a task the
client polls. If the Managed Agents MCP client supports it, the right move is to
lean on the standard rather than invent a parallel one. So: **verify native
client support first, and only fall back to bespoke tools if it is
unverifiable.** Research (spec + SDK + Managed Agents docs, then reasoning about
what the workspace's MCP client actually negotiates) could NOT confirm the
managed client negotiates or drives the Tasks extension — the capability is not
documented as supported, and we cannot make the client poll a task we cannot
observe it accepting.

**Decision.** Build the async path as **bespoke `submit_<unit>` + `check_task`
tools** on the same fan-out server, shaped to map cleanly onto the A2A/Tasks
lifecycle so a later switch to the native extension is a swap, not a rewrite.
`submit_<unit>` creates a durable task (the Aurora store from item 4), self-
invokes the worker in its own execution window (`InvocationType='Event'`,
because Lambda freezes background work after the response — D47), and returns a
task id in ~1s without running the leg; `check_task` reads state by task id, or
by run id for all three units at once; the MODEL drives the poll loop. Both tool
sets live on the ONE deployed server, and async is selected per run by a
fire-then-poll SYSTEM prompt (`system_async`, applied via `agent_with_overrides`
— no redeploy to switch topology). This is deliberately the A2A submit/poll
lifecycle *re-expressed in MCP*: the same shape item 3 measured over real A2A
endpoints, now something the model schedules rather than our client.

**Why bespoke rather than wait for the native extension.** The lab's claim is a
cross-platform comparison of *who schedules parallel work* — a host, a graph, or
the model — and fire-then-poll under MCP is a data point that comparison wants
now. A tool the model can call and poll produces that data today; it also
degrades honestly (a leg whose protocol has no task lifecycle — an AgentCore leg
— falls back to a blocking call, recorded `async→sync`, never hidden). When the
native Tasks extension is confirmed supported, the bespoke tools retire behind
it. Same trust-under-pressure posture as D44/D73: ship the measurable capability,
do not overclaim it uses a standard it may not.

**What is held for the operator.** The code and its unit tests are in
(`src/fanout_mcp/tools.py`, `lambda_entry.py`, `orchestration/agents.py`,
`cma.py`, `run_fanout.py`, `index.html`); the LIVE poll-vs-busy-wait measurement
needs the fan-out bundle redeployed with the new tools and the orchestrator re-
provisioned to write `system_async` against the live Anthropic API. On Lambda
polling is what advances the work, so a model that backs off politely makes its
own run slower — that is the measurement item 7 exists to take.

See WS11 (plan/07-workstreams.md, items 6–7), D41 (the fan-out MCP server and
the gateway ceiling), D47 (the durable store + separate-invocation worker, and
why background work must not run in the response invocation), and D61 (the
same-agent-two-inventories comparison this preserves).

## 2026-08-12 — D75: the async fire-then-poll WORKER gets its own, larger per-leg budget — it is not gateway-bound, and inheriting the sync budget defeated the whole point of async

**Symptom.** First live async mcp-variant run against a COLD Foundry leg: the
Commercial/Legal unit came back "Did not answer (timeout)". The task itself was
fine — `lab.fanout_tasks` for run `7ef510e2` shows the commercial task reached
**COMPLETED** at 27.1s — but its stored `result` was
`[leg unavailable: foundry — timed out after 25s]` (the leg measured 26,512 ms).
So the fire-then-poll lifecycle worked perfectly and stored a *timeout marker* as
the answer.

**Root cause.** The async worker (`fanout_mcp.tools.worker_runner` → `run_one`)
ran the leg with `leg_timeout_s()` = `A2ALAB_LEG_TIMEOUT_S` = **25s** — the value
`deploy/fanout/deploy_fanout.sh` pins for the *synchronous* `consult_*` path
because that path runs inside an API Gateway request bounded by the non-raisable
29s integration ceiling (D41). But the worker is a **self-invoke
`InvocationType='Event'` Lambda** (D47) — there is no gateway in front of it and
no request held open. Its entire reason to exist is to let a slow/cold leg run
*past* that ceiling, and it was applying the exact constraint it exists to
escape. Foundry cold (~26.5s) is precisely the case async should serve. Worse,
the function was deployed `--timeout 28`, so a slightly colder leg would have hit
the harder failure: the function hard-killed mid-worker, leaving the task stuck
WORKING and the model polling to its own give-up. (The `lambda_entry.py` header
had *already* documented the intent — "a leg is allowed 120s … the function
timeout must exceed that" — but the deploy shipped 25s/28s, so the comment and
reality had silently diverged.)

**Decision.** Give the async worker a **distinct, larger budget**:
`async_leg_timeout_s()` reads `A2ALAB_ASYNC_LEG_TIMEOUT_S` (default 120s, the
non-gateway `LEG_TIMEOUT_DEFAULT_S`), threaded into `run_one`/`_run_leg` as an
explicit `timeout_s` override so the sync path keeps its 25s and only the worker
changes. The Lambda **function** timeout is now computed from that async budget
+ margin (135s), not the sync one — a function timeout below the worker's budget
is the stuck-WORKING trap. Raising the function ceiling does not harm the sync
path: the gateway still 504s a client at 29s and `consult_*` self-limits at
`LEG_TIMEOUT_S`, so the extra headroom only serves the off-request worker. The
async orchestrator prompt's budget line is now `timeout_note_async()` (the async
number), not the sync one.

**Prevention / what this makes true.** Warming a runtime still helps (a warm
Foundry leg is ~17s), but async now *finishes* a cold leg instead of reporting it
unavailable — which is the capability WS11 set out to demonstrate. The guardrail
that the leg budget stays under the gateway on the sync path is preserved; the
new invariant is "the function timeout exceeds the ASYNC budget", encoded in the
deploy script.

**Held for the operator.** Redeploy the fan-out bundle
(`deploy/fanout/build_zip.sh && deploy/fanout/deploy_fanout.sh` — a code change,
full rebuild) so the worker runs the new budget, and re-run
`scripts/setup_fanout_orchestrator.py --mcp` to write the corrected
`system_async` prompt. See D74 (the async tools), D47 (the separate-invocation
worker), D41 (the gateway ceiling this budget is deliberately NOT bound by).

## 2026-08-12 — D76: fire-then-poll for all three supplier-disruption controllers — the poll loop runs in a DIFFERENT place under each, and Agentforce can only take the async half by proxy

**Context.** WS11 built A2A fire-then-poll for the Claude (Managed Agents)
orchestrator two ways — a host-side custom tool (our code runs submit+poll) and
remote MCP tools (the model runs it), items 6–9. The lab has three
supplier-disruption orchestrators on one axis (who owns concurrency: a host on
Managed Agents, a graph on ADK, a serial Apex budget on Agentforce). The other
two had only the blocking dispatch. This extends fire-then-poll to them — but the
interesting part is not "add async", it is that **the submit/poll loop physically
runs in a different place under each controller**, and one of them cannot run it
at all.

**Decision — one implementation, three homes for the loop.** All three route
through the SAME seam (`orchestration.runner.run_one` / `dispatch`), so the
capability detection, the flapping-404 ride-through (D74/item 12), the async→sync
fallback for a leg with no task lifecycle, and the partial-failure contract are
written once. What differs is *where* the loop turns:

- **Claude / Managed Agents (already built).** Host-side tool: our code is the
  A2A client, submit+poll inside one custom-tool call. Remote MCP: the *model*
  polls `check_task`, so the turn count is the poll count (D74).
- **Google ADK / Agent Engine.** The fan-out is DECLARED (`ParallelAgent`), so
  no host and no model schedules it — the framework does. `_leg_tool` now calls
  `run_one` rather than a bespoke A2A call, and `dispatch_mode`/`trace_id` thread
  from the inbound A2A task metadata (`execute()`) through
  `build_fanout_orchestrator` into each unit's tool. The poll loop therefore runs
  **inside the ParallelAgent branch, in the GCP container**, off any gateway, on
  the full async budget (`async_leg_timeout_s()`), bounded only by the
  orchestrator's own A2A deadline. Nothing calls back to a lab host.
- **Agentforce.** It **cannot poll**: its only GA outbound is one serial Apex
  callout inside a 120s transaction budget. So the async loop runs at the
  **bridge**, on the orchestrator's behalf, during the single callout Apex holds
  open — the SAME `orchestration.dispatch` the Managed Agents host tool runs.
  Agentforce never sees a task id. The bound is that ~110s callout, NOT an API
  Gateway ceiling, because the bridge is a long-lived Fargate service, not a
  Lambda. This is the honest shape: a serial-outbound platform can take the
  asynchronous half of A2A, **but only one layer down, never itself** — by proxy.

**How the mode reaches the bridge for Agentforce.** The Apex `askOne` body is
`{message, session_id, trace_id}` and carries no dispatch field, so the mode
rides the *situation text* as a `fanout-dispatch:` `[A2A-LAB ROUTING]` block
(`af_channel.dispatch_block`), exactly like the existing channel/route/topology
toggles (D28/D61). The bridge's `_fanout` reads it (`read_dispatch_mode`) and
**strips every routing block** (`strip_routing_blocks`) before the legs see the
situation, so no lab directive leaks into a business-unit prompt. Absent or
stripped → `sync`: the block is only strictly required for async, and its absence
degrades to the blocking path, never to an error. UPDATE 2026-08-12: the
Agent Script's DELEGATED path now explicitly appends any `[A2A-LAB ROUTING]`
block(s) UNCHANGED after the situation when it calls the fan-out action
(published + activated as v2). One live async run is still owed to confirm the
block survives the model turn into the Apex `question` value — an LLM
instruction, not a guaranteed wire contract; the safe default keeps an
unforwarded block a silent fall back to sync rather than a failure.

**Console.** `dispatch_mode_toggle: true` on `supplier-disruption-adk` and
`-agentforce`; the frontend dispatch radio was already generic, so the only UI
work was making `fanoutControlsDetailHtml` controller-aware — CMA keeps the
host-vs-model prose, ADK gets the graph-branch prose, Agentforce gets the
by-proxy-at-the-bridge prose; the per-platform store behaviour (Agent Engine
flapping 404, Foundry cold start) is shared, and "why async shows extra turns"
stays CMA-only because it is a property of the model-driven MCP variant.

**Tests.** `tests/unit/test_af_channel.py` (block round-trip: clamp, default to
sync, strip every block); bridge `_fanout` dispatch-mode threading + block
stripping; ADK `_leg_tool` async→`run_one` wiring including the async budget and
trace-id minting. All pass; no live platform needed.

**Held for the operator.** Three redeploys, all code/config changes (full
rebuild, not `--skip-build`): the ADK orchestrator
(`deploy/adk/deploy_adk.py --role orchestrator` — ships the new `agent.py`), the
bridge (ships `_fanout` + `af_channel`), and the console (bakes
`config/scenarios.yaml` + `index.html` + `app.py`). No Salesforce deploy is
needed for the happy path; a follow-up to make the orchestrator's Agent Script
forward the `fanout-dispatch` block would remove the "unverified" caveat above.
Then one live async run per controller to record the poll cadence and per-leg
mode. The three controllers and where each one's poll loop runs are narrated in
full in plan/14-supplier-disruption-orchestrators.md (which also answers the
"can a Salesforce Flow poll natively" question: buildable headlessly, but a
Pause resumes across a new transaction and cannot return into the agent's turn,
so it fits the D16/D17 deliver-to-a-record shape, not in-turn orchestration).
See WS11 item 13, D74 (the async tools + the header fix), D75 (the worker's
non-gateway budget), D47 (the separate-invocation worker), D41 (the gateway
ceiling this dissolves), and D61 (the Agentforce fan-out topology this rides on).

## 2026-08-16 — D77: the LangGraph agent (WS4) is hosted on HEROKU, not LangGraph Platform — so it is served through the lab's OWN adapters, and it is the lab's first non-AWS-hosted platform

**Context.** WS4 (plan/07) originally scoped the open-source-framework column as
"LangGraph on **LangGraph Platform**": the managed Agent Server exposes A2A
(`/a2a/{assistant_id}`) and MCP *natively*, and LangSmith is the queryable-SaaS
observability backend. The operator chose to deploy the LangGraph agent to a
**Heroku** team instead. That is a hosting-shape decision, not a framework one —
worth recording because it changes what WS4 demonstrates and how the agent is
served.

**Decision.** Host the LangGraph agent on Heroku (one team app, container
deploy). Because Heroku is a generic PaaS with no agent-protocol surface of its
own, the agent is served through the lab's OWN `serve()` adapters — REST/MCP/A2A,
exactly like `platforms/strands` and `platforms/openai` — rather than consuming
LangGraph Platform's native endpoints. The agent INTERIOR is unchanged either
way: a `create_react_agent` ReAct graph (agent node + `ask_agentforce` tool
node), delegation-guarded (D27), Haiku-tier brain via `langchain-anthropic`.

**Consequences.**
- **First non-AWS host.** Every other hosted seam is on AWS (Fargate faces task,
  AgentCore runtimes, Lambdas). LangGraph on Heroku is the lab's first platform
  hosted off AWS — a genuinely new box in the estate (plan/09).
- **One dyno, three protocols.** A Heroku web dyno gets exactly one HTTP `$PORT`,
  so `python -m platforms.langgraph --protocol all` reuses the faces multiplexer
  (`src/faces.build_faces_app(faces=LANGGRAPH_FACES)`) to mount the three
  langgraph faces behind one origin. The `langgraph-*-hosted` twins are therefore
  PATHS under `${A2ALAB_LANGGRAPH_BASE}` (`/langgraph-rest`, `/langgraph-mcp/mcp`,
  `/langgraph-a2a`) — the same shape as the Fargate faces twins. `langgraph` is
  deliberately NOT added to the module-level `FACES` tuple: that tuple is the
  Fargate faces task, and langgraph does not ride it.
- **Traces cross clouds via the Data API, not a VPC.** Off-VPC Heroku writes hops
  to the shared Aurora store through the rds-data **Data API** (an HTTPS AWS API:
  `A2ALAB_TRACE_SINK=postgres` + `A2ALAB_PG_CLUSTER_ARN`/`A2ALAB_PG_SECRET_ARN` +
  a scoped AWS access key as a Heroku config var) — no VPC peering. This is why
  the Heroku image carries the `aws` extra alongside `langgraph`.
- **What WS4 loses and keeps.** It loses the "framework-vs-managed-PLATFORM"
  contrast (we serve the protocols ourselves, so there is no native Agent Server
  A2A/MCP to compare). It KEEPS the queryable-SaaS observability column: LangSmith
  is host-agnostic — LangGraph/LangChain emit runs to it whenever
  `LANGSMITH_API_KEY`/`LANGCHAIN_TRACING_V2` are set, on Heroku exactly as on
  LangGraph Platform.
- **Headless deploy.** `deploy/heroku/deploy_langgraph.sh` uses the Heroku
  Platform API + Container Registry over docker+curl (app create, config vars,
  image push, release) — no interactive `heroku login`. The one irreducible human
  step is minting the API token (`heroku authorizations:create`). No environment
  identifier is hardcoded: `HEROKU_APP`/`HEROKU_TEAM`/`HEROKU_API_KEY` come from
  `.env`.

**Status.** Scaffold, targets, multiplexer, deploy script, and tests are BUILT
and committed. The `langgraph-*-hosted` twins + the hosted-mode remap are staged
COMMENTED in `config/targets.yaml`, to be uncommented in the same change as the
first successful deploy (so the matrix shows no phantom live cell). The deploy
itself waits on the operator's Heroku API token and team-access confirmation.

**Addendum (LIVE 2026-08-17, commit `29942a5`).** Deployed to Heroku team
`sfdc-ta` as app `a2a-lab-langgraph`; the hosted twins + remap were uncommented
in the same change. The one non-obvious deploy gotcha: Heroku's Container
Registry rejects OCI manifests, and Docker 29's containerd store emits OCI, so
the build pushes via buildx `--output type=image,oci-mediatypes=false,push=true`
(Docker schema2). Cross-cloud trace sink went live 2026-08-19 (WS4 item 10).

## 2026-08-19 — D78: the LangGraph pair goes live over A2A fire-then-poll — and for the REVERSE direction the BRIDGE runs the poll loop, because the Apex callout cannot

**Context.** D77 hosts the LangGraph agent on a Heroku web dyno. Heroku's router
enforces a HARD 30s request ceiling (error **H12**): any single HTTP request held
open past 30s is killed server-side with an "Application Error" page. A real
LangGraph answer runs **26–40s** (Haiku ReAct + the Agentforce consult), so a
*synchronous* request that straddles 30s dies — measured, not theoretical: a 32s
reverse answer was H12'd, a 13s one passed (plan/03). This is not a LangGraph
fault or a lab-code fault; it is the PaaS's front-door timeout, the same
gateway-ceiling problem WS11 was written for, now on a different host.

**Decision.** Serve BOTH WS4 directions over the WS11 A2A fire-then-poll
lifecycle (D74/D76): `submit()` returns a task id in ~1s, then `tasks/get` is
polled to a terminal state, so no single request is ever held past the ceiling.
The interesting half is WHERE the poll loop runs, which differs by direction —
the same principle D76 recorded for the three supplier-disruption controllers.

- **Forward (`langgraph-to-agentforce`) — the browser polls.** The console's
  `/api/run` submits and its `/api/run/poll` drives `tasks/get`, exactly the
  existing `console_dispatch: submit_poll` path. The scenario retargeted
  `langgraph-rest → langgraph-a2a`. Ships with a CONSOLE redeploy alone: the live
  dyno's A2A face already serves submit/poll (shared `create_a2a_app` +
  `InMemoryTaskStore`), so no LangGraph redeploy is needed for the transport.

- **Reverse (`agentforce-to-langgraph`) — the BRIDGE polls, on Apex's behalf.**
  Agentforce's outbound is one synchronous Apex callout; Apex cannot itself poll.
  So the bridge absorbs the loop: a target flagged **`bridge_dispatch:
  submit_poll`** in `config/targets.yaml` is driven by `run_target_async()`
  (`src/orchestration/runner.py`, reusing `_run_leg_async`) instead of a blocking
  `client.ask()`. The bridge submits + polls the Heroku A2A face and returns the
  finished answer to the one Apex callout — which therefore only ever waits on
  sub-second requests. The bridge can do this precisely because it is a
  long-lived Fargate service, not a frozen Lambda: it keeps computing between the
  sub-second HTTP turns. `run_target_async` degrades honestly — a remote that
  takes the submit but won't serve the poll falls back to blocking `ask()` and
  reports `dispatch_mode: async→sync`; a non-async client (rest/mcp/agentforce)
  reports `sync`, so the flag is a safe no-op on the wrong target.

**Consequences.**
- **A new opt-in target option, mirroring `console_dispatch`.** `bridge_dispatch:
  submit_poll` is read off the EXACT target name (`reg.get(...)`, remap-free), so
  `langgraph-a2a` carries the flag while the `A2ALAB_MODE=hosted` bridge still
  remaps the *client* to `langgraph-a2a-hosted` on Heroku. New reverse async
  seams set this flag rather than branching in `app.py`.
- **A three-level timeout ladder, innermost-fails-first.** Apex callout **110s** >
  bridge submit+poll **100s** (`A2ALAB_BRIDGE_ASYNC_TIMEOUT_S`) > dyno answer
  **90s** (`LANGGRAPH_ANSWER_TIMEOUT_S`, raised 40→90 now the 30s ceiling no
  longer binds). The ordering is the design: the dyno gives up before the bridge,
  the bridge before Apex, so a stuck answer surfaces as a clean timeout at the
  right layer, never as a caller waiting on a dead request.
- **Deploy order matters: bridge first, then the twin.** The new bridge image
  must be PRIMARY (it holds the submit_poll branch + the baked `targets.yaml`
  flag) BEFORE the twin is republished to post `target=langgraph-a2a`. Reversed,
  the old bridge would call blocking `.ask()` to the A2A face and H12 again. This
  is the general rule for any "producer emits a new value the consumer must
  already understand" cutover.
- **Republishing the twin is a production agent change.** The D25 LangGraph-paired
  twin's `ask_external_researcher` action (and its input schema) now name
  `langgraph-a2a`; shipped by editing the `.agent` authoring bundle then
  `sf agent validate → publish → activate` against `a2alab-prod` (v2).

**Corrected on the way (worth recording).** An earlier version of this work
claimed the reverse was blocked on an "unresolvable Cloudflare tunnel / ALB
cutover unscripted." **That was wrong.** `bridge-lab.agenticthings.com` was cut
over from the tunnel to the `a2alab-bridge` ALB weeks earlier (WS7); the
production `A2ALab_Bridge` Named Credential points at that ALB; there is no
laptop and no tunnel in Path A. The bogus "unresolvable" call came from testing
DNS *inside a sandbox with no outbound DNS*, not from production. The wrong reason
was corrected in `config/scenarios.yaml`, `plan/07`, `deploy/bridge/deploy_bridge.sh`,
and the operator memory in the same change.

**Status.** LIVE, shipped 2026-08-19 (commit `e80010d`). Bridge redeployed (task
def `:11`), twin republished + activated (v2), scenario flipped `coming-soon →
live`, console redeployed (full rebuild — scenarios + plan baked in). Proven end
to end — see plan/03 (a real twin turn returned CRM + LangGraph research in 45.1s
with zero H12; a direct bridge probe reported `dispatch_mode=async` over 10
polls).

## 2026-09-06 — D79: two coding agents on one repo — the propose / critique / settle / implement / cross-review loop, and which model does which work

**Context.** On 2026-09-05/06 Codex (GPT-6 Astra) reviewed the codebase
statically (`build-notes/codex/codebase-review/`: thirteen readiness findings,
seven offline probes, a stdlib eval harness) and Claude Code (Fable 5.1) turned
it into a response plan (`build-notes/claude/codex-review-response-plan.md`),
which Codex then critiqued with six verified corrections
(`build-notes/codex/codebase-review/model-selection-and-plan-response.md`).
Every claim in both directions checked out against source. That is the shape
worth keeping: each agent verified the other's work, and each was better at a
different station. The open question was how to run this deliberately rather
than by accident, and where the joint state lives so neither agent inherits
"whichever plan it read last".

**Decision.** Adopt the five-station loop in `plan/16-joint-agent-workflow.md`:
**propose → critique → settle → implement → cross-review**, with these fixed
rules.

- **The implementer is the agent with harness reach**, not the "better" model.
  Today that is Claude Code (DX MCP server, AWS SSO session, CLAUDE.md loaded);
  Codex could not run `uv run pytest` here. When a Codex environment has the
  same reach the roles invert and the loop is unchanged.
- **No code before the ADR.** Scope (fix vs accept) is the operator's call at
  the settle station and is recorded as a D<n> before an implementer opens a
  file.
- **The reviewer reruns its own evidence** (Codex: probes + harness; Claude:
  pytest + the honesty skills). Findings are answered *fixed / disputed with
  evidence / deferred to D<n>*; tests are never weakened to stay green.
- **Model allocation by station, effort by judgment.** Opus 5 at `high` is the
  implementer default; `xhigh` on security seams, CRM writes, and async state
  transitions; Fable 5.1 by escalation when Opus at `xhigh` still misses, not by
  content type. Codex mirrors this with GPT-5.6 Sol for routine work and GPT-6
  Astra for the hard items and for design review. Sonnet 5 / Sol for mechanical
  items only when no context handoff is needed.
- **Artifacts stay per agent** (`build-notes/claude/`, `build-notes/codex/`); the
  joint state is model-neutral — the ADRs and the `## WS<n>` item lines in
  `plan/07`. No `build-notes/joint/`.
- **The proposer rotates per workstream.** WS25 was Claude's proposal and
  Codex's critique; the next joint workstream is the reverse.

**Consequences.**
- `AGENTS.md` (Codex's orientation guide, 2026-09-06) now points at `CLAUDE.md`
  for the done-definition; both files are required reading at station 4.
- Each batch ends with a checked-in review under `build-notes/<agent>/reviews/`
  and the WS item line flips `⏳ → ✅` only after the verdict AND the deploy.
- The loop is measured with the lab's own coding-agent telemetry (WS9/WS16):
  per-batch cost and edit-acceptance go to `plan/03-results.md`, which is the
  evidence the model table in `plan/16` is revised from — not vendor pages.

**Status.** ADOPTED 2026-09-06. First applied to WS25 (D80).

## 2026-09-06 — D80: WS25 scope — which of the Codex review's findings the lab FIXES, which it ACCEPTS as an evaluation lab, and the corrected premises for both

**Context.** The readiness review grades against production use and says so
(its opening cites NFR-201). The lab's operating model — NFR-201 / X8 exclude
production; the org serves demo data — answers some findings outright and
leaves others as genuine defects under the lab's own rules. Executing every
"Required" line literally would be three to five times the work of the defect
list and would change the operating model. The scope split is the operator's
decision, so it is recorded here before any implementation (D79 rule).

**Decision — FIX (eleven items, WS25 A1–A11).** Trace redaction of serialized
JSON secrets and `user_token` (F04); viewer role enforcement at the protocol
faces and the ungated `DELETE /api/traces` (F01); fail-closed auth when a
hosted token is missing (F06); the brief watcher marking failed sessions
serviced, and non-idempotent brief delivery (F07); model-chosen partial
Account-name match on a real write (F03, write half); the hosted shim's shared
Agentforce conversation across callers (F02 — it corrupts the lab's own
comparisons); atomic claim + lease for durable fan-out tasks (F07); one absolute
deadline for async legs (F08); `matrix.py` passing empty answers (F09);
LangSmith pagination, the un-instrumented Guide path, and wiretap status for
JSON-RPC errors on HTTP 200 (F11); the wheel package list (README risk 4).

**Decision — ACCEPT, with the premise stated honestly.**
- **F03 read half** (`without sharing`, `bypassUser`): deliberate — the Apex
  class header says so; identity propagation is an attribution experiment
  (D36/D37), not an authorization one. Premise: the org holds demo data. That is
  an operating assumption the operator asserts, not a fact source inspection
  establishes; it is written that way wherever cited.
- **F05** full managed toolset + open network: the research brief IS the
  web-research experiment (WS7). Prompt-injection exposure is recorded as an
  untested hypothesis in `config/insights.yaml`, not dismissed.
- **F10** no admission-time spend controls: the cost sentinel (WS12/D44) is
  retrospective by design. A request body-size limit is cheap and goes in with
  A-items; quotas do not.
- **F12** synchronous trace sinks: **corrected premise** — the Postgres sink
  (`PostgresSink.emit`) and `TraceRecorder.record` are synchronous; there is no
  `to_thread` mitigation, and D80 does not claim one. Accepted because the
  evidence-first ethos says a request that cannot record must still answer; a
  dropped-event counter on `/api/obs/summary` is the only addition.
- **F13** analyst SELECT breadth, no purge: **corrected premise** —
  `DEFAULT_TRACE_TTL_DAYS=14` is the DynamoDB sink's TTL, not a JSONL purge.
  JSONL and Aurora have no purge; that is recorded in `plan/05-observability.md`
  as the retention story, and Aurora retention stays a WS19 concern.
- **F07 A2A `InMemoryTaskStore`**: single replica per face; restart-loses-task is
  a recorded platform finding (WS11), not a defect to engineer around.
- **README risk 5**, delegation depth is metadata-borne: D27 is a cooperating
  guard against accidental loops and is documented as such.
- **No CI workflow**: a GitHub Actions `uv run pytest` is ~20 lines and is added
  as a WS25 item rather than argued about.

**Plan corrections adopted from Codex's critique** (all verified against
source): the REST invoke surface is `/invoke` and `/invocations`, and A2A has
both the v1 `SendMessage` and the 0.3 spelling — auth tests exercise the
mounted aliases; the brief object is `A2ALab_Account_Brief__c`; A1's naive regex
misses escaped quotes and JSON-in-a-string, so A1 needs escape-aware, nested and
truncated cases before an implementation is chosen; A4's query-before-insert is
not concurrent-safe and needs a uniqueness boundary on the Salesforce side; A7
needs an accepted-work replay policy, not only one deadline; Codex's
`readiness_probes.py` asserts the DEFECTIVE behaviour and is expected to go red
when fixed — it is kept as the historical reproduction, and the passing
assertions live in pytest.

**The test estate.** The two failing harness regressions are ported into pytest
and must pass; the harness itself stays stdlib-only under
`build-notes/codex/codebase-review/eval-harness/` and is NOT wired into
`uv run pytest` — 71 of its 89 cases grade invented evidence and would read as
coverage the lab does not have. Its `insight` area is the evidence-grading
rubric WS20 uses. No browser automation now.

**Status.** DECIDED 2026-09-06; work tracked as WS25. Nothing implemented yet.

## 2026-09-09 — D81: WS25 batch 3 settlement — the CRM-write idempotency boundary and the trusted account map (A4/A5/A11)

**Context.** WS25 b3 (F07 brief delivery, F03 write-half, F02 shim isolation)
went propose → critique under the D79 loop. Codex's critique
(`build-notes/codex/reviews/ws25-b3.md`) returned REQUEST CHANGES with four
blockers, all verified against source; the plan was revised
(`build-notes/claude/ws25-b3-plan.md` rev 2) to resolve them. Two of the
resolutions change the production Salesforce org or add a trust surface and are
the operator's to settle before implementation (D79 rule). This ADR records
them; the plan carries the rest of the detail.

**Decision — the delivery idempotency boundary is org-enforced and per
(session × account).** `Research_Session_Id__c` alone is not unique per brief
because one scheduled session writes several accounts (one save call each). A new
external-id + **unique** text field `A2ALab_Delivery_Key__c` (value
`<research_session_id>#<account_id>`) is added to **both**
`A2ALab_Account_Brief__c` **and** the standard `Task` object, with FLS on the
integration user's permission set; both records are written by external-id
**upsert** so a concurrent losing writer matches the winning row instead of
duplicating. The Task carries the same field (not a Subject echo) because
activities are disabled on the brief object, so pair idempotency needs the Task's
own org-enforced key. This is a real production-org schema change and is
authorized here; the unique fields are **deployed first** (safe on the populated
objects because a unique external-id field ignores NULLs and every existing row
is null on the brand-new column), and the composite-key duplicate scan is a
**post-deploy assertion**, not a pre-deploy gate — the field is not queryable
until it exists, so a scan-first ordering can never run (see Amendment below).
This supersedes the "app-level query-before-insert alone" option
floated in the b3 plan rev 1 and satisfies the D80 requirement of a Salesforce
uniqueness boundary.

**Decision — account resolution prefers an operator-authored trust map, and a
binding mismatch fails closed.** The scheduled watcher receives only a session
id and the account name is model-provided, so a single preauthorized id cannot be
threaded per call. Resolution uses `A2ALAB_BRIEF_ACCOUNT_MAP` — a **JSON** env
value mapping account name → Account Id (JSON, not a delimiter, because names
contain commas). On a map hit the Id is validated and the Account retrieved; if
the retrieved Account's name conflicts with the model's asserted name the write
is **rejected**, never logged-and-continued (logging it would attach one
account's brief to another). On a miss, the deterministic name resolver runs:
reject empty names, exact match fetching ≥2 rows to detect duplicates, an
optional single `LIKE` fallback that escapes `' \ % _`; ambiguity writes nothing.
`A2ALAB_BRIEF_ACCOUNT_MAP` and `A2ALAB_BRIEF_MAX_ATTEMPTS` are added to
`.env.example` and the `deploy/briefs/deploy_briefs.sh` allow-list so the feature
survives on Fargate.

**Also settled** (no org change, recorded for the implementer): A4 retries by a
per-call delivery ledger replayed with a **direct** `save_brief` call rather than
via managed-session replay (the managed `answered`-set at `runner.py:225-242`
would otherwise skip a failed call), delivered only when every save call
succeeds; A11 removes the dead `if req.session_id is None` guard (the a2a-sdk
generates a context id) and overrides the session key in the shim's reuse mode,
threading the **verified** JWT subject with a `finally`-reset and overwriting any
caller-asserted value, tested through the real executor and overlapping/background
paths; the a2a change ships to faces + shim only (not bridge/console).

**Amendment 2026-09-09 (deploy gate).** The original decision text above read
"the unique fields deploy only after a composite-key duplicate scan is clean" —
a scan-**then**-deploy ordering that cannot execute: a SOQL `SELECT` on
`A2ALab_Delivery_Key__c` before the field exists fails with `No such column`, so
the gate could never run. Corrected to deploy-first / scan-as-post-deploy-
assertion, which is safe because a unique external-id field ignores NULLs and
every existing row is null on the new column. Folded in at deploy time per the
b3 response (Round 1 finding 6, `build-notes/claude/reviews/ws25-b3.md`).

**Status.** DECIDED 2026-09-09. Implementer: Claude Code, branch
`ws25-b3-crm-writes-sessions`. Cross-review: Codex (PASS, round 2).

## 2026-10-02 — D82: TypeSafe's Jev joins as a DECISION SERVICE, not an agent platform — a confidence gate in front of the fan-out (B) and a calibration study over the lab's own wire data (C)

**Context.** Jev (TypeSafe AI's "System One" model, `POST /v1/systemone`) answers
typed questions — `noul` (probability a statement is true), `choice`, `score` —
about a piece of state, and returns a calibrated probability and confidence with
each answer rather than generated text. It speaks neither MCP nor A2A and has no
agent loop, so it is not a seventh platform column: there is nothing to delegate
to and nothing for the protocol matrix to compare. What it *is* is a claim the
lab is unusually well placed to test — "these probabilities are calibrated, so
act above 0.9 and route elsewhere below" — because the lab already makes
routing decisions (the fan-out) and already holds thousands of raw wire hops with
their outcomes (`traces/lab.db`). Every performance figure TypeSafe publishes is
its own; the plan is in `plan/17-jev-system-one.md`.

**Decision.**

1. **B — the unit gate.** An opt-in gate in front of the WS8 fan-out
   (`src/orchestration/gate.py`): one Jev call asks one `noul` per business unit
   ("this situation requires the <unit> unit to act", built from the leg's own
   remit text). p ≥ 0.9 dispatches, p ≤ 0.1 skips, the band between dispatches
   *marked uncertain* — because the runner's contract is that a missing leg is
   reported, never omitted, and an uncertain skip would be a silent omission
   wearing a probability. Every skip is named in the hand-off with its p. The gate
   **fails open**: no key, a timeout or a malformed answer dispatches every leg and
   says so. Thresholds are `A2ALAB_JEV_GATE_DISPATCH` / `A2ALAB_JEV_GATE_SKIP`,
   read at call time.
2. **The gate is restricted to the host-side `tool` variant** of
   `supplier-disruption-cma`. Under `mcp` the model is already the router (it
   chooses which leg tools to call, D41); a second router in the same run would
   make neither measurable. `CmaOrchestrator` refuses the combination.
3. **It is a real experiment surface, not a side script**: the console's
   `supplier-disruption-cma` gains a *Unit gate* radio (`gate_toggle` in
   `config/scenarios.yaml`), `run_fanout.py --gate jev` runs it headless, and
   `scripts/jev_gate_eval.py` scores the gate alone against
   `config/jev_situations.yaml` — 14 situations that need three, two, one or
   **no** units, since the console's default (Rotterdam) needs all three and so
   gives a gate nothing to skip. The set is **author-labelled** and every number
   from it says so.
4. **C — calibration on the lab's wire data.** `scripts/jev_calibration.py`
   extracts judgeable hops from `trace_events`, labels each from the wire's own
   verdict (hop error, failed task, JSON-RPC error, empty answer, unavailable leg
   → no; completed with a non-trivial answer → yes), and asks Jev whether the
   response is a substantive answer — **over the request/response text only,
   never the status column the label came from**. Reported: Brier, ECE, a
   reliability table, and coverage/accuracy at the vendor's bands, overall and for
   status-ok hops. The `yes` label is the weak one (a refusal that arrived as a
   200 is labelled yes — the "check content, not status" case in CLAUDE.md), so
   disagreements are written out for adjudication rather than averaged away.
   C measures whether an answer **arrived**, not whether it was **correct**.
5. **Both experiments run a baseline**: the same statements put to a Haiku-tier
   model as "reply with a probability" (`platforms/jev/baseline.py`,
   `A2ALAB_JEV_BASELINE_MODEL`). "Is Jev calibrated" only means something next to
   "is the obvious alternative calibrated".
6. **Data handling.** The extracted set, the answer cache and the review file
   live under `traces/jev/` (gitignored) because they quote CRM answers from the
   production org. Only aggregates reach `plan/03-results.md`, and only on
   `--record`.
7. **A — protocol fidelity** (does a structured Jev answer survive each
   protocol?) is recorded in `plan/17` and **deferred**: the prediction is already
   readable in the code — A2A flattens to text parts
   (`src/interop/servers/a2a.py` emits `Part(text=...)`, the client keeps only
   text parts) while MCP carries `structuredContent` — and it needs Jev behind a
   lab adapter first.

**Consequences.** The remote fan-out Lambda bundles `src/orchestration` but not
`src/platforms`, so `runner.py` imports the gate lazily inside `dispatch()`; a test
pins that `import orchestration.runner` pulls in no `platforms` module. The
hosted console makes a new outbound call to `api.typesafe.ai` and needs
`TYPESAFE_API_KEY` in its task secret (`plan/09-deployment-map.md`); until then the
radio fails open, visibly. Every Jev and baseline call is a trace hop
(`typesafe-jev`, `claude-haiku-baseline`).

**Status.** DECIDED 2026-10-02. B and C built and unit-tested; live runs need a
TypeSafe key. WS26 in `plan/07-workstreams.md`.

## 2026-10-13 — D83: Agentforce memory runs from a deterministic `before_reasoning` hook, through the BRIDGE — and the agent's reply is the half no hook can see

**Context.** plan/18 Phase 2 gives the Agentforce concierge
(`A2ALab_Memory_Concierge`) Data 360 Agentic Memory. The plan's first draft
assumed Agent Script had no after-turn hook, so ingest would have been either
an action the planner was *asked* to call (unreliable) or an out-of-band
replay. That premise was wrong. `before_reasoning` / `after_reasoning` are
deterministic procedures that run every turn outside the planner and can `run`
actions and `set` variables from their outputs (Agent Script SPEC §5,
"After Reasoning" reference). But `@system_variables` exposes `user_input` and
no variable holding the reply text, so neither hook can ingest the agent side.
Separately, the Data 360 runtime APIs are tenant-only: core
`/services/data/v67.0/ssot/agentic/{context,conversations,memory}` return
NOT_FOUND, so every call needs the JWT-bearer → `/services/a360/token` chain
(plan/18 Phase 0).

**Decision.**

1. **One action, `A2ALabMemoryTurn`, run from `before_reasoning`**, never offered
   in `reasoning.actions`. On the first turn it starts the conversation and
   returns the id into `@variables.memory_conversation`. Every turn it returns
   the context (into `@variables.memory_context`, interpolated into the
   instructions) and ingests `@system_variables.user_input`. The concierge has
   one subagent and no transitions, because a mid-turn transition skips the
   original subagent's `after_reasoning`. The same discipline holds for any
   hook placement.
2. **Via the bridge (`POST /memory/turn` over the `A2ALab_Bridge` Named
   Credential), not Apex-direct.** The bridge already authenticates Agentforce,
   and the memory ECA identity (`plan/18`, D37 per-caller) is already verified.
   `src/interop/memory.py` is the client Phase 3's generic `MemoryAdapter`
   reuses, and the tenant leg becomes a traced hop (`agentic-memory`).
   Apex-direct would need an org-held signing certificate, a second ECA trusting
   it, and Remote Site Settings for My Domain and the tenant host (environment
   identifiers, so rendered and gitignored). It would also be a leg the lab
   cannot trace. It remains a comparison arm with the D30 shape.
3. **Fail-open.** A refused memory call is `ok: false` plus an empty context, so
   an outage costs memory, not the turn. Its timeout is 20 s, inside the
   measured ~85–90 s action budget (`plan/03-results.md`).
4. **Native `context:` flags OFF in the first published version.** The
   Agentforce dialect's `context.memory` / `context.past_conversations` compile
   in this org (`sf agent validate` → 0 errors), but their runtime link to Data
   360 memory is unmeasured. Off keeps recall attributable. On is the second
   arm, as its own version.
5. **The reply is measured before it is engineered.** The agentic setup's
   `AgenticConnector_*` streams (`AiAgentInteractionMessage` among them) may
   already carry Agentforce replies into Data 360. If they don't land in the
   agent's memory conversation, replay replies from the Session Trace feed
   (WS23/D73) via `MemoryClient.ingest(agent_response=…)`.
6. **Owner** is the External variable `memory_owner`, set per persona by the
   caller, with default `a2alab-persona-default`. `owner_type` is `individual`
   (plan/18 open question 3).

**Consequences.** The hosted bridge's secret `a2alab/runtime/bridge` gains
`SF_CLIENT_ID_MEMORY`, `SF_MEMORY_RUNAS_USER` and the signing key as
`A2ALAB_MEMORY_JWT_KEY` (PEM). The key now exists in Secrets Manager as well as
in the D45 chezmoi backup. GetContext on a conversation that doesn't exist
returns 403 with an empty body (2026-10-13; the SDK e2e suite's TC-NEG-17
treats a non-participant owner the same way), so
`setup_agentic_memory.py probe` writes a synthetic turn before reading, and it
is the go/no-go ahead of any deploy.

**Status.** ACCEPTED 2026-10-13, deployed the same day: bridge task definition
:13 (memory identity in its secret), `A2ALabMemoryTurn` + the
`A2ALab_Agent_Actions` grant (6/6 tests, 100% coverage), concierge v1 active.
The tenant smoke and first recall are next. Amended by D84: the native memory
actions make this route one arm of an experiment, not the only path. WS27 in
`plan/07-workstreams.md`.

## 2026-10-13 — D84: Agentforce reaches memory two ways — the bridge route (D83) and its NATIVE memory actions — and which one reaches Data 360 is an experiment, including from a Data Cloud One companion org

**Context.** D83 chose the bridge route on the premise that Agentforce had no
native path to Agentic Memory (plan/18 cited an internal guide: Apex actions
"pending a native integration"). That premise was unchecked. The org's
standard invocable actions (`/services/data/v67.0/actions/standard`, read-only,
2026-10-13) include `manageUserMemory` (`CURATE_AI_AGENT_USER_MEMORY`: an LLM
curates memories from a conversation, returns them as JSON),
`getAgentMemoryPreference` / `updateAgentMemoryPreference` (per user and
agent, v67 only) and `getAgentContext`. They are keyed to a Salesforce
principal: the running user, or `authParticipantId` for Service Agents. What is
NOT known is whether they write to Data 360 Agentic Memory, the store every
other lab platform reads, or to a separate Agentforce user-memory store.

**Decision.**

1. **The route is an experiment, not a settled choice.** The concierge runs
   three arms, each its own published version (plan/18 Phase 2b): explicit
   (D83 v1), native flag (`context.memory` / `past_conversations` on), native
   action (`manageUserMemory` from a hook). After each native-arm turn the
   tenant is read for the same owner. A write that is not visible in Data 360
   under an owner id another platform can name does not count as shared
   memory.
2. **Keep the bridge route regardless of the native result.** It depends only
   on a Named Credential and the home org's memory identity, not on the
   calling org. Under Data Cloud One a companion org's Apex reaches the same
   tenant through the same bridge, which the native actions may not.
3. **A Data Cloud One companion-org arm.** Whether the native actions exist in
   a companion org, and whether their writes reach the home org's Data 360,
   is measured from a real companion org, not inferred.
   `setup_agentic_memory.py native --org <alias>` is the first, read-only step
   there.

**Consequences.** plan/18 gains Phase 2b and open questions 7–8; the D83
rationale stays (tracing, one client shared with Phase 3) but no longer claims
there is no native path. The companion-org arm needs a companion org connected
to this lab org's Data 360, which the lab does not have yet.

**Status.** PROPOSED 2026-10-13. The native-action inventory is captured and
reproducible (`setup_agentic_memory.py native`); the arms are not built. WS27
items 13–15 in `plan/07-workstreams.md`.

## 2026-10-13 — D85: trace hops are written to Aurora off the request path, except in a Lambda

**Context.** The Aurora cluster that holds `lab.trace_events` scales to 0 ACU
and auto-pauses after 300 idle seconds. `PostgresSink.emit` ran the INSERT
inline inside `Hop.__exit__`, so the first hop after a pause waited ~25 s for
the resume, on whatever request was recording it. The memory read made it
visible: trace `ws27-smoke-read-2` shows a 430 ms GetContext inside a
`/memory/turn` that returned at 27.1 s, against Apex's 20 s callout (plan/18,
D83). Every Fargate face, the bridge and the console had the same stall; it
just hadn't been measured against a tight timeout.

**Decision.** `PostgresSink` queues and one daemon worker inserts, in order;
`atexit` drains for up to 30 s (one resume, within Fargate's stop timeout).
In a Lambda (`AWS_LAMBDA_FUNCTION_NAME` set: the shim and the fan-out server)
it stays inline, because the sandbox freezes when the handler returns.
Keeping a floor ACU (0.5, ~$43/month) was the alternative; it buys the
same latency for money and still leaves the inline write on the request path.

**Consequences.** A hop can now reach Aurora up to one resume *after* the
response, so a console view opened in that window may briefly miss it. A
hard-killed task loses at most its unflushed queue. Lambda paths still pay a
resume on a cold database. This needs a full rebuild of each image
that uses the sink (bridge, faces, console, Heroku twin, AgentCore); `--skip-build`
ships the old code (CLAUDE.md).

**Status.** BUILT 2026-10-13 (`src/observability/pg.py`,
`tests/unit/test_trace_sinks.py`). Bridge DEPLOYED 2026-10-13 (task
definition 16, full rebuild), then the same day: faces (16), console (123), the
briefs watcher (faces image) and the three AgentCore runtimes (claude, openai,
strands) and the Heroku LangGraph twin, all full rebuilds. Aurora stays at 0 ACU with auto-pause by operator
choice: the one cold wake before a demo is acceptable.

## 2026-10-14 — D86: the memory ECA runs as a dedicated API-only integration user, pre-authorized by a permission set, not as the org admin

**Context.** D1 promised "a dedicated least-privilege integration run-as user", and
`plan/04-runbooks.md` step 2 still describes one (`a2alab.integration`). It was never
built. Checked 2026-10-14: no such user exists, all six client-credentials ECAs
(`a2a_lab_app`, `_claude`, `_openai`, `_shim`, `_obs`, `_tab_embed`) run as the org
admin, and all seven lab ECAs, `a2a_lab_memory` included, pre-authorize the **System
Administrator profile**. For the memory app the gap is the widest:
- **Admin `sub`.** The app's JWT `sub` is that admin. The private key that signs it
  sits in the hosted bridge's secret (D83).
- **The `api` scope.** It gives a core token full REST reach into the production org
  as an administrator.

So a leaked bridge secret was an org-admin credential, though the app only exists to
read and write one agent's Data 360 memory. The scopes themselves were cleaned up the
same day: the org had kept all ten from the 403 debugging (plan/18), and redeploying
the preset brought it back to `Api, RefreshToken, CDPIngest, CDPProfile, CDPQuery`.
Scopes, though, bound what a token can *call*. The user bounds what those calls can
*reach*.

**Decision.** `a2a_lab_memory` runs as `a2alab.memory@<the org's domain>`, created
headlessly by `setup_agentic_memory.py user`:
- the **Salesforce Integration** license (five free per org) and the **Minimum Access
  - API Only Integrations** profile, which has no UI login and no object access;
- the standard **Data Cloud User** (`GenieUserEnhancedSecurity`) and **Context Service
  Runtime** permission sets, each with its license. Context Service Admin was planned
  and dropped: the Integration license refuses it, and the probe writes and reads
  without it (`plan/03-results.md`, 2026-10-14);
- the repo-tracked `A2ALab_Memory_Integration` permission set, which grants nothing.
  It's the gate.

The ECA's OAuth policy pre-authorizes `A2ALab_Memory_Integration` instead of the
profile (`Preset.preauth_permission_set`, `scripts/setup_jwt_eca.py`), so no admin can
be the app's `sub`. The invariant is enforced twice:
- `setup_jwt_eca.py create` refuses a gated preset whose run-as user has the System
  Administrator profile, so a stale `.env` can't quietly put the admin back;
- `identity_preflight.py` FAILs the memory identity if the token it mints belongs to
  an admin.

Starting from the full bundle and dropping what turns out unused (Context Service Admin
first, since "writes need it" was assumed in plan/18, not measured) was chosen over
building up from nothing, because each failed attempt costs a production assignment
round-trip either way, and the full bundle proves the shape works first.

**Alternatives.** A custom permission set holding only the needed user permissions was
the narrower option. It isn't possible here: `ContextServiceRuntime` and
`ContextServiceAdmin` are license-gated, and the standard permission sets are what
those licenses provide. A Salesforce Platform license would work, but it allows UI
login and costs a paid seat, for no gain.

**Consequences.**
- The bridge's secret carries `SF_MEMORY_RUNAS_USER`, so the switch needs a bridge
  **config** redeploy (`--skip-build`, CLAUDE.md). Until then the bridge keeps minting
  as the admin, and the old identity keeps working because nothing revokes it.
- Memory written by the admin-run app must stay readable by the new user, since
  conversations are keyed by owner, not by caller. That is measured by re-reading the
  2026-10-14 recall persona as the new user.
- The `PersonalizationUser` grant on the admin (a disproved 403 hypothesis) is removed
  by `setup_agentic_memory.py ungrant`.
- **Out of scope, recorded:** the six client-credentials ECAs are the same anti-pattern.
  The same shape (an integration user plus a gate permission set) is the fix, one
  identity per seam. Agent API callers would additionally need the agent-access
  permissions, so each needs its own measured bundle and preflight run (D37/F6).

**Status.** BUILT 2026-10-14: the gate permission set, the renderer and `create` guard
(`tests/unit/test_setup_jwt_eca.py`), the `user` and `ungrant` verbs (dry runs
verified), and the preflight check (now FAILing on the admin `sub`, as intended). The
production steps are in `plan/04-runbooks.md` §11, "Memory integration user".
**DEPLOYED 2026-10-14:** user created, ECA moved onto it, bridge `:17` minting
as it, preflight green, admin's `PersonalizationUser` grant removed. Earlier memory
is still recalled (`plan/03-results.md`). The `Api` scope was
measured as required 2026-10-15: the a360 exchange refuses a core token without it.
Open: the six other ECAs (item 20).

## 2026-10-15 — D87: the Agentforce reply reaches memory through `@system_variables.last_reply` from BOTH hooks, and entry ids are content-derived

**Context.** WS27 item 9 measured the reply side (`plan/03-results.md`
2026-10-15). No `agent_response` ever reached the concierge's memory
conversation. The `AgenticConnector_*` streams land replies only in the STDM
DMO under the Agentforce session, unlinked and hours late, so extraction learns
from half the conversation. D83 had assumed no hook could see the reply, but
`@system_variables.last_reply` exists and compiles in both hooks. Which reply it
holds at each hook is undocumented. Separately, `before_reasoning` fires once
per reasoning pass. That double-ingested 2 of 14 turns, and the extracted
summary recorded a repeat the user never made.

**Decision.**

1. **`A2ALabMemoryTurn` gains `agentResponse`**, which the bridge already
   accepted. `before_reasoning` passes `last_reply` alongside the user message.
   A new `after_reasoning` hook passes `last_reply` alone. On a call with no user
   message, the bridge ingests and skips GetContext, because nothing would read
   the result.
2. **Both hooks, not one guess.** If `last_reply` is the current reply at
   `after_reasoning`, the reply lands that turn. If it is the previous reply, it
   lands at the next turn's `before_reasoning`. Either way every reply lands,
   except, under the second reading, the last reply of a conversation that ends.
   That is the reason v2 measures it rather than keeping both forever.
3. **Entry ids are content-derived:** `sha256(conversation, type, text)` in
   `interop.memory.entry_id`. The tenant dedupes by id, so a hook's re-send is a
   no-op. That fixes the per-pass double ingest and makes the both-hooks design
   safe. **Accepted cost:** an identical message repeated in one conversation is
   stored once.
4. **Reply first.** When both sides travel together, the reply is stamped 1 ms
   earlier. It is the message the user's text was answering.

**Consequences.** This needs a production Apex deploy (additive input), concierge
v2 published and activated, and a bridge full rebuild (`src/` changes). Replay
from Session Trace (D83 item 5, D73) is dropped as unnecessary. The comparison
arms (D84) inherit the reply path.

**Status.** ACCEPTED 2026-10-15; **superseded in part by D89** the same day.
Deployed (Apex, concierge v2, bridge rebuild). Decision 3 (content-derived ids)
stands and is proven on the wire. Decisions 1–2 failed in production:
`last_reply` is not the reply, and v1 is active again. WS27 items 21–22 in
`plan/07-workstreams.md`.

## 2026-10-15 — D88: Salesforce identifiers committed in ECA metadata are scrubbed from HEAD and guarded, not rewritten out of history

**Context.** D39 put "no environment identifier in the repo" into CLAUDE.md on
2026-07-27, naming Salesforce org ids among them, but only the AWS half got a
boundary check (`tests/unit/test_no_account_identifiers.py`). Retrieved External
Client App metadata carries three Salesforce identifiers: `oauthLink` and
`orgScopedExternalApp` hold the **org id**, `clientCredentialsFlowUser` holds the
**admin username**, and `contactEmail` holds a **personal email**. They reached
this public repo in two ways. `745b053` (2026-07-24) came before the rule, when
the only safeguard was the runbook's "deploy, then `rm -rf` — do not commit". A
`git add -A` beat that habit, as `9b7019a` records for the consumer keys a day
later. `5c58aa9` (2026-08-10) came after the rule and violated it plainly; it got
through because nothing checked for it. Six commits and 15 files carry the values.

**Decision.**

1. **HEAD is clean and stays clean.** The ECA policy, OAuth-settings and app files
   are gitignored and rendered from `.env` by `scripts/render_eca_metadata.py`.
   The policies render byte-identical to what is deployed. The org-generated ids
   are never rendered, because the org fills them in (`plan/04-runbooks.md`
   §"To add another").
2. **The check D39 lacked.** `test_no_salesforce_org_ids_in_tracked_files` matches
   the `00D` key-prefix shape. `test_no_salesforce_usernames_or_contact_emails_in_tracked_files`
   reads the org's username domain and the contact email from `.env`, so the test
   itself names neither. It skips where `.env` is absent (CI).
3. **History is not rewritten.** D39's rewrite was affordable "only because the
   repo had one clone, no forks and no CI", and it said so as a fact about the
   repo at that time. The repo has since gained CI, four worktrees, and
   cross-agent handoff batons (D79). 229 commits would change SHA, and 42 SHA
   citations in 28 tracked files would go stale. A force-push would also not
   unpublish: GitHub keeps old commits reachable by SHA until Support purges them,
   and every clone since 2026-07-24 already holds them.
4. **The values are treated as public, and exposure is reduced at the source.**
   None of them is a credential: the org id authenticates nothing, and the
   username has no password with it. The username matters only while it is the
   identity integrations run as, and WS27 item 20 moves every seam off the admin
   onto integration users.

**Consequences.** The ECA metadata is no longer version-controlled as files.
What it is FOR, the per-caller least-privilege scope sets and the two refresh
shapes, is recorded in the renderer's `POLICIES`. A fresh clone runs
`render_eca_metadata.py write` before deploying an ECA.

**Known gap, found the same day.** The org id also sits, lowercased, inside the
agent user Salesforce generates for every Agentforce agent. Each agent's
deployable source names that user: `default_agent_user` in the 8 `.agent`
bundles and `<botUser>` in the 7 Bots. Rendering those means a publish-time
wrapper around `sf agent publish`, which is more than a gitignore. So the org-id
guard is case-insensitive and exempts exactly those two fields, and the fix is
WS27 item 24.

**Status.** ACCEPTED 2026-10-15. WS27 items 23–24 in `plan/07-workstreams.md`.

## 2026-10-15 — D89: no Agent Script variable holds the Agentforce reply; v2 rolled back, and the reply reaches memory out of band

**Context.** D87 bound `@system_variables.last_reply` to `A2ALabMemoryTurn`'s
String `agentResponse` from both hooks, on the evidence that it compiles. Once
concierge v2 was published and activated in production, every user turn returned
`Failure: "I apologize, but I encountered an unexpected error."`, and no
`/memory/turn` reached the bridge. A live preview of the same bundle
(`sf agent preview start --use-live-actions`) named the cause: `INVALID_INPUT:
Unable to convert value '{interrupted=false, interrupted_heard_text=null}' to
Apex type String`. `last_reply` is voice barge-in state. The plan trace holds the
reply text only in its LLM, response and guardrails steps, never in a variable a
hook can bind, and `after_reasoning` runs before the response step
(`plan/03-results.md`).

**Decisions.**
1. **Roll back, keep the version.** Concierge v1 is active again; v2 stays an
   inactive version in the org, and the authoring bundle in the repo is v1's, so
   a future publish cannot reship the binding.
2. **Keep what stands from D87.** Content-derived entry ids are live: v1's two
   per-pass sends of one turn carry the same id and are stored once. The bridge's
   reply-only path stays, and so does `agentResponse` on `A2ALabMemoryTurn`, as an
   optional seam with no current source. Removing an invocable input that the
   inactive v2 still references would risk a dependency failure on deploy, and the
   input is harmless when blank.
3. **The reply reaches memory out of band.** It is PROPOSED, not built. Three
   candidates, in order:
   - **Session Trace replay (D73).** This is what D87 dropped as unnecessary. The
     planner trace holds the reply text per turn.
   - **The caller-side REST seam (plan/18 Phase 3).** Callers that already hold the
     reply post it there. This covers lab traffic, not the Agentforce UI.
   - **STDM `AiAgentInteractionMessage`.** Measured unlinked and hours late, so it
     is last.
4. **Preview live before publishing.** `sf agent validate` checks names, not the
   types a hook binds. One live preview turn would have caught this without
   touching the published agent, so it is now a step in the build runbook
   (`plan/04-runbooks.md` §3).

**Consequences.** Memory sees only the user side of Agentforce turns until item 25
lands, which is D83's position, now with idempotent entries. D84's comparison
arms inherit the same gap.

**Status.** ACCEPTED 2026-10-15 for decisions 1, 2 and 4. Decision 3 is PROPOSED.
WS27 items 21, 22 and 25 in `plan/07-workstreams.md`.

## 2026-10-15 — D90: the six client-credentials ECAs move off the admin onto four integration users, each pre-authorized by its own gate

**Context.** D86 moved `a2a_lab_memory` off the org admin and recorded the other
six lab ECAs as the same anti-pattern. All six pre-authorized the **System
Administrator profile** and ran client-credentials as the admin. Five of them
carry the `api` scope, so any of their consumer secrets was an admin REST
credential in the production org. The plan was one user per seam (WS27 item 20).
Grouping by job instead gives four, because three of the six only open Agent API
sessions, and the Agent API runs the agent as its own agent user (`bypassUser`),
not as the caller.

**Decision.** Four users, created headlessly by `scripts/integration_users.py`,
which absorbed D86's memory user so all five specs live in one table. Each app's
OAuth policy pre-authorizes the user's gate permission set instead of the profile,
and is rendered from `.env` by `scripts/render_eca_metadata.py` (D88).

| User | License / profile | Bundle | Gate | Apps |
|---|---|---|---|---|
| `a2alab.agentcaller` | Salesforce Integration / Minimum Access - API Only | nothing | `A2ALab_Agent_Caller` | `a2a_lab_claude`, `_openai`, `_shim` |
| `a2alab.briefs` | Salesforce Integration / Minimum Access - API Only | `A2ALab_Brief_Writer` (on `SalesforceAPIIntegrationPsl`) | `A2ALab_Briefs_Integration` | `a2a_lab_app` |
| `a2alab.obs` | Salesforce Integration / Minimum Access - API Only | Data Cloud User | `A2ALab_Obs_Integration` | `a2a_lab_obs` |
| `a2alab.tabembed` | Salesforce Platform / Standard Platform User | Tableau Next Consumer (`TableauUser`) | `A2ALab_Tab_Embed` | `a2a_lab_tab_embed` |

`a2a_lab_app` gets its own user rather than sharing the agent caller's, because it
is also the hosted brief writer's identity (`src/briefs/salesforce.py`) and that
job needs CRM object access the Agent API callers must not hold. The embed user
takes a paid-seat-free Platform license because the frontdoor URL is a **UI**
session, which the Integration license cannot open.

**The bundles were measured, not assumed** (`plan/03-results.md`, 2026-10-15).
`identity_preflight.py` gained one check per job, run as the new user:
- **Brief writer:** every read the writer makes, plus describe-level create and
  update rights on what it writes. It writes nothing, so it can run in production.
- **obs:** the OTel Session Trace API (WS23) on a real session from the DMO read.
- **tab_embed:** JWT bearer, then `/services/oauth2/singleaccess`.

Two refusals shaped the brief writer's bundle:
1. **Task.** It is invisible ("sObject type 'Task' is not supported") with Edit
   Tasks alone. **Access Activities** is the gate.
2. **`CustomNotificationType`.** It is a Setup object, and REST `/query` refuses
   it without View Setup. The Tooling API answers the same query with no grant.
   So the writer now reads it there, rather than holding a permission that reads
   all of Setup.

**The admin check is honest about what a token can see.** The preflight FAILs any
identity whose token belongs to a System Administrator. How strong that check is
depends on the token's scopes:
- **`api`-scoped token.** An admin can always read its own profile, so a refused
  read means not admin.
- **Chatbot-only token** (the three Agent API apps). It cannot look at its own
  user at all, and the preflight says "not observable" rather than claiming
  "not admin".

For those three, the proof is operator-side. LoginHistory shows every mint since
the policy deploy ran as `a2alab.agentcaller`, and no lab app has minted as the
admin since.

**Alternatives.**
- **One user for all six apps.** It would put the brief writer's CRM writes, the
  Data Cloud reads and a UI session in one credential, which is the blast radius
  D86 removed.
- **Six users.** They would cost two more Integration seats out of four free, to
  separate three apps whose bundle is empty.
- **View Setup for the brief writer.** It is one checkbox, but it reads every
  Setup object to find one notification type.

**Consequences.**
- **No client-side change for five of the six.** Client-credentials picks its
  run-as server-side, so only the console needed a redeploy, a config-only one,
  for its JWT `sub` (`SF_TAB_EMBED_RUNAS_USER`).
- **The Tooling read needs a faces rebuild.** The hosted brief watcher runs in
  the faces image, so the change ships with the next full faces rebuild. Until
  then the watcher's in-app notification fails (best-effort, logged), and the
  brief and Task still save.
- **A new UI user must have a password before its first frontdoor session.** An
  API-created user has never set one, so frontdoor lands on ChangePassword. The
  embed user gets a random password nobody keeps. Only JWT bearer ever signs it in.
- **The admin-profile policies are gone from every lab ECA.** A new ECA follows
  the same shape: a `UserSpec` in `integration_users.py`, a gate, and a `Policy`
  in `render_eca_metadata.py`.

**Status.** ACCEPTED 2026-10-15. Live in production for all six apps. The embed
render waits on the embed user's first password. WS27 items 26–30 in
`plan/07-workstreams.md`.

## 2026-10-17 — D91: the generic memory seam keys memory by the verified lab user, and ingests both sides of the turn

**Context.** `plan/18-agentic-memory-context.md` Phase 3 calls for one memory
decorator over the inbound seam, so every agent the lab hosts gets Data 360
Agentic Memory without per-platform code (WS27 item 11). Memory is keyed by
`owner_id`, and whoever chooses the owner chooses whose memory is read. The
Agentforce concierge takes its owner from a caller-set External variable (D83),
and that was acceptable for one experimental agent that only the bridge calls.
A decorator on every face is not that.

**Decision.** `src/interop/memory_adapter.py`: `MemoryAdapter(inner, agent_id)`
reads the owner's context before `inner.handle()` and ingests the turn after it.
- **The owner is the verified end user.** `owner_of` verifies the lab JWT riding
  `metadata["user_token"]` (WS6 U2; every protocol carries it, as
  `tests/e2e/test_loopback.py` proves) and uses `a2alab-<sub>`. It never takes
  `user_context` (display-only, unsigned) or a machine identity (`role: machine`
  would pool every caller of a shared service into one owner). No verified user
  means a pass-through turn. An experiment that needs a throwaway owner mints a
  JWT for it.
- **Both sides of the turn are ingested.** The decorator holds the request and
  the response, so it sends the user's original text (not the memory-augmented
  prompt) and the reply. That is the reply ingest no Agentforce hook can do
  (D89), done for lab traffic at the seam, the fallback route WS27 item 25
  names.
- **One memory conversation per (agent, owner, lab session),** derived by
  hashing, so a restarted face resumes it (start is idempotent, 409 = success). A
  first turn without a session follows the session the inner agent mints.
- **Fail-open and bounded.** Each half runs under `A2ALAB_MEMORY_BUDGET_S`
  (default 8 s). A refusal or overrun degrades the turn to no-memory and is
  recorded in `resp.metadata["memory"]` with `read_ms` and `ingest_ms`, the
  per-turn numbers the recall matrix (item 12) reads.
- **Memory is a per-run choice, not a lab-wide switch.** `with_memory(adapter,
  platform)` wraps the platforms in `MEMORY_AGENTS` (a registered AgentApiName
  each; the a360 exchange refuses an unregistered `aid`), and the wrapper is
  dormant: a turn gets memory only when its request carries
  `metadata["memory"] = True`. The console sets it from an experiment's
  **Memory** radio (`memory_toggle` in `config/scenarios.yaml`, first on
  `claude-to-agentforce`), stamps the choice on the turn like the other run
  toggles, and badges what memory did. MCP carries it as a new `memory` tool
  argument, since MCP forwards no metadata. So one experiment runs with and
  without memory side by side, which is the comparison the recall matrix needs,
  and no env change or redeploy flips it.
- The bridge's `/memory/turn` and the decorator now share `open_and_read` /
  `write_turn` in `interop.memory`, so the "a refused read must not cost the
  ingest" rule exists once.

**Alternatives.**
- **An env var per platform (`A2ALAB_MEMORY_AGENT_<PLATFORM>`).** The first cut.
  It made memory a property of the deployment: every turn on that face, from
  every experiment, got memory, and the control arm needed a redeploy.
- **A caller-asserted `metadata["memory_owner"]`.** It would match the concierge,
  but any authenticated caller could read any owner's memory.
- **The transport JWT's subject (`verified_subject()`).** On the faces that is
  usually the calling service, not the user.
- **Ingest in the background after replying.** It would cut the ingest latency,
  but the Lambda and AgentCore hosts freeze after the response, and an
  unobserved write is unmeasurable.

**Consequences.**
- The Agentforce concierge and the seam agree on an owner only when the
  concierge's `memory_owner` is set to `a2alab-<sub>`. The cross-platform rows of
  the recall matrix must drive it that way.
- Memory adds up to two tenant round trips to a wrapped turn. Keep it off the
  Path A target until measured against the Agentforce action budget (CLAUDE.md).

**Status.** ACCEPTED 2026-10-17. Built and unit-tested. Registering
`A2ALab_Memory_Claude` and giving the hosted faces the memory identity are WS27
items 31–32 in `plan/07-workstreams.md`. Until then a memory-on run answers
without memory and its badge says why.

## 2026-10-18 — D92: the native memory arms are sibling agents of the concierge, not versions of it, and `manageUserMemory` names its GenAiFunction as `source`

**Context.** D84 planned each native arm (plan/18 Phase 2b) as another
published version of `A2ALab_Memory_Concierge`. But an Agent API session always
runs the agent's ACTIVE version. Arms as versions would mean swapping the
explicit arm (v1, D83) out of production for every native measurement, and
every console or cross-platform concierge run in between would hit whichever
arm was activated last. A native write would also be attributed to the same
registered agent name as the explicit arm's, so "which route wrote this?" would
be unanswerable from the tenant.

**Decision.**
- **Two sibling agents.** `A2ALab_Memory_Native_Flag` is the concierge with
  `context.memory` and `past_conversations` ON and no memory action or hook.
  `A2ALab_Memory_Native_Action` keeps the flags OFF and runs
  `manageUserMemory` from `before_reasoning` on `@system_variables.user_input`,
  with its `userMemories` output interpolated into the instructions the way
  `memory_turn`'s context is in v1. Same system prompt and reasoning as v1, so
  the route is the only variable. v1 stays active and unchanged.
- **Each is registered for memory under its own name** (`setup_agentic_memory.py
  register native-flag|native-action`), so a native write that reaches Data 360
  carries its arm in `agent_id`, and a fair test can't fail on an unregistered
  `aid`.
- **An OOTB action names its GenAiFunction.** A `standardInvocableAction://`
  target compiles without one (`sf agent validate` passes) but preview refuses
  it: "Please specify a `source` when using an OOTB target". For
  `manageUserMemory` that is `source: "EmployeeCopilot__ManageUserMemory"`. The
  standard functions aren't `GenAiFunctionDefinition` rows in this org, so the
  name came from internal agent bundles, not the org.
- **One driver for every arm.** `scripts/memory_arms.py` runs the same protocol
  on any arm and reads both stores afterwards. The native routes key memory to a
  Salesforce principal rather than `memory_owner`, so the planted fact is unique
  per run. `AgentforceClient` gains optional session variables, so the explicit
  arm's `memory_owner` is set the way the console sets it.

**Alternatives.**
- **Versions, as D84 said.** Rejected for the reasons above. It is still the
  shape to use when a change to the concierge itself must be measured.
- **One sibling carrying both native routes.** Recall then couldn't be
  attributed to the flag or to the action.

**Consequences.**
- Two more agents carry the generated agent user (org id) in
  `default_agent_user`, so WS27 item 24's render-at-publish now covers ten
  bundles.
- Preview can't measure `manageUserMemory`. An unpublished bundle has no agent
  record, and the action returns "No Agent or User found" with
  `userMemoryEnabled: false` (`plan/03-results.md`, 2026-10-18). The native-action
  arm is only measurable once it's published.

**Status.** ACCEPTED 2026-10-18. Both bundles validate, and the native-action
hook runs live in preview. Both agents were published, activated and registered
the same day (WS27 items 10 and 14). Their first run fell inside the tenant-side
recall break (`plan/03-results.md`), so neither has been measured against a
working tenant yet.

## 2026-10-27 — D93: every memory write ends in a close, and recall reads saved memories from the Memory API across the shared agents

**Context.** Recall broke on 2026-10-17 and was filed as a tenant defect
(`build-notes/ws27/agentic-memory-defect-2026-10-18.md`). An internal demo kit
(governed-mcp-demo-kit, agent-memory playbook) showed two things we had missed
(`plan/03-results.md`, 2026-10-27). First, extraction runs when a session is
**closed**, and no lab seam (D83's `/memory/turn`, D91's `MemoryAdapter`) ever
closed one. Second, the extracted facts and preferences are readable from the
Memory API (`GET /api/v1/agentic/memory`) even while GetContext returns no
`userContext`. The Memory API stores them **per agent**, though, so the
Concierge's facts are invisible to `A2ALab_Memory_Claude`. Measured: the 10-14
control persona's three memories are intact under the Concierge and absent
under Claude, and a fresh write extracts within 6 minutes of its close.

**Decision.**
- **Close after every write.** `write_turn` posts `sessions/{cid}/close` after
  any non-empty ingest. Neither seam has an end-of-chat signal, and a closed
  session still takes entries and re-closes (202 both), so per-turn is the
  only place a close can go. Measured: re-closing a closed session extracts
  the turn's new fact, so closing every turn keeps extraction current.
- **Recall merges two reads.** `open_and_read` keeps GetContext (the
  conversation summary, when the service serves it) and adds `saved_memories`:
  every shared agent × {`sys_PROFILE_FACT`, `sys_PROFILE_PREFERENCES`}, asked in
  parallel, keyed only by owner. The calling agent comes first, duplicates are
  dropped case-insensitively, and at most 20 lines are kept. The shared set
  defaults to the two explicit-seam agents and is overridden by
  `A2ALAB_MEMORY_SHARED_AGENTS`.
- **Fail-open per agent.** A refused agent (an unregistered name returns 500)
  costs only its own lines, as with every other memory call (D83).
- **GetContext's `contextId` goes to the trace, not the prompt.** It is a fresh
  UUID per response (17 of 17 distinct). The API reference calls it the id "for
  tracing and debugging", so it means nothing to the model. It becomes the hop's
  `platform_ref`, the field M11 reserves for a platform's own execution id. That
  makes every empty read quotable to the product team by its server-side id.
  `render_context` drops the whole envelope (`contextId`, `sessionId`,
  `createdAt`) for the same reason. This tenant returns no `sessionId` or
  `createdAt`, though the reference documents both.

**Alternatives.**
- **Wait for GetContext to be fixed.** It is the documented read and stays in
  the path, but recall should not hinge on one service's defect when the store
  answers directly.
- **One shared agent name for every platform.** It would make facts shared by
  construction, but it would erase which route wrote a memory, the attribution
  D92 depends on.
- **A new session id per turn.** It would also give a clean close per turn, but
  it fragments the conversation the summary is built from, and re-closing
  already re-extracts.

**Consequences.**
- Extraction can split one statement into overlapping facts ("has a dog named
  Biscuit", "Biscuit is a greyhound"). Exact-match dedupe keeps both, and the
  20-line cap bounds how much that costs the prompt.
- Each turn costs one more POST (the close) and four more GETs (0.5–0.7 s warm,
  3.7 s cold, inside `MemoryAdapter`'s 8 s budget).
- Writes from 10-17 onward were never closed and stay unextracted. They are
  not backfilled.
- The defect narrows to conversations not persisting and GetContext serving no
  `userContext`. Extraction is not part of it.

**Status.** ACCEPTED 2026-10-27. Built and unit-tested. A two-session recall
through these helpers worked against the live tenant within 2 minutes of the close
(`plan/03-results.md`), the first recall since 2026-10-16. Deployed the same day (full
bridge + faces rebuild). The hosted explicit arm then recalled across two Agent API
sessions while GetContext still served nothing.


## 2026-10-28 — D94: one memory conversation per owner, each chat a session inside it, and messages redacted before they are stored

**Context.** GetContext summarises **the conversation it is asked about** and nothing
else (`plan/03-results.md`, 2026-10-28). Asked about the memprobe run's session-1
conversation, it returned a `CONVERSATION_SUMMARY` holding the planted fact. Asked about
an id that had never been used, it returned 200 with no `userContext`, the shape filed
as a tenant defect. Every lab seam opened a **fresh conversation per chat**, with the
session id equal to the conversation id, as the `agentic-context` SDK does (D83, D91).
So a new chat always read an empty conversation, and recall rested on the Memory API
facts alone (D93). The internal demo kit's `AgentMemoryClient.cls` keeps one long-lived
conversation per owner for exactly this reason. Its `context: memory` is off on both of
its agents, so it is no evidence for the native route either (D92).

**Decision.**
- **The owner's conversation is derived, never sent.** `memory.owner_conversation(owner)`
  is `a2alab-o-` + a sha256 prefix of the owner id. It is keyed on the owner alone, never
  the calling agent, so the Concierge and Claude read one summary. It is hashed so a
  username never becomes a tenant id.
- **A chat is a session.** `start_conversation` creates the owner's conversation (409 is
  success), then this chat's session and both participants. It returns the **session**
  id. `ingest`, `close_session`, `open_and_read` and `write_turn` take `session_id`.
  GetContext asks about the owner's conversation.
- **Apex is unchanged.** The bridge's `/memory/turn` keeps `A2ALabMemoryTurn`'s
  `conversation_id` wire key. The id Apex threads between turns now names the chat's
  session, so the production org needs no deploy.
- **Entry ids hash the session.** The same words in two chats are two entries. Within a
  chat a re-send still dedupes (D87).
- **Redact before ingest.** `memory.redact` ports the kit's patterns: JWTs, bearer tokens,
  `password/secret/token = …`, runs of 32+ token characters, SSNs, card numbers, email
  addresses and phone numbers. Extraction would otherwise save a pasted credential as a
  "fact".
- **Close stays per turn (D93).** The kit closes at the end of a chat, with a MessagingSession
  trigger as backstop. No lab seam gets an end-of-chat signal: Agent API, A2A and MCP turns
  just stop. So per-turn is still the only place a close can go.

**Alternatives.**
- **Keep conversation-per-chat and read the previous chat's conversation.** That needs a
  per-owner index of past conversations, which the tenant already is.
- **A conversation per (agent, owner).** It would keep attribution in the summary, but it
  splits what the agents share. Attribution already rides on the per-agent Memory API store
  (D92/D93).

**Consequences.**
- Conversations and sessions written before D94 stay where they are. Their facts are still
  read through the Memory API, which is keyed by owner, and their summaries are orphaned.
- One conversation per owner grows without bound. The summary is the service's to bound.
- **Proven live the same day (about 20:00Z).** The 17:45Z write had only lagged: it read back hours
  later with its summary. A second chat, opened by the **other** agent in a new session, recalled the first
  chat's GetContext summary before writing anything (`plan/03-results.md`). Persistence still lags
  intermittently, and extraction runs ahead of it. So in that window D93's Memory API read is what carries
  the new chat's facts.
  Deployed hosted the same evening. One hosted `/memory/turn` returned a single summary that spans both chats.

## 2026-10-29 — D95: the native memory arms also run as Employee agents, through `sf agent preview` as a licensed user

**Context.** Both D92 native arms are Service agents (`EinsteinServiceAgent`), reached
over the Agent API with the agent-caller's client-credentials token (D90). Their Session
Trace shows `manageUserMemory` answering `userMemoryEnabled: false`, "No Agent or User
found", on every turn (`plan/03-results.md`, 10-29). Agentforce **Agent Memory** is per
agent and per Salesforce user, and a Service agent keys it on an authenticated
participant, which such a session never has. Three Service-agent session shapes were
tried on `A2ALab_Memory_Native_Action`: `bypassUser: false`, a `$Context.EndUserId`
variable naming the caller user, and both. All three still answered "No Agent or User
found". The Agent API sets no participant for a Service agent from either lever.

**Decision.**
- **Two more sibling agents, not versions (D92):** `A2ALab_Memory_Employee_Flag` and
  `A2ALab_Memory_Employee_Action`. They are the native bundles with
  `agent_type: "AgentforceEmployeeAgent"` and **no `default_agent_user`**, because an
  Employee agent runs as its session user. With a default agent user, the authoring API
  refuses the publish with 401 "User doesn't have access to agent". The CLI's host
  fallback reports that as a 404 `AgentApiNotFound`.
- **They run as the sf CLI's licensed user, through programmatic preview.** The Agent API
  refuses `bypassUser: true` for an Employee agent. Without it, the agent-caller
  integration user gets 412 "No access to Einstein Copilot". The Salesforce Integration
  licence refuses the `EinsteinCopilotUser` permission, so no D90 identity can ever run
  an Employee agent. `scripts/memory_arms.py employee-flag employee-action` drives them
  with `sf agent preview start|send|end -n <agent>` (named-user JWT, `bypassUser: false`).
  It reads `manageUserMemory`'s outputs from the local planner traces that `end` writes.
- **`A2ALab_Employee_Agent_User`** grants `EinsteinCopilotUser` and agent access to the
  two Employee arms only. It is assigned to the admin. `A2ALab_Agent_Caller` still grants
  nothing (D90).
- **Registered for memory** as `employee-flag` / `employee-action`, so a native write
  that reaches Data 360 carries its arm in `agent_id`.

**Alternatives.**
- **Give the Service arms a verified participant.** No Agent API lever sets one (the
  three shapes above). A verified messaging session (Enhanced Chat with a verified user)
  might, but it is a channel deployment, and the Agent API arms would still not measure it.
- **A dedicated, fully licensed lab user.** That would be cleaner than the admin, but it
  costs a Salesforce licence. The native store keys on whoever runs the session, so the
  owner is recorded with every result instead.

**Consequence.** This is a within-Agentforce arm, not a cross-platform one. Native
memory belongs to one Salesforce user and one agent, and no seam outside Salesforce can
name that user's session. So it cannot replace the Data 360 memory D83/D91 build on.
Measured the same night (`plan/03-results.md`, 10-29): the Employee native-action arm recalled across sessions,
with `userMemoryEnabled: true` and three stored memories. The Employee flag arm recalled nothing. Neither left
anything in the Data 360 tenant.

Corrected 2026-10-29 ~02:00Z (D96): the flag-arm miss did not reproduce. Three flag runs since, as the
lab user over the Agent API and as the admin through preview, all recalled the planted name with no
`manageUserMemory` call in the traces.

## 2026-10-29 — D96: the Employee memory arms run as a dedicated lab user over the Agent API

**Context.** D95 ran the Employee arms as the admin through `sf agent preview`, and listed a
dedicated, fully licensed lab user as the cleaner alternative it did not take. The admin is a
poor memory owner: its native store already holds other probes' memories ("Probe Employee",
`plan/03-results.md`), and preview is a CLI path no lab seam uses. The org has free Salesforce
licences.

**Decision.**
- **A per-seam user, as D86/D90 built the others:** `employee` in
  `scripts/integration_users.py`. It has the Salesforce licence and the `Minimum Access - Salesforce`
  profile, and its bundle is `EinsteinGPTCopilotPsl` (Agentforce (Default)) + `A2ALab_Employee_Agent_User`,
  then the empty gate `A2ALab_Employee_Caller`. **The Salesforce licence alone refuses
  `EinsteinCopilotUser` too** ("The user license doesn't allow the permission"). The permission
  comes with the Agentforce (Default) permission set licence, which is how the admin holds it.
- **A JWT-bearer app, `a2a_lab_employee`** (`setup_jwt_eca.py create employee`, no consumer secret).
  It is pre-authorized for the gate only, with scopes `Api, RefreshToken, Chatbot, SFApiPlatform` and
  **named-user JWT access tokens on** (`isNamedUserJwtEnabled`, a new per-preset switch; the memory app
  keeps it off). The Agent API requires JWT-shaped tokens.
- **The arms run over the Agent API as that user**, with `bypassUser: false`. `AgentforceClient`
  takes a `token_provider` (the JWT-bearer mint) and `bypass_user`. The client-credentials path is
  unchanged for every other caller. The first session started and answered at once.
  `memory_arms.py --preview` keeps the D95 preview path, as the CLI's user, for its local
  `manageUserMemory` traces.

**Alternatives.** Keep the admin (rejected for the reasons above). Client credentials with the
lab user as run-as: its consumer secret is retrievable only through Setup, whereas JWT bearer is
headless end to end.

**Consequence.** Every lab identity is now a per-seam user, and only two leave the Integration licence:
the embed (a UI session) and this one (an Employee agent needs a session user), pinned by
`tests/unit/test_integration_users.py`. The native-memory owner is a user that holds only this
arm's memories. Measured (`plan/03-results.md`, 10-29 ~02:00Z): both Employee arms recall across
sessions as the lab user. That corrects D95's flag-arm miss: three flag runs since have recalled.
Neither arm writes to Data 360.

## 2026-10-29 — D97: trial the AXS-inspired console design as an isolated local route

**Context.** The operator wants to explore a smoother, more visually appealing console
using the AXS Experience Specialists site as design inspiration. The released console is
a 10,835-line static SPA, and `src/console/static/index.html` already carries unrelated
uncommitted work. D79 requires the joint proposal, critique and settlement loop before an
implementation edit. Codex proposed an isolated theme route; Claude's critique found that
the new shell must share `/` and `/guide`'s public-shell auth exemption so initial browser
navigation can load before client-side persona authentication begins.

**Decision.** Build the experiment at local route `/design/axs`, serving the existing SPA
with an additional, fully scoped `axs-theme.css` layer and a pre-paint
`data-design="axs"` marker. The normal `/` and `/guide` responses remain unchanged. Add
`/design/axs` to the exact public-shell auth exemptions; all API and live-data routes stay
gated. Borrow interaction and visual principles—pale-blue field, radial navy/blue hero,
white elevated cards, generous radii, restrained lift motion, responsive polish and
reduced-motion support—not AXS branding, proprietary fonts, copy, illustrations or assets.

**Consequences.** This is local-only and is not deployed. It shares the current console's
behavior, APIs, local storage and role gates without duplicating the SPA. A later decision
is required to promote or replace the released theme; that promotion would need a full
console image rebuild because `src/` is baked into the image. A visual-only route on the
same console component does not change the deployment map.

## 2026-10-31 — D98: promote Skyline as an optional console theme

**Context.** D97 deliberately isolated the AXS-inspired design study at `/design/axs` and
left `/` and `/guide` unchanged until the operator reviewed it. The operator approved the
study under the product name **Skyline** and asked to compare it directly with the released
design from the normal console header. The same change also needs to make main-canvas
experiment identity match the Control Panel: platform marks belong in the title, while the
sporadic `aws` badge is inconsistent and carries Claude-specific copy on Strands scenarios.
Codex proposed the promotion and an actual Claude Opus headless critique verified the source,
required explicit alias precedence, distinct accessible control names, invalid-value handling,
and complete LangGraph title matching before implementation.

**Decision.** Keep the released console design as **Default** and add **Skyline** as a second,
persisted design choice in the normal header, immediately left of the independent light/dark
color-mode control. Load a renamed, versioned `skyline-theme.css` on each SPA shell, but keep it
fully scoped to `data-design="skyline"`; missing or invalid saved values select Default. Preserve
`/design/axs` as a backward-compatible, data-free Skyline preview alias: its server marker wins
for that document, opening it does not mutate the saved preference, and choosing Default there
navigates to `/`. Rename the existing light/dark accessible group to **Color mode** so it is not
ambiguous with the **Theme** selector.

Render main-canvas scenario titles with the same escaped `withLogos()` helper used by the
Control Panel and landing tiles, and add the already-defined LangGraph mark to its title matcher.
Remove only the conditional main-heading `aws` badge; retain `(AWS)` in configured titles and all
runtime/tag metadata elsewhere. D98 supersedes D97 only where D97 kept `/` and `/guide`
unchanged and deferred promotion. D97 remains the historical record of the isolated local study.

**Consequences.** Default remains visually unchanged because Skyline CSS has no effect without
its design marker. Theme and color mode persist independently, are applied before first paint,
and can be switched without losing the current SPA view. `/design/axs` bookmarks continue to
work without silently changing the normal-route preference. Publishing these `src/` changes
requires a full console image rebuild; the component topology and deployment map do not change.

## 2026-10-31 — D99: complete platform identity across experiment and protocol titles

**Context.** D98 added platform marks to scenario headings when a platform name was already in
the title. That cannot identify the two systems behind the generic Account Intelligence Brief,
the three business-unit agents behind Supplier Disruption, or protocol cells whose titles are
target ids. The operator also identified `AWS Strands (AWS) → Agentforce` as redundant. Codex's
proposal and an independent Claude Opus critique found two divergent platform-mark maps and
required role-accurate labels, full target-platform coverage, accessible icon-only groups and
configuration drift tests before implementation.

**Decision.** Keep display intent explicit and role-bearing. `account-brief-async` declares its
title identity as the Claude Managed Agents researcher and Salesforce delivery org; it does not
describe the Agentforce consumer as a called participant. Each Supplier Disruption scenario
declares the same three fan-out unit platforms (Google ADK, Microsoft Foundry and OpenAI), and
that icon group remains separate from the orchestrator mark even when both use Google Cloud.
Validate those declarations against the target registry, runtime `LEG_AGENTS` and scenario agent
cards so drift fails tests.

Use one complete platform-id-to-mark map for scenario headings, protocol-cell target titles, the
Agent Registry and warm-up rows. The Lab Guide retains its existing AWS hosting mark; MuleSoft is
explicitly text-only. “Protocol title” means the selected target/cell title, not the REST/MCP/A2A
badge, and both its Control Panel row and main-canvas heading take identity only from the target's
`platform` field. Icon-only groups carry trusted accessible labels. The Agent Registry experiment
relationship list remains title-text-only because its API does not carry scenario display data.

Remove `(AWS)` only from the operator-named forward title, yielding `AWS Strands → Agentforce`.
The reverse title remains unchanged in this batch because the requested scope was explicitly the
forward experiment; that is a deliberate narrow scope, not a claim that its suffix is different.
Retain hosting qualifiers on non-Strands titles such as `Claude (AWS)` and `OpenAI (AWS)`.

**Consequences.** Control Panel cards, landing tiles and main scenario headings now share one
renderer, while target rows and protocol-cell headings share platform metadata. The change is
display/configuration only: flows, targets, protocols and hosting are unchanged. Local validation
requires a console restart; any hosted publication requires a full image rebuild because both
`config/` and `src/` are baked into the console image. No deployment-map change is required.

## 2026-10-31 — D100: add Canvas and Parchment as optional console themes

**Context.** The operator asked to extend D98's Default/Skyline comparison with designs inspired
by the current OpenAI and Anthropic public sites. Codex inspected both live sites and proposed
two isolated skins. An actual Claude Opus headless critique found that Skyline's light root-token
selector was less specific than the base light-mode selector, so its intended palette was partly
masked. The critique also found that vendor names would be ambiguous beside the lab's OpenAI and
Claude platform identities and required generic four-theme handling for D98's `/design/axs`
compatibility alias. D100 follows D97's inspiration-without-imitation boundary, D98's persisted
theme architecture, and D99's semantic platform-identity ownership.

**Decision.** Add **Canvas**, an OpenAI-site-inspired sparse monochrome treatment, and
**Parchment**, an Anthropic-site-inspired warm editorial treatment, as original A2A Lab theme
names. Use high-level cues only: proportion, neutral palette, surface geometry, type character
and restrained motion. Do not ship vendor logos, wordmarks, imagery, prose, proprietary fonts,
exact component copies or exact Anthropic palette/coral values. Combine all optional skins in one
versioned `themes.css`, fully scoped to `data-design`, while the base stylesheet continues to own
protocol and platform colors. Canvas uses neutral black/white chrome with a periwinkle focus/bar
accent; Parchment uses deliberately shifted paper/ink neutrals with a forest primary accent, so
neither primary control impersonates the OpenAI or Claude platform chip.

Make the design allow-list `default`, `skyline`, `canvas`, `parchment` in both the pre-paint and
runtime paths. Missing or invalid storage falls back to Default; light/dark remains a separate
persisted axis. `/design/axs` still forces Skyline for that document and shows Skyline in the
selector even if another preference is stored. Selecting any non-Skyline design there stores the
choice and returns to `/`. Raise every optional theme's light and dark root-token blocks above the
base light selector's specificity, correcting the inherited Skyline cascade defect as part of
this batch. Require readable neutral tokens, visible focus, reduced-motion behavior, responsive
layout, and rendered browser evidence in both modes.

**Consequences.** Default remains unchanged and semantic protocol/platform identities retain
their established colors in every design. All three optional skins add one render-blocking CSS
request, not one request per theme. Canvas and Parchment are design-study labels, not platform
filters or vendor endorsements. Mermaid continues to choose its renderer palette from the
independent light/dark axis and is visually checked on Parchment dark. Publishing these `src/`
and `plan/` changes requires a full console image rebuild; no component topology, Dockerfile
`COPY`, deployment-map or runtime API change is needed.

## 2026-11-01 — D101: adopt one shared A2A Exchange Mark

**Context.** D98 made theme and color mode independent appearance axes, while D100 added Canvas
and Parchment as original theme studies under D97's inspiration-without-imitation boundary. Each
optional theme nevertheless replaced the compact Default gradient tile with different artwork,
so the lab itself had no stable identity across designs. The operator asked to retain the
Default mark's blueish color and 20px footprint while giving it a simple agent-to-agent meaning.
Under the D79 handoff, Codex proposed two agents in bidirectional exchange and rendered it across
all four themes; the operator approved that visual. Claude Opus confirmed the concept was
original and legible in principle, then found that white artwork would provide only 1.7–2.3:1
contrast over the existing gradient and that changing `themes.css` requires an asset-version
bump.

**Decision.** Adopt the original **A2A Exchange Mark** as the one console identity in Default,
Skyline, Canvas and Parchment, in light and dark mode. Keep the current 20×20 rounded-square
field and its exact five-stop `#09decb → #3fc7d8 → #7db9e8 → #a8a2ec → #c99df0` gradient. Draw
two endpoint nodes and two opposing open-chevron message paths in fixed deep navy `#0b1f33`,
using 1.5-unit round-capped strokes in a 20-unit view box. The resulting ink contrast is
7.2–9.8:1 across the field. The inline SVG is decorative beside the visible lab heading and is
therefore hidden from assistive technology and keyboard focus.

The mark's dimensions, palette, geometry and transform are lab identity and cannot be overridden
by a theme or responsive rule. Themes may retain spacing and chrome around it. Remove all
`.brandmark` selectors from `themes.css`, keep the field gradient in base CSS so the SVG needs no
definition IDs, and bump the versioned asset to `themes.css?v=2`. Tests inspect every optional-
theme selector header, including media blocks, and use stable `data-part` hooks rather than
element counts to preserve the two-agent/two-message meaning.

**Consequences.** Header identity is now consistent across every appearance choice without a
remote asset, font, script or vendor mark. This is a presentation-only change: experiment
identity, protocols, runtime behavior and hosting are unchanged. Publishing requires the normal
full console image rebuild because `src/` and `plan/` are baked into that image. No Details-pane,
Dockerfile `COPY`, architecture diagram or deployment-map change is required.

## 2026-11-01 — D102: supplier-disruption memory is a two-run, case-scoped Data 360 experiment hosted by the console

**Context.** WS27 proved cross-session and cross-agent recall through Data 360, while WS8 built
the same supplier-disruption fan-out under three controllers. The next question is whether the
three specialist agents can save useful observations and whether later specialists or the
coordinator actually use them. Codex proposed a seed/recall arm; Claude's D79 critique found four
required corrections: host-side CMA executes in the console task rather than faces, a case
conversation does not itself prevent owner-profile extraction, provenance ids are not known to
survive Data 360 summarization, and the current fan-out branch returns before verified identity
is threaded into an ordinary request.

**Decision.** Build the first arm only on `supplier-disruption-cma`'s host-side tool topology.
An off run remains the byte-for-byte control. A seed run asks each ADK, Foundry and OpenAI
specialist for one bounded reusable observation; the console host validates, redacts,
source-labels and ingests valid candidates into separate sessions of one case conversation. A
recall run reads that conversation after Data 360 availability/extraction and gives the bounded
context to the coordinator, specialists, or both. Same-turn feedback is forbidden because it
would measure a lab cache rather than Data 360.

The owner is derived only from the signed-in lab user's verified token before the console's
fan-out branch. The browser supplies a display case key, never an owner or conversation id; the
server hashes owner, scenario and case key into the tenant conversation id. Automatic
profile-memory extraction stays off for the four operational registrations, and case reads omit
the existing owner-level saved-facts/preferences merge. This is episodic case context, not a
claim that a conversation id scopes profile memory.

Before citation UI is enabled, a live go/no-go writes a source-labelled observation through one
registration and reads it through another. If the exact id/source survives Data 360, utilization
requires a valid cited id. If it does not, the honest metric is “recalled content used,
provenance unavailable”; no host cache may be joined back and called Data 360 attribution.
Memory remains fail-open for the business turn and fail-closed in evidence: empty, late or
refused context is reported as such.

**Consequences.** The console gains the memory ECA credential and a direct outbound Data 360
dependency, so its deploy script, deployment map, diagrams and Details copy change in the same
batch and publishing requires a full console rebuild. The remote-MCP, ADK-primary and
Agentforce-primary controllers remain follow-up arms because their memory loops and credential
boundaries live in different runtimes. Live results update `plan/03-results.md` and the memory
findings in `plan/02-matrix.md`, including a negative or mixed outcome.

## 2026-11-02 — D103: every decision and workstream reference in console prose opens its exact source section

**Context.** Experiment Details explain implementation choices with compact references such as
WS11, WS27 and D102. Decision chips already made most one- and two-digit ADR references
explorable, but the shared matcher did not recognize three-digit decisions and had no workstream
corpus. The codes therefore looked like unexplained internal notation precisely where the reader
needed their context.

**Decision.** Treat both `D<n>` and `WS<n>` as reader-facing references everywhere the shared
console text renderer runs. Decisions resolve to their exact section in `plan/00-decisions.md`;
workstreams resolve to their exact section in `plan/07-workstreams.md`. Both render in the same
accessible chip and popover pattern as document references. Only ids present in the parsed source
become chips, so ordinary text cannot create a dead navigation target.

**Consequences.** The console exposes the repository-authored workstream corpus through a public,
read-only `/api/workstreams` endpoint beside `/api/decisions`; both are documentation-class data
already visible through the public repo and Lab Guide. The MutationObserver continues to cover
static and dynamically rendered Details panes without template-specific markup. Three-digit ADRs
such as D102 and workstreams such as WS11/WS27 now open their meaning in place, and regression
tests pin parsing, auth exposure and the Supplier Disruption example.

## 2026-11-02 — D104: demonstrate Agentic Memory as customer continuity across Claude and OpenAI

**Context.** The first WS27 experiments used synthetic lab-user owner ids and the supplier arm
used case-scoped operational observations. Both exercise storage plumbing, but neither shows the
product's primary value: facts and preferences about one real customer surviving a handoff to a
different agent. Governed Data 360 reads now fail closed unless the a360 token carries `xid`, and
the registration's profile DMO defines what that identifier means. The A2A Lab org also had no
materialized Individual profiles, identity-resolution ruleset, or customer graph.

**Decision.** Add a dedicated **Agent Memory — customer continuity** experiment pair. In the
first experiment Claude learns a durable constraint/preference for demo Contact Maya Chen without
calling Agentforce: the point of that turn is an unambiguous Data 360 memory write. In the second,
OpenAI uses a separate registered agent but the same unified Individual `xid`, recalls Maya's
context, and—only when the current prompt explicitly authorizes it—asks Agentforce to perform the
remembered next step by creating a CRM Case. Seeded prompt chips make teach, correction, recall,
action, and negative-control runs repeatable; the response visibly separates “From memory” from
“Action performed by Agentforce.”

Create the minimal customer data foundation in the existing org: CRM Contact stream, Individual
and Contact Point Email mappings, exact-normalized-email ruleset `AM01`, and real-time-declared
graph `A2ALab_Memory_Customer360` rooted on `UnifiedssotIndividualAm01__dlm`. Register dedicated
Claude and OpenAI memory agents against that profile DMO and graph and enable extraction only for
those demo agents. Runtime identity remains the verified lab JWT, but an environment-only map
resolves its subject to the org-specific unified profile id; no source file contains that id and
there is no synthetic fallback. Bind every a360 exchange to both `aid` and mandatory `xid`.

**Consequences.** Governed GetContext now succeeds through both registrations for the same Maya
profile. The org can build and batch-serve the graph, but it has no sub-second/streaming license,
so the experiment must not claim source-key fast-mode behavior; DC1 remains the planned licensed
comparison environment. Publishing requires a full faces and console rebuild because source and
scenario config are image-baked, and the faces secret must include `A2ALAB_MEMORY_OWNER_MAP`.
Automatic extraction consumes the product's memory-generation entitlement for these two agents.
The OpenAI-paired Agentforce twin owns the terminal CRM write through the bulkified
`A2ALabCreateFollowUpCase` Apex action; memory remains context, never write authorization.

**Scope clarification.** “Shared customer memory” does not mean one flat, unrestricted bucket.
The data space and Unified Individual are the common identity spine: semantic facts/preferences
are linked to Maya or Jordan and can support continuity across agents, sessions and channels.
Episodic summaries remain conversation- and agent-scoped, and agent-level governance still limits
each registered agent to its authorized view. The saved-memory API consequently reads a logical
`customer profile × registered agent × category` partition. The lab's generic seam makes that
structure explicit: it reads the registered Claude and OpenAI fact/preference partitions and
merges the authorized results into the calling agent's prompt. This is application-level context
assembly over the shared customer identity, not evidence of a physically flat universal store.
Experiment Details and trace rendering teach that model directly as
`Maya → Claude/OpenAI → facts/preferences`; each saved-memory GET is labelled by registered agent
and category, so the independent authorized reads no longer resemble duplicate retries.

**Implementation evidence.** The Case action, permission set, and Agent Script were deployed,
published, and activated as version 3 on 2026-11-02. A live draft run created Case `00001880` and
returned its number; the published version rejected an unknown exact Account without DML and a
delegated request created Case `00001881` with no `ask_external_researcher` function step.

## 2026-11-03 — D105: customer facts/preferences use one shared memory-service identity, not platform partitions

**Context.** D104 initially treated the Claude and OpenAI registrations as semantic-memory
partitions and made the adapter read both. The official governance contract says otherwise:
curated facts and preferences are scoped to the customer and available to agents serving that
customer. The Memory API keys reads by `profile_id`, `profile_type`, and `category`; its
`agent_id` header is optional. The old hierarchy was therefore an application artifact, not the
product's customer-memory model.

**Decision.** Register `A2ALab_Memory_Case` as the shared customer/case memory-service identity
over `UnifiedssotIndividualAm01__dlm`. Both Claude and OpenAI use it for GetContext, ingestion,
and the two semantic category reads (`sys_PROFILE_FACT`, `sys_PROFILE_PREFERENCES`). Keep Claude
and OpenAI as execution/provenance participants in the normal trace, not storage branches. Leave
the two D104 platform-specific registrations in place for historical trace inspection but disable
their automatic extraction.

Do not attach `A2ALab_Memory_Customer360` or another standard graph to the shared registration.
Salesforce documents additional GetContext context sources as **real-time data graphs**. The
standard graph remains useful for direct batch/query experiments, but it is not substituted into
the Agentic Memory configuration. A custom Case RTDG is deferred until the org receives that
capability; built-in Individual/conversation memory is sufficient for the current demonstration.

**Consequences.** The semantic hierarchy is now
`customer profile → shared case memory → facts/preferences`. Multiple Memory API GETs represent
categories, not model platforms or retries. Both platforms share one conversation participant
identity at the memory boundary, so platform-specific memory governance is intentionally traded
for cross-platform continuity; the execution trace still shows which model read or wrote the
turn. A future Case RTDG can add authoritative structured CRM context without changing this
memory identity.

## 2026-11-02 — D106: adopt the Agentforce native A2A pilot as new native cells beside the shim and bridge

**Context.** Salesforce's Agentforce A2A pilot ships both directions the lab has had to
build around. **Inbound** (another agent calls Agentforce) is a native A2A server at
`api.salesforce.com/einstein/ai-agent/a2a/<bot_id>`, over HTTP+JSON/REST and JSON-RPC. Until
now the D28 shim stood in for it. **Outbound** (Agentforce delegates to another agent) is a
`connected_subagent` block in Agent Script plus an Agentforce Registry entry. That is the
`A2A (native)` cell `plan/02-matrix.md` records as **blocked**, and the reason Path A goes
through the bridge. The operator enables the pilot permissions on 2026-11-03 (BlackTab). The
source is the vendor's pilot enablement guide. It is a local note under `tmp-docs/`, not in the
repo, and is pilot-partner restricted, so this ADR records what the lab depends on, not the guide.

What the pilot actually is, as it bears on the lab:

- **Auth is a Salesforce OrgJWT only.** The caller gets it from an External Client App (client
  credentials for Service Agents, web-server + PKCE for Employee Agents). The token has to be a
  JWT (`isNamedUserJwtEnabled`, the box plan/04-runbooks.md already calls the one that cost a
  day). The gateway checks the `scp` claim for the custom scope `a2a_api_pilot`, `mty=oauth`,
  and the org.
- **The dialect is mixed.** The card says `protocolVersion: 0.3.0`, but requests carry
  `A2A-Version: 1.0` and use 1.0 enums (`ROLE_USER`, `TASK_STATE_COMPLETED`). That is the
  translation `interop/servers/a2a_compat.py` already does (D28).
- **Inbound returns a Message within 5 s, otherwise a Task** to poll (`/v1/tasks/<id>` or
  `GetTask`) for up to 120 s. After that the state is `TASK_STATE_UNKNOWN`. This is the WS11
  fire-then-poll shape (D74, D76). Outbound polls the remote agent for only **30 s**, then fails.
- **Plain text only, no streaming** (D11 stays unbuilt either way). A `contextId` stays valid
  for 3 days.
- **One identity for every inbound caller.** Every A2A caller runs as the agent's one user.
  That is the D95/D96 shape again: anything keyed by user sees one user.
- **The pilot enforces no delegation depth**, in either direction.
- **Baseline before enablement (2026-11-02):** the *public* card for
  `A2ALab_Research_Assistant_Script` returns `401 {"message":"JWT Token is required"}`. The guide
  says it needs no token. If it still 401s after enablement, that is the first finding.

**Decision.**

1. **Add the native cells; do not retire the shim or the bridge.** Inbound becomes a new
   `agentforce-a2a-native` target, status `native`, run alongside `agentforce-a2a-shim`. The
   shim is now the comparison arm: same scenario, same wire capture, and the gap between them
   is the measurement. Outbound becomes a new Path A row, alongside the bridge's A2A row. The
   `blocked` status changes only when a run is recorded in `plan/03-results.md`, not on
   enablement.
2. **Inbound first, on `A2ALab_Research_Assistant_Script`.** It is the plain Agent Script
   agent and nothing else depends on it (the pilot accepts only new-Builder agents). The caller
   app is a new ECA, `a2a_lab_af_a2a`. It is rendered by `scripts/render_eca_metadata.py write
   af_a2a`, which adds a global-OAuth render for apps not yet deployed. Its run-as is **that
   agent's own user** (`SF_AF_A2A_RUNAS_USER`), not an integration user, because the pilot runs
   every caller as the agent anyway. It pre-authorizes the empty gate `A2ALab_AF_A2A_Inbound`,
   not the admin profile (D86, D90). The gate goes only to that agent user, and that user is
   never shared with another agent (the guide's "Limitation 2"). The OAuth custom scope ships
   as `oauthcustomscopes/a2a_api_pilot`.
3. **No outbound cell goes live until D27 covers it.** D27 stops loops by forwarding
   `metadata["delegation"]` on every seam. Agentforce's native outbound will not carry that
   metadata, so this chain has no stop: Agentforce → lab face → `ask_agentforce` → Agentforce →
   … Any face registered as an Agentforce outbound subagent either has its `ask_agentforce`
   tool off, or treats its Agentforce OAuth client as depth ≥ `A2ALAB_MAX_DELEGATION_DEPTH`.
   Either way the decision goes through `delegation.allowed()`, not a new code path.
4. **Outbound needs an OAuth 2.0 client-credentials token endpoint on the lab side.** The
   Registry does not accept the lab's shared secret or self-issued lab JWT. That endpoint
   (lab-issued JWTs behind `/oauth/token`, or a cloud issuer) is its own build step, with a
   `plan/09-deployment-map.md` row when it ships. Its faces must finish inside 30 s, so they
   should be warm and Haiku-tier, as the Path A budget already wants. The orchestrator's
   router drops its `EinsteinHyperClassifier` `model_config` (a pilot requirement), and its
   welcome message carries the pilot's mandatory disclaimer.

**Production org.** The guide says twice not to run the pilot in production. It says not to
configure the pilot org for production or customer-facing use, and that the pilot is not
generally available in production orgs (orgfarm or a sandbox instead). The lab org is a
production org (CLAUDE.md, "Salesforce side"), though not customer-facing, and it holds no
customer data. The operator confirms with the pilot PM that enabling it here is sanctioned
before the permissions are turned on. Until then this ADR covers design, not deployment.

**Headless status (CLAUDE.md, "Headless first").** Headless: the ECA (four rendered files,
F6 recipe), the gate permission set, the bot ids (`SELECT Id, DeveloperName FROM
BotDefinition`), and the `connected_subagent` block (it lives in the tracked
`aiAuthoringBundles`). **Unproven:**
- the custom scope's metadata shape. Validate check-only (`sf project deploy validate`) first.
- how the scope **attaches** to the ECA policy. There is no known field. If the validate
  doesn't reveal one, attach it once in Setup and retrieve the policy to learn the field.
- Registry registration. It creates its own named credential, external credential and
  permission set. Look for a Connect/Tooling surface before calling it UI-only.
The consumer secret stays the one known UI-only step.

**Consequences.** Native inbound needs no `src/` change beyond an OrgJWT auth hook in
`interop/clients/a2a.py` and a `config/targets.yaml` entry. Both seams share the canonical
models, so the cell is configuration plus credentials. Findings for the `plan/02-matrix.md`
ledger include the card's 0.3 claim against the 1.0 wire, the public-card 401, and the shared
caller identity. Nothing in this ADR enables or deploys anything. The permissions, the deploy,
and the first wire-captured run are the operator's.

**Amendment 2026-11-03 — inbound enabled; what the build measured.**

- **Enablement.** The operator enabled `AgentApiA2A` in BlackTab and sanctioned inbound on
  the lab org. That is the operator's call on a non-customer-facing org with no customer
  data. So the production-org caveat above no longer holds back inbound. The second flag the
  pilot exposes, `A2ARegistration`, is Product Manager-restricted. It gates the Agentforce
  Registry ("Registered A2A Agents"), so it is the **outbound** half. It stays with the PM,
  together with D106 items 3–4.
- **The agent user was shared, so it moved.** The Builder-generated agent user of
  `A2ALab_Research_Assistant_Script` also ran nine other agents: the five other Research
  Assistants, `A2ALab_Supply_Orchestrator`, `A2ALab_Memory_Concierge` and both
  `Memory_Native_*` arms. That is the guide's "Limitation 2" exactly. A token for that run-as
  would have been one user across ten agents. The agent now runs as its own Digital Agent
  User, `integration_users.py af_a2a_agent`. It is on the Einstein Agent license, and its
  bundle copies the old user's: three PSLs, the `AgentforceServiceAgentUserPsg` group and
  `A2ALab_Agent_Actions`, minus an empty Builder permission set, plus the gate.
  `sf org assign permset` cannot assign a group, so the script creates that row itself.
- **The username stays out of the repo.** The bundle and Bot name the user as
  `{{env:SF_AF_A2A_RUNAS_USER}}`. `scripts/publish_agent.py` renders it for the publish and
  restores the placeholder afterwards, including in what `sf agent publish` retrieves. This
  is WS27 item 24's mechanism for this one bundle. The other bundles keep the D88 exemption.
- **Headless, proved.** All of these were done without the UI:
  - The custom scope deploys as `OauthCustomScope`. Its description must be alphanumeric.
  - It **attaches** through `ExtlClntAppOauthSettings.commaSeparatedCustomScopes`. A bogus
    element is rejected, and an unknown scope name fails with "Unable to find the
    CustomScopes", so the deploy really resolves it.
  - The consumer key comes back from the retrieved `ExtlClntAppGlobalOauthSettings`.
  - The only UI step left is the consumer secret.
  - Registry registration is still unexamined (outbound).
- **IP relaxation is deliberately not taken.** The guide says "Relax IP restrictions". The
  app keeps `Enforce`, as all six client-credentials ECAs do, and they issue tokens fine. If
  token issuance fails, relaxing it is the first thing to try.
- **The lab side** is `auth: {scheme: salesforce-cc}` on the A2A client. The token request
  is yielded from the httpx auth flow, and a 401 mints once more. The target is
  `agentforce-a2a-native`, with the extended card at `/v1/card` and `A2A-Version: 1.0`
  pinned.
- **The public card still 401s after enablement:** `/.well-known/agent-card.json` returns
  `JWT Token is required`. This is the first ledger finding, pending the authenticated run.
  `plan/02-matrix.md` and `plan/03-results.md` change only after that run.

**Measured 2026-11-03 — the first authenticated run** (plan/03-results.md, plan/02-matrix.md
ledger). It corrects three guide-based statements above:
- **Dialect:** the extended card says `protocolVersion: 1.0` on both bindings, not `0.3.0`.
  The wire is 1.0 end to end, so `a2a_compat.py` is not needed on this path.
- **Scope check:** the gateway accepted a JWT whose `scp` was `sfap_api api`, without
  `a2a_api_pilot`. The scope stays attached, because the pilot may start enforcing it.
- **Public card:** `/.well-known/agent-card.json` 401s even with a valid bearer, so
  discovery is the extended card only.
- **Welcome part:** a context's first reply carries the agent's welcome greeting as a
  flagged extra part, which the lab client drops.
- **Message vs Task:** short turns answer as a sync Message, so the 5 s Task fallback is
  still unexercised.

## 2026-11-03 — D107: customer-memory curation is profile-scoped, and Start fresh rotates governed experiment context

**Context.** The customer-memory experiment deliberately uses one shared
`A2ALab_Memory_Case` registration and stable customer conversations (D94, D105). That makes the
cross-session story work, but it also makes the teaching arm hard to repeat: Maya's extracted
facts/preferences and `CONVERSATION_SUMMARY` return on the next run, so the original prompt no
longer demonstrates a new write. Salesforce now exposes profile-scoped Memory Management APIs that
list curated entries with `memoryId` and permanently delete selected entries. They do not delete
episodic conversation summaries.

The same investigation found a second, independent failure. A correction containing a runbook URL
and slash-form API paths reached Claude successfully but the tenant entries POST returned a bare
nginx HTML 403. Claude's critique disproved the first closed-session hypothesis: a fresh session
failed too. A three-arm synthetic probe under `a2alab-memprobe` then isolated the boundary: URL/path
content 403'd, the normalized twin succeeded, and a benign post-close write succeeded
(`build-notes/codex/ws27-memory-403-probe.md`).

**Decision.**

1. **Expose governed curation, not registration deletion.** The customer-memory panes gain an
   operator-only memory manager. It lists the selected demo customer's complete
   `sys_PROFILE_FACT` and `sys_PROFILE_PREFERENCES` entries, permits explicit selected deletion,
   and never exposes org-specific profile ids. Maya and Jordan remain separate. The shared agent
   registration is never deleted to reset a demo.
2. **Start fresh has two parts.** It permanently removes the selected customer's currently listed
   curated facts/preferences and advances that customer to a new opaque experiment conversation.
   Historical conversation records remain under Data 360 retention; the UI says so and does not
   claim erasure. The tenant rejects custom and documented unprefixed categories for this API, so
   a reserved, server-generated marker lives in the supported `sys_PROFILE_FACT` category. Faces
   validate it, filter it from both GetContext and saved-memory prompt material, and hash it with
   owner/scenario before it can influence a tenant id. An absent marker preserves D94
   compatibility; a malformed reserved marker suppresses memory rather than exposing the old
   summary. Synthetic lifecycle evidence is in
   `build-notes/codex/ws27-generation-category-probe.md`.
3. **Reset is a convergent saga, not an atomic claim.** The console requires a complete governed
   listing, creates the new marker, deletes the previously listed semantic entries and old markers,
   then re-lists all categories. The published Read Memories contract defines `memories[]`, but not
   pagination or `totalCount`. During initial D107 acceptance that extra tenant field matched the
   row count; later the same endpoint returned 22 facts with `totalCount: 1` and one preference
   with `totalCount: 0` (trace `bbc1c17a0c79434bb7696c12c438521e`). Therefore an undocumented
   under-count cannot invalidate rows the response actually contains. A value greater than the
   returned row count remains a conservative incomplete-list signal in case the tenant introduces
   paging. A 404 triggers re-list/retry. Partial results keep the new marker so episodic summaries
   remain cut off and report every remaining entry. A reset is verified when the complete re-list
   selects the exact new valid marker and every requested delete completed without error; profile
   rows that retained history immediately re-materializes remain visible but do not make that
   verified generation boundary fail.
4. **Permanent operations require a human operator.** Both list and delete routes require a
   verified operator/master persona through `_is_operator`, with `_OPERATOR_ONLY` defence in depth.
   Viewer, machine and shared service-token callers cannot curate customer memory. The hosted
   console receives `A2ALAB_MEMORY_CUSTOMER_MAP` through its secret path with the same shape guard
   as faces; the browser receives only safe customer keys and display metadata.
5. **Treat the observed 403 as a content refusal only when its wire shape matches.** Keep D94's one
   session per chat. An entries POST that returns the observed HTTP 403 plus HTML/nginx body retries
   once after deterministic ingest-only normalization turns URLs and slash-form API paths into
   readable non-URL text. JSON 403s remain authorization/governance failures. Both attempts and the
   normalization outcome are traced and surfaced; the model still answers the original text.
6. **Deployment is both images.** The console UI/endpoints/config and the face-side memory wrapper
   change, so hosted acceptance requires full console and faces rebuilds. `--skip-build` is invalid.
   Both deploy scripts fail closed before rewriting their runtime secret when neither
   `A2ALAB_MEMORY_JWT_KEY` nor the configured local memory signing-key file is present.
7. **A reset generation is a hard profile-memory quarantine.** Live trace
   `19b1eca3ebbe4cb2b0feb00a05ad3d0b` showed why timestamp filtering is insufficient: Data 360
   re-materialized 21 deleted historical facts about one second *after* the reset marker, giving
   them new `CREATED` values. When a valid generation marker exists, both faces therefore omit
   owner-global `sourceType: Profile` rows from GetContext and skip the profile Memory API merge.
   They still accept `sourceType: Conversation` from the marker-derived conversation, so the first
   teaching turn is empty and stored, while later Claude/OpenAI turns can recall only context
   produced inside that generation. The management panel continues to show re-materialized profile
   rows for honest curation and explains that they are quarantined from agent prompts.

Hosted acceptance on the final build used reset trace `13202e8bfc704b319a574a0dd15a23de`:
the exact new marker verified successfully even though two profile rows were immediately visible.
The first teaching turn in that generation, trace `91aa0a885567d41f16d27bcf5157c3b1`, reported
`context_chars=0`, `recalled=false`, `stored=true`, and `profile_memory_suppressed=true`.

**Consequences.** Selective deletion is genuinely profile-scoped and irreversible; Start fresh is
experiment continuity control, not a right-to-be-forgotten operation. Management uses the complete
typed `memories[]` response, independent of the prompt's existing 20-entry context cap, and records
the tenant's non-contract count separately for diagnosis. Archived
pre-reset chats cannot silently continue under the current generation. Trace evidence distinguishes
an original content refusal from its normalized retry, so a successful memory badge never hides the
wire event that required adaptation. Once Start fresh creates a generation, profile-wide semantic
rows remain governed and manageable but no longer enter that generation's prompts; continuity uses
the new conversation summary instead. The implementation/cross-review batch is
`ws27-b2-customer-memory-clear`; its plan, critique and probe evidence live under `build-notes/`.

## 2026-11-03 — D108: Consumption Tagging installation uses a direct, single-permission grant

**Context.** Digital Wallet's Consumption Tagging installer requires Data Cloud Architect and the
"Access to manage the template framework templates" user permission. The operator received the
template permission indirectly through both the System Administrator profile and a Tableau Next
permission-set group, but the installer's required-permissions check did not recognize that state.
An assignment audit also found that the operator held only Data Cloud Base Permissions, not the
actual Data Cloud Architect permission set (`GenieAdmin`).

**Decision.** Assign the standard Data Cloud Architect permission set and track and assign
`A2ALab_Consumption_Tagging_Installer`, containing only the Metadata API user permission
`AppFrameworkManageTemplate`, directly to the operator. Do not assign the broader standard App
Framework permission set just to work around this installer prerequisite.

**Consequences.** Both required grants are now direct and auditable. The custom permission set is
explicit, reproducible, and least-privilege; it can be removed after installation if the operator
no longer administers template-framework apps. Data Cloud Architect remains a separate standard
grant.


## 2026-11-03 — D109: the native A2A pilot becomes the third Agentforce channel on every toggle scenario

**Context.** D106 added `agentforce-a2a-native` as a matrix cell, and the first inbound run
(WS29 item 9) answered over A2A 1.0 from the pilot's own server. The D28 channel radio,
however, still offered only two routes to Agentforce: the GA Agent API, and A2A through the
lab's shim. On a toggle scenario the A2A half therefore always ended at a component we built.
The operator asked for the native endpoint on every experiment that calls Agentforce, as a
peer of the other two channels rather than as a separate pilot experiment.

**Decision.** `a2a-native` becomes the third `af_channel` value. Its tool,
`ask_agentforce_a2a_native`, now exists in every self-hosted backend:
- Claude SDK, OpenAI Agents SDK, Strands, and ADK all have it.
- Claude managed has it as a host-side custom tool. The shim's `ask_agentforce_a2a` was added
  there at the same time; before that, the a2a-shim pick on the managed face had no tool to call.

All five tools share one body, `af_channel.consult_native`:
- It enforces the D27 guard and rider.
- It routes to each platform's own twin (D25). The pilot's bot id is the Agent API agent id, so
  `SF_AGENT_ID`/`SF_OPENAI_`/`SF_ADK_`/`SF_STRANDS_AGENT_ID` are reused. Strands gets its own twin
  here, which the shim's map still lacks.
- It authenticates with one client-credentials OrgJWT from `a2a_lab_af_a2a`.

The console injects the channel's routing block exactly as it does for the shim. The radio label
names the channel without the word "pilot". The pilot status is stated in the scenario's Details
pane, which is where the caveat travels with the numbers.

**The Task fallback is now client behavior, not a native-only special case.** The pilot answers a
turn under 5 s with a Message and returns a WORKING Task otherwise. `A2AClient.ask()` used to read
that Task's empty artifacts as "completed with no answer". It now polls `tasks/get` within its own
timeout before deciding. Twin turns routinely run 10–27 s, so without this the channel would have
failed on exactly the turns it exists to measure. WS29 item 14 covers measuring it live.

**Consequences.**
- The ECA pair `SF_AF_A2A_CLIENT_ID`/`_SECRET` now ships to the runtimes that hold an
  Agentforce tool: the faces runtime secret, the three AgentCore runtime secrets, and the ADK
  Agent Engine env. Each needs a **full rebuild**, because `src/` changed.
- The managed agent's tool list needs one `setup_managed_agent.py --update` to register the two
  A2A tools.
- The shim and native rows on the same scenario are now the measurement D106 asked for: the same
  A2A client and twin, with and without the lab's translation layer.
- The native endpoint has no API Gateway in front of it. Its budget is the calling tool's own
  timeout (34 s on OpenAI/Strands; `AF_A2A_NATIVE_TIMEOUT_S`, default 60 s, elsewhere), not 29 s.
- Pilot terms still apply (plan/07-workstreams.md WS29). The endpoint is enabled per org and may
  change before GA, so a failure on this channel is a finding about the pilot first.

## 2026-11-03 — D110: Digital Wallet attribution uses a bounded six-dimension tag taxonomy

**Context.** A2A Lab needs Digital Wallet reporting that can separate portfolio, experiment,
workload, platform, execution mode, and Agentic Memory comparison arm. Consumption records arrive
about a day after usage, and Agentforce charges can land against either a bot definition or an
active action resource. Historical action versions remain selectable in the Consumption Tagging
app, so label-only assignment would mix obsolete and current implementations.

**Decision.** Keep six tag groups with 38 controlled values: `Portfolio`, `Experiment`,
`Workload`, `Platform Pair`, `Execution Mode`, and `Memory Arm`. Assign the relevant dimensions to
all 12 current A2A Lab bot definitions and to the 18 custom function resources joined to their
active bot-version planner plugins. Tag `Individual_AM01` for the customer-memory identity path.
Do not tag inactive action versions.

The app currently accepts BotDefinition, GenAiFunctionDefinition, and
IdentityResolutionDefinition assignments. It exposes the eight managed `AgenticConnector-*`
streams, `A2ALab_Memory_Customer360`, and the graph's two generated transforms in the picker but
returns the same generic `Unknown error` when saving any of them. Treat those resources as
unattributed until Salesforce accepts the assignments; do not represent the failed saves as zero
consumption.

**Consequences.** The live baseline is 38 tags and 144 successful tagged-resource assignments:
53 bot-level, 86 active-action-level, and 5 identity-resolution assignments. Dashboard filters can
compare bridge vs direct/native execution, platform pairs, supply fan-out, and memory arms without
including stale action versions. The first wallet validation must run after the daily ingestion
lag and must retain an explicit unattributed bucket for the managed Data 360 resources. Every
current memory experiment's Details pane also carries the current Limited GA billing boundary:
real-time ingestion, retrieval, and GetContext are free; LLM extraction of facts, preferences, and
session summaries will consume Flex Credits only when usage-based pricing takes effect; final
pricing remains unannounced. A zero Digital Wallet charge is therefore not presented as evidence
that the memory path did not execute.

## 2026-11-03 — D111: Digital Wallet is a separate Observability dashboard on the existing Tableau session

**Context.** The console's Observability section already separates wire-level traces, harvested
platform interiors, live Agentforce session tracing, and the Tableau Next aggregate over the
lab-owned Aurora trace store. Digital Wallet introduces a different source and grain:
Salesforce-owned billing events in `TenantEnrichedUsageEvent`, enriched with standard resource
references, correlation identifiers, and the lab's custom consumption tags. Combining those rows
with the Agent Interop Traffic semantic model would blur execution evidence and billing evidence.

**Decision.** Add a distinct **Digital Wallet** tab under Observability and back it with a second
Tableau Next dashboard asset. Reuse the existing owner-gated Embedding SDK session,
`a2a_lab_tab_embed` run-as user, and `/api/tableau/frontdoor`; do not create another OAuth app or
send Salesforce credentials to the browser. The asset API name is optional configuration
(`TABLEAU_CONSUMPTION_DASHBOARD_API_NAME`), so the tab renders an explicit awaiting-data state until
the daily wallet events land and the dashboard exists. An optional
`TABLEAU_CONSUMPTION_APP_TAB` supplies the in-org deep link.

The first dashboard keeps five separate lenses: Agentforce root agent/action, Data 360 reportable
resource, usage type/card, the six D110 custom dimensions, and an explicit unattributed Data 360
bucket. Data-query cost can be joined to Agentforce trace/session evidence through
`CorrelationIdentifier__c`. The Details pane repeats Agentic Memory's Limited GA boundary so a
zero charge is never presented as a failed execution path.

**Consequences.** Execution observability and commercial attribution are adjacent but remain
honest about their different sources, lags, and grains. One browser session can render either
Tableau asset. The console scaffold is deployable before the dashboard exists; the remaining
operator work begins after the first approximately daily wallet delivery: inspect emitted fields,
build/share the semantic assets, set the dashboard API name, and full-rebuild the console.

## 2026-11-03 — D112: Agentic Memory names its Data 360 data space as deployment configuration

**Context.** Agentic Memory is attached to a Unified Individual inside a Data 360 data space. The
lab runtime and setup tooling silently hard-coded the current environment's data-space API name,
and the console showed the customer profile without showing that enclosing boundary. That becomes
ambiguous when the same experiments are installed in another Data Cloud One environment.

**Decision.** `A2ALAB_MEMORY_DATA_SPACE` is required deployment configuration with no code or UI
fallback. The same value drives agent registration/setup, conversation writes, GetContext reads,
turn metadata, and the public-safe `/api/config` field. Customer-memory Run and Details panes show
the active data-space name beside the selected persona. Profile identifiers remain secret and
server-resolved; the browser can display but cannot choose the data space.

**Consequences.** Each Data 360 environment declares its own memory boundary without a source-code
change, and the lab makes that boundary visible before an operator compares experiments. One
deployment still targets one Agentic Memory data space; simultaneous multi-environment routing
would require an explicit server-side environment selector rather than accepting a browser value.

## 2026-11-04 — D113: Architecture levels render as draw.io drawings by default, with the mermaid one tab away

**Context.** The console's Architecture section rendered each `plan/09-deployment-map.md` level from
its mermaid fence. Mermaid's automatic layout is reliable but generic: on the dense levels (L0, L4,
L6), boundaries overlap, edges run through nodes, and nothing tells one cloud from another at a
glance. A side-by-side comparison of hand-laid-out draw.io versions of all eleven levels read better
on every one. But plan/09's mermaid is the one place deployment facts are written, and the console
parses it at request time. A second hand-drawn copy of those facts drifts as soon as someone edits
the mermaid and forgets the drawing.

**Decision.** Each level gets a draw.io twin, `docs/architecture/<id>.drawio`, held to the style
contract in `docs/architecture/STYLE.md`. `scripts/arch_drawio.py build` exports it to a slimmed SVG
(light theme, rasterised-label fallbacks stripped) at `src/console/static/arch/<id>.svg`. The
mermaid **stays the source of facts**. `arch_drawio.py stamp` records the sha256 of the level's
mermaid in `src/console/static/arch/manifest.json`, and refuses to stamp a drawing that is missing
any mermaid label. `/api/architecture` attaches `drawio: {url, stale}` to each level. The console
opens a level on its drawing and keeps the full mermaid view (source toggle, fullscreen, zoom) on a
Mermaid tab, with the reader's choice remembered per level. **A stale level, meaning one whose
mermaid changed since its stamp, opens on Mermaid.** Its draw.io tab is marked ⚠ and shows a
warning, so a visitor is never shown a picture of an old shape by default. `/architecture-sweep`
gains a Drawings phase. It redraws every level that `arch_drawio.py status` reports stale or
label-incomplete, rebuilds it, and stamps it. This is the one thing the sweep edits: the drawings
add no facts of their own, so bringing one back to the current mermaid is mechanical. The sweep's
mermaid and console-copy findings are still reported rather than applied.

**Consequences.** The drawings cost upkeep: an architectural change now also redraws the affected
level (CLAUDE.md, "An architectural change updates its DIAGRAMS"). Skipped upkeep degrades safely
to the old mermaid view rather than to a wrong picture. Redrawing needs draw.io Desktop's CLI on the
machine that runs it. The console image already copies `src/`, so the SVGs ship with a normal
**full** console rebuild. `--skip-build` keeps the old image and the old drawings.

## 2026-11-04 — D114: every console mermaid figure gets a draw.io twin (extends D113)

**Context.** D113 made the Architecture section open on hand-laid-out draw.io drawings, with the
mermaid one tab away, and the drawings read better. The console has about twenty more mermaid
figures:
- the Details-pane `*_DIAGRAM` constants in `src/console/static/index.html` (cost sentinel,
  credentials, OTel trace, infra harvest, brief delivery, …);
- the insight-chip diagrams in `config/diagrams.yaml`, which open in a modal.

All of them still rendered mermaid's generic layout.

**Decision.** D113's mechanism now applies to every console figure.
- **Drawings and ids.** A figure's drawing is `docs/diagrams/<id>.drawio`, built to
  `src/console/static/diagrams/<id>.svg` and stamped in `src/console/static/diagrams/manifest.json`.
  `src/console/figures.py` is the single extractor of the two sources. The id is the
  diagrams.yaml `id`, or the constant's name kebab-cased. Ids share one namespace, and a collision
  is refused.
- **Tooling.** `scripts/arch_drawio.py` treats plan/09 levels and figures as one target list, so
  `status | check | build | stamp` cover both. The stamp still refuses a drawing that is missing a
  mermaid label.
- **Where staleness is decided.** For figures this happens **in the browser**, not by an API. The
  page hashes (sha256, `crypto.subtle`) the exact mermaid string it is about to render and compares
  it with the manifest.
  - A mismatch opens the figure on Mermaid, with the draw.io tab marked ⚠, the same honesty rule as
    D113.
  - This means an edit to a constant degrades safely even if nobody runs `arch_drawio.py`.
  - It is also why a figure constant must be a literal: an interpolated `${...}` is refused by the
    extractor.
- **The reader's choice.** Draw.io or Mermaid is remembered per figure.

**Consequences.**
- Redrawing a figure joins the "architectural change updates its diagrams" upkeep (CLAUDE.md). As
  with D113, skipping it falls back to mermaid rather than to a wrong picture.
- The SVGs live under `src/`, so they ship with a normal **full** console rebuild. `--skip-build`
  keeps the old drawings.
- `tests/unit/test_figures.py` pins three things: the extractor and the browser's id map agree;
  the manifest names only real figures; and the digest equals what the browser hashes.

## 2026-11-04 — D90 follow-up: the brief writer had object access but no FLS on Task fields

**Context.** The Scheduled Brief Delivery ledger showed 27 sessions terminal `failed` (D81), every
one with `PATCH /sobjects/Task/A2ALab_Delivery_Key__c/... -> 400: No such column 'WhatId' on sobject
of type Task`. D90 (2026-10-15) moved the client-credentials run-as user of `a2a_lab_app` from the
admin to the integration user `a2alab.briefs` (Minimum Access - API Only). Its permission set
`A2ALab_Brief_Writer` granted Task create/edit and FLS on the custom delivery key. It granted **no
FLS on the standard Task fields the writer sets** (`WhatId`, `ActivityDate`, `Description`). REST
reports a field the caller cannot see as "No such column", so the error reads like a schema bug and
not a permission gap. The `A2ALab_Account_Brief__c` records still landed: the brief upsert runs first,
and only the follow-up Task failed. The D90 preflight checked object-level `createable`/`updateable`
only, so it passed.

**Decision.**
- **Grant the missing FLS.** `A2ALab_Brief_Writer` grants edit FLS on `Task.WhatId`,
  `Task.ActivityDate` and `Task.Description`.
- **One list of written fields.** The fields the writer sets are declared once, in
  `briefs.salesforce.WRITTEN_FIELDS`, and two checks hold to it:
  - a unit test requires that every upserted field is in the contract and that the permission set
    grants FLS on each, apart from the always-editable `Subject`/`Status`;
  - `scripts/identity_preflight.py` now describes each written sobject **as the brief writer** and
    fails on any field it cannot both create and update. That is the field-level check D90's
    preflight lacked.
- **Re-arming failures.** `python -m briefs --requeue-failed` re-arms terminal failures once a
  cause is fixed. It sets `attempts` to 0 and keeps each session's `calls`, so a save CALL that
  already landed is never replayed.
  - That guarantee is per call, not per session. The 2026-11-05 replay (plan/03-results.md)
    showed the gap: a resumed session re-researches and issues a new `save_account_brief` call
    under a new `tool_use_id`, and that call's upsert overwrote 21 historical briefs with the
    replay day's content.
- **First write wins, per delivery key.** `BriefWriter` now checks for an existing brief or Task
  with the delivery key before upserting. If one exists, it returns that row untouched
  (`_create_once_by_external_id`), so the org-side record is protected no matter which call
  produced the write. A race between two writers can still slip past this check; the upsert then
  keeps it to one row, as before (D81).
- **The watcher re-reads its ledger every tick**, so an operator edit is not overwritten by its
  in-memory copy.

## 2026-11-05 — D105 follow-up: the org now supports real-time data graphs, but CRM input is batch

**Context.** D105 kept `A2ALab_Memory_Customer360` out of the memory configuration and deferred a
Case real-time data graph "until the org receives that capability". On 2026-11-04 the graph was
switched to `type: realtime` in this org. A probe on 2026-11-05 (`plan/03-results.md`) showed that
its lookups are served by the real-time store, ahead of both batch tables, and that source-field
edits reach it without identity resolution. Its CRM input arrives on the CRM connector's ingestion
schedule (about 10 minutes, the expected cadence): measured 3.5 to more than 8 minutes from a CRM
edit to Data Cloud. An attempt to build a graph through the API (`POST /ssot/data-graphs`) produced a graph
with no transforms, which errored.

**Decision.**
- D105's capability premise is corrected: **this org can host real-time graphs.** The Case
  real-time graph no longer needs DC1. It is still deferred, now for scope reasons rather than
  for capability.
- **D105's memory model is unchanged.** `Customer360` stays unattached. Real-time support does
  not make a unified-profile graph the Case context D105 described.
- **Build real-time graphs in the Data Graph builder, not through `POST /ssot/data-graphs`,**
  until the API path is shown to provision streaming transforms. This is a recorded exception to
  the headless-first rule. What was ruled out: the Connect API create (no transforms provisioned,
  `error` after about four minutes, run twice). The Metadata API and the Tooling API are not yet
  tried.
- **Describe CRM-sourced freshness as "within the ingestion window", not "real-time".** CRM data
  reaches Data Cloud on a fixed schedule of about 10 minutes; that is expected platform behaviour,
  not something to fix. The real-time layer serves whatever has been ingested; second-level
  freshness applies to streaming sources such as the Ingestion API.

**Consequences.** `plan/18-agentic-memory-context.md` and `plan/09-deployment-map.md` no longer say
the capability is missing. The `config/scenarios.yaml` copy ("Case real-time data graph is a
future enhancement") stays accurate.

## 2026-11-05 — D115: GetContext serves an attached graph keyed on the pipeline's own Individual, so our CRM graph returns nothing; memories are registration-scoped

**Context.** The next WS27 question after the D105 follow-up: what happens when the real-time
`A2ALab_Memory_Customer360` graph is attached to an Agent Configuration, and how does it reach
Claude and OpenAI? A read-only A/B with sibling registrations (`plan/03-results.md`, "Attaching a
data graph to an Agent Configuration") found four things:
1. The attachment is accepted and stored, but GetContext never served it. Arm B returned no
   `userContext` `Profile` entry for 30 minutes, whichever owner id kind it was given. The service
   code (`d360-personalization/decisioning-pipeline`; plan/03 has the file-by-file reading) shows
   that a plain read does fetch attached graphs: the default request carries `CUSTOM_PROFILE`.
   The service merges graph records into that `Profile` entry, not into `ontology`; `ontology`
   belongs to the separate `ontology` result. So the fetch is returning nothing. Either
   the registration's graph is not in the config the service loads, or `getDgInstance` resolves
   no record for these ids. Lookup errors are swallowed to null, and only the product team can
   read the service log counts that would tell the two apart. Maya's graph record does resolve
   through the REST data-graph lookup.
   **Answered 2026-11-06 by three more arms (E, F, G):** the attached-graph path works. Arms
   registered with the platform-made `AgenticIndividual` and `AgenticUnifiedIndividual` graphs
   return the graph record as TOON text in the `Profile` entry. So the config arrives, and it is the
   lookup that comes back empty for our graph. The cause is **identity**. The service resolves
   `owner_id` (`resolveId=true`) as an Individual id. The memory API wrote an Individual with that
   Id itself, the first time it opened the owner's conversation. That Individual unifies to its
   own profile, which holds agent sessions and conversations. Maya's CRM-backed AM01 profile is a
   different id. The operator-made `RT_UnifiedIndividual` (arm G) fails like `Customer360`. The two
   failing graphs differ in caching, so caching is not the cause. Both failing graphs have the
   real-time toggle on and both working ones have it off. The toggle goes with who made the
   graph, and the identity explanation does not need it.
2. The graph's root must be a declared profile DMO. Undeclared, the profile DMO defaults to
   `UnifiedIndividual__dlm`, which is how the live `A2ALab_Memory_Case` runs. D105 and plan/18
   describe it as running over AM01.
3. Curated facts and preferences belong to the registration that holds them; only conversation
   summaries are shared.
4. Configuration can be PATCHed in place without losing memories.

**Decision.**
- **Leave `A2ALab_Memory_Case` unchanged for the Nov 15 demo.** Attaching the graph would also
  change its profile DMO (point 2), and it would add no measured context (point 1).
- **Keep `A2ALab_Memory_Case_Graph` as the standing graph arm.** It has the AM01 profile DMO, the
  `Customer360` graph and extraction off. Re-run `scripts/graph_context_probe.py --arms A B E F G`
  after each change to the graph, to the identity setup, or to the platform. Change the live
  registration only once arm B returns a `Profile` entry carrying Maya's CRM record. Arms E, F and
  G (`A2ALab_Memory_Case_Graph_Ind`, `_Plat`, `_RT`) are the controls. Delete them when they stop
  being useful.
- **Before adopting the graph, change `render_context`.** The graph text arrives inside the
  `Profile` entry, which the D107 reset filter drops, and it shares the 4000-character cap with
  memory.
- **When the graph is adopted, PATCH the live registration; never delete and recreate it.** The
  memories live in the registration (point 3), and the PATCH keeps them (point 4).
- **Correct D105's premise.** One shared registration is the right design, but the reason is that
  memories are registration-scoped, not that the platform scopes them to the customer. A second
  registration starts empty for every customer.
- **Next step: ask the product team what `owner_id` a customer-keyed graph expects.** An internal
  product demo registers graphs with the same body we send, but its owner is a Salesforce User. The QA fit
  suite never attaches a graph. So no product caller we can see exercises a customer graph. Two
  ways forward, neither run yet:
  - ~~**Send the CRM Individual id as `owner_id`.**~~ Tested 2026-11-06 on Erin and Maya: every
    owner kind resolves to a new provisional profile, because AM01 matches only on email and the
    pipeline's Individual has none (plan/03).
  - ~~**Have the pipeline's Individual unify with the CRM one** via an AM01 Individual Id
    rule.~~ Refused 2026-11-06: "criteria are too weak" (plan/03).
  - **Re-read Erin and Maya by Contact id after 2026-11-07 06:00Z.** The real-time link maps
    each Contact to a provisional unified id, while batch AM01 maps it to the CRM profile. An
    internal product demo was served a CRM-rooted graph with exactly this `owner_id` shape. A
    reported real-time identity lock (real-time identity created before the lakehouse ID-map
    sync, up to about 24 h) would explain the difference.
    **Re-read 2026-11-07 06:18Z: the provisional ids expired from the real-time layer**
    (they were never in the lakehouse), so they did not merge, and arm F no longer returns a
    `Profile`. `Ir1` is the platform graph's projected name for AM01, not a second ruleset. Arm
    B (configuration checked first) still serves the CRM record by Contact id (plan/03).
  - **An Individual-rooted CRM graph**, which skips unification the way arm E does.
  - **Try `unifiedProfileDGs`.** This registration key is preferred over `AgenticIndividual` when
    set, per engineering on Slack; we have never sent it.
- **Governance, measured 2026-11-06 (`scripts/memory_governance_probe.py`, plan/03).** The
  governance doc says "Curated memory is scoped to the customer (`xid`) and is available to any
  agent serving that customer", and "A missing or mismatched identity returns no data". Neither
  held for our caller:
  - **Point 3 stands.** A fact saved through `A2ALab_Memory_Case` was visible there at once and
    was still not visible through `_Graph_Ind` after 300 s. Curated memory is registration-scoped
    here.
  - **`xid` is not enforced on the Memory API for an internal caller.** The a360 token carries
    `custom_attributes.xid`, `aid` and `is-internal: true`. A token whose `xid` was Maya's Contact,
    or a synthetic id, still listed a fact saved for Erin's Contact. `aid` IS enforced: an
    unregistered agent's exchange is refused (`access_denied`). Our integration identity is
    `is-internal`, and the doc defines `xid` for internal callers as the user id. So the
    customer-binding check may apply only to external callers. Whichever it is, for our faces the
    owner a caller can read is decided by the `profile_id` the caller sends, not by the token.
    That makes the faces' owner mapping (D91/D104) the effective isolation boundary.
- **"External User" in Edit Agent means the customer** (`owner_type=individual`, `xid` = an
  Individual id), not an Experience Cloud user. Both slots are stored as one
  `contextDataSources.dataGraphs` list (plan/03).
  Either change touches the faces' identity contract (D91/D104), so it gets its own ADR.
- **Our own extraction PATCH erased arm B's graph (2026-11-06, confirmed on arm G).** Every registration
  `setup_agentic_memory.py extraction` PATCHed reads back with only `isMemoryGenerationEnabled`:
  the live `A2ALab_Memory_Case` and arm B. Every registration it never touched (E/F/G) still has
  its profile DMO and graph. So arm B's "not served" result is unreliable. The "real-time graph is
  not served" conclusion rests on arm G alone, the clean control. The script now re-sends the
  current configuration. A flag-only PATCH on G wiped G the same way, and G and B are now restored. The restored B still serves nothing, so the conclusion holds on two clean arms (plan/03).
- **`unifiedProfileDGs` is core-written, not caller-set.** In the off-core service, the key makes
  the agent's individual reads use a unified graph through a lookup by id, behind the tenant gate
  `ENABLE_AGENT_RUNTIME_CONFIG_CACHE`. Core's Connect API refuses the field on v66–v68. It is
  populated by the datakit deploy that made `AgenticUnifiedIndividual`, so it is not a seam we can
  point at `Customer360` (plan/03).

- **Correction, 2026-11-06 15:18Z: the real-time graph IS served when `owner_id` is the Contact
  id.** With arm B's configuration restored, GetContext returned Erin's and Maya's full
  `Customer360` CRM records (name, title, email, the unified link to the Contact) in the `Profile`
  entry. The earlier "not served" result came from two failures that hid each other: our wiped
  configuration, and an owner id that resolves to the memory pipeline's own Individual. So the
  path to give Claude and OpenAI CRM context is:
  - the faces send the customer's **Contact id** as `owner_id`, which is a D91/D104
    identity-contract change and needs its own ADR;
  - the live registration gets `profileDmos` + the graph through a **full-configuration**
    v67 PATCH;
  - `render_context` stops dropping `Profile` rows and stops sharing the 4000-character cap
    (plan/03).
- **2026-11-07 06:18Z re-read: B's result is stable; the provisional identity expired.** B
  returned the same CRM records with the same AM01 ids. F's 11-06 entries came from the memory
  pipeline's real-time writes under a provisional unified id that never reached the lakehouse;
  a day later they are no longer served. `AgenticUnifiedIndividual` (where the `Ir1` names come
  from) was created by the platform's agentic setup, not by us (plan/03).

**Consequences.** plan/18's identity row and open question 4 are corrected. The faces and the
console are unchanged, so nothing is redeployed. Four new production registrations exist:
`A2ALab_Memory_Case_Graph`, plus the controls `_Graph_Ind`, `_Graph_Plat` and `_Graph_RT`, all with
extraction off.

## 2026-11-06 — D116: Agent Memory presentation mode teaches only current, evidenced behavior

**Context.** The customer-memory experiment is demoable, but a first-time viewer has to infer its
configuration, ingest, extraction, storage, retrieval, generation-isolation, and cross-agent
handoff from the Run and Details panes. A guided mode can make that path legible without turning
unobserved product direction into a lab claim. D57 normally keeps explanatory material in Details;
this is a narrow exception because the temporary teaching sequence spans two experiments and then
hands the presenter back to their authoritative Run/Details panes.

**Decision.** Add one console-native, eight-scene Agent Memory presentation mode. Every scene is
limited to configured, observed, measured, or explicitly open behavior in D104/D105/D107/D112/D115.
Unavailable or unpublished future capabilities are excluded from served copy, assets, routes, and
docs. The mode is a transient view: its scene lives in normal navigation state, panel suppression
is derived only from that view, and Exit/Escape use console Back. It preserves the selected demo
customer, enables memory when opening either existing experiment, loads the existing prompt, and
never sends a turn automatically. Viewers remain read-only and signed-out visitors retain the
existing landing-only boundary.

The presentation's map is semantic application UI, not a Mermaid architecture figure, so D114's
draw.io twin rule does not apply. The current experiment and trace surfaces remain the source of
live answers, actions, timing, and wire evidence.

**Consequences.** `plan/20-console-presentation-mode.md` owns the durable scene and extension
contract. Any later publication of future-product material requires a separate decision. Console
deployment requires a full image rebuild because the implementation lives in the baked static
shell. The existing browser-visible memory owner-id field is not consumed by this mode and remains
a separate follow-up.

## 2026-11-06 — D117: the memory owner is the customer's CRM Contact id, and the live registration carries the real-time Customer360 graph

**Context.** D115's 15:18Z correction showed that the real-time `A2ALab_Memory_Customer360` graph
*is* served into GetContext. Two conditions must hold: the registration still carries its
`profileDmos` (`UnifiedssotIndividualAm01__dlm`) and `contextDataSources.dataGraphs`, and the
caller's `owner_id` is the CRM Contact id that the AM01 identity link resolves. The faces broke
both conditions. The live `A2ALab_Memory_Case` had lost its configuration to a partial PATCH
(D115), and `A2ALAB_MEMORY_CUSTOMER_MAP` (D104) mapped each persona to a unified individual id.

A probe of the same registration on 2026-11-06 isolated the owner id as the deciding variable:

- With the unified id as owner, GetContext returned Maya's prior conversation history but no graph.
- With her Contact id as owner, it returned the graph record (name, title, identity link, email)
  but no history.

The unified id is also unstable: Erin's moved from a provisional to a batch id within a day,
when identity resolution re-ran (plan/03-results.md, D115).

**Decision.**

1. `A2ALAB_MEMORY_CUSTOMER_MAP` maps each allow-listed persona to its **CRM Contact id**, and
   that id becomes the Agentic Memory `owner_id`. `memory_adapter.owner_of` is unchanged,
   because the identifier is deployment configuration, as D104 already required. The fail-closed
   rules and "raw ids never reach the browser" still hold.
2. The live `A2ALab_Memory_Case` carries the AM01 profile DMO and the Customer360 graph. It is
   brought to that shape by `setup_agentic_memory.py configure case-memory`, a **full-configuration**
   v67 PATCH that re-sends the registration's current `isMemoryGenerationEnabled`. That keeps the
   memories, unlike delete + register (D115). Applied 2026-11-06.
3. `memory.render_context` treats a data-graph record as the customer's system of record, not as
   memory. The record arrives tagged `sourceType: Profile`, like curated facts; it is recognised by
   shape, as a TOON object rooted on the unified individual and not an upper-case memory-category
   table. It renders first, as `dataGraph`, on its own 2000-character budget, so a long
   conversation history cannot crowd it out. It also survives D107's post-reset Profile
   quarantine, because it is read live from Data 360 rather than re-materialized from pre-reset
   history.

**Consequences.**

- Memory accrued before this change sits under the old unified-id owners. It is not deleted, but
  the faces no longer read it, so Maya and Jordan restart with clean memory history. This is
  acceptable for lab personas and is the same outcome as a D107 reset.
- Any calling agent that knows the Contact id now receives the CRM record through the one memory
  seam: the Claude and OpenAI faces today, and an Agentforce service agent through the same
  registration. This is the base for the real-time engagement demo: web product views and
  in-store POS orders join the same graph, so every agent sees them on its next turn.
- The shape-based classifier is a heuristic over an undocumented payload. A new graph whose root
  is not the unified individual needs its own test fixture before it is trusted.

## 2026-11-10 — D118: in-store purchases reach Agent Memory through a POS-bearing real-time graph on the live registration, rung up from the console

**Context.** D117 made GetContext serve the live `A2ALab_Memory_Case` registration's real-time
Customer360 graph for the customer's Contact id. The engagement half of that demo was blocked on
the platform: graphs created 2026-11-07 got no real-time layer, so an Ingestion API order showed
up only on the 30-minute batch refresh. Re-tested 2026-11-10, the layer now serves them, and a
test registration over a POS-bearing graph returned a new order in GetContext, and in the faces'
rendered prompt, 1.8–2.0 s after ingest (plan/03-results.md). Showing that live needed three
things the lab did not have: the graph on the live registration, room in the prompt for the
orders, and a way to ring up a purchase during a demo.

**Decision.**

1. `A2ALab_Memory_Case` carries a POS-bearing real-time graph in place of
   `A2ALab_Memory_Customer360`. It is applied by `setup_agentic_memory.py configure case-memory`,
   the same full-configuration v67 PATCH as D117, which keeps memories. The graph is
   `A2ALab_Test_C360Copy`, the 2026-11-07 copy the latency was measured on. The tracked
   definition (`config/agentic_memory_customer_pos_graph.json`, built by `setup_pos_stream.py`)
   failed to build three times on 2026-11-10 (plan/03-results.md). Re-attaching a properly named
   graph is a one-line change to the `case-memory` arm, once a create succeeds (WS32 item 6).
2. The graph record's prompt budget rises from 2000 to 4000 characters, and padded decimals are
   compacted before rendering. Ten orders and the profile together render as ~2.2–2.9K, so the
   newest order is never cut.
3. The customer-memory experiments get an operator-only **In-store purchase** row. It calls
   `POST /api/memory/customer/{key}/purchase`, which accepts only a SKU from
   `config/memory_customers.yaml` `pos_catalog`. The server resolves the customer's Contact id
   from `A2ALAB_MEMORY_CUSTOMER_MAP`, as the faces do (D104/D117), and the id never reaches the
   browser. "Ask what was just bought" loads a recall prompt into the composer and never sends it.
4. The console task ingests as the memory ECA, which carries `cdp_ingest_api`, through
   `interop.pos`'s fallback. A dedicated POS caller identity (D37) is WS32 item 11.

**Consequences.**

- Any agent that reads `A2ALab_Memory_Case` for a customer sees their latest in-store orders on
  its next turn. That is Claude and OpenAI today, and an Agentforce agent through the same
  registration. The order reaches the agent through memory alone; in the hosted proof OpenAI
  still tried an Agentforce CRM lookup, which cannot see POS orders (plan/03-results.md).
- The Contact id stays out of the browser on the purchase route, but it is a field of the
  graph record, and the hosted proof showed a model quoting it in an answer. WS32 item 12 masks
  it on the read path (`interop.memory.mask_owner`, applied in `open_and_read` and the face's
  response metadata). The Data 360 unified-profile id, which models offered as a "Contact ID"
  when asked, is masked the same way (item 13). Both masks apply only to what agents are shown:
  the trace views keep the raw wire bytes (plan/03-results.md). Masking alone made both agents
  answer "Contact ID: [this customer]", so item 14 words the masks as plain prose and adds a
  prompt line (`interop.memory.IDS_WITHHELD_NOTE`) saying the ids are withheld: asked for an id,
  an agent now declines and refers to the customer by first name.
- Every purchase is a real, synthetic Data 360 row. It stays in the customer's 10-order, 7-day
  window, and repeated demos push out older orders. There is no delete path: the Ingestion API
  is append-only for this stream.
- The ~2 s figure is a ceiling set by one GetContext round trip. The platform's true latency is
  lower and unmeasured.
- The live registration names a `Test_` graph until the tracked definition builds. That is
  cosmetic, but it is visible in Agent Configuration, so the Details copy names the graph
  generically ("real-time customer graph").

## 2026-11-10 — D119: the hosted shim uses an injective, presence-preserving session key

**Context.** D81 isolated reused Agentforce sessions by `(platform, verified subject)`, but the
hosted shim flattened that tuple into `shim-shared-{platform}-{subject}`. The subject is stamped
from the verified JWT by the A2A executor; the platform is caller-controlled metadata or rider
text and can contain the `-` delimiter. A shared-token caller can therefore choose
`platform="foundry-alice"` and collide with verified subject `alice` on platform `foundry`.
Two verified callers can form the same collision across the platform/subject boundary. Codex's
plan critique confirmed the defect and also showed that the first proposed correction still
collapsed an absent platform with literal `"direct"`, while its tests did not require component
encoding (`build-notes/codex/reviews/ws25-b4.md`). Claude's rev-2 plan answers all four findings
in `build-notes/claude/ws25-b4-plan.md`.

**Decision.** Settle handoff batch `ws25-b4` with Claude as implementer and Codex as
cross-reviewer. In shim reuse mode, `src/platforms/agentforce/proxy.py` builds the cache key from
four disjoint shapes: shared/verified × absent/present platform. `None` has an explicit `none`
variant; every present platform has a `value:` variant; subject and platform components are
percent-encoded with no caller-controlled separator left unescaped. The resulting mapping is
total and injective over `(str | None)²`, including empty strings, literal `"direct"`, percent
escapes, Unicode, and lone surrogates. The key remains readable and process-local: Salesforce
continues to receive its separately generated external-session UUID.

The implementation is local to the proxy key construction. It does not whitelist the platform
contract and does not retire the shared-token path because Foundry's current A2A connection uses
that credential. Shared-token callers therefore continue to share a session per exact platform
value among themselves; they cannot enter a verified caller's namespace. Rotating the shared
token only changes its holder set. Refusing that credential at the shim is the separate action
that would remove this residual identity-less pool.

Tests are written first. Helper tests pin encoding in both components, distinguish absent from
literal platform values, reject literal-percent aliases, and decode every key back to its tuple
over the hostile corpus in the settled plan. Executor/authentication tests reproduce the
shared-token and verified-caller collisions through metadata and rider text. Before `built`, the
implementer records the six planned mutants going red; the historical Codex session probe stays
unchanged and any AST-slicing `NameError` from the new helpers is reported as a harness break,
not as isolation evidence.

**Consequences.** Every warm shim cache key changes once, so each in-flight shim conversation
starts one fresh Agentforce session after deployment; the cache is Lambda-instance-local and
nothing persists the old keys. Deployment is a full shim bundle rebuild followed by two-JWT and
shared-token-forgery smoke tests recorded in the implementer's notes. WS25 item 17 remains ⏳
until Codex passes the implementation and the operator deploys and records those smokes.

**Status.** DECIDED 2026-11-10. Implementer: Claude Code. Cross-reviewer: Codex. Handoff batch:
`ws25-b4`.

## 2026-11-11 — D120: non-default Agentic Memory tests reproduce the full profile foundation

**Context.** The first `A2ALabMemoryProbe` runtime comparison used an ACTIVE Agentic setup and
registration, but its Agent Configuration had Profile DMO = None, no customer real-time graph,
and automatic extraction disabled. The setup had created an `amp_Individual__dlm`, but not the
Contact Point Email mapping or identity-resolution outputs needed for a Unified Individual.
Failures from that state could not establish a non-default-space product defect.

**Decision.** A non-default Agentic Memory comparison is valid only after it reproduces the
working registration's dependency shape inside that space: source-to-Individual and Contact Point
Email mappings, a successful identity-resolution ruleset, its Unified Individual Profile DMO, a
READY real-time customer graph rooted on that profile, the Profile DMO and graph attached through
a full-configuration PATCH, and automatic extraction enabled. The lab retains the isolated
`A2ALabMemoryProbe` stack with tracked `AMP1` identity-resolution and customer-graph definitions.
The Employee graph remains unset because the working registration does not use one.

**Consequences.** The incomplete run is recorded as test defect AM-TEST-001, not product evidence.
A second test error copied the default DMO's qualifier names even though the custom mapping uses
`KQ_Id1__c`/`KQ_PartyId1__c`; AM-TEST-002 corrects it and withdraws AM-D360-001. The corrected
graph is READY with day-zero artifacts and attached. A paired default/custom run then showed that
facts, preferences, Conversation Retrieval, and Context work in default but fail through the same
request sequence in the custom space, establishing AM-API-012. Future reruns must verify each
dependency's health, not only its attachment, and must not infer persistence from 201/202 responses.

## 2026-11-13 — D121: Agentforce is the third execution provenance on the shared customer-memory registration

**Context.** The Agent Memory exhibit has two generic host-side participants: Claude and OpenAI
are decorated at the lab REST seam and address `A2ALab_Memory_Case` for the same server-resolved
customer owner. The next comparison needs a native Agentforce execution path without creating a
second memory island. The existing deterministic `A2ALabMemoryTurn` Apex action supplies that
path, but its bridge route predates D107 generation rotation, accepts arbitrary registration and
owner values, and cannot yet join the Agent API session to the bridge/memory trace. A D79 review
identified those gaps before implementation (`build-notes/claude/reviews/ws33-b1.md`).

**Decision.** Settle `ws33-b1` with Codex as implementer and Claude Code as cross-reviewer.

1. Add a dedicated Agentforce Service Agent and console experiment. It calls
   `A2ALabMemoryTurn` deterministically from `before_reasoning`, with native Agentforce memory
   disabled, and always addresses the existing `A2ALab_Memory_Case` registration. It reuses the
   established research-assistant Einstein Agent User through the environment-rendered
   `SF_MEMORY_AGENT_RUNAS_USER`; no username or BotDefinition id is committed.
2. The console resolves the allow-listed customer key through `A2ALAB_MEMORY_CUSTOMER_MAP`, using
   the same verified-user boundary as `memory_adapter.owner_of`. It supplies the raw Contact id
   only as an immutable Agent API session variable. Empty agent ids, unsigned callers, machine
   identities, unknown customers, raw owner input, and owner switches fail closed before an Agent
   API message is sent.
3. Agentforce session reuse is bound to `(owner, generation)`. The target-managed experiment
   forwards both `memory_customer` and `memory_generation` even though it has no generic memory
   toggle. A generation mismatch ends the cached Agentforce session and returns
   `stale_memory_generation` before sending the message.
4. Move generation selection into a shared `interop.memory` helper. The bridge uses the same
   derived generation conversation, saved-memory suppression, and post-reset profile quarantine
   as the generic adapter; Start fresh therefore has one semantic boundary across all three
   platforms.
5. `/memory/turn` accepts only `A2ALab_Memory_Case` and only owners present in the deployed
   customer map. It performs no tenant call for a refused pair. Its phases are bounded under the
   Apex callout budget and report measured phase latency and partial failures.
6. Extend `A2ALabMemoryTurn` with optional generation and lab-correlation inputs. Apex carries the
   correlation through the bridge request and trace header; the bridge records it on the hop, and
   the console returns joined Agent API plus memory evidence. The Apex class and tests deploy
   together with at least 75% production coverage.
7. `SF_MEMORY_AGENT_ID`, `SF_MEMORY_AGENT_RUNAS_USER`, and the customer map are explicit console,
   bridge, preflight, and deployment contracts. Because bridge Python and console/config assets
   change, both services require full image rebuilds. The old deployment-map language that treated
   `/memory/turn` as historical is replaced by this live route.

**Consequences.** The three cards compare execution provenance, not three memory stores. Claude
and OpenAI can ingest both sides of a turn; Agentforce can ingest only the user side because D89
found no final-reply Agent Script variable. The console labels that limit and does not infer recall
from a successful write. The DC1 home/companion-org crossover remains parked as a separate future
scenario and contributes no dependency or credential to WS33.

**Status.** DECIDED 2026-11-13. Handoff batch: `ws33-b1`.

## 2026-11-14 — D122: memory reset evidence separates deletion from extraction, and OTEL spans remain payload-first

**Context.** D107 already made Start fresh a verified generation boundary: the console deletes
the currently listed profile-memory IDs, rotates the conversation, and quarantines Profile rows
that Data 360 later re-materializes from retained history. The management panel nevertheless put
those new rows back into one unlabeled list and still promised that Start fresh deleted the whole
listing. A second presentation shortcut labeled the first 360 redacted characters as all memory
supplied to Claude/OpenAI, cutting Maya's Customer360 record at `A2ALab_POS_Order[` even though the
model received the remaining context. The live Agentforce OTel table likewise reduced each span to
five cryptic columns while its useful attributes and raw span were available only by searching the
whole session JSON.

**Decision.** Settle handoff batch `ws34-b1` with Codex as implementer and Claude Code as
cross-reviewer.

1. Start fresh keeps D107's success contract. A verified new marker plus successful delete calls
   remains successful even when extraction produces new rows. The response adds evidence-only
   counts: IDs targeted, original IDs confirmed absent, verification state, and current post-reset
   rows. A failed/incomplete verification returns null counts and “unverified”; it never computes
   from the pre-mutation fallback. A malformed marker is not quarantine: all memory is suppressed
   until a valid marker exists and the UI says so.
2. The manager labels valid-generation rows **Quarantined profile rows**, keeps them selectable for
   governance, and renames the operation **Start fresh generation**. Details on all three customer
   cards explain the Memory Management boundary: DELETE permanently removes listed profile-memory
   IDs, while automatic extraction shares the scope and can create new IDs from retained
   conversation history. This is a refinement of D107's existing contract, not a purge operation.
3. Generic-face responses carry the complete `redact(context)` value for browser evidence in
   addition to the legacy 360-character preview. `context_chars` counts the actual context block
   supplied to the agent, excluding the wrapper and withheld-ID instruction. The agent still sees
   owner/profile-masked context including system-of-record contact fields; the browser copy also
   redacts contact details. Prompt construction bounds graph and general context to 4,000
   characters each and adds at most 20 saved-memory lines; no new independent browser truncation is
   introduced. Full-field tests exclude raw customer and unified-profile IDs.
4. The Session Trace route and harvest share one OTLP span parser. It preserves exact raw spans and
   exposes parent/child IDs, integer-nanosecond duration, status, flattened attributes (including
   bytes/nested values), events and links. Each table row gains an **Explain** chip opening those
   fields plus that exact raw span; the full session `resourceSpans` document remains authoritative.
5. Span descriptions are lab interpretations, never outcome inference. Their allowlist is grounded
   in a sanitized fixture from hosted Customer-memory Agentforce session
   `01a1dd0e-6b78-7b4b-910b-762d81f41ddf`, preserving observed names and `step.type` values while
   replacing customer/action content and identifiers. Unknown pairs explicitly have no registered
   interpretation. A name alone never proves recall, a guardrail verdict, or groundedness.

**Consequences.** This batch changes evidence and explanation, not storage topology or agent
behavior. It does not repeatedly delete against extraction, erase retained conversations, delete
the shared registration, or replace raw OTLP. Faces require a full rebuild for the complete
display-redacted context; the console requires a full rebuild for Python, static, config and plan
changes. Hosted acceptance must exercise deletion/quarantine, a context tail beyond 360 characters,
and Explain on memory, guardrail/evaluation, and unregistered spans.

**Status.** DECIDED 2026-11-14. Handoff batch: `ws34-b1`.

## 2026-12-01 — D123: OpenAI Agents API ↔ Agentforce pair, on the upgraded SDK, harvested into the existing obs tables

**Context.** The lab's OpenAI platform is application-hosted: the `agents-sdk` backend builds an
`Agent` and calls `Runner.run` (D24), on the faces and the `openai-agentcore` runtime (D26). Claude
has both shapes, an SDK backend and Managed Agents. OpenAI's Agents API now provides the managed
counterpart: saved agents, provider-run sessions and turns, function calls surfaced as
`required_actions` for the application to execute, and an OTLP trace export per session. Codex
proposed a two-direction pair plus a harvester
(`build-notes/codex/openai-agents-api-pair-plan.md`). Claude's critique
(`build-notes/claude/reviews/openai-agents-api-pair.md`) returned REQUEST CHANGES on two blockers.
The first was that the locked `openai` 2.46 had no `beta.agents` namespace (F1). That blocker was
removed the same day by the dependency upgrade in `0186703`: `openai-agents` 0.26.2 and `openai`
3.61, which moved `starlette` 0.52 → 1.10. Faces, bridge, console and `openai-agentcore` were
rebuilt and both existing OpenAI experiments re-passed hosted. The insight
`sdk-vs-managed-agent-ownership` (`config/insights.yaml`, `status: hypothesis`) frames the
comparison this pair will test.

**Decision.** Settle handoff batch `openai-agents-api-pair` as **WS35**, with Codex as implementer
and Claude Code as cross-reviewer. The plan stands, amended by these rulings, which follow the
critique's finding numbers:

1. **SDK (F1).** Use the `openai` SDK's `client.beta.agents` namespace at the version in
   `uv.lock`; do not hand-roll REST. The existing `agents-sdk` backend stays on its current code
   path; the upgrade changed only its library version. Any later change to that backend remains
   Codex's under D24.
2. **Storage (F5).** No new tables. Provider spans become `obs_events` rows
   (`event_type = "otel.*"`), using the OTLP parser shared with the Salesforce OTel source (D122
   item 4). Session, turn and call IDs ride in `raw_json`, and the lab join rides
   `obs_sessions.lab_session_id`. A new table needs a named query `obs_events` cannot answer,
   raised at review.
3. **Session lifecycle (F2, F3).**
   - Every `agent.session.input.message` (and session create, if it accepts one) carries an
     `Idempotency-Key` that is persisted before the send.
   - Cancellation is `agent.session.input.cancel`, confirmed by a session readback, never by
     disconnecting.
   - The bridge path retrieves and polls the session rather than streaming.
   - Tool results are capped below the 4 MiB limit, with an explicit truncation marker.
   - Each session mapping records the saved agent's config hash at creation; a session is not
     reused across a hash change.
4. **Target (F4).** A new protocol `openai-agents-api` and its own registry branch. The target is
   exempt from the `modes.hosted` remap, like the `*-agentcore` targets (D55/D68). Its deadline
   comes from target `options.timeout`, sized against the Agentforce action budget (~85–90 s,
   `plan/03-results.md`), not the 45 s client default.
5. **Identity (F6).** A dedicated `OPENAI_AGENTS_API_KEY` in Secrets Manager (D39), separate from
   the shipped pair's `OPENAI_API_KEY`, plus a read-only harvest key. The forward
   `ask_agentforce` call reuses the `a2a_lab_openai` ECA (D37). Update its `used_by` entry in
   `scripts/identity_preflight.py`, and the "who authenticates as what" insight and diagram, in
   the same change.
6. **Reverse twin (F7).** `A2ALab_Research_Assistant_OpenAI_API` is read-only: no Case action and
   no Case-creation routing text. `default_agent_user` uses the `{{env:…}}` placeholder that
   `scripts/publish_agent.py` renders. The org-derived literal in the five existing bundles is a
   separate follow-up item, not part of this batch.
7. **Model (F8).** Pin the managed agent to the SDK pair's model (gpt-5-mini) if the Agents API
   accepts it. If it does not, the Details pane and the insight name the model difference as a
   second variable.
8. **Harvest coverage (F9–F12).**
   - `HarvestResult.status` keeps its four values. Per-signal coverage (history / usage / traces
     → complete, pending, partial, forbidden, unknown) is a new optional field.
   - The source key `openai-agents-api` registers at every entry point listed in F10.
   - The existing "no trace read API" copy is rescoped to the SDK path (F11), including the
     diagram's draw.io twin (D114).
   - A 404 on a known session is recorded as `deleted`, and its stored rows are kept.

**Consequences.**
- Both existing OpenAI experiments and their targets are untouched; the new pair is additive.
- The Claude and Strands AgentCore images and the Heroku LangGraph app build from the same
  `uv.lock`, so they pick up `starlette` 1.x on their next rebuild. Each needs its `matrix.py`
  smoke at that deploy.
- ADK on Agent Engine installs from its own list in `deploy/adk/deploy_adk.py`, so the lock does
  not reach it.
- Prerequisites are probed in batch 1, before any build: project access and the model, the
  trace-export entitlement, how long a pending required action lives, and whether the dashboard
  deep links resolve.
- If cold or warm reverse runs cannot meet the action budget, `agentforce-to-openai-agents-api`
  stays `blocked`; an async design is a separate decision.
- The insight stays `hypothesis` until both directions have measured runs.
- Deploying adds rows to `plan/09-deployment-map.md`. Finishing the build adds WS35 item lines
  to `plan/07-workstreams.md`.

**Status.** DECIDED 2026-12-01. Handoff batch: `openai-agents-api-pair`.

## 2026-12-01 — D124: Case write actions for the WS35 Agentforce twin

**Context.** D123 item 6 scoped the new Agentforce twin to read-only behavior.
The user approved the initial Agent Spec, then clarified that the twin should
also support Case creation and updates for other prompts and scenarios.

**Decision.** Amend D123 item 6 for the WS35 twin: reuse
`A2ALabCreateFollowUpCase` and add a user-mode `A2ALabUpdateCase` action.
Route writes only from an explicit request in the current user turn. Update
requires a specific Case identifier and permits only Subject, Description,
Priority, or Status fields named in that request. Keep the delegated-call guard
and CRM/external attribution from D123. The updated Agent Spec is
`build-notes/codex/openai-agents-api-agent-spec.md`.

**Consequence.** Validate create and update actions, including permission and
ambiguous-target failures, before activating the twin. The Case write path is
available to future scenarios without treating recalled context as write
authorization.

**Status.** DECIDED 2026-12-01. Handoff batch: `openai-agents-api-pair`.

## 2026-12-01 — D125: Compare OpenAI Decisions with Jev on supplier-disruption unit routing

**Context.** WS26 already has a three-question Jev gate and 14 author-labelled
supplier-disruption situations. The new OpenAI Decisions API returns named,
typed predicate probabilities from one request, making the existing gate eval
a direct, bounded comparison. The user requested an example and a Details-pane
explanation.

**Decision.** Add OpenAI Decisions as an evaluation candidate in
`scripts/jev_gate_eval.py`, using the existing per-unit questions, bands,
labels and metrics. Give it a standalone mode so a TypeSafe key is not required.
Record each call as a trace hop. Treat refusals and incomplete or invalid
answers as failed situations, never as zero probability. Explain the request,
thresholds and evaluation-only scope in the Supplier Disruption Details pane.
The live gate radio stays Jev until a measured comparison supports another
decision. See `plan/17-jev-system-one.md`.

**Consequences.** The comparison needs `OPENAI_API_KEY` locally and makes one
Decisions API call per situation, with no specialist fan-out. Its labels measure
agreement with their author, not incident ground truth. No hosted deployment,
task secret, or Dockerfile change is needed for the local evaluation; the new
Details copy requires a full console image rebuild when published.

**Status.** DECIDED 2026-12-01; local implementation under WS26 item 11.

## 2026-12-02 — D126: Keep the delivery record in the console while Jira is inactive

**Context.** The lab's Jira app on `congmingwudi.atlassian.net` was deactivated
after inactivity. The operator wants a useful project record without maintaining
a board until people are collaborating on the project.

**Decision.** The Project page lists workstreams at high level, with explicit
status, last record-update date, and a completion date only when documented.
`plan/07-workstreams.md` remains the source for scope and evidence;
`config/workstream_status.yaml` is the dated status register. Finished roadmap
plans (`horizon: done`) render in the Project page's What's Done section rather
than in What's Next. The console does not require a Jira subscription or show
individual work items. The historical one-way Jira sync remains available if a
team board becomes useful again.

**Consequence.** Update the status register whenever a workstream changes state.
Do not infer completion from Jira story arithmetic or invent missing dates.
Publishing a status change requires a full console image rebuild because the
status file is baked into the image.

**Status.** DECIDED 2026-12-02; WS36.

## 2026-12-02 — D127: Retire Jira from active workstream management

**Context.** The lab's Jira subscription expired after inactivity. The first
console status register (D126) was initialized conservatively, so delivered,
blocked and deferred work all appeared as "In progress." The operator no longer
needs a board until people collaborate on the project.

**Decision.** `plan/07-workstreams.md` holds scope and evidence;
`config/workstream_status.yaml` holds the current high-level status and dates;
the console publishes both. Statuses are **complete** (agreed scope closed),
**delivered** (usable result shipped, named follow-up/exit check remains),
**in-progress** (active build), and **blocked** (external entitlement, decision,
or dependency). A missing completion date stays unrecorded. The Project API
parses plan headings without importing the Jira sync script. Jira sync and its
delivery design remain historical examples, not an active workstream step.

The Claude `architecture-sweep` workflow also checks the status register
against workstream evidence and updates verified stale rows. Its status pass
must not infer completion merely from code presence or from the old Jira story
count. The `workstream-honesty` workflow retains item-level auditing but stops
querying the expired board.

**Consequence.** Workstream status changes ship through a full console image
rebuild. The archived Jira script can be used again only after a deliberate
decision to restore a team board.

**Status.** DECIDED 2026-12-02; WS37.

**Date-audit addendum (2026-12-02).** Historical completion dates in the
status register use dated workstream items and git delivery commits. WS7 is
**superseded**, not complete: its remaining scope transferred to WS13 on
2026-07-28. A superseded workstream has no completion date; its successor
records the delivered outcome. The architecture sweep's allowed status set
includes `superseded` for this case.

## 2026-12-02 — D128: Evidence depth and independent verification for Codex honesty sweeps

**Context.** The 2026-12-02 Codex honesty sweeps found useful discrepancies,
but their counts included path-only screens as audits, the architecture
inventory counted headings and wrapped lines as claims, and reported issues
were upheld only by the same agent that proposed them. Partial and superseded
logs could be mistaken for complete current runs. Claude's independent
comparison also found architecture omissions that a line screen could not see
(`build-notes/claude/reviews/architecture-sweep-comparison-2026-12-02.md`).
The plan critique is `build-notes/codex/reviews/honesty-sweeps-b1.md`.

**Decision.** WS38 / `honesty-sweeps-b1` makes each new Codex run identify
the claims it inventoried, the depth of each check, the primary evidence it
attempted, and whether the run is complete or superseded. A path/reference
existence check is screening; it cannot support a full audit claim. An
unverifiable result follows a documented primary-evidence attempt and is an
outcome, not a count bucket alongside audited claims. `complete` requires
every inventoried claim to receive that attempt and all proposed findings to
have an independent verdict. A different agent must uphold a finding before
it enters a confirmed list. Uncertain or unavailable refutation remains
`unverified` in `pending_refutation`; it never becomes a confirmed correction.
The logger enforces record structure, stable IDs, count coverage and declared
verdict evidence. It does not pretend that a string alone proves independence.

The architecture mode also checks component coverage against the deployment
table and target registry to find missing boxes or edges. Cross-mode
workstream results are advisory only when complete and from the same source
revision; item drift does not automatically change a high-level register row.
The historical `jira_sync.parse_plan()` state parser is narrowed so a later
mention of an already-performed operator action does not override a leading
done marker, while a genuinely pending action remains open. Tests cover both.
Numerical corrections state their counting method and dated source revision.

**Scope boundary.** The 2026-12-02 architecture prose corrections were
separately authorized after the read-only sweep. No new remediation mode is
needed for this batch, and old same-agent logs remain legacy records rather
than being retroactively marked independently verified. The source-claim
corrections are already in `e7e34b8` and `945386a`; WS38 changes the Codex
sweep contract and local logger/parser only. Claude workflows are out of
scope. The settled implementation plan is
`build-notes/claude/honesty-sweeps-b1-plan.md`.

**Consequence.** A broad run may report fewer audited claims or remain partial
until evidence and independent refutation are available. That is preferable
to a complete-looking log whose count is only a source screen. No hosted
deployment or org write is required for the skill and logger work.

**Status.** DECIDED 2026-12-02; WS38; handoff batch `honesty-sweeps-b1`,
implementer Codex, cross-reviewer Claude.

## 2026-12-02 — D129: A 3D world of the estate, with narrated tours, for live demos

**Context.** Visitors to the lab follow a call path faster when they can watch it
cross the estate than when they read a level of `plan/09-deployment-map.md`. The
operator's sibling project already had a three.js "systems in 3D" view in its
console's Architecture section. WS39 ports that engine here and writes this estate
for it: Salesforce, the four clouds, Heroku and the vendor-hosted agents. Narrated
tours walk the experiments' call paths, and a Regions view puts each component on a
world map.

**Decision.**

- **Port the engine; hand-write the facts.** The engine (`app.js`,
  `template.html`) comes from the sibling project. All facts live in one hand-written
  file, `src/console/static/estate3d/estate.js`. We do not generate it from
  `plan/09`, because the tours are narration, not data. Instead, its mechanical
  claims are pinned by `tests/unit/test_estate3d.py`:
  - every target, scenario and component id must resolve against
    `config/targets.yaml`, `config/scenarios.yaml` and plan/09;
  - every tour hop must be a drawn link;
  - no blocked-beta target and nothing MuleSoft may be drawn live;
  - audience strings carry no ADR, workstream or repo internals and no account-shaped
    ids.

  The judgement claims are checked by a new `3D` phase in the architecture-sweep
  workflow (`skills/honesty-sweeps/references/architecture.md` §3D world):
  - each region against plan/09;
  - each tour caption against `plan/03-results.md`;
  - each status against `config/workstream_status.yaml`;
  - a render of every view and tour step.
- **The tours follow the evidence contract of D116** (`plan/20-console-presentation-mode.md`).
  - Every step carries a chip: Verified, Unverified, Waiting for fix, Known limit or
    Next build.
  - Every step carries a never-rendered `evidence` field naming its source.
  - Each tour ends on a "try it live" card that hands off to the real experiment
    (`openExperiment`) or architecture level (`archNav`).
  - The 3D world never shows a live result of its own.
- **Seven tours:**
  - Agentforce reaches out (Path A);
  - Claude consults Agentforce (Path B);
  - the supplier-disruption fan-out;
  - Fire now, collect later;
  - customer memory across agents;
  - the OpenAI Agents API managed pair (D123/D124);
  - Zero Copy across the Atlantic (hands off to level L5.8).
- **Self-contained page at a public route.** `/views/estate-3d` inlines three.js
  r170 and the world-atlas land data. Both are vendored, and their SHA-256 hashes are
  recorded in the estate3d README. The page needs no CDN. The route is exempt from
  console auth because an `<iframe src>` cannot send the bearer header. The page
  contains only repo content that the Architecture section already publishes: no
  traces, no env values.
- **Console entry** is the "3D world · tours & regions" row at the top of the
  Architecture list, with `World | Regions | Details` tabs (D57). Switching World ↔
  Regions moves the camera inside the existing iframe. The render key includes the
  sub-view, so SSE-driven re-renders never reload the iframe mid-tour.

**Builder's calls** (made unattended at the operator's request and recorded here so
they can be revisited):

- `account-brief-async` is a scheduled pattern, so its tour is named "Fire now,
  collect later". The tour closes on the measured LangGraph bridge submit+poll run
  (45.1 s, zero H12).
- The bridge is drawn behind the ALB, not a tunnel.
- Zero Copy is Verified at 7.4 s / 2,999 rows. The Tableau dashboard step is marked
  Next build.
- Heroku is drawn in the US runtime region. It was first marked "Unverified: region
  not confirmed"; the operator confirmed `Region: us` (AWS us-east-1) on 2026-12-03
  and the flag was dropped. The vendor-hosted agents (Anthropic, OpenAI) sit offshore on the map
  with "region not published" rather than a guessed region.
- The native A2A pilot (WS29) and MuleSoft Agent Fabric (WS10) are drawn on hold
  (dashed, dimmed).
- The sibling project's "lineage" toggle is hidden, and its AWS account label was
  removed. Per CLAUDE.md, nothing here names a cloud account, and a test enforces it.
- `shoot.js`, the headless render check, needs playwright-core and a Chromium
  headless shell. It runs in the sweep, not in CI.

**Consequence.** A new deployment or a changed status now has one more surface to
update: `estate.js`. The unit test catches the id-level drift at commit time, and
the sweep catches the narrative drift. The page ships in the console image
(`COPY src ./src`), so changes publish with a full console rebuild.

**Status.** DECIDED 2026-12-02; WS39; deployed with the console the same night.

## 2026-12-03 — D130: Every call-path step declares whether the lab traces it

**Context.** The console decided "platform-interior · untraced" by *inference*:
a planned flow step with no recorded hop of exactly the same source → target
became a dashed ghost. Every naming drift therefore read as "this runs inside
the remote platform", silently. A sweep of all 26 experiments against the
hosted trace store (2026-12-03) found legs the lab DOES record shown as
untraced: hosted-mode twins (`claude-rest-hosted` vs the flow's `claude-rest`,
same for openai-rest and langgraph-a2a), the memory read (recorded
`memory-adapter → agentic-memory`, declared `claude-researcher →
data-360-agentic-memory`), the Agentforce entries of the customer-memory and
reverse Agents API experiments, and the bridge's onward leg in the Strands
bridge route. Two were real trace errors: the bridge recorded every
token-bearing caller as `agentforce-apex`, so Strands' bridge call and the
console's via-bridge cells drew a Salesforce hop that never happened, and
the console → OpenAI Agents API leg (D123) had no wire capture at all.

**Decision.**
- Every flow step in `config/scenarios.yaml` and every cell flow in
  `src/console/app.py` carries `traced: true|false`. An untraced step carries
  `why_untraced`, shown in the tag's tooltip. The Details step list tags from
  the declaration, never from `protocol: internal`.
- In the call path, a missing step declared **traced** renders as "expected
  hop · not recorded" (red), not "untraced". A dropped leg, a sink that does
  not persist, or name drift now shows as the bug it is.
- Hop matching strips a `-hosted` suffix (D26 twin names) alongside the
  existing caller aliases.
- The bridge records the caller named in `X-A2ALab-Caller` (the console sends
  `remote-caller`, Strands sends `strands`). A token-bearing call without it is
  still the Apex action, which sends nothing.
- The OpenAI Agents API client records its HTTP exchanges with httpx event
  hooks: session create, required-action submits, item reads, and polls folded
  into a count. It also records the lab-executed `ask_agentforce` function call.
- `tests/unit/test_flow_trace_declarations.py` fails when a step lacks
  `traced`, an untraced step lacks a reason, or a traced step names a
  participant that no `Hop`/client in `src/` records.

**Agent Engine hops now persist (closed the same day).** The sweep found that
the ADK on Agent Engine recorded its outbound hops (the Agentforce consult,
the Foundry leg, the orchestrator's three fan-out legs) to the container's
`/tmp` only, so they were first declared `traced: false`. The fix came in
four parts, all live on 2026-12-03:

- The federated role `a2alab-adk-fanout` (D40) gained a `write-trace-store`
  inline policy: the Data API on the one cluster, and read of the writer
  secret only. This is the bridge task role's grant, written by
  `deploy/adk/provision_aws_federation.py`.
- `PgClient` builds its `rds-data` client through
  `interop.cloud_auth.aws_session()` when a federated role is configured. The
  container has no other AWS credential chain.
- `deploy_adk.py` ships the four `observability` modules the sink imports.
  It sets `A2ALAB_TRACE_SINK=jsonl,postgres` with the writer secret.
- The names now match what is recorded. Async fan-out legs used to land as
  `client → <leg>`, because the A2A client records submit/poll under its own
  default name. The runner now names the client after the orchestrator. The
  ADK→Foundry client records as `adk-researcher`.

A researcher run (`agentforce-client → agentforce`, three hops) and an
orchestrator run (all three legs, AgentCore through the federation) were
confirmed in Aurora, and those steps are now `traced: true`.

## 2026-12-05 — D131: ChatGPT web reads the obs store over OAuth, on a separate read-only route

**Context.** The obs MCP server (D23) is authed by one static bearer, shared by the
hosted analyst and the desktop client. ChatGPT web connectors cannot hold a static
bearer: they need an OAuth 2.1 authorization-code flow. ChatGPT publishes its client
as a client-ID metadata document (`https://chatgpt.com/oauth/client.json`), with a
fixed callback (`/connector_platform_oauth_redirect`), and it authenticates at the
token endpoint with a signed `private_key_jwt` client assertion (keys at its JWKS).

**Decision.** The hosted console acts as a small authorization server
(`/.well-known/oauth-authorization-server`, `/oauth/obs/authorize`, `/oauth/obs/token`
in `src/console/obs_oauth.py`). It signs in the lab user with the existing persona
login (D36), requires S256 PKCE, pins the ChatGPT client id, redirect and JWKS, checks
the RS256 assertion (audience, expiry and one-use `jti`), and mints 10-minute HS256
`obs:read` tokens bound to the resource. It also issues rotating, one-use refresh
tokens. The obs Lambda serves a separate `/web/mcp` route that accepts only those
tokens, advertises RFC 9728 protected-resource metadata, and exposes only
`query_obs_store` (with no `save_brief` and no trace-hop writes). The signing key
`A2ALAB_OBS_OAUTH_SECRET` is new and is never the legacy bearer. It rides the
console runtime secret and the Lambda env. The legacy bearer route at `/` is unchanged.

**Consequences.** Codes and refresh tokens live in the single console task's memory,
so a console redeploy makes ChatGPT re-authorize. That is acceptable for a lab at
desired-count 1, but it must become a store before the console scales out. Any lab
persona that can sign in can grant read access.

**Amendment (same day): the web route has its own Postgres role.** The first live
ChatGPT run counted 11 objects in `lab`, not the five the tool documents. The cause
was `lab_reader`, which reads every lab table (and, through its default privileges,
every future one), so a third-party client could also read `usage_events`, `lab_state`,
`fanout_tasks`, `infra_metrics` and the two Zero Copy views. `/web/mcp` now runs its
SQL as `lab_web_reader`. That role has `SELECT` on exactly `trace_events`,
`obs_sessions`, `obs_events`, `obs_harvest` and `obs_briefs`. It is read-only by
default, has a 15s statement timeout, a connection limit of 5, and no default
privileges, so a new table stays hidden until someone adds it on purpose. Its grants
are `observability.pg.WEB_READER_GRANTS` (revoke-all, then the allow-list, so a re-run
converges). `scripts/setup_obs_web_reader.py` creates the role and the secret
`a2alab/obs/web-reader`, and `scripts/pg_migrate.py` re-applies the grants. The
Lambda has no fallback: if `A2ALAB_OBS_WEB_PG_SECRET_ARN` is unset, `/web/mcp` returns
503 rather than quietly reading as `lab_reader`. The grant set is now the data boundary;
the SELECT/WITH prefix check only fails fast. Verified live: `current_user` is
`lab_web_reader`, the five tables answer, the other six objects return `permission
denied`, and `information_schema` shows five tables. The analyst's bearer route still
reads as `lab_reader`.

*Boundary test (same day).* As `lab_web_reader`, `set transaction read write` succeeds,
and Postgres cannot stop it, but a following `delete from lab.obs_briefs where false` fails
with `permission denied` (42501). So the grants stop writes even with read-only off. The
role holds no write, CREATE, SECURITY DEFINER or role-membership path. A ChatGPT audit
scored the settable GUC as a FAIL, which is the setting doing what Postgres allows, not a
write path. Client configuration for both routes is in plan/04-runbooks.md §8.

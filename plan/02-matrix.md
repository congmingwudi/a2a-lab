# Protocol matrix

Statuses are honest: `native` (platform speaks the protocol itself),
`via-bridge` (Agentforce REST callout → bridge → protocol), `via-shim`
(protocol → shim → Agent API), `blocked-beta` (native path exists but gated).
`scripts/matrix.py` runs every runnable cell and appends results to
plan/03-results.md.

## Path A — Agentforce → Claude

| Cell | Status | How |
|---|---|---|
| REST | **via-bridge** | Apex `A2ALabInvokeRemoteAgent` → bridge → `claude-rest` |
| MCP | **via-bridge** | same Apex action; bridge target switched to `claude-mcp` — no SF redeploy |
| A2A | **via-bridge** | bridge target `claude-a2a` |
| MCP (native SF MCP-client action) | **blocked-beta** | Salesforce native MCP actions are gated beta; ask the AE — a prod org may qualify. If access lands, add a `native-mcp` cell |
| A2A (native) | **blocked** | no native A2A client in Agentforce |

## Path B — Claude → Agentforce

| Cell | Status | How |
|---|---|---|
| Agent API (REST) | **native** | `ask_agentforce` tool → `AgentforceClient` → Agent API directly |
| MCP | **via-shim** | lab harness MCP client → `agentforce-mcp` shim (:8021) → Agent API (no Claude component speaks MCP to the shim — the Claude agent's own consult uses the Agent API or A2A channels) |
| A2A | **via-shim** | Claude as A2A client → `agentforce-a2a` shim (:8023) → Agent API |
| A2A (Agentforce pilot inbound) | **native** (pilot, D106) | lab harness A2A client → `agentforce-a2a-native` → `api.salesforce.com/einstein/ai-agent/a2a/<bot_id>`, no shim. First measured 2026-11-03 from the lab harness. The Claude agent's `ask_agentforce_a2a_native` tool is wired under both backends (D109, the console's `a2a-native` channel). Measured end to end on 2026-11-03 from all five toggle scenarios on the hosted runtimes (Claude managed and AgentCore, ChatGPT, Strands, ADK; plan/03-results.md, WS29 item 17). The four runs whose envelope was captured each returned a 1.0 `Task` already `COMPLETED`; the ADK run's envelope was not recorded (Agent Engine keeps its hops in-container). The Task-polling fallback is still unexercised |

Claude backend note: every Claude Path B cell runs under either
`CLAUDE_BACKEND=managed` (CMA custom tools, executed host-side) or `sdk`
(in-process SDK MCP tools), so record which backend produced each result row.
The **Agent API (REST)** cell is `ask_agentforce` under both. The **A2A** cell
(`ask_agentforce_a2a` → `af_channel.ask_via_shim`) was `sdk`-only until D109
(2026-11-03). D109 added it to the managed backend as a host-side custom tool
(`managed_backend.py`, provisioned by `setup_managed_agent.py`) alongside
`ask_agentforce_a2a_native`, so all three Agentforce channels now exist under the
default managed backend. Salesforce credentials still never enter the managed
sandbox (D28).

## Local loopback cells (protocol plumbing proof, no external platforms)

| Cell | Status |
|---|---|
| RestClient → claude-rest | native |
| McpClient → claude-mcp | native |
| A2AClient → claude-a2a | native |

## Path C — Agentforce ↔ OpenAI (M9)

Same table shape as Paths A/B with `openai-*` targets; OpenAI has no A2A —
our wrapper serves it (still recorded `native` for the *serving* since we
host the agent, with a note that the platform itself lacks A2A).

| Cell | Status | How |
|---|---|---|
| OpenAI Agents API → Agentforce (Agent API) | **native** | Saved OpenAI agent requests the lab-hosted `ask_agentforce` function; the lab calls the Agentforce Agent API with the dedicated twin. Hosted forward run measured 23.9 s (WS35, 2026-12-01) |
| Agentforce → OpenAI Agents API | **via-bridge** | Agentforce Apex action → bridge → native `openai-agents-api` client and saved managed session. Hosted reverse run measured 46.8 s (WS35, 2026-12-01) |

## Cross-cloud — Google ADK ↔ Microsoft Foundry (WS3 capstone)

The lab's only cell with **no Agentforce in it**, and its only native×native
cross-hyperscaler pair: GCP-hosted Gemini (Vertex AI Agent Engine) calling
Azure-hosted gpt-5-mini (Foundry Agent Service) over both platforms' own A2A
endpoints — no bridge, no shim, no lab component in the cross-cloud leg.

| Cell | Status | How |
|---|---|---|
| ADK → Foundry (A2A) | **native × native** | Agent Engine A2A in; the GCP container's `ask_foundry_agent` tool calls Foundry's incoming A2A. Measured 16.9s end to end (2026-07-23, plan/03-results.md) |
| Foundry → ADK (A2A) | **blocked-auth** | Foundry connections cannot mint Google IAM tokens. Not a protocol failure — an identity one, and recorded as such |

Scenario: `google-adk-to-foundry` (`config/scenarios.yaml`, group `cross-cloud`).

**Why this section had to be added separately (2026-07-25):** Paths A, B and C
are each shaped as "X ↔ Agentforce", so a cell involving neither end had no
place in the matrix and was absent from it for two days while being live in the
console, recorded in results, and drawn in the README diagram. The matrix's
structure had quietly encoded the assumption that Agentforce is always one end
of the call — worth noting before adding more cross-platform cells, since the
same gap will reappear for any many-to-many topology.

## Considered and declined (cells we chose not to run, and why)

A lab that records which experiments it declined is more honest than one that
runs everything — and the reasoning is itself a finding about how to test
interop.

- **Claude (AgentCore) ↔ OpenAI (AgentCore), both directions — declined
  2026-07-25.** Same SDK-shaped adapter, same AWS account, same runtime
  (Bedrock AgentCore), same inbound auth (SigV4), same transport
  (`agentcore-http`). The only variable left is the model vendor, which is not
  a protocol-interop variable at all. The loopback suite already proves the
  three client×server pairings deterministically, and the cross-vendor
  comparison worth having was already measured without an A2A cell between
  them: identical runtimes, ~31s vs ~56s cold start, warm p50 ~10.3s vs ~8.4s
  (the `sdk-footprint` insight). **The general rule:** a same-runtime,
  same-cloud, same-auth pair tests the runtime, not the interop. Cells earn
  their place by isolating a variable no existing cell isolates.
- **Claude (AgentCore) ↔ Google ADK — NOT declined, scheduled (WS8).** Kept
  because it isolates a variable no shipped cell isolates — but **the reason
  narrowed on 2026-07-26, and the original one is now stale.** It was justified
  as crossing an AWS ↔ GCP boundary "that no current cell crosses" and as
  turning the one-directional GCP→Azure capstone into a three-cloud pattern.
  Both have since been done and measured: the ADK fan-out orchestrator reaches
  Google, Azure **and** AWS from one GCP container with no long-lived
  credential in it — GCP→AgentCore over SigV4 via Google-OIDC→STS federation,
  3/3 legs, 16.8s wall (D40/D41; plan/03-results.md, trace `802a9a3b`).
  The **AWS→GCP direction is also measured** as of 2026-07-26 (D41): the
  fan-out MCP Lambda holds no Google key, federates its ambient IAM role into a
  GCP service account, and calls `adk-logistics-a2a` on Agent Engine — 3/3 legs
  in two recorded runs (traces `ede9e3bc` 50.5s, `161d7a46` 42.6s), plus a
  1.2s leg through the hosted bridge. This paragraph said that direction was
  unmeasured until 2026-07-28; it was written before D41 landed and then not
  revisited, which is the failure mode this ledger exists to catch.
  What remains genuinely unmeasured is narrower still, and still worth a cell:
  an **AgentCore runtime** (rather than a Lambda) as the AWS caller, and a
  **direct vendor-to-vendor A2A pairing** between the two agent runtimes rather
  than an orchestrator calling hosted legs.

## Findings ledger (grow as measured)

- MCP has no protocol-level session semantics — session_id rides as a tool
  argument; A2A's `contextId` is first-class. (design-time finding)
- Managed Agents first-turn latency includes per-session container
  provisioning — **measured 2026-07-25**: provisioning costs ~2s (cold 5.2s
  p50 vs warm 3.2s), and cold managed still beats the warm self-hosted sdk
  backend (11.7s p50) by more than half. The agentic turn loop dominates,
  not the hosting; managed's p50→p95 is flat while both sdk columns fan out.
- Real Agentforce action timeout: **measured 2026-07-25 at ~85–90s**, not the
  ~60s previously reported (84.7s used, 89.7s abandoned). Failure is silent:
  the Agent API returns 200, the twin still writes its external-research
  heading, and the body reads "External research is temporarily unavailable"
  — every abandoned turn cost the full ~100s wall regardless. A caller
  checking status codes, or grepping for the heading, scores these as
  successes.
- Sync vs async delegation (D15/D16, measured): the sync collaboration turn
  (Agent API + Apex CRM + bridge + Claude) lands in 27–36s — viable but the
  timeout chain caps research depth; async managed sessions run 69–127s
  unbounded and deliver into CRM records instead of a waiting response.
  CLAUDE_ANSWER_TIMEOUT_S=40 was too tight once Claude's turn contained an
  Agent API round trip (raised to 100; upstream chain still governs sync).
- Salesforce Metadata API gotchas (D15/D16): new custom fields deploy with
  NO field-level security for any profile (grant via permission set, assign
  to the API run-as user); NamedCredential metadata has no calloutOptions
  wrapper and HttpHeader params need sequenceNumber (D15).
- Anthropic Managed Agents gotcha (D17): a scheduled deployment's AGENT
  binding is immutable — archive + recreate to change which agent/account it
  runs (D17, 2026-07-12). The SCHEDULE is not: the cost sentinel's cron was
  changed in place via `deployments.update`, and pause/unpause mutate a live
  deployment too, all preserving the deployment id, vault and run history (D44
  addendum, 2026-07-30). Earlier notes here said "immutable — recreate to
  change cron"; that was the agent-binding constraint overgeneralized.
- Observability harvest (M11, first live run 2026-07-17): CMA delivered 50
  sessions / 1043 events (thinking, tool_use, per-request token usage —
  2.09M tokens aggregated locally; no platform-side aggregation API).
  Salesforce STDM started half-provisioned — a state worth naming: the
  `ssot__AiAgentSession__dlm` DMO *entity* exists (invalid columns get clean
  parse errors) but any valid query dies with UNKNOWN_EXCEPTION — DMO shells
  ship with Data Cloud licensing, the query runtime only materializes once
  Session Tracing/audit collection is enabled in Setup (enabled during the
  same run: queries went live in ~10 min and the first pull delivered 3
  sessions / 9 interaction events). At this historical run, OpenAI's Agents
  SDK traces had no read API. D123 adds a separate Agents API session/OTLP
  source, and its export is now verified: the 2026-12-01 hosted harvest collected
  10 sessions, 140 events and 44 OTLP spans with zero source errors
  (plan/03-results.md, WS35). The coverage panel renders each platform's live
  harvest state.
- Anti-pattern remediation pass (D37, 2026-07-24): all eight self-audited
  debts shipped (F1 hosted credentials → Secrets Manager, F2 trace
  credential scrub, F3 scope diet, F4 versioned MCP ask contract, F5 Agent
  Engine path → Custom Metadata, F6 per-caller ECAs, F7 versioned rider
  grammar, F8 Apex batch guard). No matrix cell changed status — every fix
  was internal to a seam the matrix already claimed, which is itself the
  finding: the honest-status discipline held under an audit it did not
  anticipate.
- Hosted observability is not the local harvest with a bigger disk
  (measured 2026-07-25): the Aurora store looked healthy while holding zero
  ADK and zero Foundry rows, because the harvest Lambda registered neither
  source and bundled neither client library — and Foundry in particular
  *passed locally for the wrong reason*, since `DefaultAzureCredential`
  resolves to the developer's Azure CLI login on a laptop and to a service
  principal in Lambda (which lacked `Log Analytics Reader`). The same pass
  found 823 "orphaned" Salesforce events that were a data-model error, not
  stale data: `SELECT FIELDS(ALL)` caps at 200 rows, and step rows reach
  their session only through an interaction — while STDM writes the literal
  string `"NOT_SET"` for unset foreign keys, so a heuristic column match
  filed every step under a session id that does not exist. Repaired to zero
  orphans without deleting a row. Two general findings: a credential chain
  that can fall back to a human tests nothing about production, and
  "orphaned records" is a hypothesis about a schema, not a verdict on data.
- Scope diet, the real shape of it (F3/F6, measured 2026-07-24): the
  shared External Client App held `Api, RefreshToken, Chatbot,
  SFApiPlatform` because that was the UNION of four callers' needs, so
  auditing the scope list was never the fix. `RefreshToken` was simply
  dead (client-credentials and JWT-bearer flows issue none; no lab code
  reads one) and dropped. `Api` is load-bearing for exactly ONE caller —
  the M11 harvest's Data Cloud DMO reads through `/services/data/vXX/query`
  — and is kept deliberately: least privilege is not worth the org's only
  window into its own agent logs. Splitting the callers into per-app
  identities (F6) is what actually shrank the grants: the three agent
  callers reach only the Agent API and now carry `Chatbot, SFApiPlatform`
  with no `Api` at all. Least privilege was an identity-modelling problem
  wearing a scope-configuration costume.
- **Speaking A2A and implementing its async half are different claims**
  (measured 2026-07-27, WS11/D47, `scripts/a2a_async_probe.py`). Every
  `protocol: a2a` row in this matrix means the endpoint accepts
  `message/send`. It says nothing about whether the endpoint honours
  `configuration.return_immediately` and serves `tasks/get` — and the
  agent card does not say either, because the spec's "MAY continue
  asynchronously" lets a blocking implementation be fully conformant.
  Measured: the hosted Agentforce shim, both Foundry agents, **and Vertex
  AI Agent Engine** implement it. Agent Engine *appeared* submit-only at
  first — its `GET /tasks/{id}` came back *"A2A version '0.3' is not
  supported by this handler. Expected '1.0'."* — but that was OUR bug: the
  managed handler pins protocol 1.0 and reads a missing `A2A-Version`
  header as 0.3, and the a2a-sdk never sends the header. Pinning
  `options.protocol_version: "1.0"` on the ADK targets (a per-request
  `A2A-Version: 1.0`, scoped so the 0.3 Agentforce shim is untouched) makes
  fire-then-poll work end-to-end there, verified live 2026-08-11 (WS11 item
  12). The matrix deliberately does NOT grow an "async" column yet: one
  probe per endpoint is thin evidence for a standing claim.
  plan/03-results.md carries the numbers.
- **The honest-status vocabulary extends past protocol support — to
  provenance and observability claims** (WS20, convention adopted
  2026-08-10). The `native / via-bridge / via-shim / blocked-beta` ladder
  above answers "how does this platform speak the protocol"; the same
  discipline answers "how is this claim backed". An insight's evidence tier
  is the provenance analogue: `measured` = a live artifact re-produces the
  number, `observed` = the artifact existed but no longer reproduces (endpoint
  moved, credential rotated, trace pruned), `hypothesis` = no artifact
  resolves — the artifact-derived ladder now defined in `config/insights.yaml`
  and enforced by the actor-critic reviewer (`insights-audit`), which demotes
  any tier its artifact no longer backs. Observability harvest state reads the
  same way: a platform's logs are `native` (its own read API, e.g. Agentforce
  Session Tracing), `via-shim` (captured at a seam the lab inserted, e.g. the
  A2A wiretap), or `blocked` (write-only, no read path — OpenAI's Agents SDK trace
  dashboard; the managed Agents API has a separate export in D123). This is a **vocabulary, not a standard**: it is smaller and more
  defensible than a "provenance schema" precisely because it is borrowed
  phrasing applied consistently, not a spec the lab claims others should
  implement. The move is the same trust-under-pressure one the cost sentinel
  already makes — name what backs a claim, and refuse the claim the backing
  cannot support (WS12/D44).
- **A PaaS front-door timeout is a protocol problem, and A2A already has the
  answer** (WS4/D78, measured 2026-08-19). Heroku's router kills any request held
  past 30s (H12); a LangGraph answer runs 26–40s, so *synchronous* delegation
  dies at the front door — nothing to do with the framework or the lab code.
  Both WS4 directions became robust by switching transport, not host: A2A
  fire-then-poll (submit + `tasks/get`) keeps every request sub-second. The
  reverse cell (`agentforce-to-langgraph`) surfaced the reusable rule from D76 —
  **the poll loop runs wherever the caller can afford to wait.** Forward, that is
  the browser; reverse, the Apex callout holds ONE synchronous call and cannot
  poll, so the BRIDGE polls on its behalf (a long-lived Fargate service can, a
  frozen Lambda could not). Honest status unchanged: `via-bridge` on the
  Salesforce leg (Agentforce outbound is REST-only), `native` on the Heroku leg —
  the transport got more robust, the platform's protocol standing did not change.
- **An accepted Agentic Memory write is not evidence of recall availability**
  (WS27/D102, measured 2026-11-02). The hosted supplier-disruption Seed run
  received 201/202 for conversation, session, participant, entry and close
  calls, but GetContext stayed empty for 7–10 minutes and later raw
  conversation reads returned 404. The lab therefore reports Seed as accepted
  and Recall as unavailable; provenance remains undetermined until a non-empty
  cross-agent read exists. A successful mutation response proves the API
  boundary accepted the event, not that downstream conversation persistence or
  context materialization can serve it.
- **Agentforce's native A2A inbound is a real 1.0 server, and some guide details
  don't hold on the wire** (WS29/D106, measured 2026-11-03).
  - **Short turns answer synchronously.** They come back as a 1.0 `Message`
    (`ROLE_AGENT`, no `kind`) in 3–7 s, so the WS11 Task fallback was never
    exercised.
  - **The extended card (`/v1/card`) says `1.0` on both bindings** (JSONRPC and
    HTTP+JSON), not the `0.3.0` the guide warned of.
  - **The gateway accepted a token without the custom scope.** The token's `scp`
    was `sfap_api api`, with no `a2a_api_pilot`.
  - **The public `/.well-known/agent-card.json` 401s** with or without a bearer.
    An unauthenticated caller cannot discover the agent.
  - **The first turn of each context starts with the agent's welcome greeting**
    as an extra text part. It is flagged
    `urn:salesforce:agentforce:a2a:welcome-part`, so a client can drop it
    without matching on text; the lab client now does. Sending the `contextId`
    back continues the same session, with no second greeting.
  - **Native vs the AWS shim (D28):** median 6.0 s vs 4.3 s, n=3 each,
    interleaved. Roughly 0.5–0.7 s of the gap is the harness minting a fresh
    OAuth token per client (measured separately). The rest is not attributed;
    n=3 can't separate gateway overhead from turn variance. The shim's honest
    status stays `via-shim` for callers that cannot get an OrgJWT, such as
    Foundry's A2A tool and any caller without a Salesforce ECA.
- **Agent Configuration data-graph requirements (Data 360 Agentic Memory & Context)**
  (WS27/WS32, D115/D117/D118; compiled 2026-11-18). These are the rules for the graphs attached
  under *Additional Context Data Sources* in Data 360 → Agent Configuration → Edit Agent. The
  table is written to carry over to another org or project: nothing in it depends on this lab's
  names. "Measured" rows come from registration and GetContext arms (`plan/03-results.md`,
  2026-11-05 to 11-10). "Stated" rows come from Salesforce's Edit Agent FAQ copy and its Help
  support agent (an AI answer, 2026-11-18, not documentation).

  | # | Requirement | Rule | Evidence |
  | --- | --- | --- | --- |
  | 1 | Graph type | **Real-time data graphs only.** Standard (scheduled-refresh) graphs are not listed in the slot dropdowns. | Stated (FAQ: "Real-Time Data Graphs you attach per agent"; support agent). Consistent with every served graph being `REALTIME`; a standard graph was never tried. |
  | 2 | Real-time processing toggle | **Not required.** The *type* must be real-time; `isRealTimeToggleEnabled` can be off. | Measured: platform-made `AgenticIndividual` / `AgenticUnifiedIndividual` have it off and are served (D115 arms E/F). |
  | 3 | Number of graphs | **At most two:** one External User (customer) graph and one Employee graph. "External User" means the customer (`owner_type=individual`), not an Experience Cloud user. | Measured + stated. Both slots are stored as one `contextDataSources.dataGraphs` list (max 2), so the runtime cannot tell which slot a graph came from. |
  | 4 | Allowed roots | **User** (Employee slot), **Individual** (`ssot__Individual__dlm`), or a **Unified Individual** DMO. | Measured: registration error `INVALID_API_INPUT` "The data graph must be rooted on User, Individual, or a Unified DMO declared in profileDmos (UnifiedIndividual__dlm)"; Individual root served (arm E). Stated by the support agent. |
  | 5 | Unified root needs a matching Profile DMO | A Unified Individual root must be **the same DMO declared as the configuration's Profile DMO** (e.g. the ruleset-specific `Unified…Individual<ruleset>__dlm`). With none declared, it defaults to `UnifiedIndividual__dlm` and other unified roots are refused. | Measured (D115 arm D). Not mentioned in the UI or by the support agent. This is the one rule that blocks a save. |
  | 6 | Owner id must resolve to the graph's root | GetContext looks the graph up by `owner_id` with id resolution on. The id the caller sends must resolve to a profile the graph holds, or the `Profile` entry comes back empty. The graph arrives as TOON in `userContext` `sourceType: Profile`, not in `ontology`. | Measured: CRM Contact id as owner + Unified-rooted graph returns the full CRM record (D117); the same graph read with the memory pipeline's own Individual id returned nothing (D115). |
  | 7 | Individual vs Unified root in practice | Both are valid but serve different records. The platform's Individual-rooted graph returned the **memory pipeline's own Individual** (sessions, conversations), not the CRM customer. Individual-id lookups read the Lakehouse (batch); the identity-link `SourceRecordId__c` key reads the real-time layer. | Measured: POS order visible via an Individual-rooted graph only after a batch refresh (934 s); via a Unified-rooted graph read by Contact id, in GetContext 1.8–2.0 s after ingest (D118). **Untested:** an Individual-rooted graph over CRM Contact data, read with a Contact-id owner. |

  Practical recipe that works: identity resolution published → its Unified Individual declared
  as the Profile DMO → a READY real-time graph rooted on that Unified Individual (unified → link →
  Individual → contact points, plus any streamed DMOs) on the External User slot → configuration
  changed only by a full-configuration PATCH (a partial body replaces the whole configuration) →
  callers send the CRM Contact id as `owner_id`. Verify through GetContext, not the REST graph
  lookup (that lookup 404s graphs GetContext serves).

# Results

Latency + transcript results per milestone. `scripts/matrix.py` appends
matrix runs below; manual measurements (action-timeout probes, managed vs
sdk first-turn latency) are recorded by hand with date + setup.

## Timeout probes (M6) — measured 2026-07-25

`scripts/probe_action_timeout.py`, run against the live chain (Agent API →
A2ALab_Research_Assistant_Script → Apex → Named Credential → tunnel → bridge
→ local Claude, `CLAUDE_BACKEND=managed`, `A2ALAB_MODE=local`). Delay is
injected at the bridge (`A2ALAB_DELAY_S`, src/bridge/app.py), so the custom
action simply takes longer to return. "Action duration" = injected delay +
the Claude leg (the bridge's own Hop starts *after* the sleep, so its
recorded latency is the Claude leg alone).

| Injected delay | Action duration | Turn wall time | Agentforce action outcome |
|---|---|---|---|
| 10s | ~26.9s | 38.5s | completed — external answer used |
| 30s | ~46.1s | 58.4s | completed — external answer used |
| 60s | ~76.1s | 87.9s | completed — external answer used |
| 65s | ~84.3s | 95.9s | completed — external answer used |
| 70s | ~84.7s | 96.0s | completed — external answer used |
| 75s | ~89.7s / ~93.2s | 99.8s / 100.7s | **abandoned** — answer dropped (2 runs) |
| 80s | ~98.9s | 100.3s | **abandoned** — answer dropped |
| 90s | ~107.4s | 99.8s | **abandoned** — answer dropped |

**The reported ~60s action timeout is wrong.** The real cutoff sits between
~85s and ~90s of action duration: 84.7s was still used, 89.7s was not. The
lab's Path A budget chain (plan/01-architecture.md) was engineered against a
number roughly 25s tighter than reality — conservative, so nothing broke, but
the sync research depth it caps was set by a figure nobody had measured.

Two things the probe found that the table alone does not say:

- **Failure is graceful and silent, and it costs the full budget.** Every
  abandoned run still returned a complete, well-formed answer at ~100s wall
  (99.8 / 100.3 / 100.7 / 99.8 — a strikingly consistent ceiling), with the
  twin's own "External market research (from the Claude research agent):"
  heading present and filled with *"External research is temporarily
  unavailable."* Nothing in the transport says anything: the Agent API
  returns 200, the bridge hop completes normally seconds later, and the
  delegated answer is simply discarded. A caller that checks status codes —
  or greps for the section heading — records these as successes.
- **The heading proves nothing.** An earlier version of this probe classified
  on the presence of that heading and scored two timeouts as passes. The
  section BODY is the signal. This is the `fabricated-attribution` insight
  reappearing as a measurement bug in the lab's own instrument.

Method note worth keeping: the first probe attempt used an improvised
question and the twin answered from nothing at all — `"result":[]`, no
actions invoked, both sections confabulated, 7.6s wall against a 10s injected
delay. The probe now sends the console's `DEFAULT_QUESTION` verbatim and
verifies the action fired by looking for the bridge hop in the trace log
rather than trusting the reply.

## Managed vs SDK backend latency — measured 2026-07-25

`scripts/probe_backend_latency.py --runs 5`, one Claude adapter behind three
hostings, same matrix question. Backends verified on the wire per condition
(`raw.backend` = managed / sdk).

| Backend | Turn | p50 | p95 | n | Notes |
|---|---|---|---|---|---|
| managed | first (cold session) | 5.2s | 5.4s | 5 | new session id per run — provisioning included |
| managed | follow-up (warm session) | 3.2s | 3.8s | 5 | one session reused; first turn discarded |
| sdk | first (warm server) | 11.7s | 19.2s | 5 | long-running local server, no network hop |
| sdk-agentcore | warm runtime | 7.3s | 25.1s | 5 | same sdk image on Bedrock AgentCore (D26) |

**Managed-session provisioning costs ~2s, not the 5–10s the lab assumed** —
and cold managed (5.2s p50) is *less than half* warm self-hosted sdk (11.7s
p50). The intuition that a managed sandbox must be the slow option is
backwards here: the sdk backend runs an agentic loop with tool calls per
turn, and that loop, not the hosting, dominates. Its spread says the same
thing — managed's p50→p95 is essentially flat (5.2→5.4, 3.2→3.8) while the
sdk columns fan out (11.7→19.2, 7.3→25.1), which is turn-count variance, not
infrastructure variance. AgentCore's p95 (25.1s) is the one number that
should inform a sync budget.

Caveat on the sdk rows: the known WS1 flake applies — the sdk agent sometimes
tries to delegate a factual question to Agentforce and burns turns against
`CLAUDE_MAX_TURNS=3`. That is part of what the spread measures, and it is a
property of that agent's prompt, not of the hosting.

## Matrix run — 2026-07-09 22:41:56 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
claude-rest        claude      rest            native       PASS      4638   4638  **MCP** (Model Context Protocol) is a standardized protocol that connects AI models to external data sources and tools t
claude-mcp         claude      mcp             native       PASS      4473   4473  MCP (Model Context Protocol) is a protocol designed to connect AI models with external tools, data sources, and services
claude-a2a         claude      a2a             native       PASS      5357   5357  **MCP (Model Context Protocol)** is a protocol that enables AI models to connect to external tools, data sources, and sy
agentforce-rest    agentforce  agentforce-api  native       PASS      5111   5111  I'm sorry, but I couldn't access the necessary information to answer your question about the difference between the MCP 
agentforce-mcp     agentforce  mcp             via-shim     PASS      4474   4474  I'm sorry, but I couldn't access the necessary information to answer your question about the difference between the MCP 
agentforce-a2a     agentforce  a2a             via-shim     PASS      4153   4153  I'm sorry, but it seems there was an issue accessing the necessary information to answer your question. Unfortunately, I
```

## Sync vs async delegation (D15/D16) — measured 2026-07-11/12

Hand-recorded from console runs against the live platforms
(CLAUDE_AGENT_MODEL=claude-haiku-4-5 sync; CLAUDE_BRIEF_MODEL=claude-sonnet-5 async):

| Run | Pattern | Wall time | Outcome |
|---|---|---|---|
| Agentforce → Claude (sync), Omega Inc. | one turn: Agent API + Apex CRM + bridge + Claude research | 27.0–35.9 s | PASS — two-section reply (CRM + external), inside the ~60s action budget |
| Claude → Agentforce (sync) | Claude turn incl. Agent API round trip | ~30–40 s | PASS after raising CLAUDE_ANSWER_TIMEOUT_S 40→100 (40s 500'd the turn) |
| Async brief #1 (Omega) | ad-hoc managed session, 8+ web lookups | 126.8 s | Research OK; Salesforce insert 400'd — custom fields deploy with NO FLS for anyone (fixed by permset assignment) |
| Async brief #2/#3 (Omega) | same | 90.2 s / 93.2 s | Delivered: brief + Task + in-app alert |
| Async brief #4 (Apple Inc.) | same, real-world account | 69.4 s | Delivered — real current intel (earnings, Apple v. OpenAI, DMA, tariffs) |

Takeaway: the sync pattern fits the action-timeout chain only because research
is capped shallow; the async pattern runs 1–2+ min unbounded and delivers into
CRM instead of a waiting HTTP response. Managed-session cold start ~5–10s is
noise for async, but material inside the sync budget.

## Observability harvest + analyst first run (M11) — measured 2026-07-17

- STDM enablement→queryable: DMO query runtime went live within ~10 min of
  flipping the Setup toggles; first traced sessions appeared in
  `ssot__AiAgentSession__dlm` **~5 min after the Agent API session ran**
  (ingestion lag, poll-measured at 3-min intervals).
- Join key confirmed: the Agent API `sessionId` **is** STDM's
  `ssot__Id__c` — 3/3 harvested STDM sessions matched the ids in the day's
  wire traces exactly. `platform_ref` now stamps it at emit time on both
  platforms (managed backend + AgentforceClient).
- Field-name drift (real org vs docs): a2alab-prod uses
  `ssot__StartTimestamp__c`/`ssot__EndTimestamp__c`, not the documented
  `*Dttm` variants — harvester discovers columns via `SELECT FIELDS(ALL)`
  instead of hardcoding.
- Harvest volumes (first full pull): CMA 50 sessions / 1,043 events
  (2.09M tokens aggregated locally — no platform-side usage API);
  Salesforce 3 sessions / 9 interaction events (message/step child DMOs
  still empty at harvest time); OpenAI n/a by design.
- Analyst first run (Sonnet 5, read-only SQL tool): 15 queries →
  findings brief. Its top finding (platform_ref NULL on all 319 historic
  hops) was a real instrumentation gap, fixed same-day; it also correctly
  separated timeout errors (~45,010 ms, bridge cap) from fast auth-style
  failures, and flagged >45s "ok" hops that turned out to be direct client
  calls that legitimately bypass the bridge cap.

## Matrix run — 2026-07-19 11:39:42 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
openai-agentcore   openai      agentcore-http  native       PASS     10306  11920  MCP is a brokered, envelope-based protocol for interoperable message exchange that supports mediation, routing, transfor
```

## Matrix run — 2026-07-19 11:53:30 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
claude-agentcore   claude      agentcore-http  native       FAIL      8025   8025  RuntimeClientError: An error occurred (RuntimeClientError) when calling the InvokeAgentRuntime operation: Received error (500) from runtime. Please check your CloudWatch logs for more information.
```

## Matrix run — 2026-07-19 11:57:47 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
claude-agentcore   claude      agentcore-http  native       FAIL     26492  29589  TimeoutError: 
```

## Matrix run — 2026-07-19 11:59:01 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
claude-agentcore   claude      agentcore-http  native       FAIL         -      -  TimeoutError: 
```

## Matrix run — 2026-07-19 11:59:57 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
claude-agentcore   claude      agentcore-http  native       PASS      8444  15446  **MCP (Model Context Protocol)** is a standard that enables LLM applications to securely connect to external data source
```

## Matrix run — 2026-07-19 19:14:56 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
adk-a2a            adk         a2a             native       PASS      9315  34536  The primary difference lies in their communication paradigms: MCP is message-based and asynchronous, focusing on workflo
```

## Matrix run — 2026-07-19 19:48:24 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
agentforce-adk-rest agentforce  agentforce-api  native       PASS      8375   9606  The MCP (Message Coordination Protocol) is a message-based protocol used for orchestrating complex, multi-step interacti
```

## Matrix run — 2026-07-22 20:03:31 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
foundry-a2a        foundry     a2a             native       PASS     11874  12773  MCP is a lightweight message/transport specification that standardizes how agents exchange envelopes, content parts, and
foundry-rest       foundry     foundry-api     native       PASS     10375  11909  MCP is a brokered, message-centric interoperability protocol designed to route, mediate, and multiplex agent communicati
agentforce-foundry-rest agentforce  agentforce-api  native       PASS      7227   8819  The MCP (Message Communication Protocol) is a message-based protocol designed for asynchronous, decoupled agent communic
```

## Cross-hyperscaler capstone — 2026-07-23 (WS3)

`google-adk-to-foundry` scenario, run live from the console: GCP Gemini
(Vertex AI Agent Engine, gemini-2.5-flash-lite) consulting Azure gpt-5-mini
(Microsoft Foundry) over BOTH platforms' native A2A endpoints — the lab's
first native×native cross-hyperscaler cell. **16.9s** end to end, both
answer sections labeled, D27 rider honored. Auth: Entra service principal
in the engine env (EnvironmentCredential); the reverse direction
(Foundry→ADK) is auth-blocked — Foundry connections cannot mint Google IAM
tokens. Detail in plan/07-workstreams.md WS3 item 11 and ADR D34's change-set.

## Rider-provenance harvest counts — 2026-07-23 (D27/D34)

Measured against traces/lab.db after the 2026-07-23 harvests (five-platform
coverage: claude, salesforce, openai, adk, foundry):

- **62 of 220** platform-logged sessions self-attribute their caller via the
  D27 rider text visible in the platform's own logs — 58 in Salesforce's
  session logs, 4 in Anthropic's; exactly the delegated turns.
- **188** Salesforce-logged interaction events contain the rider text
  verbatim.
- **9** sessions (8 salesforce, 1 claude) additionally join to a specific
  lab run via the D34 `lab-trace:` rider line — re-counted 2026-07-24
  against `traces/lab.db` (was 2 at the first live links; the count grows
  as post-D34 runs accumulate).
  **The platform set has not grown, and structurally cannot by this
  mechanism:** foundry sessions are harvested (5 rows) but Azure Monitor
  gives spans only — timings, tokens, model, operation ids, no prompt text
  — so the rider regex has nothing to match and that column joins by
  response id (`platform_ref`) instead. Only platforms that log the
  utterance text can be joined by a text convention.

Counts move with every harvest; re-measure with
`ObsStore.session_callers()` / `session_lab_traces()` before quoting.

## Matrix run — 2026-07-25 14:12:40 MDT

```
target             platform    protocol        status       result   p50ms  p95ms  detail
-----------------------------------------------------------------------------------------
claude-rest        claude      rest            native       PASS      4732   4732  MCP (Model Context Protocol) is a protocol for connecting AI models to external tools, data sources, and services throug
claude-mcp         claude      mcp             native       PASS      5072   5072  **MCP (Model Context Protocol)** is a protocol for connecting AI models to external tools, data sources, and services th
claude-a2a         claude      a2a             native       PASS      5731   5731  MCP (Model Context Protocol) is a standardized protocol that enables AI models to connect to external tools, data source
guide-rest         guide       rest            native       PASS      2611   2611  Based on the lab's findings: **MCP has no protocol-level session semantics—session identity rides as a tool argument—whi
guide-mcp          guide       mcp             native       PASS      2460   2460  MCP has no protocol-level session semantics — the session id rides as a tool argument — while A2A's `contextId` is first
guide-a2a          guide       a2a             native       PASS      2305   2305  MCP has no protocol-level session semantics — session identity rides as a tool argument only — while A2A's `contextId` i
claude-agentcore   claude      agentcore-http  native       PASS      9187   9187  **MCP (Model Context Protocol)** is a protocol that connects AI models and agents to external tools, APIs, and data sour
agentforce-rest    agentforce  agentforce-api  native       PASS      8746   8746  The MCP (Message Channel Protocol) is a message-based protocol designed for flexible, asynchronous communication between
agentforce-mcp     agentforce  mcp             via-shim     PASS      6076   6076  The MCP (Message Channel Protocol) is a message-based protocol designed for flexible, event-driven communication between
agentforce-a2a     agentforce  a2a             via-shim     PASS      5096   5096  The MCP (Message Coordination Protocol) is designed for orchestrating message flows and coordinating tasks between agent
agentforce-openai-rest agentforce  agentforce-api  native       PASS      7357   7357  The MCP (Message Coordination Protocol) focuses on structured, message-based coordination between agents, often using a 
openai-rest        openai      rest            native       PASS      5588   5588  MCP is a brokered, event-oriented protocol for mediated, asynchronous multi-party message exchange with standardized env
openai-mcp         openai      mcp             native       PASS      5715   5715  MCP is a mediated, multi-channel coordination protocol that routes and orchestrates messages through a central hub to su
openai-a2a         openai      a2a             native       PASS      5280   5280  Direct answer: MCP is a brokered, channel-agnostic messaging protocol that standardizes and routes messages through a ce
openai-agentcore   openai      agentcore-http  native       PASS      9045   9045  Assuming MCP here refers to a mediated messaging protocol and A2A to direct agent-to-agent calls: MCP is a brokered, mes
agentforce-google-adk-rest agentforce  agentforce-api  native       PASS      7659   7659  The MCP (Message Coordination Protocol) is a message-based protocol used for orchestrating complex workflows and statefu
agentforce-a2a-shim agentforce  a2a             via-shim     PASS     10147  10147  The MCP (Message Coordination Protocol) is designed for orchestrating message flows and coordinating multi-step interact
agentforce-foundry-rest agentforce  agentforce-api  native       PASS      6661   6661  The MCP (Message Communication Protocol) is a message-based protocol designed for asynchronous, decoupled agent communic
foundry-rest       foundry     foundry-api     native       PASS     24311  24311  MCP is a message-conversion/bridging protocol that adapts or translates messages between agents using different formats,
foundry-a2a        foundry     a2a             native       PASS      9737   9737  MCP is a lightweight, message-envelope protocol focused on reliably exchanging and sequencing conversational content acr
google-adk-a2a     adk         a2a             native       PASS     38293  38293  The MCP (Messaging and Conversation Protocol) is a general-purpose communication standard for agent interoperability, wh
```

## Fan-out orchestration — first live dispatch (WS8) — measured 2026-07-25

`scripts/run_fanout.py`, dispatching one supplier-disruption task to the
scenario's legs concurrently. The orchestrator model is not in the loop here —
this drives `orchestration.dispatch` directly so the FAN-OUT is what gets
measured. Both orchestrator variants call the same code, so these numbers
describe either.

**The customer-comms leg (`openai-agentcore`) could not run: the AWS SSO token
had expired.** That turned out to be the most useful part of the run — it gave
a real failure to test the partial-failure contract against, rather than an
injected one.

| Run | Legs | Slowest leg | Wall | Serial equivalent | Coverage |
|---|---|---|---|---|---|
| 1 | adk + foundry | 36.7s (adk) | **36.7s** | ~50.7s | 2/2 |
| 2 | adk + foundry + openai | 11.9s (foundry) | **12.8s** | ~14.6s | 2/3 |

**Parallelism does what it claims.** Wall time tracks the slowest leg, not the
sum: run 1 finished in 36.7s against a 50.7s serial equivalent — 28% saved on
two legs. The saving grows with leg count and with variance between legs, which
is exactly the disruption-response case (one slow research leg, two fast
lookups).

**The partial-failure contract held against a real failure.** The dead leg
rendered inline —

```
Customer operations (openai):
[leg unavailable: openai — TokenRetrievalError: Error when retrieving token
 from sso: Token has expired and refresh failed]

[fan-out coverage: 2/3 legs answered]
```

— and `run_fanout.py` exited **1**, not 0. Both halves matter: a scheduled
fan-out that returns a short brief with a success code is the multi-agent form
of the Agentforce failure measured earlier the same day. Note also that the
failing leg failed *fast* (245ms) and cost the turn nothing; a leg that fails
by hanging is the expensive case, which is what `LEG_TIMEOUT_S` bounds.

**Six hops recorded per three-leg run**, all under one trace id — the
orchestrator's outbound hop plus each client's own inner hop, with the two
`openai-agentcore` hops correctly marked `error`. Every leg carried the D27
rider at `delegation-depth: 1` and the D34 `lab-trace:` line, confirming the
guard and the text-level trace convention both survive parallel dispatch as
they do a chain.

**An unplanned finding — instruction adherence is not stable across platforms
or across runs.** Every leg is sent the same shaping instruction ("at most 3
short bullets, 60 words, do not ask clarifying questions — state your
assumptions instead"). Foundry's gpt-5-mini honored it on both runs, explicitly
writing its assumptions inline ("assume DAP/DDP via Rotterdam"). The ADK/Gemini
leg honored it on run 1 and **ignored it on run 2**, replying "I need more
information to assess the impact… Please provide details on which specific
shipments…" — a clarifying question, which is the one thing the prompt
forbade, and useless to an orchestrator that cannot answer it.

That matters more than it looks. Determinism shaping is what makes these runs
comparable, and it is enforced only by asking politely. A leg that returns a
question instead of an answer is not a failure any status code can catch: it
was HTTP 200, non-empty, fast, and structurally fine. **The lab now has two
independent instances of the same pattern — Agentforce's empty section and
Gemini's clarifying question — where the transport says success and the content
is unusable.** Detecting that needs a content check, and no protocol in the
matrix offers one.

## Fan-out join rate — measured 2026-07-26 (WS8's deliverable number)

The question WS8 exists to answer: when one task fans out across four
platforms, how many of them can be joined back to that run **from their own
execution logs** — not from the lab's wire trace, which of course has all four.

Run: `scripts/run_fanout.py --orchestrator cma`, trace
`9024af03e4f34b7498fd39d6222d4d9a`, 3/3 legs answered, 37.4s wall, against the
three DEDICATED per-leg agents (see below). Measured with
`scripts/fanout_join_rate.py` after harvesting all four platforms.

### **Join rate: 1 of 4.**

| Platform | Joined? | Why |
|---|---|---|
| Anthropic CMA (orchestrator) | ✅ | `platform_ref` = the managed session id, stamped on the hop at emit time. Its sessions also carry the D34 rider text |
| Google ADK / Agent Engine | ❌ **structurally** | The platform exposes Cloud Logging entries and Monitoring rollups, not per-turn sessions. The harvest holds **one** obs session per deployed engine — 482 log entries, one row. There is no per-run object to join *to*, and no amount of lab instrumentation creates one |
| Microsoft Foundry | ❌ **fixable** | Foundry DOES emit per-turn sessions (20 harvested, keyed by `resp_…`). The lab simply never captures that response id as `platform_ref` on the A2A hop, so the key exists on both sides and is not written down |
| OpenAI on AgentCore | ❌ **fixable-ish** | Also per-turn (`resp_…`), but the hop's `platform_ref` is the **AgentCore** session id (`a2alab-adhoc-…`), not the OpenAI response id. Two different identifiers for the same turn, and the lab records the outer one |

**The 1-of-4 is not one problem, it is three different ones**, and separating
them is the actual result:

1. **One platform is structurally unjoinable.** ADK's preview A2A surface has
   no session/turn API, so its telemetry is request-shaped rather than
   conversation-shaped. This is not a gap in the lab's instrumentation and
   cannot be closed by better bookkeeping.
2. **Two are bookkeeping failures, not platform failures.** Foundry and OpenAI
   both hand back a per-turn id that the lab does not persist on the hop. The
   join key exists on both sides; nobody wrote it down. Those are fixable, and
   fixing them would take the rate to 3/4.
3. **The D34 text rider does not help here at all.** It joins 12 Claude and 31
   Salesforce sessions elsewhere in the lab, because those platforms log the
   utterance. None of the three fan-out legs' platforms log prompt text, so the
   convention that works across Path A contributes nothing to a fan-out.

**Why this matters more than the number.** Every platform in this run returned
HTTP 200 and a good answer. The orchestrator produced a complete, correct
brief. Nothing anywhere reported a problem — and afterwards, three of the four
platforms could not tell you they had participated. Cross-platform
observability degrades silently and it degrades *as the topology widens*: a 1:1
cell hides this because two platforms are easy to correlate by hand.

### Dedicated per-leg agents — and one that earns nothing

Deployed for this run, each its own agent on its own platform so the platform's
logs attribute this experiment rather than the lab's general researchers:

| Leg | Agent | Platform | Effect |
|---|---|---|---|
| Logistics | `a2alab-logistics-agent` | ADK / Agent Engine (own deployment) | **2.5s vs 39.8s** for the researcher on the same question |
| Commercial | `a2alab-commercial-agent` | Foundry (own agent, inbound A2A) | answered in role, stated assumptions rather than asking |
| Customer comms | — | shared `openai-agentcore` | **not deployed, deliberately** |

The customer-comms leg has no dedicated agent because it would buy nothing
measurable: OpenAI's traces are write-only by design, so a dedicated agent
there improves attribution the lab cannot read back. That is worth stating as a
finding rather than hiding as an omission — *"give every leg its own agent" is
good advice exactly as far as the platform's telemetry can repay it.*

The logistics number is the strongest argument for dedicated agents: same
question, same prompt shaping, **16× faster** because the agent has no research
toolset to reach for. The general researcher spent its time deciding whether to
go looking for data it did not have.

### A silent bug worth recording

The first join-rate measurement returned 1/4 **against the wrong agents**.
`orchestration/legs.py` resolved its per-leg target overrides into a
module-level tuple at import time, while `scripts/run_fanout.py` imports the
module at the top and calls `load_dotenv()` inside `main()` — so every override
in `.env` was read as absent and each run quietly used the default targets. The
run looked perfect: 3/3 legs, a good brief, a clean exit. It surfaced only by
reading the recorded hops and noticing the target names were wrong. Fixed
(targets resolve in `legs_for()` now) with a regression test. **Config that is
read at import time is config that silently ignores your configuration.**

## Two orchestrators, one scenario — ADK's ParallelAgent (WS8) — 2026-07-26

The CMA variant runs clean (3/3 legs, 37.4s, brief reports its own coverage).
The ADK variant — the same scenario with concurrency **declared** as
`SequentialAgent[ParallelAgent[3 units], synthesiser]` — produced two findings
before it produced a brief.

### ADK's own telemetry is not concurrency-safe (google-adk 1.x)

Every invocation failed in ~3s with the agent never reaching its legs:

```
ValueError: <Token var=<ContextVar name='current_context' ...>>
            was created in a different Context
  google/adk/telemetry/_instrumentation.py  record_agent_invocation
  google/adk/agents/base_agent.py:296       run_async
```

`ParallelAgent` runs its sub-agents in separate asyncio tasks; ADK's
OpenTelemetry instrumentation creates a context token in one and detaches it in
another, which OTel refuses. **Setting `OTEL_SDK_DISABLED=true` removes the
error**, confirming the diagnosis — the framework's flagship concurrency
primitive and its own tracing cannot both be on.

That is worth stating plainly because of the direction it cuts: the strongest
argument for declared parallelism is that the framework handles the hard parts.
Here the framework's *observability* is what the concurrency broke, and the only
lever the runtime exposes is to turn tracing off — trading the visibility the
lab exists to measure for the topology it exists to demonstrate.

### And one of the failures was ours

With telemetry off, the container reached the model four times (three units plus
the synthesiser) and still failed the A2A task. Cause: in the per-leg tool,
`Registry.load()` and `client_for()` sat **outside** the `try`, so a client that
cannot even be constructed — `openai-agentcore` needs AWS credentials, which a
GCP container does not have — raised past the handler and killed the whole
ParallelAgent branch instead of degrading to one dead leg.

The partial-failure contract was written for calls that fail. This failed
*before* the call, which the contract did not cover. **A leg can fail at
construction, not just in flight**, and a fan-out that only guards the request
has a gap exactly where the cross-cloud identity problems live.

### The identity edge this exposed

The ADK orchestrator's customer-comms leg needs **SigV4 from inside a GCP
container** — the AWS←GCP direction the lab has never wired. The WS3 capstone
established GCP→Azure works (the container holds an Entra SP) and Azure→GCP is
blocked; this is the third edge of that triangle and it is unwired rather than
impossible. Until it is, that leg reports as unavailable, which is the contract
working rather than a broken scenario — and the ADK variant stays
`status: coming-soon` in the console for exactly that reason.

### It runs now — and every leg fails from inside the container

With both fixes in, the ADK orchestrator completes: **5.0s wall**, the graph
executes, the synthesiser writes a brief. And **0 of 3 legs answered**:

| Leg | Failure from inside the GCP container |
|---|---|
| commercial (Foundry, Azure) | agent-card fetch error |
| exposure (ADK, same cloud) | network communication error |
| customer_comms (OpenAI, AWS) | runtime configuration error — no AWS credentials, as predicted |

**The important part is what the orchestrator did with that.** It named all
three units, marked each as a gap, said explicitly what decision each gap left
unsupported, and invented nothing:

> The `exposure` unit's response is unavailable, meaning the operational and
> financial exposure to our EU manufacturing customers is unassessed.

So the partial-failure contract holds in the declared-graph variant too, at the
hardest possible coverage — 0/3 — where the temptation to confabulate is
greatest. That is a stronger result than the 3/3 CMA run, because a brief that
degrades honestly under total failure is the one property you cannot test with a
happy path.

**Why the legs fail is the lab's own central finding, arriving again.** The
CMA orchestrator reaches all three from the laptop, which holds every
credential. The ADK orchestrator reaches none from a GCP container, which holds
one. Same code, same targets, same prompts — different identity context. Nothing
about the protocol changed.

Left at `status: coming-soon`. Closing it means wiring outbound identity from
the Agent Engine container to two other clouds, which is WS8.1's cross-cloud
identity triangle rather than an orchestration problem.

### Wiring outbound identity: 0/3 → 2/3, and three different reasons

2026-07-26. The three failures above looked like one problem ("the container
has no credentials"). They were three, and only one of them was about identity
at all — which is the finding, because "cross-cloud auth is hard" is the lazy
version of it.

| Leg | Real cause | Fix |
|---|---|---|
| commercial (Foundry, Azure) | `AZURE_FOUNDRY_PROJECT_ENDPOINT` was never shipped to the container. `targets.yaml` expands `${VAR}`, unset expands to `""`, so the endpoint became a bare path — reported as an agent-card fetch error | ship the var; also swapped `DefaultAzureCredential` → explicit SP (D39) |
| exposure (ADK, same cloud) | endpoint var missing too — but once fixed, **403 Forbidden**. The Agent Engine service agent holds `reasoningEngineServiceAgent`, which cannot query a *sibling* reasoning engine | ship the var; grant `roles/aiplatform.user` to `service-<projnum>@gcp-sa-aiplatform-re` |
| customer_comms (OpenAI, AWS) | two stacked causes — see below | in progress |

**Three lessons worth separating.**

1. **Config absence and network failure are indistinguishable downstream.** An
   unset `${VAR}` expanding to `""` produced "network communication error" and
   "card fetch error" — messages that send you to look at connectivity when the
   problem is a deploy manifest. Shipping a target's NAME without the vars its
   endpoint expands from is a deploy bug the registry cannot catch.
2. **Same-cloud is not same-permission.** The most surprising failure was the
   GCP→GCP leg. A container running as a Google-managed service agent had no
   rights over another agent in the same project. "It's all Google" bought
   nothing.
3. **The base image can break one SDK and no other.** Agent Engine sets
   `REQUESTS_CA_BUNDLE=${AGENT_GATEWAY_ROOT_CERTIFICATES:+/etc/ssl/certs/ca-certificates.crt}`,
   which is the **empty string** when that variable is unset. botocore reads
   `REQUESTS_CA_BUNDLE` directly; httpx and azure-identity ignore it. So AWS
   calls failed on an empty CA path while the Azure leg in the same process
   succeeded — and the error named a CA bundle, not a credential.

**Measured after the fixes:** 2/3 legs, **49.0s wall** (trace
`cb0db142a3204dd0833e022fb44bafbd`), brief named the missing unit and the
decision it left unsupported. Earlier run in the same session: 1/3 at 19.1s.

### GCP→AWS without a key

The remaining leg is the one that is genuinely about identity. Bedrock
AgentCore's data plane is SigV4-only — there is **no HTTP front door** to call
instead — so a GCP container must hold an AWS identity, and the obvious move
(paste an access key into the runtime's env) is the long-lived-secret-in-a-
container pattern D39 exists to remove.

Instead: AWS trusts `accounts.google.com` as a web identity provider natively,
so the container mints a Google-signed OIDC token for its own service account
and trades it at STS for one-hour credentials (`interop/cloud_auth.py`). No IAM
OIDC provider to register, no key to rotate.

The obstacle was pinning the trust policy: `accounts.google.com:sub` is the
service account's numeric id, and Agent Engine runs as a **Google-managed**
service agent in a project you do not own, so you cannot look it up. The
resolution was to make the first federated call fail usefully — it reports the
caller's own claims — so the error teaches you what to pin:

```
[leg unavailable: openai — RuntimeError: AssumeRoleWithWebIdentity ... (AccessDenied)
 ... Caller identity was {'sub': '1147141287970546…', 'aud': 'a2a-interop-lab',
 'email': 'service-536083661167@gcp-sa-aiplatform-re.iam.gserviceaccount.com',
 'iss': 'https://accounts.google.com'}]
```

Worth noting separately: that message only became readable because the leg
markers are now printed to container stdout. Routed through the synthesiser
instead, the same failure arrived as *"an InvalidConfigError related to its CA
bundle configuration"* — true, and useless. **An LLM asked to relay an error
paraphrases it.** Anything you intend to debug from needs a path out that does
not pass through a model.

The trust policy still denied it, and the last obstacle is the one worth
publishing. Google service-account tokens carry an `azp` claim, and AWS's
condition-keys reference says that when `azp` is set,
`accounts.google.com:aud` matches **azp** while the audience you requested
lands on `accounts.google.com:oaud`. So the intuitive policy — pin `:aud` to
your audience — fails with a bare `AccessDenied` naming no key, which reads
exactly like a wrong `sub` or an IAM propagation delay. Both wrong guesses cost
a retry cycle each. Pin `:oaud` + `:sub`.

**Result: 3/3 legs, 16.8s wall** (trace `802a9a3b73f845798b89085abf2ba4e3`;
`802a…`, `47c7…` and `1f65…` are consecutive runs across the fix). Zero leg
failures in the container log. The ADK orchestrator now reaches Google, Azure
and AWS from one GCP container with **no long-lived credential anywhere in it** —
one Entra service principal fetched from config, and an AWS role assumed with a
token the container mints for itself.

For comparison, the CMA orchestrator's 3/3 was 37.4s. Not a like-for-like
latency claim — different orchestrator models, and the CMA number included a
cold managed session — but the declared-graph variant is not paying a penalty
for having no host.

`supplier-disruption-adk` is `status: live`.

### Attribution in the brief: what a citation contract surfaced

2026-07-26. Both orchestrators were producing briefs that read as one voice,
which hid the only interesting thing about them — four agents on four platforms
wrote that text — and, worse, made them unverifiable: a reader could not tell a
claim the Commercial agent made from one the orchestrator inferred.

Two changes, applied identically to both variants so the comparison stays fair:
each unit's section now opens with a machine-generated source header (business
unit, platform, agent name, target, latency), and both orchestrator prompts
carry the same `CITATION_RULE` — tag every statement with its unit, tag your own
additions `[Orchestrator]`, end with a Sources block.

**Measured, CMA (3/3, 62.6s, trace `43836c5a…`)** — and it did something the
contract did not ask for:

> **[Orchestrator] Synthesis:** All three units agree the exposure is real and
> time-sensitive — Logistics' 7-day minimum estimate, Commercial/Legal's FM
> notice requirement, and Customer Ops' 7–14 day delay messaging are broadly
> consistent but not identical (7 vs. 7–14 days), so external communications
> should use the wider, more conservative range.

**That is the finding.** Forcing per-claim attribution made a cross-unit
*inconsistency* visible. Un-attributed, the model had been free to pick one
number and write a clean sentence; required to say who said what, it could not
merge them and had to reconcile them explicitly instead. A citation contract is
usually justified as an audit feature — here it improved the analysis.

**Measured, ADK (3/3, 23.8s, trace `75ac1fa8…`)** — tagged every sentence
correctly and produced a clean Sources block, but no reconciliation paragraph:
it reported all three units' durations side by side without noticing that 7 and
7–14 disagree. Same evidence, same instruction, different orchestrator model.

Worth keeping separate from the platform comparison: this is a *model* result
(Claude vs Gemini as synthesiser), not an architecture one. The
declared-graph-vs-host-side axis is unchanged by it.

---

## 2026-07-26 — The fan-out legs as remote MCP tools: the model schedules them (D41, WS7 item 4)

The CMA orchestrator's three business units moved from one host-side custom
tool to three tools on a hosted MCP server (`src/fanout_mcp/`, a Lambda behind
API Gateway). Two things were being tested, and both now have numbers.

### Does the model actually fan out?

**Yes, on the first attempt, and reproducibly.** Two runs, two different
disruptions, identical shape:

| Run | Trace | Call path | Units | Wall |
|---|---|---|---|---|
| Rotterdam port strike | `ede9e3bc…` | **parallel — turn 1: logistics + commercial + customer_operations** | 3/3 | 50.5s |
| Kaohsiung typhoon | `161d7a46…` | **parallel — turn 1: logistics + commercial + customer_operations** | 3/3 | 42.6s |

Both issued all three units in a **single model turn**, then wrote the brief on
the second. The prompt does not tell it to — prescribing "call all three at
once" would have answered the question by assertion. It says only that the units
are independent and the model may call them in any order and combination.

Parallelism is measured off `span.model_request_start`, the one turn boundary
the event stream offers: tool calls between two model requests were issued
together. A flat list of calls cannot distinguish "three at once" from "three in
a row", which is why the measurement is per-turn rather than per-call.

### Does coverage survive being moved from code into the model?

**Yes, with the roster stated — and this was the real open question.** The
host-side tool ends its result with `[fan-out coverage: n/3 legs answered]`,
computed by code that knows how many legs exist. Three independent tools have no
such vantage point: nothing but the model knows whether it called all three.

Both runs reported **"Coverage: 3 of 3 units"** unprompted, attributed every
claim to the unit that made it, and produced a complete Sources block naming
each unit's platform and agent. The Rotterdam run went further and flagged in
its own Gaps section that Commercial's contract terms were stated as
assumptions rather than verified — an accuracy caveat no instruction asked for.

This is a measurement, not a property. `run_fanout.py --orchestrator cma-mcp`
exits non-zero unless three distinct units were consulted, because a brief that
reads complete while a unit was never called is precisely the failure this lab
measures, and prose is not a check.

### What it costs: a request budget where there was none

Legs now run inside an HTTP request/response and inherit **API Gateway's 29s
integration timeout** — 25s per leg through this path against 120s host-side.
Not raisable for HTTP APIs: AWS's >29s support covers Regional and private REST
APIs only (quota request `7e7325274c…` filed anyway, and it would additionally
require migrating the endpoint from `apigatewayv2` to `apigatewayv1`).

Warm legs measured from inside the Lambda: **Logistics 3.9s (GCP), Commercial
12.8s (Azure), Customer operations 10.9s (AWS)** — all comfortably inside the
budget. A cold platform is not: AgentCore cold-starts at 31–56s and Agent Engine
at ~34s p95, and the first Agent Engine call through the Lambda did time out at
25s before the warm path settled at ~1s. Those legs report as unavailable
through the existing partial-failure contract rather than hanging.

**Moving a tool from the host to the orchestration layer imposes a request
budget on work that previously had none.** Nothing in the MCP protocol says so;
it falls out of where the tool is executed.

### AWS → GCP federation, the mirror of D40

The Lambda holds no Google key. google-auth signs a `GetCallerIdentity` request
with the function's ambient role, Google replays it at AWS STS, then impersonates
a service account. Three failures on the way in, all of which looked like
something else:

- **IAM eventual consistency.** `add-iam-policy-binding` failed with "Service
  account does not exist" immediately after `create` returned success.
- **A 403 that was a clock.** The first impersonation was denied ~1 minute after
  the binding was written and correct ~4 minutes later, with nothing changed.
- **A wrong var name that read as connectivity.** The deploy manifest carried
  `FOUNDRY_PROJECT_ENDPOINT` where the target expands
  `AZURE_FOUNDRY_PROJECT_ENDPOINT`; the endpoint collapsed to a relative path
  and the leg reported a network error — the same shape as the bug 7f0f625
  fixed. The env list is now derived from `targets.yaml`'s own `${VAR}`s.

**The asymmetry is the finding.** D40's GCP→AWS direction needed one AWS object
(a role whose trust policy pins the Google subject and audience), because AWS
trusts `accounts.google.com` natively. This direction needed five Google
objects — pool, AWS provider, attribute mapping, attribute condition,
impersonation binding — before Google would trust AWS at all. "Keyless
federation" costs very different amounts depending on which way you are going,
and Google's side is where the identity is *shaped* rather than merely accepted.

---

## 2026-07-26 — The bridge moves to Fargate, and Path A keeps its 45s budget (WS7 item 7)

The Path A bridge was the last lab component running on a laptop: Apex resolved
`A2ALab_Bridge` to the D20 Cloudflare tunnel, which terminated at
`uv run python -m bridge` on `:8100`. It now runs as an ECS Fargate service
behind an ALB.

**Deliberately not the D23/D28 pattern.** Every other hosted lab component is a
Lambda behind an API Gateway HTTP API. That fits the shim, whose work measures
10–19s, and does not fit the bridge, whose client timeout is 45s against an HTTP
API's hard 30s ceiling. The ALB's `idle_timeout.timeout_seconds` is set to 120s,
so the measured budget survived the move. Same cloud, same team, two components,
opposite hosting decisions — driven entirely by what each one's work costs.

**Six of six pathways verified through the hosted bridge**, second run, all warm:

| Target | Latency | Path from AWS |
|---|---|---|
| `claude-rest` | 4.6s | AgentCore runtime, SigV4 via the task role |
| `openai-rest` | 10.4s | AgentCore runtime, SigV4 via the task role |
| `google-adk-a2a` | 1.2s | Agent Engine A2A, AWS→GCP federated |
| `foundry-commercial-a2a` | 12.6s | Foundry A2A, Entra service principal |
| `agentforce-rest` | 7.6s | Agentforce Agent API |
| `agentforce-a2a-shim` | 10.2s | bridge → hosted shim → Agentforce (two hosted hops) |

Every one is inside the 30s an API Gateway would have allowed, which is worth
saying plainly: the ALB was not needed for *these* calls. It is needed for the
45s budget Path A is engineered around, and for the delegating turns that budget
exists to cover. Hosting to the measured ceiling rather than the observed
average is the point.

### Three failures on the way, and only one was about the bridge

**1. Under-specified deploy manifest, again — but a new variant.** The fan-out
server's fix was to derive env vars from `targets.yaml`'s own `${VAR}`s instead
of a hand-written list. That was necessary and *still insufficient* here:
`SF_AGENT_ID` is read straight from `os.environ` by the Agentforce client, so it
appears nowhere in `targets.yaml`. The route 500'd with "Agentforce is not
configured" while every endpoint in the manifest was correct. The deploy now
derives from two sources — the config file's `${VAR}`s **and** a scan of
`os.environ` reads across `src/` — because the config file only describes what
the *registry* expands, not what the *code* reads.

**2. The ambient variable that has now misdirected three components.** Adding
that source scan immediately shipped `AWS_DEFAULT_REGION=us-west-2` into the
task — a value that is not in `.env` at all, but exported ambiently by the
operator's shell. boto3 prefers it over `AWS_REGION`, so the container looked
for its secret in the wrong region and died at startup with **AccessDenied**,
which reads unambiguously as a broken IAM policy. It was not: `aws iam
simulate-principal-policy` returned `allowed` against the exact resource ARN.
`observability/promql.py` already documents this same variable misdirecting the
Secrets Manager client (2026-07-25) and the PromQL client (2026-07-26); this is
the third. The deploy now excludes the ambient AWS identity/region vars
explicitly and sets `AWS_REGION` from the deploy region.

**The general rule this earns:** a deploy manifest derived from the operator's
environment inherits everything the operator's environment happens to contain.
Deriving is still right — a hand-maintained list drifts — but the derivation
needs a deny-list for the host's own identity, or you ship the laptop into the
cloud.

**3. Keyless federation is not portable across AWS compute types.** The
AWS→GCP federation built for the fan-out Lambda (D41) failed on Fargate with a
`TransportError` reaching `169.254.169.254`. google-auth's built-in AWS supplier
looks in exactly two places — the `AWS_ACCESS_KEY_ID` env vars, then the EC2
metadata service. Lambda sets those env vars; **Fargate sets neither**, because
an ECS task's credentials come from the container credentials endpoint at
`$AWS_CONTAINER_CREDENTIALS_RELATIVE_URI`. The same code, the same role, the
same pool, a different compute shape, and it stops working.

Fixed by supplying google-auth a custom `AwsSecurityCredentialsSupplier` that
delegates to **botocore**, which already resolves env vars, the container
endpoint, IMDS, profiles and assumed roles. The federation now works on any AWS
compute rather than on the two shapes that happened to get tested. Worth
generalising: "workload identity federation works on AWS" is not one fact —
each compute service presents credentials differently, and a library's default
supplier encodes assumptions about which ones you are on.

### Still manual, deliberately

TLS and DNS are not scripted. `A2ALab_Bridge` points at
`https://bridge-lab.agenticthings.com`, a Salesforce-visible hostname; cutting
Path A over needs a certificate the ALB can serve and a DNS change in
Cloudflare. Everything above was verified on the ALB's own hostname over HTTP
first, so the cutover is a DNS change against a known-good target rather than a
deploy and a hope.

### Cutover: Path A off the laptop, and the 45s budget earning its keep on day one

DNS moved `bridge-lab.agenticthings.com` from the Cloudflare tunnel to the ALB,
staying proxied, with the zone on Full (strict). Verified rather than assumed:

- **Traffic really reaches Fargate.** A probe marker sent to the public hostname
  appeared in the ECS task's CloudWatch stream. Both bridges were running, so
  "it answered" would have proved nothing on its own.
- **Full (strict) did not break the tunnel hostnames.** `claude-rest-lab`,
  `claude-mcp-lab`, `claude-a2a-lab` and `console-lab` returned 401/401/401/200
  before and after — matching Cloudflare's documentation that `cloudflared`
  manages origin TLS itself (`originServerName`, `noTLSVerify`, `caPool`), so
  the zone encryption mode does not govern that hop.
- **Six of six pathways** over public TLS on the production hostname.
- **Path A end-to-end: 27.5s** (trace `dfb600f6`), the answer carrying both its
  CRM section and the delegated "External market research (from the Claude
  research agent)" section — so Apex → bridge → Claude works with no laptop in
  the path.

**The architecture decision paid off within minutes, and by accident.** On the
first production sweep `google-adk-a2a` took **39.8s** — an Agent Engine
scale-to-zero cold start. That call is 10s past API Gateway's 30s ceiling and
would have been killed had the bridge been hosted the way every other lab
component is. The 45s budget was defended on paper as "the measured number";
this is the first recorded instance of it actually being needed, and it arrived
unprompted on day one.

Worth keeping in proportion: the other five calls that sweep ran between 4.1s
and 10.3s, all of which a gateway would have served fine. The ceiling does not
bite often. It bites when a platform is cold, which is exactly when a demo is
most likely to hit it.

## Honesty sweeps — run 2026-07-27 (`insights-audit`, `matrix-honesty-sweep`)

Both audit workflows re-run against the whole record before the day's push.
They are adversarial by construction: a finder agent per item, then an
independent agent whose job is to *refute* each claimed problem, so what
survives has been argued against.

| Sweep | Items | Clean | Flagged | Survived refutation |
|---|---|---|---|---|
| insights-audit | 30 insights | 22 | 8 | **4** |
| matrix-honesty-sweep | 51 claims | 50 | 1 | **1** |

**Zero overclaims.** Not one item claimed a capability the lab does not have —
the failure mode was the opposite in every case. All five confirmed defects were
**staleness**: a claim that was true when written and had been overtaken by the
lab's own later work.

- `a2a-async-at-heart` said the D11 SSE demo "exercised" streaming. D11 only
  *scoped* it; the servers advertise `AgentCapabilities(streaming=True)` and the
  client hard-codes `ClientConfig(streaming=False)`, and there is no streaming
  exchange anywhere in the trace archive. The same phrasing had propagated into
  README.md and CLAUDE.md, which is how a single unbacked clause becomes three.
- `orchestration-topology` still published the **prediction** that 3 of 4 legs
  would be joinable "and THAT NUMBER is the deliverable". It was measured the
  next day at **1 of 4**. Predicting a number then measuring it is the method;
  leaving the prediction up as though it were the result is not.
- `telemetry-config-is-not-evidence` reported Codex landing zero datapoints,
  fixed since — under metric names that were never a mirror of Claude Code's.
- `least-privilege-is-identity` claimed the split was verified by a *negative*
  probe (a scope-less token being refused). `identity_preflight.py` is a
  positive check: it proves each identity is sufficient, not minimal — and the
  refusal would be 403, not the 401 the entry claimed.
- The matrix justified the scheduled Claude(AgentCore)↔ADK cell as crossing an
  AWS↔GCP boundary "that no current cell crosses" and as making the GCP→Azure
  result three-cloud. **D40/D41 did both, measured**, a day before the sweep.

**The pattern worth keeping:** in a lab that publishes its findings, the durable
risk is not lying about what works — the honesty rules and the wire archive
catch that. It is the record falling behind the work, and it fails toward
*understating* the lab. A sweep that finds only stale self-underclaims is a
good result, and it is only visible because the audit compares every published
claim against the current state rather than against the day it was written.

---

## 2026-07-27 — WS11: who implements A2A's asynchronous half

The matrix records who *speaks* A2A. It has never recorded who implements the
half that decides hosting shape: `SendMessage` MUST return immediately and
processing MAY continue afterwards. **"MAY" is not a guarantee, and an agent
card cannot tell you** — so this is measured, with
`scripts/a2a_async_probe.py` (submit with `configuration.return_immediately`,
then poll `tasks/get`). `ratio` = submit / total: near 0 means the work outlived
the request, near 1 means the request *was* the work.

| Target | Verdict | submit | total | ratio | polls | state@submit → final |
|---|---|---:|---:|---:|---:|---|
| `agentforce-a2a-shim` (Lambda + API GW) | **async** | 1180ms | 31084ms | 0.04 | 21 | SUBMITTED → COMPLETED |
| `foundry-a2a` (Azure Foundry) | **async** | 4731ms | 19169ms | 0.25 | 6 | SUBMITTED → COMPLETED |
| `foundry-commercial-a2a` | **async** | 3231ms | 9817ms | 0.33 | 3 | SUBMITTED → COMPLETED |
| `google-adk-a2a` (Agent Engine), header missing | **submit-only** | 826ms | — | — | 0 | SUBMITTED → *400 version mismatch* |
| `google-adk-a2a` (Agent Engine), `A2A-Version: 1.0` | **async** | ~500ms | ~4.2s | 0.12 | 1–2 | SUBMITTED → COMPLETED |
| `adk-logistics-a2a` (Agent Engine, warm), `A2A-Version: 1.0` | **async** | ~500ms | ~4.2s | 0.12 | 1 | SUBMITTED → COMPLETED |

**The headline: the API Gateway ceiling is gone, on the component that hit it.**
D41 measured the fan-out legs inheriting API Gateway's 29s integration timeout.
Here the same hosted shim ran **31.1 seconds of work** with a longest single
request of **1.18s**. Nothing was raised, no quota was granted, and the
apigatewayv2→v1 migration D41 costed out is not needed: the work simply stopped
living inside one request.

**Loopback control** (`tests/e2e/test_a2a_async.py`, deterministic slow adapter):

| Adapter work | submit | state at submit | polls | total |
|---:|---:|---|---:|---:|
| 2.0s | 29ms | SUBMITTED | 5 | 2.1s |
| 10.0s | 14ms | SUBMITTED | 21 | 10.3s |
| 45.0s | 13ms | SUBMITTED | 89 | 45.2s |

Submit latency is **flat at 13–29ms while the work grows 22x**. That is the
property being bought: request duration decoupled from agent duration.

### The premise WS11 was written on was wrong, in the lab's favour

The workstream said the blocker was `AdapterExecutor.execute()` awaiting the
adapter inline. **No server change was required.** The a2a-sdk's
`DefaultRequestHandler` already reads `blocking = not
params.configuration.return_immediately` and, when non-blocking, returns after
the first Task event while a tracked background task drains the queue into the
task store. The executor runs as its own producer task, so awaiting inline never
held the response. The lab had the asynchronous half switched on the whole time
and was calling it with `return_immediately` unset — which is a sharper version
of the published `a2a-async-at-heart` finding than the one it replaces.

### Agent Engine's "submit-only" was OUR missing header (resolved 2026-08-11)

The first probe recorded Agent Engine as **submit-only**: it returned a task in
826ms with `TASK_STATE_SUBMITTED`, and every attempt to read the task back
failed. That verdict was wrong, and the cause was ours. Re-probed live
2026-08-11:

- `GET {endpoint}/tasks/{id}` with **no** `A2A-Version` header → 400
  `FAILED_PRECONDITION`: **"A2A version '0.3' is not supported by this handler.
  Expected version '1.0'."** The a2a-python REST handlers are decorated
  `@validate_version("1.0")`, and a *missing* header is interpreted as "0.3"
  (`a2a.utils.constants`) — so the header-less request our client sent was
  rejected as an old-version call. The SDK never sends this header on its own.
- `GET {endpoint}/tasks/{id}` **with `A2A-Version: 1.0`** → the request is
  accepted; a task that exists returns `TASK_STATE_COMPLETED` with its artifact,
  and a task that does not returns a structured 404 `TASK_NOT_FOUND`. **This is
  the fix.**
- `GET {endpoint}/v1/tasks/{id}` (the `/v1`-prefixed path in Google's newer
  Agent Runtime docs) returns 404 on our `v1beta1` reasoningEngines deployment —
  the deployed app serves the **unprefixed** `/tasks/{id}`, which is exactly what
  the a2a-sdk's native REST transport builds. So no path change was needed,
  only the header.

The fix is one line of config: `options.protocol_version: "1.0"` on the
`google-adk-a2a` and `adk-logistics-a2a` targets, which the A2A client turns
into an `A2A-Version: 1.0` header on **every** request (submit, poll, card) —
scoped per-target, never global, because our own Agentforce A2A shim speaks 0.3.
With it, fire-then-poll works end-to-end against the managed Agent Engine: the
supplier-disruption async run now shows **exposure (ADK) → async, 1 poll**
alongside Foundry, with only the OpenAI AgentCore leg falling back (it exposes no
A2A task lifecycle at all — a genuine platform difference, not our bug).

One live-measured wrinkle the header alone did not cover: right after submit, the
first `tasks/get` can still 404 while Agent Engine's task store catches up (the
store is eventually consistent), and a later poll succeeds — a *warm* logistics
deployment took two transient 404s, a cold one takes many more during the ~34s
cold start. The runner rides through a not-yet-visible task for a bounded grace
window (`POLL_NOT_FOUND_GRACE_S`, 45s, wide enough to cover a cold start) before
treating an unretrievable poll as the genuine submit-only degradation. The
distinction is *position*, not error code: the same 404 means "not visible yet"
right after submit and "will never appear" once the task has been read once.

This is still a measured cost of the A2A version spectrum `a2a_compat.py` exists
for — but the cost is "the SDK client must know to send `A2A-Version: 1.0`", not
"Agent Engine cannot serve the async half". It can, and does.

### On Lambda, polling is not free — it is what buys the CPU

The shim result above needs a caveat that changes how it should be used.
Submitting and then **staying quiet for 45s** left the task at
`TASK_STATE_WORKING` — well past the ~30s the underlying Agentforce call takes.
It reached COMPLETED only after 12 further polls, at t+67.7s.

**Lambda freezes the execution environment when the response is sent**, so the
background consumer gets no CPU between invocations. Each poll thaws the
container and the work advances in that slice. So:

- The ceiling is genuinely dissolved — no single request is long.
- But there is **no free background execution**. Total wall-clock got *worse*
  (67.7s quiet-then-poll vs 31.1s polled steadily); a client that backs off
  aggressively starves the work it is waiting for. This exactly inverts the
  usual polling advice.
- And it rides on `InMemoryTaskStore` in one warm container. Nothing guarantees
  a later poll reaches the same instance, so a task can become unreadable
  through no fault of the protocol. A durable task store is the prerequisite for
  treating this as production-shaped, and it is not built.

The always-on hosts (Foundry, and the lab's own Fargate bridge) have neither
problem: their work progresses whether or not anyone is looking.

---

## 2026-07-28 — WS7: why the console has to move, and what the proxy actually blocks

**The operator's corporate proxy blocks the lab's domain at DNS — the whole
domain, not a hostname.** Measured on one machine within one minute:

| Host | With the proxy on |
|---|---|
| `console-lab.agenticthings.com` | no resolution, **30s timeout** |
| `agenticthings.com` (apex) | **30s timeout** |
| `zzz-nonexistent.agenticthings.com` — never existed | **30s timeout** |
| `zzz-nonexistent.cloudfront.net` — never existed | **NXDOMAIN in 0.05s** |
| `*.execute-api.<region>.amazonaws.com` | HTTP 200 in 0.1s |

The discriminator is **timeout vs NXDOMAIN**. A fast "no such host" proves the
resolver is answering for that domain; a 30s hang is policy. A name that has
never existed on the lab domain still hangs, so the block cannot be worked
around by pointing the name somewhere else — DNS resolution happens before any
of that.

**Two things follow, and the second is the one that matters.**

1. A custom domain and this proxy are mutually exclusive until the domain is
   recategorised. Not a lab problem to solve in code.
2. **Hosting is not a front-door problem.** A CDN in front of the console was
   built, measured working (HTTP 200, 301,525 bytes, 0.45s with the proxy on)
   and then **reverted the same day**: it removed a toggle, not a dependency.
   The dependency is that the console, nine protocol faces and the Managed
   Agents watcher run on a laptop — which is WS13, and which makes the toggle
   irrelevant, because with nothing running locally there is no cost to
   dropping the proxy while looking at the console.

The measurement is kept because it is the evidence for WS13's shape: **the
browser-facing surface is the only one the proxy touches at all.** Apex reaches
the bridge, Foundry and Agent Engine reach the shim, and AgentCore is SigV4 —
all from clouds, none through the proxy. So the lab domain keeps working for
every machine-to-machine hop, and the console is the single exception.

### The SSE finding that survived the revert

The live tail emits only when trace hops land, so a quiet lab sends no bytes at
all. Every intermediary reads that as a dead connection — the ALB the console
moves behind idles at 120s, proxies and CDNs commonly at 30s. The drop itself is
harmless; **the data loss is not.** The browser's `EventSource` reconnects, but
the new generator rebuilds its per-file offsets from current EOF, so hops that
landed during the gap are never sent and the tail under-reports with no error
anywhere. Fixed with a 15s keepalive comment; the same applies to the Lab Guide
chat, which is SSE on the same origin.

---

## 2026-07-28 — Honesty sweeps after WS11/WS12/WS13

Both audit workflows run against the record as it stood after the overnight
session. **Insights: 33 audited, 26 backed, 7 problems. Matrix: 53 cells
audited, 51 consistent, 2 discrepancies** — both upheld under adversarial
verification. Every finding was a claim the record had let drift, and **all
seven insight problems were the record lagging the work, not overclaiming it**
— the same direction the previous sweep found.

| Entry | Problem | Fix |
|---|---|---|
| `a2a-async-at-heart` | Still said the lab drives A2A synchronously with "no callback leg on the wire" — WS11/D47 made that false **the day before** | Rewritten around the measurement; status `observed` → `measured` |
| `timeout-budget-stack` | Published `→ remote agent 40s` while the shipped `.env` sets `CLAUDE_ANSWER_TIMEOUT_S=100`, and contradicted itself two sentences later | Chain corrected to 100s, with 40s named as the superseded value |
| `managed-vs-self-hosted` | Carried the pre-measurement **assumption** of ~5–10s managed provisioning, refuted at ~2s on 2026-07-25 | Replaced with the measured numbers; re-opened for sign-off |
| `orchestration-topology` | Leading comment still read "not yet measured — the platform agents are not deployed" after WS8's live runs | Comment corrected; both named preconditions had been met |
| `fabricated-attribution` | No `review:` key at all, despite growing new findings since it was written | `review: required` added |
| `least-privilege-is-identity` | Cited D25, which does not discuss the topic | Refs corrected |
| `antipattern-lens` | Said "Salesforce's MCP inbound is gated beta" — the matrix's `blocked-beta` row is Agentforce as an MCP **client**, the opposite direction | Reworded to the direction the record supports |
| `plan/02-matrix.md` | Said the **AWS→GCP** federation direction was unmeasured; D41 measured it the same day the paragraph was last touched | Corrected; residual gap narrowed to AgentCore-as-caller |
| `config/targets.yaml` | Described `foundry-rest` as "Entra ADC auth" — the exact thing `platforms/foundry/core.py` refuses to do (D39) | Corrected to "explicit service principal" |

**The pattern, now seen three sweeps running:** the durable risk in a lab that
publishes its findings is not that a claim was too strong when written — it is
that the claim stopped being true and nobody re-read it. Two of these were
falsified **by work done in the same 24 hours**, which is the shortest
staleness interval yet recorded and the strongest argument for running the
sweep at the end of a session rather than before a demo.

## Data 360 Zero Copy federation (M10 / WS19) — measured 2026-08-08

First read of the `lab.trace_events` obs store *through* Salesforce Data 360,
after the Zero Copy data stream was created (DLO `A2A_Lab_Trace_Events__dll`,
primary key `hop_seq`, acceleration OFF so rows stay resident in us-east-1).
Queried over the **core REST API** (`/services/data/v62.0/query`) as the
`a2a_lab_obs` client-credentials identity — the same credential and path the
M11 harvest already uses for STDM DMOs, so no new auth. The tenant is in
**eu-central-1**, the Aurora cluster in **us-east-1**, so every row crossed the
Atlantic live (no copy, no ETL):

| Query | Result | Wall time |
|---|---|---|
| Full-table paginated pull (`SELECT` 7 cols, 2 pages of ≤2000) | **2,999 rows**, 957 distinct traces | **7.4s** |
| 5-row `ORDER BY ts_at__c DESC LIMIT 5` | 5 rows | sub-second |

Aggregate shape (computed client-side from the 2,999 federated rows — see the
caveat below on why not server-side): 8 protocols (rest 756, agentforce-api
611, internal 585, a2a 367, mcp 276, agentcore-http 234, managed-agents-api
139, foundry-api 31); status ok 2,828 / error 171; avg latency by protocol
ranged mcp ~1.8s … foundry-api ~21.5s. These match the console's own view of
the same table — **the point of M10: two independent readers, one table, and
Zero Copy means they never diverge.**

**What works and what doesn't, over the core REST API against a federated DLO:**
- **Row `SELECT` (with or without `WHERE`/`ORDER BY`/`LIMIT`) federates cleanly.**
  This is the end-to-end proof the connection, data stream, and query path all
  work.
- **`COUNT()` → `UNSUPPORTED_QUERY`; `FIELDS(ALL)` and `GROUP BY`/aggregates →
  `UNKNOWN_EXCEPTION`.** Aggregation over a Zero Copy DLO is not served by core
  SOQL — it wants the **Data Cloud Query API** (`/api/v2/query`, ANSI SQL) or
  Tableau's own query pushdown. Not a federation fault; a SOQL-surface limit.

**This is NOT the L5.8 headline number.** 7.4s is a REST full-table pull, useful
as a floor. The number WS19 exists to publish is the **Tableau Next dashboard's
end-to-end render** (item 6c) — the true EU→US round trip a business user sees —
recorded here once the dashboard is built.

## WS4 LangGraph pair over A2A fire-then-poll — measured 2026-08-19 (D77/D78)

The binding constraint on Heroku is the router's HARD 30s timeout (**H12**): any
single HTTP request held open past 30s is killed server-side with an
"Application Error" page (`status=503`, `service=30000ms`). A real LangGraph
answer runs 26–40s, so a synchronous request straddling the ceiling dies. Both
WS4 directions dodge it with A2A fire-then-poll (submit returns a task id in
~1s; `tasks/get` is polled to a terminal state), so no single request outlives
30s. Measured against the live `a2a-lab-langgraph` dyno:

| Path | Transport | Result | Wall time |
|---|---|---|---|
| Forward `langgraph-to-agentforce` | A2A submit+poll (browser polls) | `TASK_STATE_COMPLETED`, full answer incl. the Agentforce consult | **41.5s**, zero H12 |
| Forward, same length | **synchronous** `/langgraph-rest/invoke` | killed by the router | **`service=30000ms`** (H12) |
| Reverse `agentforce-to-langgraph` | Agentforce twin → Apex → bridge → Heroku, **bridge polls** | twin returned CRM section + a full LangGraph research section | **45.1s**, zero H12 |
| Reverse transport probe | direct `POST /invoke/langgraph-a2a` on the bridge | `dispatch_mode=async`, 200 OK, 2,751-char report | 9.6s over **10 polls** |

**The 45.1s reverse number is itself the proof of async.** A synchronous
Apex→bridge→Heroku delegation of a 26–40s answer is H12-killed at 30s
(measured: a 32s reverse answer was killed, a 13s one passed). A 45.1s answer
coming back *whole* is only possible because the bridge polled — no single
bridge→Heroku request was held that long. Correlation by trace id is not
available on this path (the Apex invocable mints its own trace id), so the
async claim rests on two independent signals instead: the bridge-log source IP
was the internal ALB (`172.31.x`, the Salesforce callout — not the operator's
public IP), and the wall-clock exceeds the 30s ceiling a sync path cannot.

**Operational note — the Agentforce planner is probabilistic on the reverse.** A
single imperative prompt sometimes *narrates* the delegation ("the external
research agent will now gather…") without actually calling the action, so no
Apex→bridge hop fires. A two-turn session, or phrasing that matches the
account-status topic ("tell me what you know about account X, its opportunities
and cases"), reliably triggers `get_account_summary` + `ask_external_researcher`.
This is Agentforce reasoning nondeterminism, independent of the transport fix —
worth knowing before scoring a reverse run as "the bridge didn't work."

## 2026-10-02 — WS26 Experiment B: Jev unit gate on labelled situations (D82)

`scripts/jev_gate_eval.py` — gate only, 14 situations × 3 units, bands dispatch ≥0.9 / skip ≤0.1; trace `acb632a67e9c4fa5b1c7088c74a3714d`. Situations are AUTHOR-LABELLED (config/jev_situations.yaml) — these numbers measure agreement with the author, not with incident ground truth. Method: plan/17-jev-system-one.md.

| Model | situations | recall | precision | legs saved | wrong skips | uncertain | Brier | median latency | usage |
|---|---|---|---|---|---|---|---|---|---|
| Jev jev-1.13.0 | 14 | 1.00 | 0.57 | 12% | 0 | 36 | 0.1021 | 148 ms | {'input_tokens': 6253, 'output_tokens': 784} |
| claude-haiku-4-5 (baseline) | 14 | 1.00 | 0.57 | 12% | 0 | 25 | 0.1333 | 620 ms | {'input_tokens': 3578, 'output_tokens': 602} |

Repeat run (same day, trace not kept): Jev Brier 0.1027 (Δ 0.0006), Haiku 0.1273
(Δ 0.006 at temperature 0) — every decision identical in both runs for both models.

**Reading.** Neither model made a wrong skip, and on this set the two save the same
12% of legs — almost entirely on the two `none` situations. The difference is in the
middle: Jev put 36 of 42 unit decisions in the uncertain band (every all-three unit
scored 0.73–0.89, under the 0.9 dispatch line), Haiku 25. With dispatch-on-uncertain,
that caution costs nothing in coverage and buys nothing in savings; Jev's lower Brier
says its probabilities sit closer to the labels even where neither crosses a band.
The one-unit situations are where a gate should pay and neither did: the non-needed
units scored 0.2–0.5, above the 0.1 skip line. The bands, not the models, are the
binding constraint — a skip line near 0.3 would have saved one-unit legs for Jev
without a wrong skip on this set, which is a threshold to test on unseen situations,
not to adopt from these 14.

**Live gated fan-out** (`run_fanout.py --gate jev`, invoice-penalty-dispute text,
trace `acc2bb751d75458a801c0d57b1d54bc7`): gate 286 ms; Logistics p=0.33, Commercial
p=0.87, Customer operations p=0.25 — all in the uncertain band, so all three
dispatched and nothing was skipped. Commercial (Foundry, 18.9 s) and Customer ops
(OpenAI on AgentCore, 51.1 s) answered; **Logistics (ADK on Agent Engine) timed out
at 67 s** — the slowest leg of the run was one the situation did not need and Jev
scored low. Coverage 2/3, wall 67.7 s. The concrete cost of a 0.1 skip line: here a
0.35 line would have saved the leg that bounded the turn.

## 2026-10-02 — WS26 Experiment C: Jev calibration on lab wire data (D82)

`scripts/jev_calibration.py run --limit 200 --seed ws26` over `trace_events`; trace `12b33256134942fca5b096a67a4090d1`. 200 hops (185 wire-yes / 15 wire-no). Label = the wire's own verdict (plan/17-jev-system-one.md); the model sees request/response text only. 21 hops where some model disagreed with the wire; 21 adjudicated — 16 for the model, 5 for the wire.

| Model | n | Brier / ECE vs wire | status-ok Brier / ECE | Brier / ECE adjudicated | acc@0.5 adjudicated | acts on (p≥0.9 or ≤0.1) | accuracy when acting | usage |
|---|---|---|---|---|---|---|---|---|
| Jev jev-1.13.0 | 200 | 0.0823 / 0.1599 | 0.089 / 0.1737 | 0.0191 / 0.0938 | 0.99 | 70% | 1.000 | 117,194 in / 4,000 out |
| claude-haiku-4-5 (baseline) | 200 | 0.0823 / 0.166 | 0.0888 / 0.1816 | 0.0333 / 0.0933 | 0.965 | 72% | 1.000 | 81,884 in / 7,891 out |

Usage is from the uncached run (trace `4a42fca2048f4d878eb0b1e5fefa1ccc`); the
recorded run above re-read every answer from the cache to apply the verdicts.
Adjudication is a FIRST PASS by Claude Code against the statement asked, one note
per hop in the local review file — the operator's to overturn.

**Reading.** Against the wire label the two look identical (Brier 0.082 both) — and
both look worse than they are, because 16 of the 21 disputed hops were refusals,
permission requests, clarifying questions, "retrieving now" promises or
assumption-based placeholders that arrived as a completed 200: the wire's `yes`
was wrong, exactly the "check content, not status" case. Against the adjudicated
label Jev's Brier is **0.019 vs Haiku's 0.033**, accuracy 0.99 vs 0.965, and every
decision either model was confident enough to act on (p ≥ 0.9 or ≤ 0.1, ~70% of
hops) was right. The difference is in the middle: Haiku put 5 real CRM answers at
0.15–0.35 and 2 placeholder summaries at 0.75; Jev's only misses were two
real answers at 0.30 and 0.47. Jev's ECE (0.094) is almost all **under**confidence —
everything it scored 0.6–0.9 was in fact an answer — which is the safe direction
for a gate, and means its 0.9 band is conservative on this task, not that it is
miscalibrated toward over-trust. Scope: one statement, 200 hops, 15% negatives
after adjudication (31), general-domain text; and it measures whether an answer
arrived, not whether it was right (plan/17-jev-system-one.md).

## 2026-10-06 — WS26 first hosted gated run (console, D82)

Hosted console `/api/run`, `supplier-disruption-cma`, variant `tool`, dispatch
`sync`, gate `jev`, the scenario's default Rotterdam port-strike situation; trace
`06aa959575ae4195934918ab315fd9d2`, 84.0 s wall.

| unit | Jev p (`noul`) | band | leg |
|---|---|---|---|
| exposure (Vertex ADK logistics, A2A) | 0.89 | uncertain → dispatched | **timed out** 66.4 s (`A2AClientTimeoutError`) |
| commercial (Foundry, A2A) | 0.73 | uncertain → dispatched | ok, 20.0 s |
| customer_comms (OpenAI AgentCore) | 0.84 | uncertain → dispatched | ok, 21.5 s |

One Jev call, 199 ms, `jev-1.13.0`, 449 in / 56 out tokens. The gate saved no
legs and cost nothing measurable: every unit landed between the 0.1 skip and
0.9 dispatch lines — the same cautious middle Experiment B measured on
2026-10-02 (36 of 42 unit decisions uncertain), now seen on the hosted path.
Coverage 2/3: the logistics leg timed out, as the slowest leg did on 2026-10-02;
that is the Vertex leg, not the gate. One run, one situation — an observation,
not a measurement.

## 2026-10-14 — WS27 first recall across sessions (Agentforce concierge, D83)

Concierge v1 over the GA Agent API (client credentials, `bypassUser`), the
`memory_owner` session variable set per persona. Native `context:` flags off,
so the explicit `before_reasoning` → `A2ALabMemoryTurn` → bridge `POST
/memory/turn` path is the only memory route. Driver: a throwaway script with run
`9c030a89`, owner `a2alab-recall-9c030a89` and a control owner
`a2alab-recall-control-9c030a89`.

| session | owner | turn | memory conversation | GetContext returned | concierge reply |
|---|---|---|---|---|---|
| 1 | persona | "favourite tea is lapsang souchong, training for the Porto half marathon in March" | new `a2alab-2f82ee8c3574` | nothing (`contextId` only) | acknowledged |
| 1 | persona | "always answer me in short bullet points" | same | `sourceType: Conversation`, turn 1 verbatim | acknowledged |
| 2 (+90 s, new Agent API session) | persona | "What do you remember about me from before?" | new `a2alab-7080376a6bb6` | `sourceType: Profile`: 1 preference + 2 facts | **all three recalled** |
| 3 | control | same question | new `a2alab-d2f8b12f8904` | nothing | "nothing remembered yet" |

Traces (Aurora `lab.trace_events`): `4a02d79943…` and `c10605919c…` (session 1),
`9845ec4761…` (session 2), `a71af0d95a…` (control).

**Reading.**
- **Cross-session recall works, and it's profile memory.** Session 2 opened a
  brand-new memory conversation, so the facts couldn't have come from that
  conversation's history. GetContext returned the owner's extracted
  `SYS_PROFILE_PREFERENCES` ("prefers responses in short bullet points") and
  `SYS_PROFILE_FACT` ×2. So profile memory is scoped to the owner, not to one
  conversation, at least within one agent. Cross-agent sharing (open question 4)
  is still Phase 4.
- **Within a session the context is raw history.** Turn 2 read back turn 1's
  user message as an `INTERACTIONS` table (`sourceType: Conversation`) before
  extraction had run.
- **Owner isolation holds.** The control persona's fresh conversation returned
  no `userContext`, and the concierge didn't invent any memories.
- **Extraction lag was about 64 s this time, not about 1 s.** The facts are
  stamped `CREATED 20:11:57Z`, against a last ingest at 20:10:53Z and a session
  end about 20:11:00Z. The 2026-10-13 probe saw stamps within a second of the
  write. Two samples aren't a distribution, but the ~90 s wait used here is
  sufficient, and a recall test with a shorter gap could fail.
- **Latency.** `/memory/turn` took 2.5 s on a persona's first turn (three
  lifecycle POSTs, token mint, read, ingest) and 0.6 s on the next turn. A new
  conversation for a warm owner took 1.1–1.4 s. Tenant calls were 150–560 ms
  each. Whole Agent API turns took 4.7–6.4 s, well inside the action budget.
- **Not measured: the reply side.** The bridge ingests only the user's text
  (D83), and every recalled fact here was something the user said. Whether
  Agentforce's replies reach memory through the `AgenticConnector_*` streams is
  still open (WS27 item 9b).

## 2026-10-14 — WS27 memory ECA moved off the admin (D86, plan/18 Phase 0b)

Run-as `a2alab.memory@<org domain>`: Salesforce Integration license, profile
**Minimum Access - API Only Integrations**. The ECA policy now pre-authorizes the
`A2ALab_Memory_Integration` permission set instead of the System Administrator
profile. The check-only deploy accepted `commaSeparatedPermissionSet`, and the
real deploy succeeded.

| Measured | Result |
|---|---|
| Data Cloud User (`GenieDataPlatformStarterPsl` + `GenieUserEnhancedSecurity`) on an Integration user | assigned |
| Context Service Runtime (license + permission set) on an Integration user | assigned |
| Context Service **Admin** license on an Integration user | **refused**: "user license doesn't support it" |
| `verify memory --agent-id A2ALab_Memory_Concierge` as the new user | both legs ok: core token `api cdp_ingest_api cdp_profile_api cdp_query_api`, a360 tenant token `expires_in` 7199 |
| `probe concierge --apply` as the new user, **without** Context Service Admin | create conversation 201, create session 201, add participant 202, add entries 202, GetContext 200 ×3, get conversation 200 |
| `identity_preflight.py` | 5/5 green; the memory user cannot read its own `Profile` (API-only), which no admin can fail to do |
| `ungrant --apply` (PersonalizationUser off the admin) | removed; removing the permission set released `PersonalizationPsl` with it |
| Bridge config redeploy (task definition `:17`); the secret's `SF_MEMORY_RUNAS_USER` is now the integration user | service stable, PRIMARY |
| Concierge recall of the **2026-10-14 persona** (`a2alab-recall-9c030a89`, memory written by the admin-run app), now read through the integration user | "short bullet points… Porto half marathon in March… lapsang souchong"; agent turn 7.0 s. Trace `f1f870e6c726f6777ee5532723d7cdfd`: `/memory/turn` 2717 ms, five tenant calls all 2xx, and GetContext returned the `SYS_PROFILE_PREFERENCES` entry created 2026-10-14T20:11Z |

**Reading.** Context Service Admin is not needed for the runtime memory path:
neither writes nor reads use it. plan/18 had assumed the writes did. The
integration license couldn't hold it anyway, so the minimum bundle is Data
Cloud User plus Context Service Runtime plus the empty gate. Memory is keyed by owner, not by the calling identity, so what the admin wrote
is still recalled after the switch. The `Api` scope was tested 2026-10-15; see below.

## 2026-10-15 — WS27 memory ECA: is the `Api` scope needed? (D86)

The memory ECA was deployed with `RefreshToken, CDPIngest, CDPProfile, CDPQuery`
(no `Api`) and tested as the integration user with a freshly minted token:

| Step | Result |
|---|---|
| Leg 1: JWT bearer → core token | ok, scope `cdp_query_api cdp_ingest_api cdp_profile_api` |
| Leg 2: `/services/a360/token` exchange | **refused**: HTTP 200, `{"error":"invalid_request","error_description":"invalid subject token"}` |
| `probe concierge`, `identity_preflight.py` | fail at leg 2 |

The scope was restored (`setup_jwt_eca.py create memory`) and re-checked green:
both legs, probe 201/201/202/202/200×3/200, preflight ok. **Reading:** `api` is
needed. It is never in the tenant token (the exchange filters to the three
`cdp_*` scopes), but the exchange only accepts a core token that carries it, so
`api` is what authorizes the subject token. The minimum is therefore
`Api, RefreshToken, CDPIngest, CDPProfile, CDPQuery`, the preset as committed.
The hosted bridge was without `Api` for about 2 minutes. No traffic was sent in
that window, and its cached tenant tokens were unaffected.

## 2026-10-15 — WS27 item 9: does the Agentforce reply reach the memory conversation? (D83 → D87)

Two Agent API runs against the concierge (v1, `before_reasoning` hook only),
each with a fresh owner and a control owner. The prompts make the agent produce
content only its REPLY holds: first a codename, then a tea recommendation. The
recall was then asked in a new session. After 120 s, each memory conversation
was read back (`GET …/conversations/{id}` + GetContext).

| Measured | Result |
|---|---|
| `agent_response` entries in either memory conversation | **none**: every entry is a `user_message` |
| Recall of reply-only content in a new session ("which tea did you recommend?") | "I have nothing remembered yet"; the control owner gave the same answer |
| The Agentforce replies in Data 360 | only in STDM `ssot__AiAgentInteractionMessage__dlm` (`Output` rows) under the Agentforce **session** id: no link to the memory conversation, and batch-lagged by hours. The same DMO also holds the memory conversations' `user_message` rows, as their own unlinked sessions |
| `before_reasoning` firing | once per reasoning **pass**, not per turn: 2 of 14 turns ingested the user message twice |
| Effect of the double ingest on extraction | the conversation summary reads "the same request was repeated moments later". Memory learned a repeat that never happened |
| Tenant dedupe: two posts of one entry `id` | both 202; one entry stored (`dupid.py`, probe owner) |
| `after_reasoning:` in Agent Script, and `@system_variables.last_reply` | both compile (`sf agent validate authoring-bundle`, scratch bundle, then on the concierge itself) |

**Reading.** The `AgenticConnector_*` streams do not carry replies into the
agent's memory conversation, so profile and summary extraction only ever see
the user's side. D83's premise that no hook can see the reply was wrong:
`@system_variables.last_reply` exists. A Session Trace replay (D73) is therefore
not needed. The fix is D87: pass `last_reply` from both hooks, with
content-derived entry ids so that re-sends are no-ops. Which reply `last_reply`
holds at each hook (the current one or the previous one) is not documented, and
the v2 run measures it.

## 2026-10-15 — WS27 item 21: which reply does `last_reply` hold? None: it is not the reply (D87 → D89)

Concierge v2 (D87: `agentResponse = @system_variables.last_reply` from both hooks)
published and activated in production, then driven over the Agent API with a
fresh owner. Localised with an Apex trace flag on the agent user and a live
preview of the same bundle (`sf agent preview start --use-live-actions`), whose
plan trace records each step's bound inputs.

| Measured | Result |
|---|---|
| Agent API turn on v2 | `Failure: "I apologize, but I encountered an unexpected error."` on **every** user message; 0 `/memory/turn` hops at the bridge |
| Apex debug log | the `A2ALabMemoryTurn` request binds `userMessage`, `ownerId`, `conversationId`; no statement of the method body runs and no callout is made |
| Live-preview plan trace, `FunctionStep memory_turn` | `INVALID_INPUT: Unable to convert value '{interrupted=false, interrupted_heard_text=null}' to Apex type String for Apex action A2ALabMemoryTurn Variable agentResponse` |
| Where the reply text exists | only `LLMStep.prompt_response`, `PlannerResponseStep.message` and `GuardrailsStep.generatedResponse`; no state variable at either hook carries it |
| Hook order in one turn (v1 `before_reasoning` + a bare `after_reasoning`) | before → LLM → after → output evaluation → before → LLM → after → response: both hooks fire per reasoning pass, and `after_reasoning` runs before the response step |
| v1 reactivated, one turn | answered; two `/memory/turn` calls (one per pass), and both `/entries` posts carry the **same** content-derived id, which the tenant stores once (dedupe row above) |

**Reading.** `@system_variables.last_reply` is voice barge-in state
(`interrupted`, `interrupted_heard_text`), not reply text, so binding it to a
String input fails the turn before Apex runs, and the fail-open Apex never gets
the chance to protect it. "It compiles" was the only evidence behind D87's
premise. No variable a hook can bind holds the reply, so the reply reaches memory
out of band (D89); v1 is active again. D87's other half, content-derived entry
ids, is live and proven on the wire.

## 2026-10-15 — WS27 items 26–29: what does each seam need once it no longer runs as the admin? (D86 → D90)

The six client-credentials ECAs moved to four integration users
(`scripts/integration_users.py`), each app's policy pre-authorizing its own gate
permission set. `identity_preflight.py` ran before and after the policy deploy,
with one capability check per job (D90). Users are named by role. Usernames,
the org domain and ids stay in `.env`.

| Measured | Result |
|---|---|
| Baseline, all six policies on the System Administrator profile | `a2a_lab_app` and `a2a_lab_obs` pass their capability **and** FAIL "runs as a System Administrator". The three Agent API apps' Chatbot-scoped tokens cannot read their own profile, so the token alone cannot tell an admin apart (this is why the check now says "not observable" there). `a2a_lab_tab_embed` with the new `sub` gets `invalid_app_access` — "user is not admin approved", which is the gate working |
| After the deploy, the three Agent API apps as `agentcaller` (empty bundle) | Agent API session OK ×3. Nothing beyond the gate is needed, because the Agent API runs the agent as its own agent user |
| `a2a_lab_app` as `briefs`, with Account + Contact read, brief object CRUD, Task delivery-key field, Edit Tasks, Send Custom Notifications | Account and brief reads OK. Task: `sObject type 'Task' is not supported` |
| + **Access Activities** | Task readable, and createable and updateable by describe. `CustomNotificationType` through REST `/query`: `sObject type ... is not supported` |
| `CustomNotificationType` through `/tooling/query`, same user, no View Setup | 200, the type found. The notification action describe also answers 200, so the writer reads the type through Tooling (`src/briefs/salesforce.py`) and View Setup is not granted |
| `a2a_lab_obs` as `obs` (Data Cloud User only) | DMO query OK. OTel Session Trace API on a session from that query OK |
| `a2a_lab_tab_embed` as `tabembed` (Platform license, Tableau Next Consumer) | JWT bearer + `/singleaccess` OK, run-as profile `Standard Platform User`. Hosted console redeployed config-only: `/api/tableau/frontdoor` 200 as owner |
| Frontdoor URL opened in headless Chrome, then the Tableau Next tab | lands on `/_ui/system/security/ChangePassword`: an API-created user has never set a password. The render is not yet measured |
| LoginHistory, today, per app × user | every mint before the deploy was a non-integration user (the admin). Every mint after it is the app's integration user, and no lab app has minted as the admin since |
| 2026-10-16: an admin-set password (`POST /sobjects/User/{id}/password`) | `LastPasswordChangeDate` set, but frontdoor still routes to ChangePassword (an admin-set password is temporary, and a security question is required). `sf org generate password` refuses users `sf org create user` did not create |
| + the user signs in once and changes its own password | frontdoor routes to `/one/one.app` |
| Hosted inline embed, Tableau Next Consumer only | "We couldn't display this content" (`coerceAuraErrors` in `analytics_embedding/dashboard3p`) |
| + **Data Cloud User** | the inline dashboard renders |
| Console "Open the live dashboard" link (`/lightning/n/A2A_Lab_Traffic`) | opens in the browser session the embed's frontdoor left, so as `tabembed`; its token lists 81 tabs, not this one, and Salesforce reports the page as missing |
| + **`A2A_Lab_Access`** (that tab's visibility only) | the link opens the dashboard tab, as `tabembed` |

**Reading.** Only one seam needed anything the plan did not list: the brief
writer. Edit Tasks does not open Task; Access Activities does. And one Setup-object
read is cheaper to move to the Tooling API than to buy with View Setup. Three apps
need no object access at all, which is why they share one user. For the
Chatbot-only apps the token cannot prove its own run-as, so the evidence there
is LoginHistory, not the preflight. The embed was the last seam proven end to
end (2026-10-16), and it needed three things the plan did not list: a first
password changed by the user itself, Data Cloud User (the dashboard's queries run
as the viewer), and the deep-link tab, because the link lands in the session the
embed left in the browser.

## 2026-10-17 — WS27 Claude behind the generic memory seam, hosted (D91, item 32)

`A2ALab_Memory_Claude` registered (ACTIVE) with Automatic Memory Extraction on;
the faces secret carries the memory identity; faces and console rebuilt and
running the new images. Driver: a throwaway script against `claude-rest-hosted`
with `metadata["memory"] = True` (what the console's Memory toggle sends), as a
throwaway owner `a2alab-recall-smoke-1017` (a lab JWT minted for it).

| Step | Result |
|---|---|
| Local read + write as `A2ALab_Memory_Claude` (before the deploy) | ok: open/read and ingest, no errors |
| Session 1, hosted face, memory on ("teal kayak named Marmalade… summaries as three bullets") | `ok: true`, read 2629 ms, ingest 187 ms; reply acknowledged |
| Session 1's conversation read back (`GET /conversations/{id}?scope=all`) | **both** entries stored: the user message AND the agent's reply, the reply side D89 left open, now ingested at the seam |
| Session 2 (+2 min) and session 3 (+hours), new memory conversations | `ok: true`, `context_chars` 49 (`contextId` only, empty `ontology`); the agent said it had nothing |
| `probe claude --apply` / `probe concierge --apply` | writes 201/201/202/202; GetContext ×3 empty; `get conversation` **404** at +15 s, 200 a few minutes later |
| **Control:** concierge + the 2026-10-14 persona `a2alab-recall-9c030a89` (recalled 10-14 and 10-15) | **empty `ontology`** today, read on a fresh conversation and again minutes later |
| `identity_preflight.py` | all identities ok, `a2a_lab_memory` both legs |

**Reading.**
- **The seam works hosted, end to end.** The per-run flag crosses the faces,
  the verified owner is used, each half stays under budget, and both sides of
  the turn land in the tenant.
- **Recall is blocked tenant-side, not by the seam.** GetContext returns 200
  with an empty `ontology` for every agent and owner today, including the
  persona whose profile memory was recalled on 10-15 by the same code
  (`get_context` is unchanged). Writes are also slow to become readable
  (conversation 404 for minutes, against seconds on 10-13/14). What changed on
  the tenant between 10-15 and 10-17 is not yet known.
- **Next:** re-run the control first; when it recalls again, re-run sessions
  2–3 for the smoke owner. No lab change is needed for that.

## 2026-10-18 — WS27 tenant re-probe, and the native arms built (D84 → D92)

**Re-probe (read-only, then one fresh explicit-arm run).** GetContext now
requires `conversation_id` (400 "Required parameter 'conversation_id' is not
present" without it), so each read uses a fresh conversation id.

| Check | Result |
|---|---|
| Control persona `a2alab-recall-9c030a89` (concierge; recalled 10-14 and 10-15) | 200, `contextId` only, **empty `ontology`** |
| Smoke owner `a2alab-recall-smoke-1017` (`A2ALab_Memory_Claude`) | 200, empty `ontology` |
| `GET /api/v1/agentic/memory` with `ctx-agent-id` (memory CRUD) | **403** "Access forbidden" for both agents, the same as 2026-10-13 without the header |
| Registrations (v67) and the `default` setup | both agents ACTIVE, `isMemoryGenerationEnabled: true`; setup ACTIVE, unchanged since 10-13 |
| `AiParticipantInsight_std__dlm` (+ its chunk/index DMOs) | **0 rows** |
| `memory_arms.py explicit --wait 150`: concierge v1, NEW owner `a2alab-arms-eb12d11f`, plant "dinghy named Silver Glacier" + bullet-point preference | within session 1 the second reply restates the fact (conversation history); **session 2: "I do not have anything remembered about you yet"**; GetContext empty for the persona and the agent-caller user; no insight rows |

**Reading.** Recall is still blocked tenant-side, and it now fails for a fresh
write, not just the old personas. The same protocol recalled all three facts
after 90 s on 10-14. Nothing on the lab side changed between 10-14 and today
(registrations, setup, ECA identity and the v1 path are all unchanged). The
first registration change since 10-13 is `A2ALab_Memory_Claude`, created
2026-10-17T17:55Z. Whether the control went empty before or after that time
is the next question (the bridge's GetContext hops in Aurora would date it;
AWS SSO had expired, so that query wasn't run).

**Native arms (D92).** `A2ALab_Memory_Native_Flag` and
`A2ALab_Memory_Native_Action` validate (`sf agent validate authoring-bundle`, 0
errors each).

| Native-action preview (live actions, admin) | Result |
|---|---|
| Start, `standardInvocableAction://manageUserMemory` with no `source` | refused: "Please specify a source when using an OOTB target" (validate had passed) |
| With `source: "EmployeeCopilot__ManageUserMemory"` | session starts; both turns run the hook with no binding error |
| `manageUserMemory` outputs, both turns | `resultMessage` **"No Agent or User found"**, `wasMemoryOperationPerformed: false`, `userMemoryEnabled: false`, `userMemories` empty |
| In-session "what do you remember?" | correct, but from chat history: `memory_context` was empty |

So the native action needs a published agent before it can be measured.
`userMemoryEnabled: false` may also mean memory is off per user and agent until
`updateAgentMemoryPreference` turns it on; that is to be measured on the
published agent.

**Later the same day: onset dated, and the arms published and run.** With AWS
SSO renewed, the bridge's and adapter's GetContext hops in `lab.trace_events`
date the break. **Correction to the 10-17 and 10-18 readings:** recalled memory
comes back in `userContext` entries, not `ontology`. `ontology` is `{}` even on
a read that recalled (trace `f1f870e6c726f6777ee5532723d7cdfd`, 10-15). Those
readings still stand, because they also saw `contextId` only, with no
`userContext`. `scripts/memory_arms.py` now reports `userContext`.

| Window (hosted GetContext hops) | `userContext` |
|---|---|
| 2026-10-13 19:46Z → 2026-10-16 02:48Z (26 reads) | present on every read of a written owner |
| 2026-10-17 18:23Z → 2026-10-18 20:42Z (8 reads) | absent on every read, bridge and adapter alike |

So the break falls between 10-16 02:48Z and 10-17 18:23Z. That window holds
the D90 ECA-policy deploys (from 10-16 15:31Z) and the `A2ALab_Memory_Claude`
registration (10-17 17:55Z); the traces can't separate them. The memory ECA's
own identity is not the cause: it moved off the admin on 10-14 (D86), and
recall kept working through 10-16.

The native arms were then published, activated and registered, and
`memory_arms.py native-flag native-action` was run (120 s wait, 300 s total):

| Arm | Session 1 | Session 2, new session | Tenant `userContext` (persona, caller username, caller Id) | Insight rows |
|---|---|---|---|---|
| `native-flag` (Silver Otter) | both turns answered in-session | "I do not have anything remembered about you yet" | none ×3 | 0 |
| `native-action` (Silver Lantern) | both turns answered in-session | "I do not have anything remembered about you yet" | none ×3 | 0 |
| Control `a2alab-recall-9c030a89` (concierge) | — | — | none ×3 | — |

**Reading.** All three routes fail the same way: the explicit hook, the platform
flag and the platform action. The native routes don't go through our
registration or our bridge at all, so the fault is in the tenant's memory
pipeline (extraction or retrieval), not in the lab's seam. The next step is
the tenant side: check extraction status and the D90-window changes against
the memory DMOs, and raise it with the Agentic Memory team if neither
explains it.

## 2026-10-18 — WS27 diagnosis: the tenant acknowledges memory writes and does not keep them (defect, not client)

The question was whether recall is blocked by something the lab does wrong, or by
a defect in Data 360 Agentic Memory. All checks ran against the production tenant
as the memory integration user, bound to `A2ALab_Memory_Concierge`.

| Lab-side variable | Checked | Result |
|---|---|---|
| Request shape | GetContext and write hops, 10-15 (recalled) vs 10-18, in `lab.trace_events` | identical params, headers and bodies |
| `conversation_id` on GetContext | git history of `interop.memory.get_context` | sent since the first commit, including on reads that recalled |
| Agent memory generation | v67 `GET agent` + `DataAgenticContextAgent` | `isMemoryGenerationEnabled` true for the concierge and Claude, unchanged since 10-13 / 10-17 |
| Agentic setup | `GET /ssot/agentic/setups/default` | `enabled`, ACTIVE, unchanged since 10-13 |
| Memory user's grants | `PermissionSetAssignment` since 10-15 | unchanged since 10-15 03:07Z; recall worked after that |
| Token | CDP exchange | memory integration user, `aid` = the concierge, data space `default`, same tenant |
| Call sequence | the product team's smoke driver (`#agent-conversation-script-results`) | same five calls; no extraction trigger, flush or close required |

| Controlled probe (fresh owner, explicit preferences) | Result |
|---|---|
| Writes: conversation, session, participant, entries | 201 / 201 / 202 / 202 |
| GetContext, same and new conversation id, at +60 / +180 / +360 s | 200, `contextId` + `{}` `ontology`, **no `userContext`** |
| `GET /conversations/{id}?scope=all` at +6 min and +10 min | **404 "Conversation not found"** |
| Agentic stream counts (Conversation / Message / Insight) before → after | 51 / 51 / 59 → **51 / 51 / 59** |
| A/B: distinct `sessionId`, then `POST …/sessions/{sid}/close` | close 202 `"closed"`; GetContext empty and the conversation 404 at +20 / +90 / +240 s |
| Re-create either conversation id | **201 `created`** again (not 409); owner's conversation list `[]` |

Baseline: on 10-15 the same probe read its conversation back at once (200, above),
and on 10-17 it was readable after a few minutes (404 at +15 s, then 200). Today it
never is. So the service has degraded in steps: extraction stopped first (last
`userContext` 10-16 02:48Z), then storage.

**Reading.** The tenant acknowledges every write, including closing a session it
never stored, and keeps none of them. Retrieval has nothing to return, and old
owners are empty too. No client sequence can fix that. The Setup Audit Trail shows
system-initiated platform changes inside the onset window, none of them ours:
`Customer 360 Data Platform Integration` was converted to the integration
permission set `sfdc_a360` (10-16 22:00Z), standard groups were recalculated with
`Data Space default` removed and re-added (22:02Z), Data Cloud object/field and
record-level policies were regenerated (10-17 01:00Z), there was an org-wide
provisioning push (04:32Z), and new agentic connector DLO fields were created
(07:52Z). The product's own 6-hourly smoke test last produced memory at 10-15
19:00Z, and every run since 10-16 19:00Z has failed with `500 "[AgentConversation]
Failed to create conversation"`. A separate observation: the AiParticipantInsight
stream holds 59 records but has no DLO→DMO mapping, and a `COUNT(*)` on its DLO
scans 59 rows and returns 0 for this identity, so the DMO has never shown rows.

Filed as a defect (the draft is in `build-notes/ws27/agentic-memory-defect-2026-10-18.md`). The
native arms also have `isMemoryGenerationEnabled` false (registration's default),
to turn on before their rerun once the tenant is fixed.

## 2026-10-27 — WS27 rerun, nine days after the defect was filed: still broken, same signature

The explicit route was rerun end to end. The two native arms were not: their
`isMemoryGenerationEnabled` is still false, so a miss there would prove nothing. The
probe was also run directly against the tenant (`setup_agentic_memory.py probe concierge`).

| Check | Result |
| --- | --- |
| Control persona `a2alab-recall-9c030a89` (recalled 10-15), and `a2alab-recall-smoke-1017` | GetContext 200, **no `userContext`** |
| Tenant probe writes (conversation / session / participant / entries) | all acknowledged (`participantsAdded`, 202 `entriesAdded`) |
| Probe GetContext at +5 / +10 / +15 s | 200, `contextId` + `{}` `ontology`, no `userContext` |
| `GET /conversations/a2alab-probe-50071f62` at +15 s and at about +5 min | **404 "Conversation not found"** |
| `memory_arms.py explicit` (run `2b6b2fae`, wait 150 s) | session 1 planted "Ochre Cactus"; session 2: "I do not have anything remembered about you yet"; `recalled: false` |
| Arm tenant reads (persona, caller username, caller Id) | 200, no `userContext` for all three |
| AiParticipantInsight rows since run start | 0 |

**Reading.** Nothing has changed since the 10-18 diagnosis: writes are acknowledged
and not stored, so there is nothing to recall. The lab side is unchanged since then
too. A working demo elsewhere fits a fault in this tenant (or its cell), not in the
feature. Open: set the native arms' extraction on
(`setup_agentic_memory.py extraction native-flag|native-action on --apply`) before
their rerun.

## 2026-10-27 (later) — the Memory API holds what GetContext will not serve, and the close is what extracts

Prompted by the governed-mcp-demo-kit's agent-memory playbook (an internal Salesforce
demo repo; its org's memory worked from 10-23 to 10-26). The kit reads extracted memories
from the **Memory API** (`GET /api/v1/agentic/memory?profile_id&profile_type&category`,
`agent_id` header), not GetContext, and closes every session. Rerun here against the
concierge registration:

| Check | Result |
| --- | --- |
| Memory API, control persona `a2alab-recall-9c030a89`, as Concierge | **2 facts** (Porto half marathon, lapsang souchong) + **1 preference** (short bullet points) — the 10-14 memories are intact |
| Same persona, as `A2ALab_Memory_Claude` | 0 — facts and preferences are stored **per agent** |
| `a2alab-recall-smoke-1017` (never closed) | 0 |
| Fresh probe, two owners, kit's wire shape and ours | create 201, session 201, entries 202, **close 202** |
| `GET /conversations/{cid}` for the probe | 400 without `owner_id`, 404 with it; re-create 201; owner's list `[]` |
| Memory API at +6 min after close | **extracted in both shapes**: a fact about two beehives in Lisbon, a preference for Portuguese |
| GetContext, every variant (incl. `insight_query`, `unfiltered_insights`) | 200, no `userContext` |
| A closed session: more entries, then re-close | 202 `entriesAdded`, 202 `closed`; **re-extracted** at about +7 min (the new fact about a greyhound named Biscuit, as two overlapping facts) |
| New `open_and_read` (as Claude, control persona, no start) | the Concierge's 3 lines; 3.7 s cold, 0.5–0.7 s warm — inside the 8 s adapter budget |

**Reading.** The 10-18 diagnosis was too broad. Extraction works and the store is intact:
what is broken is that conversations are not persisted (so no summary) and that
GetContext serves no `userContext` even while the Memory API holds facts for the same
owner. One gap was ours: no seam ever closed a session, and the close is the extraction
trigger, so every owner written since 10-17 had nothing to extract. The fix (D93) closes
after every write and reads saved memories from the Memory API across the shared agents.

## 2026-10-27 — D93 seam, two-session recall against the live tenant (before deploy)

The D93 helpers (`write_turn`, `open_and_read`) were driven directly from the
operator's machine as `A2ALab_Memory_Claude`, for a fresh owner `a2alab-d93-2145e1a5`.
The hosted bridge and faces are not yet rebuilt: the image build stopped at Docker
Desktop's enforced organization sign-in.

| Step | Result |
| --- | --- |
| Session 1: start, ingest a planted fact plus the reply, close | no errors, 3.0 s |
| Session 2 at +60 s: a NEW conversation, `open_and_read` | no recall, no errors |
| Session 2 at +120 s: another new conversation | **recalled**: two saved facts (a kayak named "Saffron Otter 2145e1a5", paddled on the Tagus), no errors |
| GetContext hops | 200, no `userContext`; `contextId` recorded as `platform_ref` on both |

**Reading.** First recall since 2026-10-16, and all of it came through the Memory API.
GetContext still serves nothing. Extraction took 1–2 minutes after the close, in line
with the ~64 s measured 2026-10-14.

## 2026-10-27 — D93 deployed: hosted recall through the explicit arm

The bridge and the faces were fully rebuilt and deployed (commit `7540607`); both
services are stable, and `/healthz` returns 200 on both hostnames. Then
`memory_arms.py explicit --wait 180` (run `f07c03ca`, persona `a2alab-arms-f07c03ca`):
the concierge's `before_reasoning` hook goes to the hosted bridge's `/memory/turn`.

| Check | Result |
| --- | --- |
| Session 1 | planted "Saffron Lantern" and asked for short bullet points |
| Session 2 (new Agent API session, +180 s) | "Your dinghy is named Saffron Lantern … You prefer answers in short bullet points." **`recalled: true`** |
| GetContext for persona, caller username, caller Id | 200, no `userContext` for all three |
| AiParticipantInsight rows | 0 |

**Reading.** The first hosted recall since 2026-10-16. The tenant's GetContext still
serves nothing, so the recall came entirely through the D93 path: close on write,
then a Memory API read. The two native arms still have extraction off and were not run.

## 2026-10-28 — WS27 item 32: hosted Claude recalls behind the seam, and the first three-arm run with extraction on

**Claude, hosted.** Two turns against `claude-rest-hosted` with the Memory toggle on
(`metadata.memory`) and a locally minted token for the new test user `memprobe`
(owner `a2alab-memprobe`, `listed: false` in `config/users.yaml`). Each turn ran in its
own lab session, so each had its own derived conversation.

| Turn | Memory metadata | Reply |
| --- | --- | --- |
| Session 1: plant "my telescope is named Cobalt Heron efeaa6, I observe from Sintra" | `ok`, `context_chars` 0, read 3.8 s (cold), ingest 0.5 s | acknowledged |
| Session 2 at +150 s, a new conversation: "What do you remember about me?" | `ok`, `context_chars` 111, read 1.5 s, ingest 0.4 s | "…an observer based in Sintra, and you have a telescope called Cobalt Heron efeaa6" — **recalled** |

**Three arms, extraction on.** The two native arms' `isMemoryGenerationEnabled`
was set true at about 11:57Z, and `memory_arms.py explicit native-flag native-action
--wait 180` started at 11:58Z.

| Arm | Session 2 | Tenant GetContext | Memory API (Native agents, every candidate owner) |
| --- | --- | --- | --- |
| explicit (`f81239a6`) | "Your dinghy is named Ochre Falcon … short bullet points" — **recalled** | no `userContext` | — |
| native-flag (`2c66824b`) | "I have nothing remembered yet" — not recalled | no `userContext` | 0 for persona and username; the user **Id** as `profile_id` is refused, 400 "request does not satisfy partitionKeyRules" |
| native-action (`92f4dabb`) | "I have nothing remembered yet" — not recalled | no `userContext` | same |

**Reading.** Claude and Agentforce now share the D93 path, and both recall. The native
routes left nothing in the Data 360 Memory API for any owner they could key to. That fits
the demo kit's claim that GA `context: memory` uses a separate store. This run was
inside the 15–20 minutes a config change can take to apply, so the arms are rerun after it.

**Settled rerun, 15:40Z (about 3.7 h after the flag change), `--wait 300`.** native-flag
(`3bd1c872`) and native-action (`6001d172`) both answer "I have nothing remembered yet".
GetContext shows no `userContext` for the persona, the caller username or the caller Id, and
there are 0 insight rows. The Memory API, as each native agent, holds 0 facts and 0
preferences for the personas and the username, under both `individual` and `employee`.
So the miss is not the settle window. Neither native route writes to the Data 360 Memory
API store that the explicit seam reads and writes, or it writes under an owner key that
this API cannot be asked for.

### 2026-10-28 — GetContext answers per conversation; both filed defects fail to reproduce (WS27, D93)

**Where the idea came from.** The internal demo kit's `AgentMemoryClient.cls` keeps **one long-lived
conversation per owner** (`<prefix>-<ownerId>`) and opens one session per chat. Its comment says
GetContext "only returns memory for the conversation id it is given", so every agent sharing memory
must use the same id. The lab does the opposite. `memory_adapter._derived_conversation` and the bridge's
`/memory/turn` open a **new conversation for every session**, so each session-2 read asked about a
conversation with no history yet. The kit also sets `context: memory: enabled: False` on both of its
agents and does all memory through explicit Apex actions. It is no evidence that the native route works.

**Read-only probe** as `A2ALab_Memory_Claude`, owner `a2alab-memprobe` (the item 32 run, about 3.5 h earlier):

| GetContext `conversation_id` | Result |
| --- | --- |
| session-1 conversation (`…b6404102…`) | 200, `userContext` = `CONVERSATION_SUMMARY`: "…their telescope is named Cobalt Heron efeaa6, and they observe from Sintra" |
| session-2 conversation (`…ddf4f488…`) | 200, `userContext` = that session's summary, the recall included |
| an id never used | 200, `contextId` + `ontology`, **no `userContext`** — the shape filed as the defect |

`GET /conversations/{cid}?scope=all` (it needs `owner_id`, `owner_type` and the `agent_id` header) returns
200 for both conversations, with their entries, and each session is `CLOSED`.

**Reading.** GetContext is not broken. It summarises the conversation it is asked about, and the
lab never asked about one that had history. Conversations persist again. The 10-17/18 non-persistence was corroborated
by the product smoke driver failing in the same window. It is **intermittent, not over**: see the 17:45Z A/B below. `build-notes/ws27/agentic-memory-defect-2026-10-18.md` withdraws the GetContext defect. The same scoping is a
candidate explanation for the native arms' misses: every Agent API session is a new conversation. That is a hypothesis
and has not been tested. It also does not explain why no Memory API facts appear under any owner.

**17:45Z — the D94 probe, and an A/B on the id shape.** The first one-conversation-per-owner write
(`a2alab-o-0e3c…`, session `a2alab-ce93…`, written as `A2ALab_Memory_Claude`) was acknowledged
end to end: conversation 201, session 201, participants 202, entries 202, close 202 `closed`.
GetContext then stayed empty for 7 minutes, and `GET /conversations/{cid}` returned 404. The A/B ran at 17:55Z
with two fresh owners. One had session id = conversation id (the old shape), the other had different ids (D94):

| Shape | GET conversation at +15 / +45 / +120 / +240 s |
| --- | --- |
| session id = conversation id | 404 / 404 / 404 / 404 |
| session id ≠ conversation id | 404 / 404 / 404 / 404 |

The shape makes no difference. The tenant was persisting no new conversation in that window, though the
ones written at about 12:00Z read back fine. So the defect is intermittent. While it lasts, GetContext can
summarise nothing new, and recall falls back to the Memory API facts already extracted (D93).

**~20:00Z — the D94 two-chat proof (after the reboot).** The 17:45Z conversation (`a2alab-o-0e3c…`, owner
`a2alab-d94-f6e80374`, chat 1 as `A2ALab_Memory_Claude`) now reads back 200, with a `CONVERSATION_SUMMARY`
naming the canoe "Indigo Lark" on the Douro. So the earlier 404s were **lag of some hours, not loss**. The
planted key in chat 1 is stored as `[REDACTED_TOKEN]`, so `memory.redact` holds on the live wire. Chat 2 then ran
as the **other** agent (`A2ALab_Memory_Concierge`) in a new session (`a2alab-3578…`) under the same owner:

| Step | Result |
| --- | --- |
| chat 2 `open_and_read`, before any chat-2 write | GetContext `userContext` = chat 1's summary (Indigo Lark): **cross-chat, cross-agent recall through GetContext** |
| chat 2 `write_turn` (green Hilleberg tent "Basalt Wren") | ingest + close acknowledged, no errors |
| Memory API facts, +15 min | Concierge: tent named Basalt Wren, green Hilleberg. Claude: the canoe facts from chat 1 |
| `GET /conversations/{cid}`, +15 min | still lists chat 1's session only. Chat 2's session is not persisted yet |
| GetContext summary naming both chats, polled 15 min | not yet: it waits on the same persistence lag |

**Reading.** The D94 claim holds live. A new chat, opened by a different agent, recalls the earlier chat from the
owner's one conversation. Before D94 that read always came back empty. Extraction runs ahead of conversation
persistence: chat 2's facts were listed while its session was still missing. So D93's Memory API read covers the lag
window. A summary naming both chats is the one check still open. Re-read GetContext for this owner once chat 2's
session appears.

**~20:40Z — native arms, with reads that ask about the right conversation.** Until today `memory_arms.py`'s
tenant reads asked GetContext about a **fresh** `conversation_id`. After D94 that is known to be empty
whatever is stored, so every earlier native-arm "no `userContext`" was uninformative. The reads now ask about
each arm's two **Agent API session ids**. Those are the conversations a per-session native route would write.
They cover every candidate owner (the run persona, the agent-caller username, the caller's user Id). Both arms
ran at `--wait 240`:

| Arm | Session-2 recall | GetContext at either session id, any owner | AiParticipantInsight rows |
| --- | --- | --- | --- |
| native-flag (`A2ALab_Memory_Native_Flag`) | no: "nothing remembered yet" | 200, no `userContext` (6/6) | 0 |
| native-action (`A2ALab_Memory_Native_Action`) | no: "no memories about you yet" | 200, no `userContext` (6/6) | 0 |

**Reading.** The per-session-conversation hypothesis is **refuted**. The native routes write nothing GetContext can
read, not even under the conversation their own session ran in. With 0 Memory API facts (earlier today) and 0
insight rows, the lab's reads find no trace of the native routes in the Data 360 agentic store at all. That fits
the demo kit's warning that GA `context: memory` is likely a separate store (D92). Next is the platform's own
surface for that store (the agent's memory, per user), not more Data 360 reads.

**~23:10Z — D94 deployed (bridge `:20`, faces `:20`, full rebuild), and the summary now spans both chats.** One hosted
`POST /memory/turn` (`bridge-lab`, as `A2ALab_Memory_Concierge`, owner `a2alab-d94-f6e80374`, no id sent) opened a
third session (`a2alab-e9ab…`) inside the owner's conversation. It returned one `CONVERSATION_SUMMARY` covering
**both** earlier chats: the canoe "Indigo Lark" on the Douro (chat 1, Claude) and the green Hilleberg tent "Basalt
Wren" (chat 2, Concierge). The Memory API facts of both agents came back beside it. That closes the one check left open
at 20:00Z. The summary dates the tent at 23:10:33Z, though chat 2 was written at about 20:00Z. So the tenant timestamps
the summarised entry when it finally persists, not when it was ingested, which fits the persistence lag.

**~00:45Z (10-29) — why the native arms never remember: "No Agent or User found".** The Session Trace (WS23, OTel
API) for native-action session 1 (`01a184e1-8971-…`) shows both `manage_user_memory` steps returning
`__action_execution_status__: success` with `userMemoryEnabled: false`, `wasMemoryOperationPerformed: false`,
`userMemories: ""` and `resultMessage: "No Agent or User found"`. The help docs (Salesforce Help, *Agent Memory*,
`ai.agent_memory*.htm`, read 10-28) say what that means:

- Agentforce **Agent Memory** is a store of its own, **per agent and per Salesforce user**: 50 per agent per user,
  plus 50 user-level memories. It is not Data 360 Agentic Memory, which is why no Data 360 read ever saw it (D92).
- It needs three switches: the org's conversational-memory setting (on by default), `context: memory: enabled: True`
  in Agent Script, and, for **Employee agents in Lightning only**, a user opt-in. Other surfaces need no opt-in.
- For **Service** agents, memories key on the **authenticated participant** (User, Contact, Lead or Account:
  `getUserMemories.authParticipantId`). Both native arms are `EinsteinServiceAgent`, reached over the Agent API with
  a client-credentials token, so the session has no authenticated participant, and nothing is ever stored.
- `getUserMemories`, invoked outside an agent session, fails with "Agent context not established". Native memory can
  be read only from inside an agent turn: `GetAgentMemoryPreference`, `getUserMemories`, or the session trace.

**Reading.** The native arms' misses are an **identity gap, not a store or wiring defect.** To test the native route,
the arm needs a session that carries a user: an Employee agent (the run-as user is the memory owner), or a Service
session with a verified participant. Either way the native store stays per agent and per Salesforce user, so it can
never be the cross-platform memory D83/D91 builds on Data 360. It is a within-Agentforce comparison arm.

**~01:30Z (10-29) — the native arms, given a user (D95).** Two routes to a session that carries a user.

*B: keep the Service agent and give the session a user.* Each shape got one `A2ALab_Memory_Native_Action` turn
over the Agent API as the agent-caller. Each was read back from the Session Trace once the spans landed (~1 h lag):

| Session start | `manage_user_memory` output |
|---|---|
| `bypassUser: false` | `userMemoryEnabled: false`, "No Agent or User found" |
| `bypassUser: true` + `$Context.EndUserId` = the caller's User Id (`type: Text`; `Id` is refused, 400 `InvalidTypeIdException`) | the same |
| `bypassUser: false` + `$Context.EndUserId` | the same |

No Agent API lever gives a Service agent's session a participant that Agent Memory accepts.

*A: rebuild the arms as Employee agents.* `A2ALab_Memory_Employee_{Action,Flag}` are the native bundles with
`agent_type: "AgentforceEmployeeAgent"`; `validate` rejects any other value, and any unknown config key. Three
refusals on the way, each with its real cause:

| Step | Refusal | Cause |
|---|---|---|
| `sf agent publish` | `AgentApiNotFound` (404) | the CLI's host fallback hides the real answer. Replaying the POST gives **401 "User doesn't have access to agent"**: an Employee agent must not carry `default_agent_user`. Removing it published v1 |
| Agent API session as the agent-caller, `bypassUser: false` | **412 "No access to Einstein Copilot"** | the token user lacks `EinsteinCopilotUser` |
| Assign `A2ALab_Employee_Agent_User` to the agent-caller | "The user license doesn't allow the permission: EinsteinCopilotUser" | the **Salesforce Integration licence cannot run an Employee agent**, so no D90 identity can |

The arms therefore run as the admin, through programmatic `sf agent preview start|send|end -n <agent>`.
`scripts/memory_arms.py employee-action employee-flag` (wait 120 s, 350 s total):

| Arm | Session 2 recalls the planted name? | `manageUserMemory` (from the preview planner traces) | Data 360 GetContext (admin username and Id × both session ids) | `AiParticipantInsight` rows |
|---|---|---|---|---|
| employee-action | **yes**: "Cobalt Glacier", plus "Probe Employee" from a one-turn preview an hour earlier | `userMemoryEnabled: true`; "I updated the user memory"; 3 memories at 0.95 confidence (canoe, dinghy, Sundays). The bullet-point preference was not stored | `userContext` NONE ×4 | 0 |
| employee-flag | **no**: "I have nothing remembered yet" | no action runs | `userContext` NONE ×4 | 0 |

**Reading.**
- **Agent Memory works once the session has a user.** Agent-scoped native memory recalls across sessions. It is
  written only when something calls `manageUserMemory`.
- **The flags alone write nothing.** `context.memory` and `past_conversations` gave no recall here, even on an
  Employee agent.
- **The native store never reaches Data 360**, under any owner or session id.
- So the native route is a **within-Agentforce, per-user** memory. Its owner is whoever is signed in, which is
  why no non-Salesforce seam can share it. The cross-platform memory stays the explicit Data 360 route
  (D83/D91/D94).

**~02:00Z (10-29) — the Employee arms as a dedicated lab user (D96).** The `employee` lab user
(Salesforce licence, `Minimum Access - Salesforce`) was created by `integration_users.py employee --apply`.
Assigning `A2ALab_Employee_Agent_User` first failed, "The user license doesn't allow the permission:
EinsteinCopilotUser". **The full Salesforce licence refuses it too.** The admin holds it through the
`EinsteinGPTCopilotPsl` (Agentforce (Default)) permission set licence, and assigning that first fixed it.
`setup_jwt_eca.py create employee` (validated check-only, then deployed: 4 components) made the
`a2a_lab_employee` JWT-bearer app with named-user JWT tokens on. The minted token is JWT-shaped. An Agent API
session on `A2ALab_Memory_Employee_Action` with `bypassUser: false` started (200) and answered on the first
try.

`memory_arms.py employee-action employee-flag` (Agent API as the lab user, wait 120 s, 305 s total), then
`memory_arms.py employee-flag --preview` (the admin, through preview):

| Arm (session user, path) | Session 2 recalls the planted name? | Data 360 GetContext (user's username and Id × both session ids) | `AiParticipantInsight` rows |
|---|---|---|---|
| employee-action (lab user, Agent API) | **yes**: "Saffron Falcon" | `userContext` NONE ×4 | 0 |
| employee-flag (lab user, Agent API) | **yes**: "Amber Quokka" | `userContext` NONE ×4 | 0 |
| employee-flag (admin, preview) | **yes**: "Silver Lantern"; the planner traces show no `manageUserMemory` call | `userContext` NONE ×4 | 0 |

**Reading.**
- **A dedicated lab user can run an Employee agent over the GA Agent API.** It needs a Salesforce licence +
  Agentforce (Default) PSL, and a JWT-bearer app issuing named-user JWT tokens. No preview, no admin.
- **Correction to ~01:30Z: the flags alone do recall.** The flag arm's single miss did not reproduce in three
  runs, across both users and both paths. Recall came with no `manageUserMemory` call, so the flag route
  stores and injects memory platform-side. The one miss was the arm's first run after publish; the cause is
  not measured.
- **Neither the bullet-point preference nor any native write reaches Data 360.** No session-2 reply used
  bullets, and every GetContext read is empty. The reading above stands: native memory is per agent and per
  Salesforce user, within Agentforce only.

## 2026-11-02 — WS27 supplier-disruption case memory: Seed passes, Recall unavailable (D102)

The D102 implementation passed Claude's second headless review and was deployed
with a full console image rebuild. The public health check returned 200. All
four supplier-memory registrations were ACTIVE, automatic profile extraction
read back off, and the dedicated memory ECA completed its core and Data 360
token exchanges for every exact agent API name.

Hosted controls passed. An unsigned memory run returned 401, an invalid case
key returned 400, and the memory-Off run completed in 69,792 ms with state
`off`, no memory errors and 3/3 business-unit coverage (trace
`e57ebf20e4b2412881a60379e32399c7`).

The fresh case `ws27-live-20261102` then ran in Seed mode. It completed in
84,780 ms with two nominated and two written observations, no memory errors,
and 2/3 business-unit coverage because the independent Logistics leg failed
(trace `148ef9a05157498b956f10c3ba0f3efb`). The archived memory hops prove that
Data 360 returned 201/202 for both conversation creates, session creates,
participant additions, entry writes and session closes. The two accepted ids
were `obs-9cde147377477c8b` from Commercial and `obs-206673de01c4caa6` from
Customer Operations.

Recall was not promoted to a pass. The unique provenance probe polled for seven
minutes and the hosted case polled for ten; GetContext stayed successfully
empty through the Coordinator and both writer registrations. Raw conversation
reads with `scope=all` subsequently returned 404 through Logistics,
Commercial, Customer Operations and Coordinator, despite the archived write
acknowledgements. The provenance result is therefore **undetermined**, not
NO-GO: there was no context in which the exact id/source could survive or be
lost. The coordinator/specialists/both Recall arms and different-case/owner
controls were deliberately not run because the runbook requires observed
non-empty context first.

The measured boundary is precise: console identity, four-agent preflight,
candidate extraction, Data 360 write calls and honest evidence all work;
conversation persistence/GetContext materialization does not currently expose
the accepted entries. WS27 items 39, 40 and 43 remain open on that external
read boundary.

## 2026-11-02 — WS27 customer continuity passes Claude → OpenAI (D104)

The new customer arm uses an actual unified profile rather than `a2alab-<user>`.
Ryan resolves to demo Contact Maya Chen's `UnifiedssotIndividualAm01__dlm` id;
Ana resolves to Jordan Alvarez as the isolation control. Both a360 exchanges
carry the platform registration as `aid` and the unified customer key as `xid`.

After full faces and console rebuilds, the hosted **Teach Claude** run succeeded
(trace `3faf462162814e8bbc1fa8068270e7df`). Its first GetContext was correctly
empty (`context_chars=0`, 4,223 ms); the turn then ingested and closed in 605 ms.
The input taught three durable details: increasing the supplier API timeout was
already tried, concise checklists are preferred, and rollout must complete in
90 days. Claude separately labelled the Agentforce CRM contribution.

After 45 seconds, the hosted **OpenAI recalls** run passed (trace
`cc08cb64a08746819fed51cae957903c`). OpenAI used its own registration but
Maya's same owner conversation. GetContext returned 281 rendered context
characters in 1,472 ms, and the response's explicit “From memory” section
recalled all three taught details. Its separate “From Agentforce” section
reported the fresh CRM answer. Ingest/close took 615 ms.

The Jordan negative control also passed (trace
`f0a90c0703974d1fac5771f8c62c239c`): a distinct unified owner and conversation
returned `context_chars=0` in 3,736 ms, and OpenAI stated that it had no
remembered rollout constraints before presenting the Agentforce answer. This
proves customer isolation as well as positive cross-agent continuity.

The org's `A2ALab_Memory_Customer360` graph is ready, but the org has no
sub-second/streaming permission-set licence. These runs prove governed profile
identity, Data 360 memory persistence, and cross-platform recall; they do not
claim source-key fast-mode graph serving. DC1 remains the licensed comparison.

## 2026-11-02 — WS27 customer-memory recall can perform a terminal CRM action (D104)

The approved `A2ALab_Research_Assistant_OpenAI` Agent Spec added one bounded
write action: `create_follow_up_case`. The Apex implementation resolves one
exact Account in user mode, performs one user-mode insert, returns safe errors,
and exposes the generated Case number. A queue-routing automation immediately
changes ownership of new Cases, so the first live run inserted Case `00001627`
but its user-mode reread could not see the queued record and returned a false
failure. The fix marks the successful `SaveResult` immediately and uses a
scoped `without sharing` reader for only the generated Case number of those
exact inserted ids; no other Case data is exposed.

The focused Apex suite passed 3/3, including 251-request bulk invocation, with
75% coverage on `A2ALabCreateFollowUpCase`. Live draft acceptance then created
exactly one High-priority New Case on Acme Corp and returned `00001880` in both
the action trace and direct agent response. The published v3 negative test
returned “No Case was created” for a nonexistent exact Account. A delegated
request then created `00001881`; its trace contains only
`create_follow_up_case`, proving the terminal action did not call OpenAI back.

The story boundary is intentional: Claude's teaching prompt stores Maya's
facts/preferences without Agentforce. A later OpenAI turn reads Maya through a
different memory registration, attributes the recalled context, and only then
uses Agentforce when the current user explicitly asks to carry out the CRM
next step. Memory informs the decision; it does not authorize the write.

After the faces and console full rebuild, the revised two-turn hosted story also
passed. **Teach Claude** as Maya (trace `6733d71013594f63a9d79394069142e1`)
read 6,589 characters of existing governed context, stored the completed turn,
and had no Agentforce target in its trace. **OpenAI recalls** (trace
`e927eeddb48f403cb7c207269e6ff6bf`) used the OpenAI registration with Maya's
same unified customer, read 6,967 context characters, and separately invoked
Agentforce. The visible response attributed the recalled constraints and
reported the action result as Case `00002134`; trace metadata marked both
`recalled=true` and `stored=true`.

## 2026-11-03 — WS27 shared case-memory identity replaces platform partitions (D105)

Official governance and Memory API documentation corrected the lab's earlier
interpretation: curated profile facts/preferences belong to the customer and
are filtered by category; they are not inherently separate Claude and OpenAI
stores. The org readiness classifier returned `harmonize: ready`, then
`A2ALab_Memory_Case` registered ACTIVE over
`UnifiedssotIndividualAm01__dlm` with no custom context graph. Automatic
extraction is on for the shared registration and off for the superseded
Claude/OpenAI registrations.

After full faces and console rebuilds, **Teach Claude** passed under the shared
identity (trace `7066fb9c530144bb9e4c026b6e09be5a`). Its only saved-memory
reads were `sys_PROFILE_FACT` and `sys_PROFILE_PREFERENCES`, both through
`A2ALab_Memory_Case`; wrapper evidence reported recalled/stored/ok true, and
the trace contained no Agentforce target.

**OpenAI recalls** then passed through the same registration (trace
`3c87d2977f03482eba133298e003e509`). It made the same two category reads,
reported recalled/stored/ok true, attributed Maya's constraints under “From
memory,” and separately invoked Agentforce to create Case `00002136`. This is
the intended hierarchy: customer → shared case memory → facts/preferences;
Claude and OpenAI remain execution provenance.

No custom graph participates in these results. Salesforce documents additional
GetContext sources as real-time data graphs, so the existing standard
`A2ALab_Memory_Customer360` graph is not attached as a substitute. A Case RTDG
remains a future enhancement after the org receives that capability.

## 2026-11-03 — WS27 Agent Configuration opens inside the A2A Lab app

The `A2A_Lab` CustomApplication now includes Salesforce's `standard-Agents`
navigation item after the targeted check-only deployment and one-component
production deployment both succeeded. The customer-memory Details component
uses the custom app developer name in its route:
`/lightning/app/c__A2A_Lab/n/standard-Agents`. This selects the A2A Lab app and
its Agent Configuration tab together instead of opening the same nav item in
whichever Lightning app the operator used most recently.

## 2026-11-03 — WS27 Agent Configuration cleanup

The live Agent Configuration registry was reconciled against current runtime
references. Eight completed or superseded experiment registrations were
deleted, including all conversations and memories stored beneath them:
`A2ALab_Memory_{Customer_Claude,Customer_OpenAI,Claude,Native_Flag,
Native_Action,Employee_Flag,Employee_Action,Concierge}`. Their definitions
remain in `scripts/setup_agentic_memory.py`, so they can be registered again as
empty configurations if another experiment needs them.

An independent post-delete Connect API listing returned exactly five ACTIVE
registrations: shared customer `A2ALab_Memory_Case` plus the Logistics,
Commercial, Customer Ops and Coordinator Supplier Disruption registrations.
The cleanup added a dry-run-by-default `delete` verb whose applied path sends
the endpoint's required empty JSON body and re-lists the registry before
reporting success.

## 2026-11-03 — WS29 first inbound run: Agentforce native A2A vs the AWS shim

Target `agentforce-a2a-native` (D106) against `agentforce-a2a-shim` (D28). Both
front `A2ALab_Research_Assistant_Script` v5, running as its own Digital Agent
User. Caller: the lab A2A client on the operator laptop, interleaved, using the
same two-sentence protocol question.

| Target | n | median | range | envelope |
|---|---|---|---|---|
| `agentforce-a2a-native` | 3 | 6.0 s | 5.2–7.0 s | 1.0 `Message` (sync), via the pilot gateway |
| `agentforce-a2a-shim` | 3 | 4.3 s | 4.0–4.7 s | shim → Agent API |

- **Token mint:** 0.51–0.73 s per client-credentials mint at the org's My
  Domain. The harness builds a client per call, so each native sample includes
  one mint.
- **Raw JSON-RPC `SendMessage`** (`/a2a/rpc/<bot_id>`): 200 in 3.2 s, returning
  `result.message` with two text parts, the flagged welcome part and the answer.
  A second turn on the returned `contextId` kept the same context, in 4.8 s,
  with no welcome part.
- **Envelopes kept local:** raw envelopes and the extended card are in
  `traces/ws29/` (gitignored).
- **Two lab-client fixes found by the first call, both with tests:**
  `salesforce-cc` needed `requires_response_body` (an async client cannot
  `.read()` inside an auth flow), and a bare `SF_MY_DOMAIN` host now gets
  `https://`.

## 2026-11-03 — D109: the a2a-native channel seam, one consult per paired twin

`af_channel.consult_native` called from the operator laptop, once per platform's own
twin (D25): the same seam the five backends' `ask_agentforce_a2a_native` tools use.
Each call ran through the D27 rider, minted one client-credentials token, and sent one
`SendMessage`. The question was one sentence on what the agent can help a customer with.

| Calling platform → twin | latency | envelope |
|---|---|---|
| claude → `SF_AGENT_ID` | 7.1 s | 1.0 `Message` (sync) |
| openai → `SF_OPENAI_AGENT_ID` | 6.0 s | 1.0 `Message` (sync) |
| adk → `SF_ADK_AGENT_ID` | 9.0 s | 1.0 `Message` (sync) |
| strands → `SF_STRANDS_AGENT_ID` | 5.1 s | 1.0 `Message` (sync) |

- **Each twin answered as itself.** The ADK twin introduced itself as the ADK-paired
  assistant, so the per-platform routing reaches distinct agents rather than collapsing
  onto one.
- **No Task above 5 s.** Every turn ran past 5 s, and each still came back as a
  synchronous `Message` with no `GetTask` hop. The pilot guide's "a Message within 5 s,
  otherwise a Task" did not apply to a blocking `SendMessage` at 9 s. The client's new
  Task fallback (D109) is in place, but the live path stays unexercised (WS29 item 14).
- **Not yet measured:** the console scenarios end to end on the `a2a-native` channel.
  These wait on the hosted runtimes shipping the ECA pair (WS29 item 17).

## 2026-11-03 — D109: the five toggle scenarios end to end on `a2a-native`, hosted

One run per scenario through the hosted console (`POST /api/run`, `af_channel:
a2a-native`, the scenario's default account question), after full-rebuild deploys of the
faces, the three AgentCore runtimes and the ADK researcher, plus the managed agent's
tool update (WS29 item 17). The calls ran as owner. Every run returned 200 with CRM
figures (open pipeline, case load) in the answer.

| Scenario | entry hop | native A2A hop | envelope |
|---|---|---|---|
| claude-to-agentforce (Managed Agents) | 15.9 s | 8.6 s | 1.0 `Task`, `COMPLETED` on arrival |
| claude-aws-to-agentforce (AgentCore sdk) | 16.6 s | 7.3 s | 1.0 `Task`, `COMPLETED` on arrival |
| chatgpt-to-agentforce (faces, openai) | 26.0 s | 8.7 s | 1.0 `Task`, `COMPLETED` on arrival |
| strands-to-agentforce (AgentCore) | 13.3 s | 8.0 s | 1.0 `Task`, `COMPLETED` on arrival |
| adk-to-agentforce (Agent Engine) | 12.4 s | ≈6.3 s † | not captured † |

- **Every model chose the native tool** when the routing block named it (D28). For the
  four runs whose hops reach the lab trace store, the native hop is
  `client → agentforce-a2a-native` (a2a).
- **The ADK twin routing held.** † Agent Engine writes its hops to the container's own
  `/tmp/traces`, so the lab trace shows only the inbound ADK hop. Cloud Logging shows
  the native call: a `GET …/a2a/<ADK twin>/v1/card` for the ADK-paired card, then a
  `POST …/a2a/rpc/<ADK twin>` with a 200 6.3 s later. The envelope is not in the log.
- **Hosted, the native endpoint answered with a Task.** The laptop calls above received a
  synchronous `Message`. These account questions, which run a CRM action, received a 1.0
  `Task` that was already `COMPLETED` inside the blocking `SendMessage`. The A2A client
  records a Task digest (`taskId`, `state`, `artifacts`) and a Message as `{message}`, so
  the difference is in what Agentforce sent, not in our recording. No `GetTask` hop ran.
  The client's poll-a-WORKING-task fallback is still unexercised (WS29 item 14). What
  decides Message vs Task is not established: the question and the twin both differ
  from the laptop runs.

## 2026-11-03 — WS27 D107 customer-memory management deployed by operator override

The operator explicitly skipped the pending round-two Claude review and directed deployment of
Codex implementation commit `8df42f6`. Both required images were rebuilt in a detached clean
worktree, so unrelated working-tree changes were excluded. Faces task definition
`a2alab-faces:28` and console task definition `a2alab-console:142` reached `COMPLETED`; both ALB
health routes returned 200.

Non-destructive hosted acceptance passed: Maya's operator-only management listing returned a
complete 22-row response (trace `1fc33a2849b541f18d1126c506ef049d`), viewer and shared-token reads
returned 403, and a bogus non-governed delete returned 400 without mutation. The deployed UI carries
the manager, normalization badge and stale-chat fork copy. A deliberately stale customer-memory
turn was refused at the face before Claude ran (trace `4b5bc448c6224150b1d432177464b997`).
The console's remote REST client wraps the face's `StaleMemoryGeneration` HTTP 500, so that hosted
result lacks the direct-adapter `error_code`, but the error text requires a new chat and the old
platform session cannot execute.

No destructive Maya/Jordan reset was run for smoke. The supported `sys_PROFILE_FACT` marker
lifecycle and prompt filtering had already passed against `a2alab-memprobe`, with cleanup, under
trace `e3c30627c7f945a99a54b6e7535f20a3`.

## 2026-11-03 — D107 reset count-drift hotfix deployed

Trace `bbc1c17a0c79434bb7696c12c438521e` explained the reported reset failure: the Memory API
returned all 22 fact entries beside undocumented `totalCount: 1`, and one preference beside
`totalCount: 0`. The previous equality guard therefore called a complete row set incomplete. The
published Read Memories contract defines `memories[]` and no paging input; the hotfix retains the
extra count for diagnosis, accepts under-counts, and still refuses a reported value greater than
the returned rows.

Exact clean source `1253cd1` was full-rebuilt into faces `a2alab-faces:29` and console
`a2alab-console:144`; both rollouts completed 1/1 and both ALB health routes returned 200. A
read-only hosted acceptance then returned `complete=true`, zero curated Maya facts/preferences,
and a valid reset generation (trace `dbff59487c644796a697631582794b61`). The two customer-memory
scenario documents both returned `default_memory: on`; Run All remains explicitly memory-off.
No additional delete/reset was issued by the acceptance probe.

## 2026-11-03 — D107 generation isolation accepted live

Data 360 re-materialized deleted profile facts from retained conversation history, including rows
created after the earlier reset marker. The final implementation therefore treats a valid reset
generation as a source boundary: `sourceType: Profile` context and the saved profile-category merge
are suppressed, while marker-derived `sourceType: Conversation` remains eligible. The management
panel still lists re-materialized rows for honest curation.

The final Start fresh returned `ok=true`, `complete=true`, an exact valid new marker,
`profile_memory_suppressed=true`, and no errors even though two profile rows were immediately
visible again (trace `13202e8bfc704b319a574a0dd15a23de`). The first Claude teaching turn in
that generation then returned `context_chars=0`, `recalled=false`, `stored=true`,
`profile_memory_suppressed=true`, and `normalized=false` (trace
`91aa0a885567d41f16d27bcf5157c3b1`). This is the intended first-run badge combination: stored
without recalled. Console ECS task `a2alab-console:149`, image digest
`sha256:79974e6542a7b95e3f96bc0607f6745c38398995ea92a72e9e493bc4dc4bb1d3`, reached stable 1/1
with ALB health 200; faces remained on the accepted generation-isolation image
`sha256:c77ce2229bc84bf845880ee75a529c00855b61221703081ca24f8d517c878c07`.


## 2026-11-04 — Scheduled Brief Delivery: 27 terminal failures traced to missing Task FLS

The console's Scheduled Brief Delivery pane showed 88 delivered, 0 retrying and **27 failed**. Every
failure was the same Salesforce 400: `No such column 'WhatId' on sobject of type Task` (INVALID_FIELD)
on the delivery-keyed Task upsert. The brief record itself was written in each of these sessions;
only the follow-up Task failed. Root cause: the D90 run-as move to `a2alab.briefs` without FLS on
standard Task fields. The fix is the D90 follow-up in plan/00-decisions.md. A check-only validate of
the permission set against the org succeeded. The production deploy and the requeue of the 27
sessions are operator steps. Record the replay outcome here when they run.

**Replay outcome (2026-11-05).** The permission set deployed to production, and
`identity_preflight.py` then passed all seven identities, including the new field-level check on
the brief writer. The hosted watcher `a2alab-briefs` was scaled to 0. `python -m briefs
--requeue-failed` ran against the Aurora ledger and re-armed **28** sessions: the 27 above plus
that morning's daily run, which failed the same way before the deploy. The watcher was then scaled
back to 1. It served the sessions one at a time from 18:35 to 22:40 UTC. The first four logged
94–602s each, with 7–10 web lookups and 0 failed calls.

Measured in the org afterwards:
- **All 28 requeued sessions now have their delivery-keyed Task.** That is 28 Tasks, one per
  session id, and none is duplicated.
- **21 existing `A2ALab_Account_Brief__c` records were overwritten.** These are the records
  created 2026-10-16 through 11-05. Each now holds that day's re-researched content and has
  `Brief_Date__c` = 2026-11-05. The upsert matched the delivery key, so no duplicate was created,
  but the original daily briefs were replaced.
  - Cause: each resumed session ran its research again and issued a NEW `save_account_brief`
    call. Calls are keyed by `tool_use_id`, so the kept `calls` map does not cover a new call.
  - So the D90 follow-up's "a save that already landed is never re-written" holds per call, not
    per session.
- **7 brief records were created new.** These are the oldest sessions, and none of them had a
  prior brief record. So the earlier statement that "the brief record itself was written in each"
  was true for only 21 of the 28.

The per-session watcher log totals after the fourth session were not collected, because the AWS
SSO session expired. The Salesforce counts above are the record of this replay.


## 2026-11-05 — Real-time data graph probe: the graph serves real-time lookups, but its CRM input is batch

**Question.** Does the A2A Lab org have a real-time data graph (RTDG), and are its lookups served
from the real-time layer? D105 had recorded that the org lacked the capability.

**Inventory** (`GET /ssot/data-graphs/metadata`). Five graphs, all `Ready`.
`A2ALab_Memory_Customer360` (Unified Individual AM01 → Unified Link → Individual → Contact Point
Email) is `type: realtime` with the real-time toggle on, CRM and Ingestion API processing on, a
30-minute session window, and a 30-minute full batch refresh. The switch to real-time happened on
2026-11-04, and the graph was edited again at 01:49 and 02:50 GMT on 2026-11-05. The four
auto-provisioned `Agentic*` graphs report `isRT: true` with the toggle off.

**The lookup reads the real-time store.**
- `GET /ssot/data-graphs/data/A2ALab_Memory_Customer360/{unifiedId}` returns the nested profile as
  one HTML-entity-escaped `json_blob__c`. Consumers must `html.unescape` it before `json.loads`.
- Adding `?live=true` is refused by the query service with "Live lookup is not supported for real
  time DGs". Live lookup is the standard-graph mode.
- At 03:07Z the lookup returned a Contact Title edit, at both the unified root and the nested
  Individual, while both batch tables still held the old value: the identity-resolution output
  `UnifiedssotIndividualAm01__dlm` and the graph's VALUE DMO (`last_refreshed_on` null,
  `version 0`).
- Each graph node has its own `STREAMING` fragment transform, plus one `BATCH` transform. The
  Individual and Contact Point Email streams run continuously. The unified-root and link streams
  have been idle since 2026-11-04 11:19, because they only have work when identity resolution
  changes those tables.
- So a source-field edit reaches the graph without identity resolution. A new or merged person
  would not appear until identity resolution runs.

**Freshness is bounded by ingestion, not by the graph.** Three reversible Title edits to a
non-demo Contact; all values were restored.

| Run | CRM write → `ssot__Individual__dlm` | CRM write → graph lookup |
|---|---|---|
| 2026-11-04 23:44Z | (overwritten before it could be timed) | not seen within 180 s |
| 2026-11-05 02:39Z | ≈ 3.5 min | not seen at 5 min; present by 27 min, ahead of both batch tables |
| 2026-11-05 19:54Z (baseline read first) | not seen within 480 s | not seen within 480 s |

These delays are the CRM connector's ingestion cadence, which is expected behaviour. The
`Contact_Home` stream (`GET /ssot/data-streams`) is `refreshConfig.frequency.frequencyType: BATCH`,
as is every `SalesforceDotCom_Home` stream: CRM data reaches Data Cloud on a fixed schedule of
about 10 minutes. Every measurement above fits inside one such window. The graph is not the slow
part.

**What the API does when building a graph** (recorded so the next attempt does not rediscover it):
- `POST /ssot/data-graphs` needs `type: "REALTIME"` (uppercase), even though GET returns
  `realtime`. It also needs `primaryObjectName` and `isKeyColumn` on every field. The parser
  reports the position *after* the bad token.
- The created graph (`A2ALab_RTDG_Probe`, a single `ssot__Individual__dlm` node, made twice) was
  registered with **no streaming or batch transforms**. It went to `status: error` about four
  minutes later, and every lookup returned 404. The UI-built `Customer360` graph does have its
  transforms and its `dayZero*` mapping. The probe was deleted.
- `sf api request rest -X DELETE` fails with "No 'mode' found in 'body' entry". It works through
  `--file` with a Postman-style request (`"body": {"mode": "raw", "raw": ""}`).

**Conclusion.** The org supports real-time data graphs, and `Customer360`'s lookups are served
by the real-time layer. For CRM-sourced data, end-to-end freshness is bounded by the CRM
connector's ingestion schedule (about 10 minutes). That is the expected behaviour, not a
misconfiguration; second-level freshness applies to sources that stream into Data Cloud, such as
the Ingestion API.

## 2026-11-05 — Attaching a data graph to an Agent Configuration: what GetContext returns (D115)

The question: when `A2ALab_Memory_Customer360` (a real-time graph rooted on
`UnifiedssotIndividualAm01__dlm`) is attached to an Agentic Memory registration, does GetContext
return it to the calling agents (Claude, OpenAI), and how do the registration's settings change
what they get? The test was read-only on the demo path. The faces' registration
(`A2ALab_Memory_Case`, constant in `src/interop/memory_adapter.py`) was never changed. Sibling
registrations served as the experimental arms. Script: `scripts/graph_context_probe.py`; arms in
`scripts/setup_agentic_memory.py` (`case-graph`, and `case-twin`, which was deleted afterwards).
Raw bodies are under `traces/graph-probe/` (gitignored: they hold CRM profile data).

**Arms** (v67 `GET /ssot/agentic/agent/{name}` + `DataAgenticContextAgent` row):

| Arm | Registration | Profile DMO | Graph | Extraction |
| --- | --- | --- | --- | --- |
| A | `A2ALab_Memory_Case` (live, faces) | **none declared**; `ProfileObjectList` is null | none | on |
| B | `A2ALab_Memory_Case_Graph` | `UnifiedssotIndividualAm01__dlm` | `A2ALab_Memory_Customer360` | off (on briefly to isolate) |
| C | `A2ALab_Memory_Case_Twin` | none (A's live shape) | none (then PATCHed to add both) | off |
| D | graph with no profile DMO | refused at registration | | |
| E | `A2ALab_Memory_Case_Graph_Ind` | none (Individual root) | `AgenticIndividual` (platform-made) | off |
| F | `A2ALab_Memory_Case_Graph_Plat` | `UnifiedssotIndividualAm01__dlm` | `AgenticUnifiedIndividual` (platform-made) | off |
| G | `A2ALab_Memory_Case_Graph_RT` | `UnifiedssotIndividualAm01__dlm` | `RT_UnifiedIndividual` (operator-made) | off |

E, F and G were added on 2026-11-06 (05:30–05:40Z) to isolate why B serves nothing. The graphs
compare as follows (`GET /services/data/v66.0/ssot/data-graphs/{name}`):

| Graph | Root | Made by | Real-time toggle | Record caching disabled | Served (arm) |
| --- | --- | --- | --- | --- | --- |
| `A2ALab_Memory_Customer360` | AM01 unified | operator | on | yes | no (B) |
| `RT_UnifiedIndividual` | AM01 unified | operator | on | no | no (G) |
| `AgenticUnifiedIndividual` | AM01 unified | agentic setup | off | yes | **yes** (F) |
| `AgenticIndividual` | `ssot__Individual__dlm` | agentic setup | off | yes | **yes** (E) |

**Results.**

| Read (Maya; Jordan in brackets) | A | B | C |
| --- | --- | --- | --- |
| Memory API `sys_PROFILE_FACT` / `sys_PROFILE_PREFERENCES` | 11 / 1 (7 / 1) | 0 / 0 (0 / 0) | 0 / 0 (0 / 0) |
| GetContext `userContext` sourceTypes | Conversation ×2, Profile | Conversation ×2 | Conversation ×2 |
| GetContext `ontology` | `{}` | `{}` | `{}` |
| GetContext median latency | 240–410 ms | 200–400 ms (first read ≈1 s) | — |

| Read 2026-11-06 (Maya) | A | B | E | F | G |
| --- | --- | --- | --- | --- | --- |
| `userContext` sourceTypes | Conversation ×2, Profile | Conversation ×2 | Conversation ×2, **Profile** | Conversation ×2, **Profile** | Conversation ×2 |
| `Profile` entry length (chars) | 1195–1244 | — | 1193 | 1447–1496 | — |
| `Profile` entry content | curated `SYS_PROFILE_FACT` / `PREFERENCES` | — | graph record (TOON) | graph record (TOON) | — |

Jordan got no `Profile` entry on any arm except A's curated one, which is empty for him today.

- **Arm B's graph never reached GetContext.** B returned no `Profile` entry in `userContext` on
  16 reads spread over 30 minutes (22:09–22:39Z). `ontology` was `{}` throughout, but that was the
  wrong field to watch (see the code reading below). The lookup itself works:
  `GET /ssot/data-graphs/data/A2ALab_Memory_Customer360/{xid}` returns Maya's record (760 bytes:
  Unified Link → Individual → Contact Point Email). Reading B with `owner_id` set to the unified
  id, the Individual id, or the Unified Link's source record id gave no `Profile` entry with any of
  them. The attachment is stored on both surfaces (`configuration.contextDataSources.dataGraphs`
  and `DataAgntcCntxtAddlDgLst`). It is not served.
- **Where the graph would appear: service code** (`d360-personalization/decisioning-pipeline` on
  git.soma, sha `864b9bd`, read 2026-11-05):
  - **Plain reads fetch the graph.** A read with no `purpose_id` resolves to the default request,
    which carries the `CUSTOM_PROFILE` need "to preserve backward compatibility". The request is
    also treated as initial (`ContextMetadata.java`). So `FastContextRequestHandler.fetchAdditionalDatasourceData`
    runs whenever `owner_id` is set and the agent config lists additional graphs. The plain reads
    the faces make already qualify.
  - **The config path.** `AgentConfigLoader` fills `additionalDatasourceDgs` from the realtime
    management service's `GetAgentConfiguration` response
    (`getAdditionalDatasources().getDgsList()`, by graph name). That service is outside this repo,
    so whether our registration's `contextDataSources.dataGraphs` arrives there is not visible from
    here.
  - **The lookup.** `AdditionalDatasourceSupplier` calls realtime gRPC
    `getDgInstance(dgTypeId=<graph name>, id=owner_id, resolveId=true)`. A failure is logged and
    turned into null, so a failed lookup and an empty one look the same on the wire.
  - **The response.** `AdditionalDatasourceToonContextComposer` converts each record to TOON text
    and adds it with `addProfileContext`. **Graph data lands in the `userContext` `Profile` entry,
    not in `ontology`.** `ontology` is filled only by the reserved `ontology` result.
  - **`mode` and `token_budget` are ignored.** `ContextRestController` reads neither, so the reads
    that set them were plain reads.
  - **Conclusion.** B's missing `Profile` entry means `additionalDatasourceDg` came back empty.
    Either the registration's graph is not in the config the service loads, or `getDgInstance`
    resolves nothing for these ids. The service writes both counts to its own logs
    (`configured_additional_datasource_dgs=N`, `additional_datasource_results=N`), and only the
    product team can read those logs.
    *Answered 2026-11-06 by arms E–G:* the config does arrive, because E and F are registered with
    the same body and serve. It is the lookup that resolves nothing for B (see "identity" below).
- **What the product's own callers do** (git.soma, read 2026-11-05):
  - **An internal product demo sends the same body we do.** Its agent registration path registers graphs as
    `configuration.contextDataSources.dataGraphs: [{"name": ...}]` with no profile DMO. So our
    registration shape is not the difference.
  - **It reads with a different kind of owner.** The demo's `owner_id` is the signed-in
    Salesforce User id, which makes it an employee, User-rooted
    case. Ours is a customer graph keyed by a Unified Individual.
  - **The QA fit suite never attaches a graph.** The internal fit suite always creates agents with an empty
    `dataGraphs`, and marks the element type "unverified". No product test we could find covers
    a customer-keyed graph reaching GetContext.
- **A graph's root must be a declared profile DMO.** Registering D returned `INVALID_API_INPUT`:
  "The data graph must be rooted on User, Individual, or a Unified DMO declared in profileDmos
  (UnifiedIndividual__dlm)". A registration with no profile DMO therefore defaults to
  `UnifiedIndividual__dlm`, and that is how the live `A2ALab_Memory_Case` runs, not over AM01.
- **Curated memories belong to the registration, not to the customer.** C has A's exact live
  configuration and listed none of Maya's 11 facts. A synthetic fact written through C was then
  listed by C and not by A. B with extraction switched on still received no `Profile` row. Only
  `Conversation` summaries are shared across registrations, which is what the Agent Config dialog
  says ("same access to session and summary data"). This answers plan/18 open question 4.
- **Configuration can be changed in place without losing memories.** A v67 PATCH of
  `{label, configuration: {profileDmos, contextDataSources}}` on C was accepted, and C's synthetic
  fact was still listed immediately and 150 s later.
- **A new registration takes about 2.4 minutes to reach the tenant.** Until then, tenant calls
  return 404 "Agent not found", although the core API already reports `ACTIVE`.

- **The attached-graph path works: E and F serve the graph record.** Two new arms with no
  memories of their own and extraction off returned a `Profile` entry for Maya. The entry is the
  graph record as TOON text. F's entry, abridged:
  ```
  UnifiedLinkssotIndividualIr1[1]:
    - SourceRecordId: <owner_id>
      UnifiedRecordId: <a different unified id>
      Individual[1]:
        - Id: <owner_id>
          Conversation[1]{ConvInitiatorIndividualId,isUserInitiated,...}: ...
          AiAgentSession[2]{SessionOwnerId,...}: ...
          AiParticipantInsight_std[0]
  ```
  That confirms the code reading: the record comes back in `userContext` as `sourceType: Profile`,
  and `ontology` stays `{}`. No memory leaked across registrations either. E and F list
  `AiParticipantInsight_std[0]`, and none of A's case facts appear.
- **What E and F serve is the memory pipeline's own Individual, not Maya's CRM record.** The
  `Individual.Id` in F's record equals the `owner_id` the faces send, and its `Conversation` and
  `AiAgentSession` rows come from `AgenticConnector_*` data sources. The memory API wrote that
  Individual itself, from `owner_id`, the first time it opened Maya's conversation. That
  Individual is unified into its own profile, a different id from the CRM-backed AM01 profile
  that `owner_id` names. The service looks the graph up with `resolveId=true`, which treats
  `owner_id` as an Individual id and resolves it to that profile. The REST lookup on
  `Customer360` and `RT_UnifiedIndividual` finds no record at the resolved id. It finds Maya's
  CRM record only at the AM01 id the faces send, which the service never uses as the key. So B
  and G fail because of **identity**: the key the service resolves to is not a profile those
  graphs hold.
- **The real-time toggle is the only setting that separates the graphs, and it goes with who made
  them.** All four have the same root. The two that serve are platform-made with the toggle off.
  The two that don't are operator-made with the toggle on. Caching is not the cause: the two
  failing graphs have opposite caching settings. The identity explanation covers B and G without
  the toggle. Separating the two would need an operator-made graph with the toggle off, whose
  record is keyed on the pipeline's own Individual.
- **Changing the kind of `owner_id` does not help** (2026-11-06, 06:01–06:17Z). For three owners
  (Erin Walsh's CRM Individual id, Erin's AM01 unified id, and Maya's CRM Individual id), a
  conversation was opened on each of B, E, F and G, then each arm was read every 60 s for 15 min:

  | owner_id sent | resolves to (F's `UnifiedRecordId`) | B (`Customer360`) | G (`RT_UnifiedIndividual`) |
  | --- | --- | --- | --- |
  | Erin, CRM Individual id | a new provisional id | empty | root `Id` only |
  | Erin, AM01 unified id | another new provisional id | empty | empty |
  | Maya, CRM Individual id | a new provisional id | empty | empty |

  E and F served each owner's pipeline Individual and its sessions on every read. B never served
  anything. The pipeline's Individual has the same `Id` as the CRM Individual when `owner_id` is
  the CRM id, yet E's record carries none of the CRM Individual's fields. The two stay separate
  records, from different data sources (`AgenticConnector_*` against `Salesforce_Home`).
- **Why the pipeline's Individual never joins the CRM profile.** AM01 has one match rule, exact
  normalized email. The pipeline's Individual has no email, so real-time resolution gives every
  owner a new profile. The batch `ssot__Individual__dlm` holds only the 146 `Salesforce_Home`
  Contacts. The pipeline's Individuals exist only in the real-time layer, so a batch
  identity-resolution run never sees them. The REST lookup confirms the split for Erin: `Customer360`
  holds her CRM profile (name, title, email) and has no record at the provisional id, while
  `RT_UnifiedIndividual` holds both ids.
- **An AM01 rule matching on Individual Id is refused** (2026-11-06). The PATCH adding an
  `Exact Individual Id` rule (`ssot__Individual__dlm.ssot__Id__c`, exact) returns `INVALID_INPUT`:
  "criteria are too weak". Individual Id is not a match key on its own, and the pipeline's
  Individual carries nothing else to match on (no email, name or party identification). AM01 is
  unchanged. The other route is an Individual-rooted CRM graph, which needs no unification (that
  is why E works). This org has no data-graph metadata type, so it is a Data Builder or Data Kit
  build.
- **The same Contact resolves to two unified ids, one real-time and one batch.** A re-read at
  06:50Z (arms B, F, G; Erin and Maya by Contact id) matched the 06:17Z reads. F's TOON shows the
  real-time link `UnifiedLinkssotIndividualIr1` mapping Erin's Contact to a provisional unified id.
  Batch AM01 maps the same Contact to her CRM profile. G serves the provisional id's root `Id` and
  nothing else, and B serves nothing. So the graphs are read; they are read at the wrong profile.
  An internal product demo did get a CRM-rooted graph (rooted on Unified Individual) back as the
  `Profile` item, with `owner_id` = the Contact id and `owner_type=individual`. The difference
  between that demo and ours is not yet known. One candidate is a reported real-time issue: a CRM
  event can create a real-time identity before the lakehouse ID-map sync. The lookup then stays
  on the session cache, with no lakehouse fallback, for up to about 24 h. Re-read the same owners
  after 2026-11-07 06:00Z: if the link moves to the batch unified id, B should serve Erin's CRM
  record.
- **The two graph slots in Edit Agent are one list.** The product team describes them as data
  for external users (Individuals / Unified Individuals) and for Employees (Users). The governance
  doc uses the same words: `xid` is "the Individual ID of the end user (external customers) or the
  user ID (internal employees)". The UI stores both as one `contextDataSources.dataGraphs` list
  (max 2), so the runtime cannot tell which slot a graph came from. "External user" means the
  customer (`owner_type=individual`), not an Experience Cloud user. Engineering also says, on
  Slack: an attached graph "serves profile attributes but never carries memory insights",
  `profileDmos[].associatedDataGraph` is not read by GetContext, and a separate `unifiedProfileDGs`
  key, when set, is preferred over `AgenticIndividual`.
- **REST and the service's lookup disagree.** The REST lookup returns `ITEM_NOT_FOUND` for both
  platform graphs at every id we tried, including the resolved id. Yet the service read them.
  Use GetContext to verify a graph, not the REST lookup.
- **Governance probe (2026-11-06, `scripts/memory_governance_probe.py`, run `5afef5f575`, plus a
  Contact-id variant).** Each test wrote one fact and deleted it again afterwards.

  | Test | Result |
  | --- | --- |
  | Save through `A2ALab_Memory_Case`, read through the same registration | visible after 0.3 s |
  | Same fact, read through `A2ALab_Memory_Case_Graph_Ind` | not visible after 300 s: **registration-scoped** |
  | Read owner P with a token whose `xid` is owner Q (synthetic ids) | 200, **fact returned** |
  | Read Erin's Contact with a token whose `xid` is Maya's Contact, or a synthetic id | 200, **fact returned** |
  | Read with Maya's token and no `profile_id` | 400 "does not satisfy partitionKeyRules" |
  | GetContext for P with Q's token | 200, empty (P has no conversation, so inconclusive) |
  | Token exchange for an unregistered `aid` | refused, `access_denied` |
  | Delete, then list | gone |

  The decoded a360 token carries `custom_attributes` = {`xid`, `aid`, `is-internal: true`,
  `dataspace`, `user-id`}. So `aid` gates the exchange, but `xid` does not restrict which
  `profile_id` the Memory API returns for an internal caller. The governance doc's "a mismatched
  identity returns no data" did not hold for this identity (D115).
- **GetContext `mode=deep` adds nothing here (2026-11-06, Maya, `A2ALab_Memory_Case`).** The
  internal usage guide documents `mode=fast|deep`, where deep means "LLM agent assembles
  query-driven context", plus `query`, `token_budget` and `latency_sensitivity`. Here are the four
  reads:

  | Read | `userContext` |
  | --- | --- |
  | Baseline (no mode) | Conversation, Conversation, Profile (3,860 bytes) |
  | `mode=deep` + `query` | the same three entries, reordered, byte-identical sizes |
  | `mode=deep` + `token_budget=800` | the same, so the budget was not applied |
  | `mode=fast` + `insight_query` | the two Conversation entries only: Profile dropped, no search hits |

  This fits the empty search indexes below. Nothing query-driven reaches the prompt on this
  tenant.
- **The memory back end, read headlessly (2026-11-06).** Eight `AgenticConnector_*` Ingestion API
  streams, one per memory object (Conversation, AiAgentSession, AiAgentSessionParticipant,
  AiAgentInteraction, AiAgentInteractionMessage, AiAgentInteractionStep, AiParticipantInsight,
  Individual). Six of their eight lake objects hold **0 rows**, while
  `ssot__AiAgentInteractionMessage__dlm` holds 1,446, `ssot__AiAgentSession__dlm` 543 and
  `ssot__AiAgentInteractionStep__dlm` 3,305. The two exceptions also fall far short of their DMOs:
  Interaction holds 97 against 1,443, and SessionParticipant 232 against 2,221 (live read,
  2026-11-06 07:3xZ). The real-time layer writes the DMOs directly, so neither a stream's "Total
  records" nor its lake object measures what memory holds; the DMO does. The console's Memory Back
  End section reads these counts live (`src/observability/memory_backend.py`). Two HYBRID search indexes were created with the agentic
  setup:

  | Index | Source DMO · field | Embedding | Chunk / vector DMO | Rows |
  | --- | --- | --- | --- | --- |
  | AI Agent Interaction Message | `ssot__AiAgentInteractionMessage__dlm` · `ssot__ContentText__c` | multilingual-e5-large | `AI_Agent_Interaction_Message_chunk/_index__dlm` | 0 |
  | AI Participant Insight | `AiParticipantInsight_std__dlm` · `InsightPayloadTxt__c` | e5_large_v2 | `AI_Participant_Insight_chunk/_index__dlm` | 0 |

  Both use 1024 dimensions, HNSW (M=64, efConstruction=2000), cosine, and 512-token passage
  chunks. Both are READY but were refreshed only once, on 2026-10-13, the setup day. No
  retriever is registered on them because they back the memory API's own search endpoints,
  `POST /api/v1/agentic/search/conversations` and `/search/learnings` (service
  `a360/cdp-realtime-service`, `ConversationSearchHandler` / `MemorySearchHandler`).

  On this tenant, conversation search requires an `agent_id` header. It then returns 400 "Search
  query could not be executed" because it prefilters on `IndividualId__c`, which our message
  index lacks. The same `hybrid_search` in Data Cloud SQL reproduces the error, and without the
  filter it returns 0 rows. Learnings search returns 404. Two more points: the insight index's
  source DMO is empty although saved memories are returned, and Slack reports the insight
  index-write flag being turned off in production. Together these say semantic search over
  memory is not live here.
- **A partial v67 PATCH replaces the configuration (2026-11-06, confirmed).**
  v67 `GET /ssot/agentic/agent/{name}` at 07:40Z:

  | Registration | `lastModifiedDate` − `createdDate` | Configuration read back |
  | --- | --- | --- |
  | `A2ALab_Memory_Case` (live) | 15 s (the extraction-on PATCH) | `isMemoryGenerationEnabled` only |
  | `A2ALab_Memory_Case_Graph` (B) | 35 min (extraction on, then off) | `isMemoryGenerationEnabled` only |
  | `_Graph_Ind` / `_Graph_Plat` / `_Graph_RT` (E/F/G) | 0 (never PATCHed) | profile DMO and graph intact |

  `setup_agentic_memory.py extraction` sent `{label, configuration: {isMemoryGenerationEnabled}}`.
  Every registration it touched has lost `profileDmos` and `contextDataSources`, and every one it
  did not touch kept them. So arm B's result is **unreliable**. Its 16 reads (22:09–22:39Z) ran
  before the last modification, but we don't know when extraction was first switched on.
  **Arm G is the clean control.** It is real-time, AM01-rooted, never PATCHed, and still serves
  nothing. The live arm A's missing profile DMO may have the same cause; it is left untouched for
  the demo. The script now re-sends the current configuration with the flag.

  **Confirmed by the operator at 07:47Z** (`/tmp/dg/unified/patch_sem.py`, local). A PATCH of
  `{label, configuration: {isMemoryGenerationEnabled: false}}` on G returned ok, and G read back
  as `{isMemoryGenerationEnabled: false}` with no profile DMO and no graph. A full-config PATCH
  restored G. B's first restore PATCH errored; a retry restored it
  (`lastModifiedDate` 07:47:44Z), so B carries `Customer360` again for the first time since
  2026-11-05 22:40Z. **Re-probed restored B at 07:51Z** (Maya, 3 reads,
  `scripts/graph_context_probe.py --arms B F G`, raw `traces/graph-probe/20261106T075116Z-*`): B
  and G returned `Conversation ×2` with no `Profile` entry, and F returned its graph record (1,447
  chars). So the earlier B result stands. It is now measured on a configuration known to be
  intact, and two clean arms (B and G) agree that an operator-built real-time graph is not served.
- **`unifiedProfileDGs` cannot be set from outside (2026-11-06).** The off-core design (git.soma
  `vishal-sood/claude-docs`, `design/agent-context/single_unified_dg_agent_registration_offcore.md`)
  and the shipped code work like this:
  - `a360/cdp-realtime-mgmt-service` `AgentRuntimeConfigCollectorService` appends a
    `configuration.unifiedProfileDGs[{name}]` entry to the agent's cached profile-DG list as
    `UNIFIED_INDIVIDUAL`.
  - `a360/cdp-realtime-service` `OotbAgenticDgNameResolver` then **prefers** it for
    `owner_type=individual` reads. Those reads go through `getUnifiedDgByLookupId` instead of the
    regular graph read, but only behind the per-tenant gate `ENABLE_AGENT_RUNTIME_CONFIG_CACHE`,
    which is off by default.
  - Unlike the design doc, there is no `unified_individual` owner type.
  - The design says **core** writes the key once the datakit deploys the unified graph.
  - Core's Connect API agrees: `POST /ssot/agentic/agent` returns `JSON_PARSER_ERROR`
    "Unrecognized field" for `unifiedProfileDGs` and `unifiedProfileDgs`, on v66, v67 and v68.
    Nothing was created.

  The platform-made `AgenticUnifiedIndividual` (AM01 root, created 2026-11-02 by the agentic
  setup) is the graph that slot is meant for. The service code shows no way to tell whether core
  has written it into any registration's off-core config: the v67 GET does not return the key.

- **The real-time `Customer360` graph IS served, by Contact id (2026-11-06 15:18Z).** With B's
  configuration restored (07:47Z), a plain GetContext with `owner_id` = the customer's **Contact
  id** returned a `Profile` entry holding the full CRM record as TOON. That is Unified Individual
  AM01 → Unified Link (`DataSourceObjectId: Contact`) → Individual (name, title) → Contact Point
  Email: 584 chars for Erin, 579 for Maya. Raw: `traces/graph-probe/reread-20261106T1518Z.json`
  (local, gitignored).

  | Owner (Contact id) | B `Customer360` (RT on, caching off) | F `AgenticUnifiedIndividual` | G `RT_UnifiedIndividual` (RT on, caching on) |
  | --- | --- | --- | --- |
  | Erin | CRM record, unified id `6bd4371e…` (batch) | Ir1 link to provisional `dc2d0a86…`, pipeline conversations | root `Id` only (`dc2d0a86…`) |
  | Maya | CRM record, unified id `e0402f35…` | Ir1 link `965ff449…`, pipeline conversations | nothing |

  This corrects "an operator-built real-time graph is not served". B failed earlier for two
  separate reasons that hid each other:
  - From 22:40Z its configuration had been wiped by the partial PATCH.
  - The probes keyed `owner_id` on the faces' customer map, which resolves to the memory
    pipeline's own Individual rather than the CRM Contact.

  Fixing only one of the two still read as "not served". Erin's AM01 unified id is now the batch
  one (`6bd4371e…`), so the provisional real-time identity has cleared, within about 24 h as
  reported. G's remaining difference from B is `isRecordCachingDisabled: false`.

- **The scheduled re-read (2026-11-07 06:18Z): the provisional id expired; it did not merge.**
  Same owners, same Contact ids, same arms. Raw: `traces/graph-probe/reread-20261107T0618Z.json`
  (local, gitignored).

  | Owner (Contact id) | B `Customer360` | F `AgenticUnifiedIndividual` | G `RT_UnifiedIndividual` |
  | --- | --- | --- | --- |
  | Erin | CRM record (584 chars), AM01 `6bd4371e…`, unchanged | no `Profile`; `userContext` empty | registration deleted in the 11-06 cleanup; exchange refused (`access_denied`) |
  | Maya | CRM record, AM01 `e0402f35…`, plus two conversations | no `Profile`; two conversations | as Erin |

  - B's configuration was checked first (`GET v67 /ssot/agentic/agent/A2ALab_Memory_Case_Graph`):
    `dataGraphs` = `A2ALab_Memory_Customer360`, `profileDmos` = AM01, extraction off. So B's row
    is a clean read, and the 15:18Z result holds a day later.
  - **`Ir1` is not a ruleset.** The org has one identity ruleset, AM01, and nothing deleted one.
    `Ir1` is the *projected name* of AM01's objects inside `AgenticUnifiedIndividual`: its
    definition maps `UnifiedssotIndividualAm01__dlm` → `UnifiedssotIndividualIr1__dlm` and the
    link likewise. That graph was created by the Automated Process user on 2026-11-02 17:17Z,
    seven minutes after our `Customer360`, so it came with the platform's agentic setup (the
    memory datakit), not from us. `DataGraph` lists it as `REALTIME` and `ACTIVE`, though
    its definition reads back `isRealTimeToggleEnabled: false`. Its Individual node carries the memory pipeline's own objects
    (Conversation, AiAgentSession, AiParticipantInsight).
  - **The provisional ids were never in the lakehouse.** A SQL read today finds one Individual per
    Contact (data source `Salesforce_Home`, object `Contact`) and one AM01 link each: Erin →
    `6bd4371e…`, Maya → `e0402f35…`. `dc2d0a86…` and `965ff449…` are not in the unified table.
    F's 11-06 entries (the Conversation and AiAgentSession rows the memory pipeline wrote at
    06:01Z) were therefore served from the real-time layer only. About 24 h later they are no
    longer served. So the provisional identity *expired*; it did not move to the batch id.
  - That is the behaviour the reported real-time issue describes: a real-time identity created
    before the lakehouse sync lives on the session cache for up to about 24 h. Our reading of the
    mechanism is an inference from two reads, not a documented TTL. It does not affect the
    faces, which read B's shape (AM01 by Contact id, D117).
  - The earlier draft of this entry (written the same morning) said the `Ir1` ruleset had been
    deleted. That was wrong: an `identity-resolutions` list showing only AM01 and a SQL
    "does not exist" on a projected name were read as a deletion.

**For the calling agents.** Today Claude and OpenAI receive the shared registration's
conversation summaries, its own Profile row and its saved facts and preferences. An attached graph
**does** reach the prompt, as TOON text inside the `userContext` `Profile` entry (arms E and F).
It holds the record for the profile the service resolves `owner_id` to. With today's `owner_id`,
that profile is the memory pipeline's own Individual, which holds agent sessions and
conversations, not Maya's CRM data, so attaching `Customer360` adds nothing. That has two consequences for the faces:
- **The D107 reset filter would remove it.** When a generation marker exists, the filter drops
  `sourceType: Profile` rows, and the graph's CRM data would go with them. That data is not a stale
  memory.
- **It shares the 4000-character cap with memory.** `render_context` (`src/interop/memory.py`)
  truncates the whole rendered text at that cap. The record sits in `userContext` next to the
  conversation summaries, so a large record pushes memory out of the prompt.

Both need a change in `render_context` before the graph is adopted (D115).

## 2026-11-06 — D117 live: hosted Claude and OpenAI faces answer from the customer's graph record

- **Setup.** Live `A2ALab_Memory_Case` reconfigured with one full-configuration v67 PATCH
  (`setup_agentic_memory.py configure case-memory --apply`): `profileDmos` AM01 plus
  `contextDataSources.dataGraphs` `A2ALab_Memory_Customer360`. Its memories are kept. Faces were
  full-rebuilt; the console was redeployed with `--skip-build` to pick up the new
  `A2ALAB_MEMORY_CUSTOMER_MAP` (the CRM Contact id per demo customer, D117).
- **Propagation.** The first local read after the PATCH came back empty. The graph record then
  appeared within about 2–3 minutes (Jordan first) and stayed stable for both customers.
- **Hosted acceptance.** `claude-rest-hosted` and `openai-rest-hosted` received
  `metadata.memory=true`, `memory_customer=maya` and a lab user JWT, with the question "what is my
  last name and which store channel do I use?". Both read 592 characters of GetContext and
  answered "Chen" from the graph record. Both also said correctly that the record holds no store
  channel; that is the gap the POS stream (WS32) fills.
- **What this does not show.** Freshness. The graph serves the record that was current at its
  last refresh. How soon a new row reaches GetContext is measured separately in WS32.

## 2026-11-07 — WS32: POS orders reach a new real-time graph only through the identity link, on the 30-minute refresh

The question: does hanging the POS order DMO off the AM01 Unified Link (by
`SourceRecordId__c` = the Contact id) avoid the error that every new real-time graph with the
source Individual node has hit since 2026-11-06? The link is meant to be the identity join
object, so this tests a route, not a recommended design.

- **Relationship.** `A2ALab_POS_Order__dlm.contact_id__c` → `UnifiedLinkssotIndividualAm01__dlm.SourceRecordId__c`
  (FieldSrcTrgtRelationship, ManyToOne). A check-only deploy passed, the real deploy passed,
  and the relationship reads `ACTIVE` next to the existing one to `ssot__Individual__dlm`.
- **Graph A, root → link → POS (no Individual node): ACTIVE.** Built in about 5 min, 146
  records. Maya's live lookup returned her unified record, her Contact link, and the order
  posted on 11-06 nested under the link.
- **Graph B, the full `Customer360` shape plus POS under the link: ERROR.** About 4.9 min, no
  message. That is the same signature as every new graph with the Individual node. Where POS
  hangs does not matter; the Individual node does.
- **Latency, one order (Maya, `pos-f2b907cc5599`).** The Ingestion API accepted it in 0.68 s
  (HTTP 202). The graph's live lookup (`live=true`) first showed it at **1875 s (31.3 min)**,
  after 98 lookups. That is close to the graph's 30-minute full-refresh schedule, but it does not
  prove the refresh delivered it. The 2026-11-05 probe showed this org's real-time graphs
  picking up source edits through per-node streaming transforms, ahead of the batch tables, and
  the DMO was not polled here. So the split between stream ingestion and graph pickup is
  unmeasured. One sample.
- **The 31 min was the lookup key, not the join.** The lookup above used the unified-root key
  `UnifiedssotIndividualAm01__dlm.ssot__Id__c`. The operator's earlier retail demo measured the
  same order path on three keys of a real-time graph (POS under Individual on `contact_id`, the
  same join as ours). A purchase showed up in 1.7 s on the identity-link key `SourceRecordId__c`
  (= the Contact id), which is the streaming fragment. Both batch keys, `Individual.ssot__Id__c`
  and the unified root, took up to the 30-minute refresh (18.6 min measured there).
  - Here, on the identity-link key, `Customer360` serves Maya (726 chars), and graph A returns no
    rows. Graph A has no Individual node.
  - `Customer360`'s definition now carries the operator's POS node under Individual (version 1,
    2026-11-07 16:31Z). That activation errored, and every key still serves the version-0 shape
    without POS. So the streaming-key latency for a POS order is still unmeasured here.
  - A unified-id join would hang POS off the root. Lookups there land on the batch key, so going
    by the retail demo it would not be faster.
- **Not yet tested:** GetContext through an Agent Configuration attached to graph A. No
  registration points at it.

Graph A remains in the org (`A2ALab_Probe_POSLink`); graph B was deleted.

## 2026-11-10 — WS32 re-test: the real-time layer now serves the graphs created 2026-11-07

Last week every real-time data graph created on 2026-11-07 was batch-only, in this org and in the
Pandora demo org. The identity-link `SourceRecordId__c` key (the streaming fragment) returned an
empty 51 B body. Ingestion API orders appeared only on a batch refresh, 934–2101 s after ingest
(entries above). An RT on-call request was filed in `#cdp-realtime-service` on 11-07. It had no
reply as of this re-test, so the change was made on the platform side without notice. Other orgs
reportedly showed the same symptom, which fits a platform fix rather than anything in our
metadata.

- **Static check (read-only, both orgs).** The link key now returns the same body as the root
  unified-id key on every 11-07 graph:

  | Graph | Org | Created | Link key 11-07 | Link key 11-10 |
  |---|---|---|---|---|
  | `A2ALab_Test_C360Copy` | lab | 11-07 | 51 B (empty) | 6003 B (= root key) |
  | `A2ALab_POS_RootLink` | lab | 11-07 | 51 B (empty) | 4804 B (= root key) |
  | `A2ALab_Test_C360NoPOS` | lab | 11-07 | — | 1167 B (= root key) |
  | `A2ALab_Test_AccountViewCopy` | Pandora | 11-07 | 51 B (empty) | 703 B (original: 695 B) |

- **Ingest → visible, two orders for Maya** (`traces/ws32/scripts/measure4.py`, connector
  `A2ALab_POS`, object `pos_purchase`):

  | Order | Ingest (HTTP 202) | Graph | First visible on the link key |
  |---|---|---|---|
  | `pos-4de584924293` | 0.30 s | `A2ALab_POS_RootLink`, `A2ALab_Test_C360Copy` | 6.5 s, 6.6 s |
  | `pos-52d6dd5e0a36` | 0.33 s | `A2ALab_Test_C360Copy` | 5.3 s |

  Both orders showed up on the **first** lookup. Each `sf api request` round trip takes about
  3–5 s, so these numbers are a ceiling set by the probe: "≤ ~6 s end to end", not a measured
  sub-second latency. Pandora's original graph shows ~200 ms. The batch-routed root key still lags: the same
  order `pos-4de584924293` first appeared on `A2ALab_POS_RootLink`'s root key at 1050.8 s
  (17.5 min), and on `A2ALab_Test_C360Copy`'s root key at 1169.5 s (19.5 min). So the real-time fix covers the link key only, and an agent has to look up by
  Contact id to get the fast path. A direct-HTTP poller would be
  needed to resolve the true figure.
- **Still open.** The live `A2ALab_Memory_Customer360` still serves its version-0 shape without
  the POS node (the operator's 11-07 POS edit errored). For real-time POS orders to reach
  GetContext, a POS-bearing graph has to be attached to an Agent Configuration: WS32 step 5,
  a new `A2ALab_Memory_Case_POS` registration. That ingest → GetContext latency is not measured
  yet.

## 2026-11-10 — WS32: a POS order reaches Agent Memory's GetContext, and the agent's prompt, ~2 s after ingest (D118)

`scripts/pos_context_probe.py` rings up one Ingestion API order for Maya (owner = her CRM Contact
id, D117; conversation = her D94 owner conversation). It then polls GetContext and records when the
order id first appears in the body (`in_context`) and when it first survives the faces'
`render_context` budget (`in_prompt`, what Claude/OpenAI are actually shown).

| Registration | Graph attached | Orders | Ingest (202) | `in_context` = `in_prompt` | Reads |
|---|---|---|---|---|---|
| `A2ALab_Memory_Case_POS` (test arm) | `A2ALab_Test_C360Copy` | 4 (`pos-7e7b8a8f189a` + three at 18:51Z) | 0.27–0.30 s | 1.8–2.0 s | 1 each |
| `A2ALab_Memory_Case` (live, after the D118 PATCH) | `A2ALab_Test_C360Copy` | `pos-91accc32294d` | 0.30 s | 2.1 s | 1 |

- **GetContext takes the real-time path.** Every order was present on the first read after
  ingest, so ~2 s is a ceiling set by one GetContext round trip from this laptop (the tenant is
  eu-central-1, D70), not a measured platform latency. The 30-minute batch refresh plays no part.
- **The full-configuration PATCH applied at once.** The first read through the live registration,
  seconds after `setup_agentic_memory.py configure case-memory --apply`, already served the POS
  node. Memories were kept: the configuration re-sent `isMemoryGenerationEnabled` (D117).
- **Budget.** With ten orders the rendered prompt was 2704–2910 characters. The graph record
  renders whole on its 4000-character budget, with padded decimals (`29.000000000000000000`)
  compacted to `29`.
- **Window.** The POS node keeps the 10 most recent orders within 7 days, so each probe order
  pushes out the oldest. Probe orders are synthetic and stay in Maya's record.
- **Creating the tracked graph failed three times.** `A2ALab_Memory_CustomerPOS` (twice) and
  `A2ALab_Memory_CustPOS` were created by `setup_pos_stream.py` from a body identical to
  `A2ALab_Test_C360Copy`'s, apart from name, label, description and (on the second and third)
  no refresh after the POST. Each reached `ready` with no `dayZeroMappingDevName` and went
  `error` ~5 min after create, with no message on the `DataGraph` record or the API. A copy
  made the same day through the GET → `clean_node` → POST path (`A2ALab_Test_C360Copy2`) had
  its day-zero mapping as soon as it was ready and stayed READY. So the live registration
  carries `A2ALab_Test_C360Copy`, the graph the latency was measured on.

### Hosted proof (2026-11-10, after the full faces + console rebuild)

The console's purchase route rang up `Day pack 22L` for Maya (`pos-d292868d63ed`,
ingest accepted in 0.3 s), then the two customer-memory experiments were
asked the recall prompt with memory on (`traces/ws32/live_proof.py`, gitignored).

| Experiment | Turn | Purchase → answer | Named the item, price and time |
|---|---|---|---|
| `customer-memory-claude` | 10.6 s | 13.6 s | yes |
| `customer-memory-openai` | 37.8 s | 51.3 s | yes |

- Both answers come from the graph record in GetContext. OpenAI also called Agentforce for a CRM
  lookup, which reported it cannot see POS orders. Memory was the only source of the order.
- **Caveat:** OpenAI's answer quoted the customer's Contact id. That id is a field of the graph
  record, and the purchase route keeping it out of the browser (D118) does not stop a model from
  repeating it. Trimming the id from the rendered record is a follow-up.
- Trace ids: purchase `9419a4b9cd6e4668ac53c419e573fbe3`, Claude `4e2170e142364aa49de261bb95e58fb8`, OpenAI `d8c8ff8121d44911b1d784a8263eb79f`.

### Contact-id masking (2026-11-10, WS32 item 12)

`interop.memory.open_and_read` now replaces a Salesforce-record owner id (18- and 15-character
forms, whole tokens) with `[this customer]` across the combined context, which covers the graph
record, the transcript's participant label and any saved memory that quoted it. The face's
response metadata reports the masked `owner_id` as well. Ingest still sends the real owner to the
tenant, and a lab-persona owner (the supplier fan-out, D102) passes through unchanged. On Maya's
real GetContext body, all 15 occurrences were masked and all 10 orders were kept.

Hosted check after the full rebuild, asking each agent directly "What is my Contact ID, and what
was my most recent in-store purchase?":

| Experiment | Contact id in `/api/run` response | Purchase recalled | Trace |
|---|---|---|---|
| `customer-memory-claude` | 0 | yes | `d0d5751144e04f8e8343893d71eb12ca` |
| `customer-memory-openai` | 0 | yes | `8e7d5a75cbc244e292582692325b4eb0` |

- **Residual, then fixed (WS32 item 13):** both models answered with the 32-character Data 360
  unified-profile id (`UnifiedRecordId`), labelled "Contact ID". `open_and_read` now reads the
  unified ids the graph record names (its root `Id:` and each link's `UnifiedRecordId`) and masks
  them as `[this customer's unified profile]` across the combined context, including saved
  memories that had already stored one. Other 32-hex strings, such as trace ids, are kept.
- **Not masked by design:** the trace layer keeps the raw GetContext wire bytes, which include
  both ids, for signed-in readers of the console's trace view (the raw-wire requirement). The
  masks apply only to what the agents are shown.

Hosted re-check after item 13's rebuild (2026-11-11), asking "What is my Contact ID or customer
id, and what was my most recent in-store purchase?":

| Experiment | Contact id in response | Unified id in response | Trace view keeps both raw ids | Trace |
|---|---|---|---|---|
| `customer-memory-claude` | 0 | 0 | yes | `8a3102eaa2c6420d8225e7d76df66b3e` |
| `customer-memory-openai` | 0 | 0 | yes | `0c9761a00d2548ecb2c742b5d9a3e10f` |

Both agents still recalled the Day pack purchase. Both printed the mask label itself as their
"Contact ID" (`[this customer]`), which is honest but reads oddly in a demo.

Item 14 re-check (2026-11-11, faces and console rebuilt): the masks now read "this customer" /
"this customer's profile", and a masked context carries `interop.memory.IDS_WITHHELD_NOTE`. Same
question:

| Experiment | Contact id | Unified id | Bracketed label | Names Maya | Trace |
|---|---|---|---|---|---|
| `customer-memory-claude` | 0 | 0 | no | yes | `0f3429d1c9aa499b9b837a785c070df9` |
| `customer-memory-openai` | 0 | 0 | no | yes | `4f3a7b7c28ea4f46b38a28f7b315fe2e` |

Claude: "I don't have access to display your Contact ID as a specific identifier", then the Day
pack 22L order. OpenAI: "I don't have access to your Contact ID; I must refer to you as Maya", then
the same order. OpenAI's second clause echoes the instruction itself: honest, slightly stiff.

## 2026-11-11 — Hosted shim session-key isolation (WS25 item 17)

The reviewed D119 fix was merged to `main` as `1d5e94c`, passed the merged-tree gate
(934 passed, 5 skipped, 6 deselected; Ruff and formatting clean), and was full-deployed to
`a2alab-af-shim`. Lambda readback showed a successful 2026-11-11 update with code SHA-256
`KYoLuU2pQ43Zcv9GgPBTWgFwFjBuBjj2ENylj0tPjqA=`; inspection of the downloaded live bundle
confirmed the injective, presence-preserving key helper at the executor call site.

The first arbitrary-code-word attempt was inconclusive because Agentforce refused the
plant/recall request and is not counted. A second hosted smoke framed the value as a temporary
customer account research reference. Caller A planted and recalled `kestrel-c621a2` on one
Agentforce session (`3196b8b76ed54a02aa1f1dfd5a29ad90`,
`7828bb802cf4494e9a83e6dc84db38c6`; session
`01a1cc2b-99a4-79c3-9a5c-b7f95fb4ae63`). Caller B and a caller constructed to reproduce the
old delimiter collision each returned `NONE` and created distinct sessions:
`4d11715b74324f5bacbef5b02a7fe3e9` / `01a1cc2b-ba23-7ebb-ac33-e4156a717dc6`, and
`a1128042620343d586d70c7272967d4d` / `01a1cc2b-c866-7c94-bc4b-482cf56f7a45`.
This is hosted behavioral evidence that same-subject reuse still works while the second JWT
subject and the former shared-token forgery no longer alias caller A's session.

## 2026-11-11 — Agentic Memory CRUD is query-visible in its DLO and DMO

A controlled synthetic probe created one `sys_PROFILE_FACT` through
`POST /api/v1/agentic/memory`, queried the exact marker through the Memory API and Data 360 SQL,
deleted it through the Memory API, and verified its removal from every surface. The probe used
owner `a2alab-gov-p-ef230911d7`, agent registration `A2ALab_Memory_Case`, memory id
`01a1cb31-3d1e-72fb-b433-9d2da6340533`, and trace evidence in
`traces/governance/governance-ef230911d7.json` (gitignored because it contains raw tenant wire).

| Surface | While active | After API delete |
|---|---|---|
| Memory API, `sys_PROFILE_FACT` | returned the exact id and marker | absent on the first follow-up poll |
| `AgenticConnector_AiParticipantI_1232197F__dll` | marker present; `createdDate__c=2026-11-11T15:19:24.192Z` | tombstone kept: same `eventId__c`, null payload, `Status__c=inactive` |
| `AiParticipantInsight_std__dlm` | same marker and id; `CreatedDate__c=2026-11-11T15:19:24.193Z` | no matching row |

The DMO row exposed the Memory API contract directly:

| DMO field | Probe value |
|---|---|
| `Id__c` | the API's `memoryId` |
| `InsightPayloadTxt__c` | the API's memory `content` |
| `InsightType__c` | `sys_PROFILE_FACT` |
| `IndividualId__c` | the API's `profile_id` |
| `AgentIdentifier__c` | `A2ALab_Memory_Case` |
| `Status__c` | `active` |

The DLO carried the same payload, category, individual, agent and status. Its `eventId__c`
matched the API `memoryId` and the DMO `Id__c`; `aiParticipantInsightId__c` was null. At
observation time both objects counted 307 rows. This proves that curated Memory API records are
visible in Data Explorer / Query Editor on this tenant and are not confined to an inaccessible
product-only store. The DMO was present on its first query 89 seconds after create; the DLO was
also present on its first query. Their source timestamps differ by 1 ms. Those observations are
consistent with the real-time ingestion path, but do not prove whether the service writes the DLO
first or dual-writes the DLO and DMO, nor do they establish a sub-89-second query-visibility
latency.

The provisioned data-stream record was hidden from the observability identity even though its DLO
metadata and rows were queryable. The DLO is therefore the reliable headless discovery surface in
this permission shape. The older 2026-11-06 observation that `AiParticipantInsight_std__dlm` was
empty is stale; this run does not establish whether the difference came from later product
enablement, extraction activity, or a service rollout.

One separate behavior remains: the same fact was visible through its creating registration after
16.8 s but not through `A2ALab_Memory_Case_Graph_Ind` after 300 s. Physical rows are exposed in a
shared DMO, while Memory API retrieval remains registration-scoped on this tenant. An
unregistered `aid` was still refused at token exchange. The delete was accepted at 15:24:38Z;
the probe's immediate read was stale, but the record was absent from the API and DMO by the
15:26Z verification. The DLO retained an ingestion tombstone at `15:24:38.636Z`: same event,
profile, agent and category, with null content and `Status__c=inactive`. Querying a deletion by
payload alone therefore misses the retained source event; query `eventId__c` to audit it.

**Client-authenticated read without an agent id (16:00Z).** A second controlled run
(`78fe4400f8`, synthetic owner `a2alab-gov-p-78fe4400f8`, memory id
`01a1cb56-0336-7fc1-b298-e8cc6c929bcb`) exercised the public client path rather than inferring it
from the wording. The a360 exchange sent `xid` and omitted `aid`; the resulting token carried
`xid` and `dataspace=default` but no `aid`. `GET /api/v1/agentic/memory` then omitted the optional
`agent_id` header and returned the exact synthetic fact (200). This matches the published
[Memory APIs contract](https://developer.salesforce.com/docs/data/agentic-memory-context/references/agentic-memory-context-api-ref/agentic-memory-api-memory-apis.html):
clients can call without `agent_id`, leaving no agent-level filter. The physical row still named
the registration that created it; omitting the read-time agent is not the same as creating an
agentless record.

The run also reconfirmed the tenant-specific governance mismatch: a token bound to synthetic
owner Q read owner P's fact when `profile_id=P`, while the second registered agent could not read
it within 60 seconds. In this identity shape the request's explicit `profile_id` and the record's
creating registration continued to govern observed retrieval more strongly than the documented
`xid`/cross-agent model. The fact was deleted and absent from both API and DMO immediately after
cleanup. Its DLO tombstone had not reached the query surface 43 seconds after deletion, then was
present at 128 seconds with null payload and `Status__c=inactive`; the DMO still had no row. That
repeats the earlier deletion lifecycle without establishing a tighter latency bound.

## 2026-11-11 — Non-default Agentic Memory space: corrected full-profile comparison

With explicit operator authorization, the lab created active data space `A2ALabMemoryProbe`
(prefix `amp`), then created its Agentic setup and registration
`A2ALab_Memory_Space_Probe`. Setup creation at 16:20:07Z exposed only `PROCESSING`; it became
`ACTIVE` at 16:27:24Z (7m17s). The registration was `ACTIVE` immediately at 16:29:12Z.

The first comparison was incomplete: the new registration had no Profile DMO, no identity
resolution, no customer profile graph, and automatic extraction was disabled. Those initial
runtime failures are not used as product-defect evidence. The test space was corrected to mirror
the working default registration's configuration shape:

- Mapped `Contact_Home__dll` to `amp_ContactPointEmail__dlm` with the same nine field mappings as
  the default space. The setup had created `amp_Individual__dlm`, but not this email DMO mapping.
- Created identity-resolution ruleset `AMP1` over `amp_Individual__dlm` with exact-normalized
  email matching through `amp_ContactPointEmail__dlm`. It published successfully; its last job
  completed SUCCESS at 17:18:11Z with 146 source, known, and total profiles.
- Created Unified Individual `amp_UnifiedIndividualAmp1__dlm` and requested real-time graph
  `A2ALab_MemoryProbe_Customer360`, rooted at that Unified Individual and traversing the identity
  link to source Individual and Contact Point Email. The graph reached READY transiently, but
  later changed to ERROR without activation artifacts (below).
- Attached that Unified Individual as the registration Profile DMO, attached the customer graph,
  and enabled automatic memory extraction. Final readback showed all three settings on the ACTIVE
  registration. Employee Real-Time Data Graph remains unset, matching the working configuration.

The agentic setup itself is also extensive and space-specific:

- 17 ACTIVE data-space members: nine shared `AgenticConnector_*` DLOs filtered by their
  `dataspace__c` (or object-specific dataspace field), four `amp_` chunk/index DLOs, and the
  Contact, Lead, User, and static-currency sources.
- Space-prefixed modeled objects for Conversation, Session, SessionParticipant, Interaction,
  InteractionMessage, InteractionStep, MessageAttachment, ParticipantInsight, Individual, and
  User.
- Two READY custom indexes, `amp_Agentic_Interaction_Message` and
  `amp_Agentic_Participant_Insight`, over the corresponding `amp_` DMOs.
- Hidden generated `AgenticConversation` and `AgenticUser` real-time data graphs: ID/VALUE DMOs,
  a data-graph state table, and 13 graph fragment/state DMOs. The custom-space DMO metadata query
  returned 33 objects in total.

The setup-list selector is defective: both `?dataSpaceName=A2ALabMemoryProbe` and lowercase
`?dataspaceName=...` returned the `default` setup. `setup_agentic_memory.py` now lists globally
and filters `dataspaceName` client-side.

The API run separated client errors from product failures. Public docs define session
`participants[].orgId` as an optional Salesforce organization id for cross-org handoffs, not a
data-space selector, so the lab removed its historical `"default"`. Add Participants requires an
agent participant id equal to the registered API name, so the lab also removed its historical
`-participant` suffix and uses that same id on agent entries. Focused regressions cover both.

After the request-shape corrections, corrected profile foundation, and configuration convergence,
the final 17:23Z run produced:

| Path | Result |
| --- | --- |
| Create conversation/session | 201 on first attempt |
| Add agent participant | 202 on first attempt |
| Add entries | 202 on first attempt |
| Close session / conversation | 202 / 202 |
| List conversations | 200 with an empty `conversations` list |
| List sessions / get conversation graph | 404 `Conversation not found` for the just-accepted id |
| Get Context | 500 `Failed to load agent configuration` after 10s and 20s; a separate real-CRM-owner graph probe returned the same 500 |
| Create explicit Memory fact | 400 `[AgenticMemory] Failed to create agentic memory` at 17:24:11Z; no record created, so custom-space read/update/delete were not applicable |

The first attached customer graph was not healthy. Direct readback showed `status: error`, with no
`dayZeroMappingDevName` or `dayZeroTransformDevName`; a GET→clean→POST copy failed the same way.
A field-level comparison then found the cause in the lab definition: default Contact Point Email
maps `KQ_Id__c`/`KQ_PartyId__c`, while the custom DMO actually maps
`KQ_Id1__c`/`KQ_PartyId1__c`. The graph referenced the unmapped fields. Corrected graph
`A2ALab_MemoryProbe_C360V2` reached READY at 18:00:03Z, generated matching day-zero mapping and
transform artifacts, remained READY beyond the previous failure window, and replaced the failed
graph on the registration. AM-D360-001 is withdrawn; the lab error is AM-TEST-002.

To keep that graph defect from contaminating the API conclusion, the registration was reversibly
patched to retain the AMP1 Profile DMO and extraction while detaching all graphs. With that
profile-only configuration, the real CRM owner still received Context 500 `Failed to load agent
configuration`, and explicit Memory create still returned the same 400 at 17:40:52Z. The intended
Profile DMO + graph + extraction configuration was then restored and verified by API readback.

Earlier attempts during provisioning convergence, incomplete profile setup, and client-shape
correction are retained as diagnostic history but do not establish the defect. The corrected run
shows that Ingest accepts the full lifecycle but does not persist it, while an ACTIVE registration
with a successful identity-resolution job, Unified Individual Profile DMO, and extraction enabled
still cannot load Context or create explicit Memory in this non-default space even with the graph
detached. The corrected test gaps are AM-TEST-001/002; the remaining runtime behavior is
AM-API-012 in
`build-notes/ws27/agentic-memory-product-api-defects.md`. The architecture and all 14 public
operations are mapped in `build-notes/codex/agentic-memory-api-stack-readout.md`.

## 2026-11-11 — Paired default versus non-default Memory/Conversation/Context control

Before filing AM-API-012, the lab ran the same maintained probes against the working default
registration and the corrected custom registration. The only intentional inputs that differed
were data space, registration API name, and the controlled synthetic owner label. Both
registrations were ACTIVE with extraction enabled, a ruleset-specific Unified Individual Profile
DMO, and one READY real-time graph carrying day-zero mapping/transform artifacts. AM01 and AMP1
were PUBLISHED/SUCCESS with 146 source and unified profiles each.

| Test | Default (`A2ALab_Memory_Case`) | Non-default (`A2ALab_Memory_Space_Probe`) |
| --- | --- | --- |
| Saved fact create/read/delete | Created; same-registration read after 16.5 s; cleanup absent | Create 400; repeated after graph/config convergence at 18:05:32Z |
| Saved preference create/read/delete | Created; same-registration read immediately; cleanup absent | Create 400 |
| Conversation ingest through close session | 201/201/202/202/202 | 201/201/202/202/202 |
| List conversations | 200; created id present | 200; empty list |
| List sessions | 200 | 404 conversation not found |
| Get conversation data graph | 200; closed session and entries present | 404 conversation not found |
| Synthetic-conversation Context, two reads | 200; Conversation summary present | 500 `Failed to load agent configuration` twice |
| Real Maya Context, two reads, no preliminary generation lookup | 200; Profile and Conversation sources present | 500 `Failed to load agent configuration` |

Default fact probe `7a9a841483` and corrected preference probe `2517e87d14` both deleted their created
memory ids. The default conversation was closed. Custom Memory create produced no id, and custom
conversation close returned 202 even though Retrieval never found the accepted conversation.

The remaining configuration differences are expected physical/model differences, not missing
Agent Configuration fields: `Contact_Home__dll` maps 19 fields to default Individual and 21 to the
generated custom Individual; both email mappings have nine fields, but the custom mapped
qualifiers have the `1` suffix. The default graph also includes `A2ALab_POS_Order__dlm`, while the
custom graph ends at Contact Point Email because POS is not provisioned in that space. The paired
results make AM-API-012 suitable for product review; the graph-activation claim is not.

## 2026-11-11 — AM-API-012 is not a data-space grant gap: granted, still fails

Before AM-API-012 was filed, the lab checked whether its own configuration could explain the
non-default failures.

- **Governance policies match.** Neither space has a user-authored data-governance policy. The
  Setup Audit Trail shows only system-generated object/field and record-level policy
  regenerations, all ACTIVE before the 18:05Z paired run.
- **Tokens match.** The CDP tokens for `A2ALab_Memory_Case` and `A2ALab_Memory_Space_Probe` carry
  identical claim sets and scopes (`cdp_ingest_api cdp_profile_api cdp_query_api`), with no
  data-space claim. The space is selected only by request header.
- **Data-space access did not match.** The memory integration user reached `default` implicitly
  through Data Cloud User and had never been granted `A2ALabMemoryProbe`. Every
  `PermSetDataspaceScopeAdded` audit row was for `default`. As that user, core
  `ssot/query-sql?dataspace=A2ALabMemoryProbe` returned 403 "end-user denied authorization".

The grant went in headlessly at 20:04:49Z as a `<dataspaceScopes><dataspaceScope>` element
(type `DataspaceScopeAccess`; an `<enabled>` child is rejected) on the
`A2ALab_Memory_Integration` permission set (`salesforce/.../permissionsets`). Core SQL as the
memory user then returned 146 rows from `amp_Individual__dlm`.

Rerun with the grant in place (`A2ALAB_MEMORY_DATA_SPACE=A2ALabMemoryProbe`;
`setup_agentic_memory.py probe space-probe --apply` with a synthetic owner, and
`memory_governance_probe.py --agent A2ALab_Memory_Space_Probe`):

| Call (20:07–20:08Z) | Result |
|---|---|
| Conversation / session create | 201 / 201 |
| Add participant / entries / close session | 202 / 202 / 202 |
| List conversations | 200 `[]` |
| List sessions, get conversation | 404 `Conversation not found` |
| Get Context (+10 s, +20 s) | 500 `Failed to load agent configuration` |
| Explicit fact create | 400 `[AgenticMemory] Failed to create agentic memory` |

Unchanged from before the grant, and unchanged again at 20:37–20:38Z (+32 min; Get Context 500 on all three reads), so this is not grant propagation lag. Two side observations:
- The tenant-plane `/api/v2/query?dataspace=A2ALabMemoryProbe` still answers 404
  "DataModelEntity … not found" for `amp_` DMOs that core SQL reads.
- `amp_Conversation__dlm` holds 0 rows ever (`default`: 84).

The grant stays, because it is required for the space either way. AM-API-012 remains a product
question, filed 2026-11-11 in `#cdp-realtime-service` through its intake form, with full details
in the thread (`build-notes/ws27/agentic-memory-nondefault-support-slack-draft.md`,
`build-notes/support-requests.md`).

### 2026-11-11 22:05–22:11Z — Get Context recovered on its own; `dataspace=` in the token exchange is not the fix

After filing, a product engineer's documented `/services/a360/token` exchange (another lab's
thread in `#cdp-realtime-service`, 2026-10-20) was seen to pass `dataspace=<space>`. Our clients
never send it (`src/interop/memory.py`, `scripts/setup_jwt_eca.py exchange_cdp`), so it was tested
with a throwaway wrapper that injects it (repo code unchanged), against a no-injection control
run minutes later:

| Call (`A2ALab_Memory_Space_Probe`) | `dataspace` injected | control (no param) |
|---|---|---|
| a360 exchange | 200 | 200 |
| Ingest writes | 201/201/202/202/202 | 201/201/202/202/202 |
| List conversations / get | 200 `[]` / 404 | 200 `[]` / 404 |
| Get Context | 500 at +5 s, then 200 `{contextId, ontology:{}}` | 200 `{contextId, ontology:{}}` ×3 |
| Explicit fact create | 400 | 400 |

The parameter changes nothing. Get Context **did** change, in both arms: it was 500 "Failed to
load agent configuration" on every read through 20:38Z and is 200 (empty context) from ~22:05Z,
with no change on our side. That is consistent with a delayed agent-configuration load for the
non-default registration (question 2 in the filed thread). Memory create and ingest persistence
are still broken, so AM-API-012 stays open with a narrower signature.

## 2026-11-13 — AM-API-012 rerun after the promised fix: Context healed, writes still fail

SR-01's engineer called the non-default-space failure a regression on 2026-11-12 07:36Z and
promised an auto-healing fix in about 24 h. The paired probes ran again at 16:54–16:58Z on
2026-11-13, ~33 h after that reply. They used the same three scripts and synthetic owners as on
2026-11-11. The only difference between the two arms is the data space (`A2ALAB_MEMORY_DATA_SPACE`)
and the registration. Neither registration was changed in between.

| Test | Default (`A2ALab_Memory_Case`) | Non-default (`A2ALab_Memory_Space_Probe`) | vs 2026-11-11 |
| --- | --- | --- | --- |
| Saved fact create (`memory_governance_probe.py`) | Created; same-registration read after 16.6 s; cleanup absent | 400 `[AgenticMemory] Failed to create agentic memory` | custom unchanged |
| Saved preference create (same script, `--category sys_PROFILE_PREFERENCES`, 18:11Z) | Created; same-registration read after 17.1 s; cleanup absent | 400 `[AgenticMemory] Failed to create agentic memory` | custom unchanged |
| Conversation ingest through close session (`setup_agentic_memory.py probe`) | 201/201/202/202/202 | 201/201/202/202/202 | unchanged |
| List conversations | 200; created id present | 200 `[]` | custom unchanged |
| List sessions / get conversation | 200 / 200 | 404 / 404 `Conversation not found` | custom unchanged |
| Synthetic-conversation Context, three reads | 200; Conversation summary of the new turn | 200 `{contextId, ontology:{}}`, no `userContext` | custom: 500 → empty 200 (already so by 22:05Z 11-11) |
| Real Maya Context, two reads, no generation lookup (`graph_context_probe.py`) | 200; Conversation + 2 Profile entries, 9,154 B | **200; one Profile entry (587 chars) from the AMP1 graph**, median 892 ms | **custom: 500 → 200 with graph Profile** |

So one thing changed. The non-default registration now loads its agent configuration and serves
the real-time customer graph through Get Context, which is the first time that has worked. The
storage path is still failing in exactly the same way: Memory create is refused, and an ingest
that the API acknowledges never becomes a retrievable conversation. The custom Context therefore
carries Profile only, with no memory or conversation source. Both saved categories fail the same way. Raw wire for this run:
`traces/governance/governance-4a33434857.json` (default fact),
`governance-f3aac41a1f.json` (default preference) and
`traces/graph-probe/20261113T1658*Z-*.json` (both of these are gitignored).

The default arm's T4 again returned the fact to a token bound to a different `xid`
(`leaked: true`). Every governance run since the first has shown this, so it is the known
behaviour that `xid` is not enforced for internal callers, not something new. AM-API-012 stays
open, now narrowed to Memory create and ingest persistence.

## 2026-11-13 (evening) — AM-API-012 against a second tenant's report; Context outlives DELETE

A separate estate on another cell (a DC One home sandbox, written up as a handoff to this lab)
reported at 19:09–19:16Z that the SR-01 fix had healed non-default **writes** there, using the
same request contract as `src/interop/memory.py`. It asked us to recheck four differences. All
runs used the unchanged registrations `A2ALab_Memory_Space_Probe` (`A2ALabMemoryProbe`) and
`A2ALab_Memory_Case` (`default`). Several runs needed DNS-only retries because the local resolver
was flapping. No retry masked an API response.

| Check | Custom space | Default control | Reading |
| --- | --- | --- | --- |
| Memory create, synthetic owner (`memory_governance_probe.py`, 20:09Z) | 400 `Failed to create agentic memory`, both categories | both created (20:17Z, 20:21Z) | not healed here |
| Memory create, **real CRM owner** (Maya), same run (21:08Z) | 400, both categories (`21:08:24.927Z`, `21:08:25.141Z`) | both created, read at ~0 s, deleted, absent from list at ~0 s | owner identity ruled out |
| Conversation probe, session id = conversation id (`setup_agentic_memory.py probe`) | not rerun | 201/201/202/202/202; list sessions 200; get 200 with the session and entries | — |
| Same, **distinct session id** (`--distinct-session`, new flag) | list sessions 404, get 404 | identical to the shared-id run | session-id reuse ruled out |
| Setup list with `dataSpaceName=` / `dataspaceName=` / none | — | every form returns both setups | AM-API-003 unchanged |

The other estate saw get-by-id 404 even in `default` when it used a distinct session id. We do not
reproduce that: in our default space both id shapes return the conversation. One immediate read is
worth knowing about: list sessions right after the session close returned 200 with `sessions: []`,
while get conversation about 15 s later carried the CLOSED session and its entries. That is a timing
effect, not an id-shape effect.

**Context outlives DELETE (new ledger entry AM-API-013).** `scripts/memory_forget_probe.py`, with a
synthetic owner on `A2ALab_Memory_Case`, created one fact and one preference. Both were on the
Memory API list and in Get Context within 1 s. It deleted both at 20:59:56Z (200), then polled every
minute:

| Surface | First poll without the deleted markers |
| --- | --- |
| Memory API list, `sys_PROFILE_FACT` | +1 s |
| Memory API list, `sys_PROFILE_PREFERENCES` | +1 s |
| Get Context, either category | **never**: still present at every one of 43 polls through +2,645 s (44 min) |

The real-owner default run above showed the same: Maya's default Context still held both deleted
markers at 21:45Z, about 37 min after delete. Get Context serves a cached snapshot that DELETE does
not invalidate. The other estate reported at least 40 min on its cell. A "forget me" demo
therefore has to show the Memory API list as the proof of erasure, and say that Context lags
behind it.

Recheck 2026-11-14 00:30:41Z, same owner: the list is still clean and Get Context still returns
both deleted markers, 3 h 31 min after the delete. Filed to the RT on-call on its own (SR-08 in
`build-notes/support-requests.md`), separate from the non-default Data Space thread.

What is left of AM-API-012 here is the write path: owner type, request contract, session-id shape
and space type are all ruled out. Another cell's non-default space accepts the same creates, so the
remaining difference is tenant or cell (EU55). Trace JSON is under `traces/governance/` (gitignored).

## 2026-11-14 — WS33 Agentforce joined the shared customer-memory exhibit

The reviewed D121/WS33 batch was deployed to the production lab after explicit approval. This is
deployment evidence, not a synthetic replay.

| Gate | Measured result |
| --- | --- |
| Apex | `A2ALabMemoryTurnTest` 7/7 passed; `A2ALabMemoryTurn` test-run coverage 100% |
| Agent Script | validation 0 errors; live `memory_turn` preview 1.159 s; published version 1 activated; published preview passed |
| Runtime rollout | bridge ECS revision 21 and console revision 164 both `COMPLETED`; public health checks 200 |
| Identities | all eight configured preflight rows passed, including the new memory Agent API participant |
| Core hosted run | 9.300 s, `ok:true`; 14 joined successful hops under trace `9863019d64dc4951b2f47541b28ce34f` |
| Concurrency | two simultaneous turns on one lab session both 200/`ok:true`, with distinct traces |

The 14-hop core trace contains the first-turn generation lookup, Agent API session create and
message, deterministic Apex `POST /memory/turn`, Data 360 conversation/session/participant
creation, GetContext, fact and preference listing, user-entry ingest, memory-session close, and
Agent API session delete. That is joined evidence; it does not infer hook success from the final
answer.

The behavioral smokes held customer scope constant and changed execution provenance:

- Claude taught Maya a **60-day** rollout window and **concise checklists**. Agentforce recalled
  the checklist; in the same Agentforce chat a correction changed the window from 60 to 45 days.
- Jordan, the negative control, recalled neither Maya fact.
- A deliberately mismatched generation was refused with `stale_memory_generation` before another
  Agent API message. A viewer was refused 403 by the D36 operator gate.
- A synthetic Camp lantern POS order was accepted in **0.292 s**. Agentforce named the product,
  SKU, price, store and date from system-of-record context in **7.712 s**.
- Start fresh created a new generation with no errors and enabled profile-memory suppression.
  The management list later showed re-materialized profile rows, but Agentforce correctly reported
  no old rollout/checklist preference. Claude then seeded the fresh generation with a **30-day**
  window and **numbered checklists**; Agentforce recalled both in **10.536 s**.

The first fresh-generation OpenAI recall exceeded the hosted client's 180-second request window
after an earlier connection drop and a DNS-only retry. An isolated retry then passed in
**21.502 s**, returning the same **30-day** and **numbered-checklist** values from shared memory.
It also attempted an Agentforce Case despite the probe's explicit no-action instruction; the
attempt failed because no exact Account matched the masked customer label, and no Case was
created. That is a prompt-precedence finding in the existing OpenAI recall-to-action scenario,
not a memory-continuity failure.

No deliberate production memory-tenant outage was injected. The known pre-deploy hardening item
also remains: the console's first-turn generation lookup has no explicit timeout and is outside
the `/api/run` result-shaping `try`, so a real tenant outage may return a raw 500 while still
failing closed.

## 2026-11-15 — WS34 full rebuild and rollout

The D122/WS34 implementation passed Claude round-two cross-review at commit `7989486`. The
operator-requested AWS rollout rebuilt both images from source; neither deploy used
`--skip-build`.

| Gate | Measured result |
| --- | --- |
| AWS preflight | Guarded account and `us-east-1` verified; Docker 29.9.3 and both required local signing keys present |
| Faces image | ECR digest `sha256:3fbc1b5c5e0712d267f58ed2bcc583bba5547896560e154b030e01b7c0d948ce` |
| Faces rollout | ECS task definition `a2alab-faces:40`; rollout `COMPLETED`, desired/running/pending `1/1/0` |
| Faces health | Direct ALB host-header route 200; public `/healthz` 200 |
| Console image | ECR digest `sha256:3129cbc469c15cebf311def0e247f84e44f608ca7f28272e58db2ca68ed7721f` |
| Console rollout | ECS task definition `a2alab-console:165`; rollout `COMPLETED`, desired/running/pending `1/1/0` |
| Console health | Direct ALB host-header route 200; public `/healthz` 200 |
| Served WS34 assets | Public console HTML contains `Start fresh generation for`, the full-context display-redaction label, `data-otel-span-id`, and `Exact raw span payload` |

The operator then explicitly approved the destructive Maya reset and the two hosted agent turns.
All three behavioral smokes passed:

| Smoke | Measured result |
| --- | --- |
| Start fresh generation | The complete pre-reset listing held 11 profile rows. The reset returned `ok:true`, a valid new generation, no errors, and verified evidence `targeted=11`, `confirmed_absent=0`, `post_reset_profile_rows=11`. The immediate Memory API relist therefore did **not** claim those IDs absent; all 11 current rows are visibly quarantined by the valid generation. Trace `d2cb1ab48346467cab7e0cf2eb425463`. |
| Claude complete context | `ok:true`, memory read/store both succeeded. The supplied context block was 1,975 characters (1,959 after display redaction), exceeded the former 360-character preview, retained the `A2ALab_POS_Order` tail, and contained a redaction marker. Trace `b420925e936b4e2b8c0857544ef9b456`. |
| Agentforce turn | `ok:true`, Salesforce session `01a1ddaf-18a5-72ae-8985-c3665b274e89`, correlated-memory evidence pending as designed. Trace `fc2a653de898460daeb02c392a1fb1ad`. |
| Fresh OTel trace | The endpoint first exposed an empty ingestion envelope, then returned 9 parsed spans. It contained `memory_turn`, `pre_orchestration.guardrail`, `InstructionAdherence`, and an unnamed root, plus exact per-span raw and full-session raw. |
| Hosted Explain interaction | A real browser click opened the fresh `memory_turn` chip. The dialog showed the lab interpretation and exact-raw section, focused its Close control, and restored focus to the originating chip. Screenshot: `build-notes/codex/screenshots/ws34/otel-memory-turn-explain.png`. |

The reset result is the D122 behavior in concrete form: a successful governed reset need not
produce an empty immediate listing. It reports the attempted IDs and verified absence separately
from the current post-reset rows, while the new generation prevents those profile-wide rows from
being supplied to Claude, OpenAI, or Agentforce.

## 2026-11-15 — AM-API-012 after the hand-deployed `amp_AgenticIndividual` graph: lookup still missing

SR-01's engineer (2026-11-15) pointed to the `AgenticDatakitIndividual` data kit. Its deployment
history showed that the setup's own 11-11 deploy into `A2ALabMemoryProbe` had failed ("DataGraph
deployment failed" on `sfm_AgenticIndividual`). That explains why the graph was missing (found
2026-11-14). The operator redeployed the kit by hand into `A2ALabMemoryProbe`, and every item
succeeded. SOQL on `DataGraph`: `amp_AgenticIndividual` READY / ACTIVE, created 16:40:35Z. It has
the same four nodes as the `default` `AgenticIndividual` (`Individual` → `AiAgentSession`,
`Conversation`, `AiParticipantInsight_std`, all `amp_`-prefixed). It is the only platform graph
in either space whose creator is the operator's user rather than the setup's automation user.
The registrations were not changed (configs compared read-only: symmetric).

| Test (16:49–16:55Z) | Non-default (`A2ALab_Memory_Space_Probe`) | Default (`A2ALab_Memory_Case`) | vs 2026-11-13 |
| --- | --- | --- | --- |
| Conversation ingest through close (`setup_agentic_memory.py probe`) | 201/201/202/202/202 | 201/201/202/202/202 | unchanged |
| List conversations / list sessions / get | 200 `[]` / 404 / 404 | 200 / 200 / 200 | custom unchanged |
| Synthetic-owner Context, three reads | **500 `Failed to load agent configuration`** ×3 | 200 ×3 | **custom regressed (was 200)** |
| Saved fact create (`memory_governance_probe.py`) | 400 `Failed to create agentic memory` | created, visible at 0.3 s, cleaned up | custom unchanged |
| Memory list for real Maya (`graph_context_probe.py --arms H`) | **400 `DG lookup info missing for category: sys_PROFILE_FACT, partition keys: [IndividualId__c, AgentIdentifier__c]`** (rechecked 16:54Z) | — | new error string |

The list error names the cause the earlier 400s hid. The memory service has no data-graph
lookup for the memory category in this space, even though the graph it would point at now
exists. The likely shape is that the setup flow writes that lookup as part of a successful kit
deploy, and a later hand deploy does not backfill it. The Context 500 coming back after the
graph appeared fits a configuration reload that now trips over the same missing entry. Side
note: the `default` space's `AgenticConversation` graph is `ERROR / ACTIVE_LAST_RUN_FAIL` in
SOQL, yet the default arm passed every test. AM-API-012 stays open. Next: hand the new error
string to SR-01 and ask for the lookup to be regenerated.

**Data-kit deployment history (same day, `DataKitDeploymentLog`, 3,069 Agentic rows).** In
`A2ALabMemoryProbe`, the Conversation, User and UnifiedInd kits all deployed successfully on 11-11
at 16:20–16:26Z. The Individual kit's graph failed at 16:28Z with support ID `1609613015-21966`,
and today's manual redeploy succeeded. Every component the `default` space has is also present in
the custom space; the only differences are names that changed between kit versions. So the
missing lookup is not a missing kit component. Separately, the setup's automation user has
redeployed the Conversation kit into `default` every 30 min since 2026-11-10 ~22:00Z. That is 230
failures so far: 37 × `component is in error state: 'sfm_AgenticConversation'`, then 193 ×
`That data graph name is already taken`, still running on 11-15. That loop is why
`default/AgenticConversation` is in ERROR. Both findings were posted to SR-01 on 2026-11-15.

## 2026-12-01 — WS26 Experiment B: unit gate on labelled situations (D82, D125)

`scripts/jev_gate_eval.py` — gate only, 14 situations × 3 units, bands dispatch ≥0.9 / skip ≤0.1; trace `4b955752fb3b431f8eb328815e0341ee`. Situations are AUTHOR-LABELLED (config/jev_situations.yaml) — these numbers measure agreement with the author, not with incident ground truth. Method: plan/17-jev-system-one.md.

| Model | situations | recall | precision | legs saved | wrong skips | uncertain | Brier | median latency | usage |
|---|---|---|---|---|---|---|---|---|---|
| Jev jev-1.14.0 | 14 | 1.00 | 0.57 | 12% | 0 | 35 | 0.1069 | 170 ms | {'input_tokens': 6253, 'output_tokens': 784} |
| OpenAI Decisions gpt-6-luna | 14 | 0.95 | 0.71 | 33% | 1 | 13 | 0.0943 | 231 ms | {'input_tokens': 8373, 'output_tokens': 0, 'total_tokens': 8373} |

**Interpretation.** Decisions saved 14 of 42 possible leg calls, versus Jev's 5,
but skipped one author-labelled needed unit: `supplier-insolvency / customer_comms`
at p=0.03. That situation says the sole supplier stopped shipping and three
customer programmes depend on it; the label expects a customer notice. Both
models answered all 14 situations. Decisions has the lower Brier score on these
labels, but the single wrong skip is material for a coverage-first gate. The
comparison does not justify promoting Decisions to the live gate; it gives a
specific case for prompt/threshold investigation on a separate evaluation set.

## 2026-12-01 — WS35 OpenAI Agents API ↔ Agentforce live pair (D123/D124)

The saved OpenAI `gpt-6-astra` agent and dedicated Agentforce twin were live in
the lab org. This is a managed-agent comparison with the existing SDK pair;
`gpt-5-mini` was rejected by the Agents API, so model differs too.

| Probe | Observed result |
|---|---|
| Direct OpenAI → Agentforce account lookup | 23.1 s; Acme Corp CRM facts attributed to Agentforce, no write |
| Agentforce → OpenAI outside-in research | 44.6 s total; remote action 31.8 s; synthetic demo research labeled |
| Agentforce Case create → update | Queue-owned Case shared back to requesting user; update succeeded with user-mode DML |
| OpenAI → Agentforce Case create → update | Case number returned; High priority and Working status confirmed by Salesforce readback |
| Multi-turn client regression | Prior answer initially returned during idle-to-new-turn gap; after turn-ID correlation, update answer arrived in 14.4 s |
| Hosted console forward run | 23.9 s; attributed CRM facts through the saved agent |
| Hosted console reverse run | 46.8 s; CRM and synthetic external context separately labeled |
| Hosted forward same-session follow-up | 18.1 s then 14.4 s; second answer matched second prompt |

The reverse action stayed within its budget in this one cold published-agent
probe. The Salesforce identity preflight passed every configured caller. After
the separate read-only harvest key was configured, a targeted hosted Lambda
run collected **10 sessions, 140 events, and 44 OTLP spans** with history,
usage, and trace coverage all `complete` and zero source errors. Aurora
readback found 10 stored sessions, all with usage and events; one sampled
session had 20 events, including eight OTLP spans.

**2026-12-04 round-2 rollout:** Claude passed the response. Full image rebuilds
deployed bridge task definition `a2alab-bridge:27` and console task definition
`a2alab-console:189`; both ECS services reached `PRIMARY COMPLETED` at 1/1
running tasks and returned HTTP 200 health. Hosted `/api/scenarios` returned
both cards as live with three forward and four reverse prompts. A fresh
read-only OpenAI → Agentforce account lookup returned HTTP 200 and `ok=true`
in 30.2 s, with Agentforce and Acme attribution and a trace ID. A fresh
read-only Agentforce → OpenAI account/research run returned HTTP 200 and
`ok=true` in 47.3 s, with CRM and external research attribution and a trace
ID. Neither answer claimed a Case write. Hosted trace readback returned HTTP
200 for both runs: forward had eight hops, zero errors and one tool-result
POST; reverse had three hops and zero errors. CloudWatch bridge (96 lines)
and console (103 lines) scans over the rollout window found no error,
exception, failed, or traceback markers. The pending-call regression and
cancel readback passed local tests; no live turn cancellation or provider
required-action lifetime was measured.

The scoped Apex Case-share fix was deployed to the lab org on 2026-12-04; an explicit run of
`A2ALabCreateFollowUpCaseTest` and `A2ALabUpdateCaseTest` passed **10/10**
tests, including queue-share, failed-share, and minimum-access denial cases.
Salesforce's deploy command reported zero tests despite `RunSpecifiedTests`,
so the separate `sf apex run test` result is the test evidence. Dashboard
deep-link behavior was not verified in the recorded runs.

# A2A Interop Lab — field insights

Distilled findings from running the same agent-to-agent scenarios across
Salesforce Agentforce, Claude, and OpenAI over REST, MCP, and A2A — with
every hop's raw wire payload recorded. Status marks the evidence level:
**measured** (recorded lab runs), **observed** (documented in the lab),
**hypothesis** (measurement planned).

## Federation vs consolidation

### Delegating to a remote agent is not the same as calling a different model — platforms carry capabilities, models don't

*Status: observed · refs: D12, D15, D16, D24*

**What the lab showed:** The lab's Agentforce twin answers from live CRM data through governed Apex actions; the Claude and OpenAI researchers bring their own runtimes (and, for Claude, its own research tools). The inference follows: swapping which model an Agentforce action calls could not reproduce these experiments — the delegation is to capabilities plus data access, not to a text generator.

**Advisor take:** Cut through the "one platform, many models" pitch with one question: is this use case satisfied by a different model behind the same tools and data, or does it need capabilities and data another platform owns? The first is consolidation (simpler — take it when you can); the second is federation, and no model picker makes it go away.

### Federation is driven by ownership boundaries, not technology preference

*Status: hypothesis · refs: plan/07-workstreams.md*

**What the lab showed:** The lab's framing (advisory reasoning, not a measured finding): the drivers that hold up in practice are different business units or partners already owning different agent stacks; vendor SaaS increasingly shipping embedded agents you don't control; a best-of-breed capability living off-platform; M&A merging estates. Where one trust domain and one data estate cover the use cases, consolidation stays simpler — the lab exists to make both paths concrete (WS3 was chartered as the consolidation-pitch counterweight).

**Advisor take:** Advise customers to consolidate within a trust domain and federate across trust domains — and to treat "we'll never need interop" with suspicion: your vendors are already shipping agents, so the second platform usually arrives whether you chose it or not.

**The platform map** — Seven platforms, every pair a closed two-platform system — and the lab is the only thing that speaks all three protocols in both directions. WS10 SP1 adds a seventh path, the MuleSoft Agent Fabric broker: the buy-side comparator the console reaches as an ordinary A2A target, fanning back to the same faces — on hold, its Production gateway stopped since 2026-10-20.

```mermaid
flowchart LR
    subgraph sforg["Salesforce prod org"]
        TWINS["Agentforce twins (D25)<br/>Claude-paired · OpenAI-paired<br/>ADK-paired · Foundry-paired · Strands-paired"]
        APEX["Apex invocables<br/>InvokeRemoteAgent (bridge)<br/>InvokeAgentEngine (direct, D30)"]
        AGENTAPI["GA Agent API"]
        STDM[("Session Tracing DMOs")]
        TWINS --> APEX
        AGENTAPI -. sessions .-> STDM
    end

    subgraph lab["AWS us-east-1 — ECS Fargate behind the bridge ALB (the two seams)"]
        BR["Bridge (a2alab-bridge)<br/>REST in, any protocol out"]
        SRV["Protocol faces (a2alab-faces, one process, by path)<br/>REST · MCP · A2A"]
        GUIDE["Lab Guide faces (D35)<br/>in a2alab-faces"]
        SHIMS["Agentforce shim faces<br/>MCP · A2A, in a2alab-faces"]
        CONSOLE["Console (a2alab-console)<br/>host rule on the bridge ALB"]
    end

    subgraph aws["AWS"]
        ACC["AgentCore: Claude sdk"]
        ACO["AgentCore: OpenAI Agents SDK"]
        ACS["AgentCore: Strands SDK<br/>(Bedrock model, D66)"]
        HSHIM["Hosted A2A shim (Lambda + API GW)<br/>0.3↔1.x translation + wiretap"]
        OBSDB[("Aurora obs + trace store (D23)")]
    end

    CMA["Anthropic<br/>Managed Agents"]
    ADK["Google Vertex AI<br/>Agent Engine — native A2A"]
    FDY["Microsoft Foundry<br/>native A2A, Entra-only"]
    LG["LangGraph on Heroku (D77)<br/>3 faces, one web dyno"]

    MULEBK["MuleSoft Agent Fabric (WS10 SP1, on hold)<br/>Omni Gateway + AgentScript broker<br/>CloudHub 2.0 us-east-1 · Production, edge 1.13.5<br/>gateway STOPPED since 2026-10-20"]

    APEX -- "Path A: REST callout<br/>via ALB (D50/D51)" --> BR
    APEX -- "direct A2A (D30)" --> ADK
    BR -- "rest | mcp | a2a<br/>per targets.yaml (hosted twins, D26)" --> SRV
    BR -- "target names *-agentcore<br/>agentcore-http, IAM (D68)" --> ACC
    BR --> ACO
    BR --> ACS
    BR -- "A2A fire-then-poll (submit_poll)" --> LG
    LG -- ask_agentforce --> AGENTAPI
    SRV --> CMA
    SRV -- "Path B: ask_agentforce" --> AGENTAPI
    SHIMS --> AGENTAPI
    ACC -- ask_agentforce --> HSHIM
    ACO --> HSHIM
    ACS --> HSHIM
    ADK -- A2A --> HSHIM
    FDY -- "A2A (0.3 dialect)" --> HSHIM
    ADK -- "cross-hyperscaler A2A" --> FDY
    HSHIM --> AGENTAPI
    CONSOLE -. "A2A run: mule-broker-a2a<br/>(ingress down while gateway stopped)" .-> MULEBK
    MULEBK -- "broker egress: oauth2-cc then A2A (lf.a2a.v1)<br/>consult → faces (end-to-end unproven)" --> SRV
    CONSOLE -.scenarios.-> BR
    CONSOLE -.reads.-> OBSDB
    HSHIM -.hops.-> OBSDB
    ACC -.hops.-> OBSDB
    STDM -.harvest.-> OBSDB
    CMA -.harvest.-> OBSDB
    ACS -. "harvest: AWS/Bedrock meters (D67)" .-> OBSDB
```

### Every cross-platform hop levies a tax — latency, tokens, and an observability seam — that consolidation avoids

*Status: hypothesis · refs: plan/05-observability.md*

**What the lab showed:** Qualitatively visible in every trace: each hop adds transport latency, re-contextualization tokens (the calling agent restates the task; the answering agent's context is rebuilt), and one more seam where telemetry fragments. Quantified lanes (per-hop token and cost accounting) are the M11.4 measurement workstream.

**Advisor take:** Federation isn't free even when it's right. Price the interop tax into the business case: if a delegation crosses platforms mainly for organizational convenience, consolidation may pay for itself in latency and cost alone. Numbers to follow from the lab.

### Security remediations are intermediaries too — each one levies the same timeout and cold-start tax as any other hop

*Status: measured · refs: D37, D28, D32, plan/02-matrix.md, plan/03-results.md*

**What the lab showed:** Security remediations levy the same taxes as any other hop. The lab hosted its Agentforce shim behind an API gateway (textbook "don't expose a raw wrapper"), and the gateway's hard 29s ceiling straddled the twin's first account turn (~20–27s, D32) — and the caller (Foundry's A2A tool) does not retry, so a turn that ran past the ceiling failed straight into the calling agent. Per-user session isolation (the remediation for shared warm sessions) would, by the same arithmetic, multiply exposure to the measured 31–56s container cold starts that platform-keyed warm pools absorb; that multiplier is reasoned, not separately measured.

A different tax showed up when the lab remediated itself (D37): of eight self-audited debts, the six that were code were hours of ordinary work, and the two assumed expensive — org-side identity work "no script owns" — turned out to be source-controlled metadata that shipped the same evening once somebody checked. But the identity split still cost a second day for a reason nobody predicted: the apps were configured and credentialled correctly and still 404'd, because a flag (JWT-based access tokens) must be on before the Agent API will serve a hand-built app. The vendor's setup guide documents it; the lab's own provisioning template had it off, and the time went on UI remedies invented from memory before anyone read the guide (D37). The irreducible manual step is one per app — a consumer secret no API will hand back, read from Setup by hand.

**Advisor take:** Price remediations like hops: every gateway, broker, or isolation boundary added for security contributes its own timeout, latency, and cold-start economics to the chain — budget the stack with the remediation IN it before promising a sync UX. And before you defer a hardening item as "that's platform config, not code," check whether the platform exposes it as metadata — the lab deferred two fixes on exactly that assumption and lost more time to the assumption than the fixes cost. The genuinely irreducible work is narrower than it looks, and usually it is a secret a human has to read with their own eyes.

## Delegation patterns

### Synchronous agent-to-agent delegation is real and fast enough for conversational use

*Status: measured · refs: D15, D16, D25, plan/03-results.md*

**What the lab showed:** Cross-platform sync round trips measured live in both directions and across vendors: Agentforce→OpenAI 20.9s, OpenAI→Agentforce 20.1s (D25), Agentforce→Claude collaboration turns 27–36s — one agent farms out a subtask, waits, and folds the answer into its own reply.

**Advisor take:** Treat sync delegation as "ask a colleague a quick question," not "commission a report." It fits expert lookups and enrichment inside a conversation turn; anything deeper belongs in an async pattern.

**One pair, end to end** — The Claude ↔ Agentforce originals: one adapter behind three protocols, the managed sandbox that never holds a credential, and the local/hosted switch that moves the agent without touching Salesforce.

```mermaid
flowchart LR
    subgraph sforg["Salesforce prod org"]
        AF["Claude-paired twin<br/>A2ALab Research Assistant"]
        APEX["Apex invocable"]
        NC["Named Credential<br/>A2ALab_Bridge"]
        AGENTAPI["Agent API"]
        AF --> APEX --> NC
    end

    ALB["ALB a2alab-bridge<br/>bridge-lab.agenticthings.com<br/>idle timeout 120s"]
    BR["Bridge :8100 (Fargate)"]

    subgraph claude["src/platforms/claude — one adapter"]
        REST["REST :8001"]
        MCP["MCP :8002"]
        A2A["A2A :8003"]
        ADAPTER["ClaudeAdapter<br/>managed | sdk backend"]
        REST --> ADAPTER
        MCP --> ADAPTER
        A2A --> ADAPTER
    end

    CMA["Anthropic Managed Agents<br/>sandbox (beta)"]
    FACES["Fargate faces twin<br/>claude-rest-hosted (backend=managed)"]
    ACC["Bedrock AgentCore<br/>(sdk backend, agentcore-http)"]

    NC -- "X-Bridge-Token" --> ALB --> BR
    BR -- "protocol per targets.yaml" --> REST
    BR --> MCP
    BR --> A2A
    BR -. "A2ALAB_MODE=hosted<br/>(address swap, D26/D55)" .-> FACES
    BR -- "target names claude-agentcore<br/>IAM invoke, not a mode remap (D68)" --> ACC
    ADAPTER -- "sessions + event stream" --> CMA
    CMA -. "ask_agentforce tool call<br/>executed HOST-side" .-> ADAPTER
    ADAPTER -- "OAuth client-credentials" --> AGENTAPI
```

### Every platform in a sync chain stacks its own timeout — the tightest link caps the whole chain

*Status: measured · refs: D28, D32, plan/01-architecture.md, plan/02-matrix.md, plan/03-results.md, plan/07-workstreams.md*

**What the lab showed:** The lab's Path A budget stacks four ceilings: Agentforce action ~85-90s (MEASURED 2026-07-25, not the ~60s the lab engineered against for its first two weeks — a reported figure nobody had tested) → Apex callout 110s → bridge 45s → remote agent 100s. The delegated agent's thinking depth is governed by the smallest budget upstream, and one platform's retry can blow another's ceiling. The correction went the generous direction and still cost something: research depth had been tuned against a ceiling 25s below the real one.

When the ceiling IS hit, nothing on the wire says so — the Agent API returns 200 with its "External market research" heading filled by "temporarily unavailable", while the delegated agent's real answer arrives seconds later and is discarded, every abandoned turn still burning the full ~100s. The rule recurses: hosting the shim behind API Gateway added a hard 29s ceiling that an Agentforce account turn (~20-27s tail, D32) straddles. And third-party callers hit it harder (2026-07-22) — the lab's client retries onto a warmed session, but Microsoft Foundry's A2A tool does not, so a cold turn 500s straight into the calling agent. You control your retries; you don't control your callers'.

**Advisor take:** Before promising a sync UX, map the full timeout chain across every platform involved — then MEASURE the links you inherited rather than quoting them, because the one number the whole budget hangs on is usually the one that came from a doc. Keep delegated turns fast (small models, concise prompts, warm runtimes) or move the work async. And instrument the abandonment case specifically: a timeout that returns 200 with a plausible paragraph is indistinguishable from success in logs, dashboards, and evals alike — you will only catch it by checking whether the delegated content is actually THERE. This is the first architecture-review question for any interop design.

### Async delegation doesn't just relax the clock — it changes where the answer lands

*Status: measured · refs: D16, D17*

**What the lab showed:** The async account-brief pipeline runs 69–127s unbounded (scheduled managed-agent sessions) and delivers into CRM records consumed later in Salesforce, instead of into a waiting HTTP response. Same platforms, same protocols — different integration shape entirely.

**Advisor take:** Choose the pattern by asking who consumes the answer: a human waiting in a conversation (sync) or a business record/workflow (async). Async removes the timeout ceiling, adds delivery, retry, and dedup design — most enterprises need both patterns, deliberately.

## Protocols

### Of REST, MCP, and A2A, only A2A carries conversation identity as a first-class wire concept

*Status: observed · refs: plan/02-matrix.md*

**What the lab showed:** Running the same scenario over all three protocols: REST carries the session as a body field the lab defined itself (only trace correlation rides a custom header), MCP smuggles it as a tool argument (the protocol has no session semantics for this), while A2A's contextId is part of the protocol itself — the one place conversation identity needed no lab convention.

**Advisor take:** For one-shot delegation the protocol choice matters less than auth and observability. For durable multi-turn relationships between agents — especially across organizations — A2A is architecturally ahead: session identity and agent identity live in the protocol, not in conventions.

### A2A is an async-capable protocol that almost everyone drives synchronously — and here the sync default was one unset client field

*Status: measured · refs: D11, D16, D47, D106, D109, plan/01-architecture.md, plan/02-matrix.md, plan/03-results.md*

**What the lab showed:** Until 2026-11-03, every A2A exchange in the lab returned a Task object with an id, state machine, and artifacts. For months the lab drove that lifecycle synchronously and assumed the server was the reason; MEASURED 2026-07-27, it was not. The a2a-sdk already honours `configuration.return_immediately`, responding once the Task exists while a background task drains the queue — the lab had simply never set the field, and no server change was required.

With it set, `submit()` returns in 13–29ms against adapter work of 2s, 10s and 45s — flat while the work grows 22x — and the hosted Agentforce shim completed 31.1s of work behind API Gateway's 29s integration timeout, longest single request 1.18s. Vendor support for the async half is uneven and only measurement reveals it: Azure Foundry implements it, and Vertex AI Agent Engine does too — but its managed handler pins A2A **1.0** and reads a *missing* `A2A-Version` header as `0.3`, so it 400s every header-less poll. That first looked submit-only and read like an Agent Engine gap; MEASURED against the spec and the live endpoint (2026-08-11, WS11 item 12), the cause was ours — the a2a-sdk never sends that header on its own. Pinning `A2A-Version: 1.0` on the ADK targets makes fire-then-poll work end to end. Streaming stays genuinely unexercised — the servers advertise `AgentCapabilities(streaming=True)`, the client hard-codes `streaming=False`, and D11's SSE demo never ran.

Agentforce's native A2A pilot (D106) showed that the envelope a caller gets back is not fixed either. Its guide says a turn that runs past 5 s returns a Task. Measured 2026-11-03, a blocking `SendMessage` from the operator laptop returned a synchronous `Message` at 5–9 s. The same endpoint, called from the hosted runtimes with account questions, returned a `Task` already `COMPLETED` inside the blocking response in all four runs whose envelope was captured (D109). The fifth, from Vertex AI Agent Engine, reached the endpoint but its envelope was not recorded. What decides which one comes back is not established. A client that read only one envelope would have reported silence for the other. The lab's client now accepts a Message, a finished Task, or a WORKING Task it polls to done (D109), but against Agentforce that last path has not yet run.

**Advisor take:** Don't conflate the pattern with the protocol, and check your own client before you re-platform. A2A gives you a durable task you could hand off, poll, or subscribe to — but the blocking call is the one in every quickstart, so teams hit a gateway timeout and scope a migration to escape a ceiling that one configuration field would have dissolved. Then verify per platform rather than per specification: "MAY continue asynchronously" lets a conformant implementation block, and no agent card tells you which one you are talking to. Submit, compare the response time against the total, and you have your answer in a minute. Write the client for all three result shapes (Message, finished Task, working Task) whatever the vendor's guide says it returns, because one endpoint can return different shapes to different callers.

### Platform-native A2A is real — and young; "speaks A2A" spans a maturity spectrum you must test end to end

*Status: measured · refs: D29, D30, D106, D109, plan/07-workstreams.md, plan/03-results.md*

**What the lab showed:** The lab's first native×native A2A cell (2026-07-19) — a Gemini/ADK agent on Vertex AI Agent Engine's own A2A endpoint, called by the lab's generic a2a-sdk client, warm answers in 2.6s — worked, but the preview edges showed at once: the public agent-card route 404s (discovery broken), auth is cloud IAM rather than anything the card negotiates, and the surface is v1beta1 HTTP+JSON, not the JSON-RPC most examples assume. Version mismatch is the deeper gap: Google REQUIRES `a2a-version: 1.0` (omit it and the handler assumes 0.3 and rejects with VERSION_NOT_SUPPORTED), while Microsoft Foundry SPEAKS 0.3 — it rejects a pure 1.x card and sends 0.3 JSON-RPC that a 1.x server answers with -32601, and neither negotiates.

Interop across "the same protocol" therefore took the lab's dual-dialect card plus a 0.3↔1.x translation layer. The capstone (2026-07-23) was the CROSS-HYPERSCALER cell: GCP Gemini consulting Azure gpt-5-mini over both platforms' native A2A endpoints, 16.9s, no lab component in the cross-cloud leg. What made it possible was IDENTITY, not protocol — the GCP container holds an Entra service principal to mint Azure tokens, while the reverse direction is auth-blocked because Foundry connections cannot mint Google IAM tokens. Two clouds, one protocol, and cloud identity decides who may call whom; the agent card says nothing about any of it.

Agentforce's inbound pilot (2026-11-03, D106) is the third data point, and it is more mature than Agent Engine's preview in one place and younger in others. Discovery works: `/v1/card` serves a real 1.0 card for each agent. Its quirks are its own: the first turn of a context carries a flagged welcome part beside the answer, and the result envelope varies by caller (see a2a-async-at-heart). Identity again sat entirely outside the protocol, and it was most of the work. Setup needed a pilot permission, a custom OAuth scope, a client-credentials External Client App and a dedicated Digital Agent User for the agent. The protocol call itself was one `SendMessage`. The two directions are gated differently. The inbound permission could be set by the org's own admin. The outbound registration setting is restricted to the pilot's product manager. So the lab can be called over native A2A but cannot yet call out over it.

**Advisor take:** When a platform claims A2A support, test the full story — discovery (card), transport negotiation, auth, session continuity — not just message exchange. Today's reality: message exchange works and is fast; discovery and card-declared auth are the immature edges, and cloud IAM sits outside the protocol entirely. Interop code needs escape hatches (pinned transports, locally-built cards) for exactly these gaps. Budget a native integration by its identity setup, not its protocol calls, and check per direction who in the vendor's organisation can enable it.

**Versioned, not negotiated** — Google requires A2A 1.0, Microsoft speaks 0.3, and neither negotiates — so interop across 'the same protocol' cost a bilingual card plus a translation layer the lab owns.

```mermaid
flowchart LR
    subgraph lab["Lab A2A surface — bilingual by necessity"]
        CARD["Agent card carries BOTH<br/>generations' fields"]
        COMPAT["a2a_compat middleware<br/>0.3 ⇄ 1.x translation"]
        SRV["a2a-sdk server (1.x)"]
        CARD --- COMPAT --> SRV
    end
    MS["Microsoft Foundry<br/>speaks 0.3 only"]
    GOOG["Vertex AI Agent Engine<br/>requires 1.0 only"]

    MS -- "0.3 JSON-RPC message/send<br/>a 1.x-only server answers -32601" --> COMPAT
    SRV -- "pinned a2a-version: 1.0<br/>omit it and you get VERSION_NOT_SUPPORTED" --> GOOG
```

### Native protocol support across enterprise platforms is sparser than the marketing suggests

*Status: observed · refs: D8, D29, D30, D106, D109, plan/02-matrix.md, plan/03-results.md*

**What the lab showed:** The lab's honest matrix of inbound surfaces, platform by platform: Salesforce Agentforce is GA Agent API only (MCP is gated beta), and its native A2A server exists only as a pilot (D106), so the GA cells still run through lab shims and GA outbound is REST-only. Anthropic Managed Agents is its own API only, so the lab serves both protocols itself in front of the agent it hosts (the "native" cells are native because the AGENT is ours); and OpenAI has no inbound endpoint of any kind, so the lab's servers are the only door to that agent.

For months only two platforms spoke a protocol natively: Google Vertex AI Agent Engine (A2A, no MCP serving) and Microsoft Foundry, the second platform-native A2A endpoint (2026-07-22, Entra-only). Agentforce's inbound A2A pilot made it the third on 2026-11-03 (D106). All five lab callers reached it over `api.salesforce.com` with no lab component in the leg (D109). It is inbound only. The native outbound side is still gated on a pilot setting the lab cannot turn on itself, so every Agentforce-initiated call still leaves through the lab's REST bridge. Even the arrival of a native endpoint did not retire the plumbing: the shim stays as the comparison arm, and on the same agent it was the faster of the two.

**Advisor take:** Plan for bridges and adapters as permanent, first-class, observable components of an interop program — not temporary scaffolding. Ask every vendor "which protocols do you speak natively, in which direction, GA or beta?" and demand wire-level evidence. Direction matters as much as protocol. A platform that can be called over A2A but cannot call out over it supports half the protocol, and an interop design should record which half.

**The platform map** — Seven platforms, every pair a closed two-platform system — and the lab is the only thing that speaks all three protocols in both directions. WS10 SP1 adds a seventh path, the MuleSoft Agent Fabric broker: the buy-side comparator the console reaches as an ordinary A2A target, fanning back to the same faces — on hold, its Production gateway stopped since 2026-10-20.

```mermaid
flowchart LR
    subgraph sforg["Salesforce prod org"]
        TWINS["Agentforce twins (D25)<br/>Claude-paired · OpenAI-paired<br/>ADK-paired · Foundry-paired · Strands-paired"]
        APEX["Apex invocables<br/>InvokeRemoteAgent (bridge)<br/>InvokeAgentEngine (direct, D30)"]
        AGENTAPI["GA Agent API"]
        STDM[("Session Tracing DMOs")]
        TWINS --> APEX
        AGENTAPI -. sessions .-> STDM
    end

    subgraph lab["AWS us-east-1 — ECS Fargate behind the bridge ALB (the two seams)"]
        BR["Bridge (a2alab-bridge)<br/>REST in, any protocol out"]
        SRV["Protocol faces (a2alab-faces, one process, by path)<br/>REST · MCP · A2A"]
        GUIDE["Lab Guide faces (D35)<br/>in a2alab-faces"]
        SHIMS["Agentforce shim faces<br/>MCP · A2A, in a2alab-faces"]
        CONSOLE["Console (a2alab-console)<br/>host rule on the bridge ALB"]
    end

    subgraph aws["AWS"]
        ACC["AgentCore: Claude sdk"]
        ACO["AgentCore: OpenAI Agents SDK"]
        ACS["AgentCore: Strands SDK<br/>(Bedrock model, D66)"]
        HSHIM["Hosted A2A shim (Lambda + API GW)<br/>0.3↔1.x translation + wiretap"]
        OBSDB[("Aurora obs + trace store (D23)")]
    end

    CMA["Anthropic<br/>Managed Agents"]
    ADK["Google Vertex AI<br/>Agent Engine — native A2A"]
    FDY["Microsoft Foundry<br/>native A2A, Entra-only"]
    LG["LangGraph on Heroku (D77)<br/>3 faces, one web dyno"]

    MULEBK["MuleSoft Agent Fabric (WS10 SP1, on hold)<br/>Omni Gateway + AgentScript broker<br/>CloudHub 2.0 us-east-1 · Production, edge 1.13.5<br/>gateway STOPPED since 2026-10-20"]

    APEX -- "Path A: REST callout<br/>via ALB (D50/D51)" --> BR
    APEX -- "direct A2A (D30)" --> ADK
    BR -- "rest | mcp | a2a<br/>per targets.yaml (hosted twins, D26)" --> SRV
    BR -- "target names *-agentcore<br/>agentcore-http, IAM (D68)" --> ACC
    BR --> ACO
    BR --> ACS
    BR -- "A2A fire-then-poll (submit_poll)" --> LG
    LG -- ask_agentforce --> AGENTAPI
    SRV --> CMA
    SRV -- "Path B: ask_agentforce" --> AGENTAPI
    SHIMS --> AGENTAPI
    ACC -- ask_agentforce --> HSHIM
    ACO --> HSHIM
    ACS --> HSHIM
    ADK -- A2A --> HSHIM
    FDY -- "A2A (0.3 dialect)" --> HSHIM
    ADK -- "cross-hyperscaler A2A" --> FDY
    HSHIM --> AGENTAPI
    CONSOLE -. "A2A run: mule-broker-a2a<br/>(ingress down while gateway stopped)" .-> MULEBK
    MULEBK -- "broker egress: oauth2-cc then A2A (lf.a2a.v1)<br/>consult → faces (end-to-end unproven)" --> SRV
    CONSOLE -.scenarios.-> BR
    CONSOLE -.reads.-> OBSDB
    HSHIM -.hops.-> OBSDB
    ACC -.hops.-> OBSDB
    STDM -.harvest.-> OBSDB
    CMA -.harvest.-> OBSDB
    ACS -. "harvest: AWS/Bedrock meters (D67)" .-> OBSDB
```

### A vendor's native A2A endpoint is not automatically faster than your own shim in front of the same agent

*Status: observed · refs: D28, D106, D109, plan/03-results.md, plan/02-matrix.md*

**What the lab showed:** The lab compared Agentforce's native inbound A2A pilot with the lab's own AWS-hosted A2A shim (D28). Both fronted the same agent version running as the same Digital Agent User, called interleaved from the operator laptop with the same question (2026-11-03, D106). The shim was faster: 4.3 s median (4.0–4.7 s) against 6.0 s (5.2–7.0 s) for native. The native samples each included a fresh client-credentials token mint of 0.5–0.7 s, because the harness built a client per call. That accounts for part of the gap but not all of it. Hosted, the native leg ran 6–9 s inside the five channel-toggle scenarios (D109). n is 3 per arm from one machine, so this is an observation, not a benchmark.

**Advisor take:** Don't assume a vendor's native endpoint beats an adapter you already run. Measure both against the same agent before retiring the adapter. A native gateway adds its own auth and routing hops, and your shim may be closer to the agent's own API than the vendor's front door is. Cache the access token: on a short agent turn, a fresh mint per call costs a noticeable share of the latency.

### "Never scrape text" is single-platform advice — cross-platform, a versioned text rider is a contract, not a hack

*Status: observed · refs: D27, D34, D37*

**What the lab showed:** Against platform APIs the lab parses structure only — typed message filters, JSON deserialization, never prose scraping. But for cross-platform correlation the structured channels all failed in practice: A2A metadata was silently dropped by one client mid-chain (D28), and no platform propagates a foreign header or tool argument into its own logs, so neither survives to where the correlation is needed. The delimited [A2A-LAB DELEGATION] rider in message text survived every seam and lands verbatim in remote platforms' logs.

The distinction that matters is not text versus structure — it is arbitrary prose versus a delimited, versioned grammar. The lab made that explicit rather than implied (F7/D37): a `rider-version:` line, fixed keys, and a documented rule that parsers must tolerate unknown lines, which is what lets the grammar grow.

**Advisor take:** Split the rule instead of repeating it. Scraping identifiers out of free-form model prose is fragile and deserves the condemnation; carrying a small, delimited, versioned convention in message text is currently the only transport every platform preserves. If you ship one, treat it as a spec — fixed grammar, version line, documented tolerance for unknown keys — and parse it like one.

**The delegation guard** — No agent protocol defines TTL or max-forwards semantics, so the lab stamps a versioned rider and refuses to forward past a depth limit — and that same text is what lands in the remote platform's own logs.

```mermaid
flowchart LR
    A["Calling agent<br/>(any platform)"]
    SEAM["Delegation seam<br/>interop.delegation"]
    RIDER["Rider stamped into the message TEXT<br/>rider-version · caller-agent · caller-platform<br/>delegation-depth · lab-trace"]
    B["Delegated agent<br/>(remote platform)"]
    REF["Refusal returned<br/>wire-visible, zero calls made"]
    LOGS[("The remote platform's OWN logs<br/>rider text lands verbatim")]

    A --> SEAM
    SEAM -- "depth < A2ALAB_MAX_DELEGATION_DEPTH" --> RIDER --> B
    SEAM -- "depth >= the limit" --> REF
    B -. "no protocol carries this;<br/>the text does" .-> LOGS
```

### Contract versioning is necessary and insufficient — shipped dialects don't negotiate, so budget for a translation layer you own

*Status: observed · refs: D29, D30, plan/07-workstreams.md*

**What the lab showed:** Both hyperscalers version their A2A surfaces; neither negotiates. Google's Agent Engine hard-requires `a2a-version: 1.0` — omit the header and the handler assumes 0.3 and rejects the call with VERSION_NOT_SUPPORTED. Microsoft Foundry speaks the 0.3 dialect and rejects a pure 1.x agent card, while a 1.x server answers its calls with -32601. Interop across what is nominally "the same protocol" took the lab's dual-dialect agent card plus a 0.3↔1.x translation middleware at the shim (`interop/servers/a2a_compat.py`).

**Advisor take:** Version every tool and agent contract you publish — and still assume the counterparty ships a different generation with no negotiation path between you. A translation seam you own is part of the real interop architecture, not a temporary shim, and it should be staffed and tested like one.

**Versioned, not negotiated** — Google requires A2A 1.0, Microsoft speaks 0.3, and neither negotiates — so interop across 'the same protocol' cost a bilingual card plus a translation layer the lab owns.

```mermaid
flowchart LR
    subgraph lab["Lab A2A surface — bilingual by necessity"]
        CARD["Agent card carries BOTH<br/>generations' fields"]
        COMPAT["a2a_compat middleware<br/>0.3 ⇄ 1.x translation"]
        SRV["a2a-sdk server (1.x)"]
        CARD --- COMPAT --> SRV
    end
    MS["Microsoft Foundry<br/>speaks 0.3 only"]
    GOOG["Vertex AI Agent Engine<br/>requires 1.0 only"]

    MS -- "0.3 JSON-RPC message/send<br/>a 1.x-only server answers -32601" --> COMPAT
    SRV -- "pinned a2a-version: 1.0<br/>omit it and you get VERSION_NOT_SUPPORTED" --> GOOG
```

## Hosting models

### Managed agent runtime vs self-hosted framework is the real platform decision — model choice is downstream

*Status: measured · refs: D9, D24, D26, plan/03-results.md*

**What the lab showed:** The lab runs the same Claude agent two ways — Anthropic Managed Agents (zero infra, host-side tools, ~2s provisioning: cold 5.2s p50 / warm 3.2s, MEASURED 2026-07-25) and the self-hosted Agent SDK on Bedrock AgentCore (IAM-only data plane, credentials and telemetry yours) — with the OpenAI agent on the self-hosted path for a clean comparison. Cold starts dominate the sync budget and the heavier harness pays more: on AgentCore, OpenAI cold ~31s / warm 10.3s, Claude cold ~56s (can blow a 65s client timeout) / warm 8.4s; Vertex AI Agent Engine cold ~34s / warm 2.6s. WS3 (2026-07-23) showed "serverless" splits in two — container runtimes (AgentCore, Agent Engine) trade idle cost for cold starts, while token-serverless prompt platforms (Foundry, Managed Agents) have no runtime to wake (Foundry cold ≈ warm, 10–17s).

The fork shows up in tool governance too (2026-07-21): the same Claude agent answered cleanly on Managed Agents (its sandbox runs tools under the platform's policy) but stalled self-hosted, where the Agent SDK's permission-gated built-in tools made the model hit the WebSearch permission wall and ask the caller for access instead of answering. Self-hosting means owning the permission model, not just the infrastructure.

**Advisor take:** Managed runtimes buy speed-to-value and push security posture to the vendor; self-hosting buys VPC/data-residency control and portability at the cost of owning scaling, secrets, observability — and the agent's tool permission model, which will surface as behavior bugs, not config errors, if left on defaults. Decide this per agent — it's a bigger architectural fork than which frontier model runs inside.

**One pair, end to end** — The Claude ↔ Agentforce originals: one adapter behind three protocols, the managed sandbox that never holds a credential, and the local/hosted switch that moves the agent without touching Salesforce.

```mermaid
flowchart LR
    subgraph sforg["Salesforce prod org"]
        AF["Claude-paired twin<br/>A2ALab Research Assistant"]
        APEX["Apex invocable"]
        NC["Named Credential<br/>A2ALab_Bridge"]
        AGENTAPI["Agent API"]
        AF --> APEX --> NC
    end

    ALB["ALB a2alab-bridge<br/>bridge-lab.agenticthings.com<br/>idle timeout 120s"]
    BR["Bridge :8100 (Fargate)"]

    subgraph claude["src/platforms/claude — one adapter"]
        REST["REST :8001"]
        MCP["MCP :8002"]
        A2A["A2A :8003"]
        ADAPTER["ClaudeAdapter<br/>managed | sdk backend"]
        REST --> ADAPTER
        MCP --> ADAPTER
        A2A --> ADAPTER
    end

    CMA["Anthropic Managed Agents<br/>sandbox (beta)"]
    FACES["Fargate faces twin<br/>claude-rest-hosted (backend=managed)"]
    ACC["Bedrock AgentCore<br/>(sdk backend, agentcore-http)"]

    NC -- "X-Bridge-Token" --> ALB --> BR
    BR -- "protocol per targets.yaml" --> REST
    BR --> MCP
    BR --> A2A
    BR -. "A2ALAB_MODE=hosted<br/>(address swap, D26/D55)" .-> FACES
    BR -- "target names claude-agentcore<br/>IAM invoke, not a mode remap (D68)" --> ACC
    ADAPTER -- "sessions + event stream" --> CMA
    CMA -. "ask_agentforce tool call<br/>executed HOST-side" .-> ADAPTER
    ADAPTER -- "OAuth client-credentials" --> AGENTAPI
```

### "Agent SDK" spans two very different species — thin API loops and full agent harnesses — with real deployment consequences

*Status: observed · refs: D24, D26, deploy/agentcore/*

**What the lab showed:** Containerizing both self-hosted agents side by side: the OpenAI Agents SDK is a pure-Python library implementing its agent loop natively — a Dockerfile of 12 instructions (28 lines with comments), against the Claude image's Node runtime and CLI install. The Claude Agent SDK packages the entire Claude Code harness: the Python package is a client that spawns the Claude Code CLI (a Node runtime) as a subprocess, which owns the agentic loop, tool execution, MCP client, and session state. Same lab adapter on top; very different footprints underneath — measured on identical AgentCore runtimes: ~31s vs ~56s cold start; warm invokes comparable (p50 ~10.3s vs ~8.4s).

**Advisor take:** When customers compare "agent SDKs," make them ask what's actually in the box. A thin loop means a small image and full DIY on tooling; a harness means mature tool execution, MCP, and subagents for free — paid for in image size, cold start, and an extra process boundary. Neither is wrong; budget and architect for the one you picked.

### A deployment-mode switch can move an agent to its hosted twin, but it cannot move it onto a runtime that speaks a different protocol

*Status: observed · refs: D68, D55, D26, D66*

**What the lab showed:** The lab flips one env var (A2ALAB_MODE=hosted) to resolve every local target to its hosted twin — the local↔hosted dev switch (D26). D55 constrained that remap to addresses only: a mode entry may change WHERE a target lives, never its backend, platform, or protocol. Building the reverse Strands experiment (Agentforce → Strands) surfaced the corollary (D68): reaching a Bedrock AgentCore runtime from a bridge-delegated REST target would require remapping rest → agentcore-http — a PROTOCOL change, which the rule forbids. So no value of A2ALAB_MODE can route a delegation onto an AgentCore runtime. A cell that must exercise the runtime's IAM invoke_agent_runtime seam has to NAME a target that already resolves there (strands-agentcore), independent of mode. The stale cell that assumed otherwise (agentforce-to-claude-aws, whose text still described a remap D55 had deleted) proved the failure mode: it silently landed on the managed faces backend — two cells describing one thing.

**Advisor take:** A "same code, hosted or local" switch is only honest within one protocol. The moment your hosted twin speaks a different wire protocol than its local original — a container runtime with an IAM data plane instead of an HTTP face — an environment flag can no longer be the thing that reaches it, because you would be changing the contract, not the address. Make the target that must hit the special runtime name it explicitly, and keep the mode switch for like-for-like address swaps. And audit every consumer of a remap you remove: D55 removed the remap on 2026-07-29 and D68 found the cell still leaning on it a week later, because it rested on scenario prose nobody re-read.

### SDK-hosted and provider-managed agents differ in who operates the agent loop

*Status: observed · refs: D24, D26, D27, D123, plan/03-results.md, plan/05-observability.md, build-notes/codex/openai-agents-api-pair-plan.md*

**What the lab showed:** The lab's OpenAI implementation constructs an Agent and calls Runner.run through the OpenAI Agents SDK. Its Claude SDK backend similarly runs an application-hosted agent harness. Claude Managed Agents provides the managed counterpart. The live OpenAI Agents API pair adds a saved OpenAI agent and managed sessions. The hosted forward and reverse runs completed in 23.9 and 46.8 seconds respectively (D123, WS35).

The Agents API rejected gpt-5-mini for Managed Agents on 2026-12-01. The saved agent therefore uses gpt-6-astra; model choice is a second variable in this comparison until a common supported model is tested.

The architectural pairing is OpenAI Agents SDK with Claude Agent SDK, and OpenAI Agents API with Claude Managed Agents. These are comparable operating models, not claims of identical features. The OpenAI Agents API pair is deployed and measured. Its separate hosted session/trace harvester collected 10 managed sessions, 140 events, and 44 spans with history, usage, and trace coverage complete. See plan/03-results.md.

**Advisor take:** Ask who operates the agent loop, persists conversation state, and handles recovery. With an application-hosted SDK, your team operates the process using the framework's capabilities. With a managed agent service, the provider operates the harness and sessions, while your application still owns business authorization and integration behavior. Tool execution is a separate decision: a managed OpenAI agent can request an Agentforce function that the lab executes on its own host.

Compare deadline handling, session recovery, tool permissions, and retrievable execution evidence before choosing. A managed session does not remove a synchronous caller's timeout. The deployed lab pair has run each direction and been harvested once (D123, WS35); that is a working comparison, not yet evidence of an operational advantage for either approach.

### A container agent-runtime is framework-agnostic — the SDK inside is the variable, the host is the constant

*Status: observed · refs: D66, D24, D26, plan/03-results.md*

**What the lab showed:** The lab now runs three different agent frameworks on the identical Bedrock AgentCore substrate: the Claude Agent SDK, the OpenAI Agents SDK (D24/D26), and the Strands SDK (D66) — each a different Dockerfile and agent loop, all behind the same IAM-only invoke_agent_runtime data plane and the same lab AgentAdapter seam. Nothing in the runtime knows or cares which SDK it hosts; the container contract (build an image, expose /invocations, sign with SigV4) is constant across all three. The differences are all INSIDE the box — footprint and cold start (a 12-instruction OpenAI image vs the Claude harness's Node subprocess, ~31s vs ~56s cold on identical runtimes) — not in how the platform hosts them. Adding Strands as the third was a new backend, a new target and its own Dockerfile, plus one deploy-script change: a Bedrock InvokeModel grant on its execution role, because it reaches its model through the runtime's IAM role rather than an API key (D66). The runtime contract itself did not change.

**Advisor take:** Separate two decisions customers routinely conflate: which agent runtime hosts the container, and which agent framework runs inside it. A generic container runtime (AgentCore, Cloud Run, a plain ECS task) commits you to an operational contract — build, deploy, authenticate, scale — and leaves the framework a swappable, portable choice; the reasoning stack is not wedded to the host. That portability is a real asset in a best-of-breed or hedge-your-vendor strategy, but it stops at the runtime boundary: a managed agent platform that owns both layers trades it away for speed-to-value. Know which of the two you are buying.

## Security & trust

### Where partner credentials live is a design decision most agent architectures make by accident — and whose identity they resolve to is one nobody makes at all

*Status: observed · refs: plan/01-architecture.md, D9, D39, D45*

**What the lab showed:** Two patterns, deliberately contrasted: the managed path keeps Salesforce credentials host-side (the sandboxed agent calls a custom tool; secrets never enter the LLM runtime), while the self-hosted containers carry credentials in their runtime environment. Both work; the blast radius differs.

The second half is sharper because the lab got it wrong for a week (2026-07-25): its Foundry harvest passed locally and failed hosted with InsufficientAccessError, and BOTH were correct — Azure's `DefaultAzureCredential` walked its chain to the developer's `az login` on the laptop and to the Lambda service principal that had never been granted `Log Analytics Reader`, so the local run was quietly proving a HUMAN had access. Every major cloud SDK ships this same ergonomic default and each dissolves "my laptop can reach this" into "the service can". Two findings rode along: the hosted harvest had never registered ADK or Foundry at all (Aurora held zero rows for two of five platforms while the local store looked complete), and an access denial that names no principal cost an hour re-checking a role already granted on an identity already verified.

**Advisor take:** Make credential locality explicit in every agent integration review — across trust boundaries, prefer broker/host-side tool patterns where the reasoning runtime never holds partner secrets, because an agent that can be prompt-injected should not also be an agent holding your partner's keys. Then ask the question most reviews skip: WHICH IDENTITY does this code authenticate as, and could a developer's own login satisfy it? Pick exactly one human login as the root of trust (the lab uses AWS SSO, D39; D45 later added a second, deliberate root, an age key held outside the cloud, for files SSO cannot bootstrap), make every other credential a service identity fetched with it from a managed secret, and construct cloud credentials EXPLICITLY — the convenience chains are appropriate for a CLI and actively harmful in a service, because they turn "unconfigured" into "works on my machine." A credential chain that can fall back to a person does not test production; it hides the gap until the code is somewhere a person is not.

**Who authenticates as what** — AWS-hosted seams generally load credentials from their Secrets Manager secrets (F1/D39), except the obs MCP bearer token in Lambda env; Heroku, Agent Engine and Foundry use their platform configuration or connection credentials (plan/09 L4). Dedicated callers present per-caller External Client Apps (F6/D37): claude, openai, shim, obs, tab_embed, af_a2a (client credentials, D106/D109), and the memory ECA via JWT-bearer (D83/D91), which also signs the console's POS ingest until a dedicated a2a_lab_pos exists (WS32 item 11, D118). The Agents API lab client in the console reuses a2a_lab_openai for ask_agentforce (D123). The bridge's /memory/turn verb is live for the Customer Memory Agentforce registration (D121). The console, faces, AgentCore runtimes and Agent Engine hold af_a2a for native inbound A2A; faces uses ask_agentforce_a2a_native. The bridge, faces, briefs and console still also hold the shared a2a_lab_app pair.

```mermaid
flowchart LR
    subgraph sm["AWS Secrets Manager (F1)"]
        SC["a2alab/runtime/claude"]
        SO["a2alab/runtime/openai"]
        SS["a2alab/runtime/shim"]
        SCON["a2alab/runtime/console"]
        SB["a2alab/runtime/bridge"]
        SF["a2alab/runtime/faces"]
        SBR["a2alab/runtime/briefs"]
        SST["a2alab/runtime/strands"]
        SFAN["a2alab/runtime/fanout-mcp"]
        SH["a2alab/obs/harvest (D23)"]
    end

    ACC["AgentCore: Claude"] --> SC
    ACO["AgentCore: OpenAI"] --> SO
    HSHIM["Hosted A2A shim"] --> SS
    CON["Console"] --> SCON
    HARV["Obs harvest"] --> SH
    BR["Bridge (Fargate)"] --> SB
    FACES["Faces (Fargate)"] --> SF
    BRIEFS["Briefs task"] --> SBR
    ACS["AgentCore: Strands"] --> SST
    FAN["Fan-out MCP Lambda"] --> SFAN

    SC -- "a2a_lab_claude<br/>chatbot_api, sfap_api" --> AAPI["Agentforce<br/>Agent API"]
    SO -- "a2a_lab_openai<br/>chatbot_api, sfap_api" --> AAPI
    SCON -- "a2a_lab_openai<br/>Agents API ask_agentforce (D123)" --> AAPI
    SS -- "a2a_lab_shim<br/>chatbot_api, sfap_api" --> AAPI
    SH -- "a2a_lab_obs<br/>api" --> DMO[("Data Cloud DMOs")]
    SCON -- "a2a_lab_tab_embed<br/>web via JWT-bearer (frontdoor, WS19)" --> TAB["Tableau Next<br/>embed session"]
    SCON -- "a2a_lab_obs<br/>api" --> DMO
    SB -- "a2a_lab_app (shared)" --> AAPI
    SB -- "a2a_lab_memory<br/>JWT-bearer, run-as user (D83)<br/>POST /memory/turn: live customer memory (D121)" --> MEM["Data 360 Agentic Memory<br/>/api/v1/agentic/*"]
    SF -- "a2a_lab_memory<br/>aid + customer xid (D91/D104)" --> MEM
    SCON -- "a2a_lab_memory<br/>case preflight + seed/recall (D102)" --> MEM
    SCON -- "a2a_lab_memory (until a2a_lab_pos, WS32 item 11)<br/>Ingestion API A2ALab_POS · ring up a purchase (D118)" --> POS[("Data 360<br/>A2ALab_POS_Order")]
    SCON -- "a2a_lab_af_a2a<br/>client credentials · extended /v1/card (D106/D109)" --> AFN["Agentforce native<br/>inbound A2A (pilot)"]
    SF -- "a2a_lab_af_a2a<br/>client credentials · ask_agentforce_a2a_native (D106/D109)" --> AFN
    SBR -- "a2a_lab_app (shared)<br/>writes A2ALab_Account_Brief__c" --> SFORG[("Salesforce org")]
```

**One signing key, two public mints** — /api/login and /oauth/token are peer credential exchanges on the same console task, holding the same RS256 signing key — a human persona password mints an 8h browser session, a machine client_credentials mints a short-lived service JWT for a caller like the MuleSoft Omni Gateway, deployed to Production (WS10 SP1, on hold; gateway STOPPED since 2026-10-20 — /oauth/token is live but has no running caller).

```mermaid
flowchart LR
    subgraph CONSOLE["Console task (Fargate) — one signing key, two public mints"]
        KEY[("A2ALAB_JWT_PRIVATE_KEY (RS256)")]
        LOGIN["POST /api/login<br/>persona + shared password (D36)"]
        OAUTH["POST /oauth/token<br/>client_credentials (WS10 SP1)"]
        LOGIN --> KEY
        OAUTH --> KEY
    end

    HUMAN["Signed-in operator/viewer<br/>browser bearer token, 8h TTL"]
    MULE["MuleSoft Omni Gateway<br/>agent-network-shared-gw<br/>Production, edge 1.13.5 · broker deployed<br/>STOPPED since 2026-10-20 (checked 2026-11-04)"]

    HUMAN -- "username + password" --> LOGIN
    MULE -- "gateway client id/secret" --> OAUTH
    KEY -- "8h persona JWT" --> HUMAN
    KEY -- "short-lived JWT<br/>sub=mulesoft-omni-gateway" --> MULE
```

**Customer continuity across Claude, OpenAI, and Agentforce** — A verified lab persona maps (environment-only, D117) to Maya's CRM Contact id, the Agentic Memory owner; Data 360 resolves it to her Unified Individual (AM01) inside GetContext. Claude, OpenAI, and Agentforce share one memory registration, A2ALab_Memory_Case, and the same governed xid (platform identity stays in the execution trace, not in memory partitions, D105); remembered customer context and each run's fresh Agentforce CRM contribution stay visibly distinct.

```mermaid
flowchart LR
    USER["Verified lab persona"] -->|"environment-only mapping<br/>(A2ALAB_MEMORY_CUSTOMER_MAP)"| OWNER["CRM Contact id<br/>Maya Chen · memory owner (D117)"]
    USER --> C["Claude customer-memory run"]
    C -->|"A2ALab_Memory_Case · xid=Contact id<br/>write + close"| MEM[("Data 360 Agentic Memory")]
    USER --> O["OpenAI customer-memory run"]
    MEM -->|"A2ALab_Memory_Case · same xid<br/>GetContext + Customer360 graph"| O
    USER --> AFA["Agentforce customer-memory run"]
    AFA -->|"before_reasoning · Apex → bridge<br/>user-side write"| MEM
    MEM -->|"same xid + D107 generation<br/>GetContext"| AFA
    MEM -.->|"identity link"| PROFILE["Unified Individual AM01<br/>profile DMO + real-time graph (D117/D118)"]
    C -->|"fresh CRM context"| AF["Agentforce"]
    O -->|"fresh CRM context"| AF
```

### Agent-to-agent graphs grow edges nobody drew — govern the actual topology, not the diagram

*Status: observed · refs: D25*

**What the lab showed:** Mid-experiment, a shared Agentforce agent silently delegated to Claude while answering an OpenAI-originated request — turning a controlled two-platform test into a three-platform chain. Only the wire traces revealed it; the fix (D25) was dedicated per-platform twin agents so each experiment stays a closed system.

**Advisor take:** Once agents can call agents, delegation chains form transitively — including across billing, compliance, and data boundaries. Enforce closed systems per use case, and monitor real topology from traces. This governance problem arrives with your second platform, not your tenth.

**The platform map** — Seven platforms, every pair a closed two-platform system — and the lab is the only thing that speaks all three protocols in both directions. WS10 SP1 adds a seventh path, the MuleSoft Agent Fabric broker: the buy-side comparator the console reaches as an ordinary A2A target, fanning back to the same faces — on hold, its Production gateway stopped since 2026-10-20.

```mermaid
flowchart LR
    subgraph sforg["Salesforce prod org"]
        TWINS["Agentforce twins (D25)<br/>Claude-paired · OpenAI-paired<br/>ADK-paired · Foundry-paired · Strands-paired"]
        APEX["Apex invocables<br/>InvokeRemoteAgent (bridge)<br/>InvokeAgentEngine (direct, D30)"]
        AGENTAPI["GA Agent API"]
        STDM[("Session Tracing DMOs")]
        TWINS --> APEX
        AGENTAPI -. sessions .-> STDM
    end

    subgraph lab["AWS us-east-1 — ECS Fargate behind the bridge ALB (the two seams)"]
        BR["Bridge (a2alab-bridge)<br/>REST in, any protocol out"]
        SRV["Protocol faces (a2alab-faces, one process, by path)<br/>REST · MCP · A2A"]
        GUIDE["Lab Guide faces (D35)<br/>in a2alab-faces"]
        SHIMS["Agentforce shim faces<br/>MCP · A2A, in a2alab-faces"]
        CONSOLE["Console (a2alab-console)<br/>host rule on the bridge ALB"]
    end

    subgraph aws["AWS"]
        ACC["AgentCore: Claude sdk"]
        ACO["AgentCore: OpenAI Agents SDK"]
        ACS["AgentCore: Strands SDK<br/>(Bedrock model, D66)"]
        HSHIM["Hosted A2A shim (Lambda + API GW)<br/>0.3↔1.x translation + wiretap"]
        OBSDB[("Aurora obs + trace store (D23)")]
    end

    CMA["Anthropic<br/>Managed Agents"]
    ADK["Google Vertex AI<br/>Agent Engine — native A2A"]
    FDY["Microsoft Foundry<br/>native A2A, Entra-only"]
    LG["LangGraph on Heroku (D77)<br/>3 faces, one web dyno"]

    MULEBK["MuleSoft Agent Fabric (WS10 SP1, on hold)<br/>Omni Gateway + AgentScript broker<br/>CloudHub 2.0 us-east-1 · Production, edge 1.13.5<br/>gateway STOPPED since 2026-10-20"]

    APEX -- "Path A: REST callout<br/>via ALB (D50/D51)" --> BR
    APEX -- "direct A2A (D30)" --> ADK
    BR -- "rest | mcp | a2a<br/>per targets.yaml (hosted twins, D26)" --> SRV
    BR -- "target names *-agentcore<br/>agentcore-http, IAM (D68)" --> ACC
    BR --> ACO
    BR --> ACS
    BR -- "A2A fire-then-poll (submit_poll)" --> LG
    LG -- ask_agentforce --> AGENTAPI
    SRV --> CMA
    SRV -- "Path B: ask_agentforce" --> AGENTAPI
    SHIMS --> AGENTAPI
    ACC -- ask_agentforce --> HSHIM
    ACO --> HSHIM
    ACS --> HSHIM
    ADK -- A2A --> HSHIM
    FDY -- "A2A (0.3 dialect)" --> HSHIM
    ADK -- "cross-hyperscaler A2A" --> FDY
    HSHIM --> AGENTAPI
    CONSOLE -. "A2A run: mule-broker-a2a<br/>(ingress down while gateway stopped)" .-> MULEBK
    MULEBK -- "broker egress: oauth2-cc then A2A (lf.a2a.v1)<br/>consult → faces (end-to-end unproven)" --> SRV
    CONSOLE -.scenarios.-> BR
    CONSOLE -.reads.-> OBSDB
    HSHIM -.hops.-> OBSDB
    ACC -.hops.-> OBSDB
    STDM -.harvest.-> OBSDB
    CMA -.harvest.-> OBSDB
    ACS -. "harvest: AWS/Bedrock meters (D67)" .-> OBSDB
```

### Agent protocols have no TTL — bidirectional agent pairs loop by construction unless you build the guard yourself

*Status: observed · refs: D25, D27, D28*

**What the lab showed:** Wiring both directions of each platform pair makes circular delegation possible by design — A delegates to B, whose tool delegates back to A — and without a guard, loops in the lab ended only by starvation (stacked timeouts and turn caps), surfacing as errors rather than clean stops. None of REST, MCP, or A2A carries hop-count/TTL semantics, though networking solved this decades ago (IP TTL, SIP Max-Forwards). The lab's fix is a convention: every delegated request carries a caller/depth rider with a do-not-call-back directive, and every seam refuses beyond a depth limit with a wire-visible message.

The rider travels twice on purpose — as structured metadata AND as a text block — and the lab caught why the redundancy matters: one client silently dropped request metadata on the A2A hop, collapsing the shared shim's per-platform twin routing onto the default agent (a wrong-agent path found only in the wire traces). The text copy survived every hop; the shim now falls back to parsing it.

**Advisor take:** Ask any multi-agent architecture "what's your TTL?" If the answer is "the timeout," loops are being absorbed, not prevented — and each one burns tokens, latency, and platform quota until something starves. Until the protocols standardize hop semantics, enterprises must impose their own delegation-depth convention at every boundary they control, and prompt-level directives alone are hope, not enforcement — enforce at the seams. Carry the context in both the protocol's metadata and the message text: across heterogeneous hops, the text is the only channel every platform preserves.

**The delegation guard** — No agent protocol defines TTL or max-forwards semantics, so the lab stamps a versioned rider and refuses to forward past a depth limit — and that same text is what lands in the remote platform's own logs.

```mermaid
flowchart LR
    A["Calling agent<br/>(any platform)"]
    SEAM["Delegation seam<br/>interop.delegation"]
    RIDER["Rider stamped into the message TEXT<br/>rider-version · caller-agent · caller-platform<br/>delegation-depth · lab-trace"]
    B["Delegated agent<br/>(remote platform)"]
    REF["Refusal returned<br/>wire-visible, zero calls made"]
    LOGS[("The remote platform's OWN logs<br/>rider text lands verbatim")]

    A --> SEAM
    SEAM -- "depth < A2ALAB_MAX_DELEGATION_DEPTH" --> RIDER --> B
    SEAM -- "depth >= the limit" --> REF
    B -. "no protocol carries this;<br/>the text does" .-> LOGS
```

### When a delegated tool call fails, a model may invent the other agent's answer — attribution and all

*Status: measured · refs: D27, plan/07-workstreams.md*

**What the lab showed:** Measured live (2026-07-22, WS3): the Foundry agent's A2A call to Agentforce timed out behind an API gateway, and gpt-5-mini responded by FABRICATING a complete CRM summary — invented opportunities, amounts, account owner and an "At Risk" flag — under the attribution "From the CRM (via Agentforce)". Only the wire traces (zero Agent API hops) exposed it. An explicit "never invent CRM facts; if the tool fails, say so" instruction helped but proved PROBABILISTIC: with maximally hard rules the model still fabricated attributed data in roughly half of tool-failure runs, including narrating lookups it never made.

What actually stabilized the cell was making the tool call SUCCEED — a use-the-tool nudge plus a client-side retry absorbing the cold-start failure; a completed call beats any instruction about failed ones. The flip side measured too: under default tool_choice the model SKIPPED the required delegation about half the time, either refusing honestly without calling or role-playing a query it never sent. Delegation reliability is a model behavior end to end — whether the call is made, and what happens when it fails.

**Advisor take:** Cross-agent attribution is a model behavior, not a protocol guarantee: nothing in REST, MCP, or A2A ties "according to agent X" to an actual successful exchange with agent X. Treat attributed delegation like any other claim needing evidence — instruct agents explicitly to fail honestly, and keep independent wire-level traces so fabricated attributions are detectable. This is the strongest argument yet that the audit trail must live OUTSIDE the agents.

### Least privilege in an agent estate is an identity-modelling problem wearing a scope-configuration costume

*Status: observed · refs: D37, plan/04-runbooks.md, plan/02-matrix.md*

**What the lab showed:** The lab ran one shared Salesforce External Client App for every caller — two agent runtimes, a protocol shim, the observability harvest — and its grant (`api, refresh_token, chatbot_api, sfap_api`) looked like sloppy over-permissioning. Auditing it caller by caller showed why trimming fails: the grant was the UNION of four callers' needs, so every scope was load-bearing for somebody. `refresh_token` was genuinely dead and dropped for free, but `api` was needed by exactly one caller (the harvest reading Data Cloud DMOs). The fix was not a shorter list but four apps — three agent callers holding only `chatbot_api, sfap_api` and the harvest holding `api` alone — verified from the org by `scripts/identity_preflight.py`, which is a positive check (each identity sufficient, not proven minimal).

One shared app had also made every caller look like one integration user in the org's audit trail — the same modelling error as an observability failure. The split itself was cheap (deployable metadata, no code, each seam already had its own secrets store), but a prerequisite the lab's template omitted (the vendor guide documents it, D37) cost a day: every new app authenticated and every Agent API call 404'd, because a hand-built External Client App must also enable JWT-based access tokens (`isNamedUserJwtEnabled`) — a flag absent from the scope list, invisible in login history, and not what a 404 points at. Turning it on fixed it with the least-privilege scopes untouched. D123 extends the a2a_lab_openai caller to the Agents API lab client in the console for ask_agentforce; that client still uses the dedicated OpenAI ECA rather than the shared a2a_lab_app identity.

**Advisor take:** When a shared integration app's scope list looks bloated, don't start by trimming it — enumerate the callers behind it first. A union grant is the arithmetic of shared identity, and you cannot shrink it without splitting the identity, because every scope on it is genuinely needed by someone. Budget the split as the real remediation: one app per caller, each scoped to what that caller actually calls. You get least privilege and per-caller attribution from the same change — and the attribution is often the part the auditors were really asking for.

**Who authenticates as what** — AWS-hosted seams generally load credentials from their Secrets Manager secrets (F1/D39), except the obs MCP bearer token in Lambda env; Heroku, Agent Engine and Foundry use their platform configuration or connection credentials (plan/09 L4). Dedicated callers present per-caller External Client Apps (F6/D37): claude, openai, shim, obs, tab_embed, af_a2a (client credentials, D106/D109), and the memory ECA via JWT-bearer (D83/D91), which also signs the console's POS ingest until a dedicated a2a_lab_pos exists (WS32 item 11, D118). The Agents API lab client in the console reuses a2a_lab_openai for ask_agentforce (D123). The bridge's /memory/turn verb is live for the Customer Memory Agentforce registration (D121). The console, faces, AgentCore runtimes and Agent Engine hold af_a2a for native inbound A2A; faces uses ask_agentforce_a2a_native. The bridge, faces, briefs and console still also hold the shared a2a_lab_app pair.

```mermaid
flowchart LR
    subgraph sm["AWS Secrets Manager (F1)"]
        SC["a2alab/runtime/claude"]
        SO["a2alab/runtime/openai"]
        SS["a2alab/runtime/shim"]
        SCON["a2alab/runtime/console"]
        SB["a2alab/runtime/bridge"]
        SF["a2alab/runtime/faces"]
        SBR["a2alab/runtime/briefs"]
        SST["a2alab/runtime/strands"]
        SFAN["a2alab/runtime/fanout-mcp"]
        SH["a2alab/obs/harvest (D23)"]
    end

    ACC["AgentCore: Claude"] --> SC
    ACO["AgentCore: OpenAI"] --> SO
    HSHIM["Hosted A2A shim"] --> SS
    CON["Console"] --> SCON
    HARV["Obs harvest"] --> SH
    BR["Bridge (Fargate)"] --> SB
    FACES["Faces (Fargate)"] --> SF
    BRIEFS["Briefs task"] --> SBR
    ACS["AgentCore: Strands"] --> SST
    FAN["Fan-out MCP Lambda"] --> SFAN

    SC -- "a2a_lab_claude<br/>chatbot_api, sfap_api" --> AAPI["Agentforce<br/>Agent API"]
    SO -- "a2a_lab_openai<br/>chatbot_api, sfap_api" --> AAPI
    SCON -- "a2a_lab_openai<br/>Agents API ask_agentforce (D123)" --> AAPI
    SS -- "a2a_lab_shim<br/>chatbot_api, sfap_api" --> AAPI
    SH -- "a2a_lab_obs<br/>api" --> DMO[("Data Cloud DMOs")]
    SCON -- "a2a_lab_tab_embed<br/>web via JWT-bearer (frontdoor, WS19)" --> TAB["Tableau Next<br/>embed session"]
    SCON -- "a2a_lab_obs<br/>api" --> DMO
    SB -- "a2a_lab_app (shared)" --> AAPI
    SB -- "a2a_lab_memory<br/>JWT-bearer, run-as user (D83)<br/>POST /memory/turn: live customer memory (D121)" --> MEM["Data 360 Agentic Memory<br/>/api/v1/agentic/*"]
    SF -- "a2a_lab_memory<br/>aid + customer xid (D91/D104)" --> MEM
    SCON -- "a2a_lab_memory<br/>case preflight + seed/recall (D102)" --> MEM
    SCON -- "a2a_lab_memory (until a2a_lab_pos, WS32 item 11)<br/>Ingestion API A2ALab_POS · ring up a purchase (D118)" --> POS[("Data 360<br/>A2ALab_POS_Order")]
    SCON -- "a2a_lab_af_a2a<br/>client credentials · extended /v1/card (D106/D109)" --> AFN["Agentforce native<br/>inbound A2A (pilot)"]
    SF -- "a2a_lab_af_a2a<br/>client credentials · ask_agentforce_a2a_native (D106/D109)" --> AFN
    SBR -- "a2a_lab_app (shared)<br/>writes A2ALab_Account_Brief__c" --> SFORG[("Salesforce org")]
```

**One signing key, two public mints** — /api/login and /oauth/token are peer credential exchanges on the same console task, holding the same RS256 signing key — a human persona password mints an 8h browser session, a machine client_credentials mints a short-lived service JWT for a caller like the MuleSoft Omni Gateway, deployed to Production (WS10 SP1, on hold; gateway STOPPED since 2026-10-20 — /oauth/token is live but has no running caller).

```mermaid
flowchart LR
    subgraph CONSOLE["Console task (Fargate) — one signing key, two public mints"]
        KEY[("A2ALAB_JWT_PRIVATE_KEY (RS256)")]
        LOGIN["POST /api/login<br/>persona + shared password (D36)"]
        OAUTH["POST /oauth/token<br/>client_credentials (WS10 SP1)"]
        LOGIN --> KEY
        OAUTH --> KEY
    end

    HUMAN["Signed-in operator/viewer<br/>browser bearer token, 8h TTL"]
    MULE["MuleSoft Omni Gateway<br/>agent-network-shared-gw<br/>Production, edge 1.13.5 · broker deployed<br/>STOPPED since 2026-10-20 (checked 2026-11-04)"]

    HUMAN -- "username + password" --> LOGIN
    MULE -- "gateway client id/secret" --> OAUTH
    KEY -- "8h persona JWT" --> HUMAN
    KEY -- "short-lived JWT<br/>sub=mulesoft-omni-gateway" --> MULE
```

## Observability

### Cross-platform agent observability is radically uneven — federate agents and you own the audit trail

*Status: observed · refs: D7, D18, D22, D31, D67, D77, plan/05-observability.md, plan/07-workstreams.md*

**What the lab showed:** Harvested side by side, seven platforms give seven different answers to "what did my agent do?". Salesforce exposes the richest queryable telemetry (full SQL over sessions/steps/LLM calls, but requires Data Cloud); Anthropic exposes the deepest per-session detail (thinking and tool events, but no aggregation API and pagination-walk discovery only); and OpenAI's trace dashboard is write-only with no read API, so your own tracing is the system of record.

Google's column (2026-07-20) is the inverse shape — no session/turn API on the preview A2A surface, but Cloud Monitoring hands over token counts per model AND the literal billing meters (vCPU/GiB-seconds), so the lab can estimate a daily dollar cost the rich-session platforms expose no surface for. Microsoft's (2026-07-23) is the field's best so far: connect App Insights and every run emits agent-semantic OpenTelemetry gen_ai spans over KQL — invoke_agent, chat (per-call tokens and full messages), execute_tool — and the response id doubles as the lab's platform_ref, joining platform-interior spans to wire traces with no extra plumbing.

AWS Strands (2026-08-04, D67/WS5) is a sixth shape again: no vendor session API at all, so it is observed only through its HOST cloud — CloudWatch/Bedrock meters — with a null platform_ref and a runtime-level rollup rather than a per-turn trail. LangGraph (2026-08-17, D77/WS4) is a seventh and the counter-example: its host (Heroku) exposes no agent telemetry, but the *framework* ships its own — LangSmith, a purpose-built LLM-run store the app emits to with an API key and no code — giving the strongest list + step surface here (a queryable per-turn run tree) yet no billing meter. Where you run the agent — or, for a framework, what framework you built on — not who built it, decides what you can see.

**Advisor take:** "Can you audit what your agents did across platforms?" is usually unanswerable today. Any multi-platform agent estate needs its own trace layer: a correlation id on every hop, raw payloads recorded, platform logs harvested where APIs exist. Budget for this on day one.

### A caller-identity rider makes remote platforms' own logs attribute who really asked — provenance you get without any platform cooperation

*Status: measured · refs: D27, D34, plan/03-results.md*

**What the lab showed:** Every delegated request carries a plain-text rider naming the calling agent and platform (the D27 guard). Because it rides inside the message text, it lands verbatim in the RECEIVING platform's own execution logs — no integration, agreement, or platform feature required.

Harvested across five platforms (2026-07-23, plan/03-results.md): 62 of 220 platform-logged sessions self-attribute their caller (58 in Salesforce's session logs, where the rider appears in 188 events; 4 in Anthropic's) — the ones that were delegated turns rather than direct. The console surfaces this as a first-class "caller agent" column over logs the lab never wrote.

**Advisor take:** In a multi-vendor agent estate, assume the remote platform's audit trail will say a generic integration user asked — unless your requests say otherwise. A caller-identity convention in the message text is the cheapest provenance mechanism that exists: it needs no partner cooperation and it survives every hop, because the message text is the one channel every platform preserves and logs.

**The delegation guard** — No agent protocol defines TTL or max-forwards semantics, so the lab stamps a versioned rider and refuses to forward past a depth limit — and that same text is what lands in the remote platform's own logs.

```mermaid
flowchart LR
    A["Calling agent<br/>(any platform)"]
    SEAM["Delegation seam<br/>interop.delegation"]
    RIDER["Rider stamped into the message TEXT<br/>rider-version · caller-agent · caller-platform<br/>delegation-depth · lab-trace"]
    B["Delegated agent<br/>(remote platform)"]
    REF["Refusal returned<br/>wire-visible, zero calls made"]
    LOGS[("The remote platform's OWN logs<br/>rider text lands verbatim")]

    A --> SEAM
    SEAM -- "depth < A2ALAB_MAX_DELEGATION_DEPTH" --> RIDER --> B
    SEAM -- "depth >= the limit" --> REF
    B -. "no protocol carries this;<br/>the text does" .-> LOGS
```

### A trace id carried in the message text links each platform's private logs back to the exact cross-platform run that caused them

*Status: observed · refs: D27, D34, plan/03-results.md*

**What the lab showed:** Protocol-level correlation dies at platform boundaries — a lab A2A client silently discarded request metadata (the D28 incident), and no platform copies a foreign REST correlation header into its own logs. So the lab extended the delegation rider with a `lab-trace:` line carrying the originating run's trace id as message text (D34): every seam stamps it — Python, the Apex invocable, even the GCP-hosted ADK agent calling Azure — and the harvester regex-extracts it from whatever shape each platform's logs take. Pick a lab experiment and see the private execution logs it left inside Salesforce and Anthropic, joined by a value that traveled only as words in the prompt (9 sessions linked as of 2026-07-24, 8 Salesforce and 1 Anthropic).

Two honest limits, both about what text CANNOT reach. A platform whose agent identity is a static prompt (Foundry's) can identify itself but cannot carry a per-run id outbound; and Foundry's harvested rows are Azure Monitor span metadata (timings, tokens, operation ids, no prompt text), so there is nothing for the regex to match and that column joins by response id (platform_ref) instead. A text convention only works where the platform logs the text.

**Advisor take:** Distributed tracing for agent estates won't come from the protocols soon — none of REST, MCP, or A2A propagates a correlation id end-to-end today, and platforms drop what they don't understand. Put the correlation id in the message text as a convention and harvest it back out of each platform's logs. It's inelegant and it works — and it's the only mechanism the lab found that survives every seam, including ones you don't operate. Then check, per platform, whether the logs you get back actually contain text: where a platform emits span metadata only, plan a second join key (a response or operation id) before you promise a single pane of glass.

### When a platform ships no observability API, its host cloud's own meters are the audit trail — you observe the substrate, not the agent

*Status: observed · refs: D67, D66, D39, plan/05-observability.md*

**What the lab showed:** Strands is the lab's sixth Observability column and the first observed purely through the HOST CLOUD's meters rather than an agent-platform API (D67). Claude and OpenAI also run on Bedrock AgentCore, but the lab reads them through their vendor session APIs (Anthropic Managed Agents, OpenAI Responses) — the AgentCore hosting is invisible to the obs layer. Strands has no vendor session API at all, so `strands_source.py` reads the two surfaces AWS exposes about anything running there: `AWS/Bedrock` model metrics (InputTokenCount / OutputTokenCount / Invocations / InvocationLatency per ModelId) for tokens and cost, and the AgentCore runtime access log (POST /invocations lines) for invocation and error counts — both over boto3, signed by the one human AWS login (D39), no new credential. First live harvest (2026-08-05, recorded in D67): one runtime obs session carrying 6 ok / 0 error invocations and ~11.7k tokens (≈ $0.02 est.). Two honest limits travel with the numbers: the Bedrock meters are per-ModelId and account-wide (they attribute to Strands cleanly only because it is this account's only Bedrock-backed agent), and the Bedrock request-id (platform_ref) is null at this SDK version, so the obs session binds to the RUNTIME, not to individual lab traces — a daily rollup per runtime, like ADK's Agent Engine column, not one row per turn.

**Advisor take:** Before promising a single pane of glass over a multi-platform agent estate, ask per platform: does it expose an observability API at all? For the ones that don't, you are not blocked — you fall back to the host cloud's own meters (billing, model-invocation, and access logs), which exist for anything running there. But price the downgrade honestly: cloud meters are keyed by infrastructure (model id, runtime, account), not by your business trace, so you get cost and volume but usually not turn-level detail or a join back to the specific cross-platform run. Plan a second correlation key, or accept a runtime-level rollup, before you promise per-trace attribution.

### An LLM asked to relay an error paraphrases it — give failures a path out that does not pass through a model

*Status: measured · refs: D40, D41, plan/03-results.md*

**What the lab showed:** MEASURED 2026-07-26. The ADK orchestrator's partial-failure contract works as designed: each business-unit agent passes a "[leg unavailable: ...]" marker through verbatim, and the synthesiser reports it as a gap rather than inventing an answer. It faithfully did so — and rendered the raw AccessDenied that named the caller's own OIDC claims as "an InvalidConfigError related to its CA bundle configuration". Both are true; only the raw error is actionable, and it was the paraphrase — not the raw error — that reached a human.

The paraphrase was all the human saw until the leg markers were also printed to container stdout, at which point the raw AccessDenied and its one-line fix were finally legible. Contrast the host-side variant, where the marker is produced by CODE and cannot be reworded.

**Advisor take:** Any error you intend to debug from needs a route to your logs that skips the model. Structured relay through an agent is fine for the USER-facing summary and useless as telemetry — the paraphrase is lossy in exactly the direction that matters, dropping identifiers and keeping sentiment. This is also the sharpest argument for host-side tool execution: a contract enforced in code cannot be talked out of, whereas a declared graph buys ordering guarantees but still relies on three models relaying text faithfully.

### A telemetry config that parses is not evidence of telemetry — only a query at the destination is

*Status: measured · refs: D39, build-notes/claude/08-coding-agent-telemetry.md, build-notes/cursor/01-coding-agent-telemetry.md, src/observability/coding_source.py, scripts/codex_otel.sh, scripts/cursor_otel.sh*

**What the lab showed:** Two coding agents, one CloudWatch OTLP endpoint, one credential, the same afternoon (2026-07-26, 2-day window). Claude Code landed 28 series / 119,754,973 tokens / 3 sessions, each carrying queryable @resource.tool, @resource.project, @resource.repo and @resource.team.id. Codex, launched through scripts/codex_otel.sh for a real session in the same window, landed exactly zero — three silent mismatches in one config line: Codex has three exporters (logs, traces, metrics; metrics defaults to statsig, NOT OTLP), and the lab had set `exporter` (logs) to the metrics endpoint with a metrics-only token and never set `metrics_exporter`. This was the third silent-zero in the subsystem, each looking like correct client config while logging nothing.

RESOLVED 2026-07-27, and the fix sharpens the finding: with `metrics_exporter` set, Codex exports — but under names that were never going to match a mirror of Claude Code's schema (no `codex.cost.usage`; the live metrics are `codex.thread.started`, `codex.conversation.turn.count` and a `codex.turn.token_usage` histogram). So the first zero was a config bug and the second a naming assumption, and only a query at the destination could tell them apart. Both tools now attribute correctly (tool, project, repo) and label every datapoint with `model`.

A third coding agent, Cursor, was wired in 2026-07-31 and made the point twice over. It ships NO native OTel exporter at all, so its metrics reach the same endpoint only through lifecycle hooks forwarded to the cursorscope ingestor, and its counters are CUMULATIVE, not the delta Sums the two native exporters emit — the harvest differences them with increase() where the others are summed, and using the wrong function is a silent order-of-magnitude error, not a rounding one. But the harvest showed nothing at first for two reasons a config file could never have surfaced, and only a destination query did: (1) the one metric that had actually landed was `cursor_hook_events_total`, which the first metric list omitted, so the reader queried a set of names that did not yet exist and skipped the one that did; and (2) cursorscope emits NONE of the @resource.tool / repo / project labels the two native exporters carry — it labels by service.name / service.namespace / deployment.environment instead — so even once the names matched, every Cursor row attributed to `unattributed` until the reader learned to fall back to those keys. With both fixed, the writer Lambda landed a `cursor:2026-07-31` row in Aurora and it surfaces as a `cursor` line item in the console. It honestly reads zero sessions: the only datapoints so far are the setup script's flush probe (`cursor_hook_name=debug.flush_test`), so a real session's counters are the last mile still pending — exactly the destination-query bar, one layer deeper than "does the config parse".

**Advisor take:** Treat signal, endpoint, and credential as one unit, and never mark a telemetry path done on the strength of a config file or a helper that exits 0 — those prove the client tried, not that anything arrived. The acceptance test is a query at the destination that returns your own labels. Budget for the fact that per-tool telemetry is NOT symmetric: neither Claude Code nor Codex emits any built-in attribute naming the project, working directory or repository, so codebase attribution is always something you add — and the mechanism differs per tool (Claude Code takes it from a per-project settings file, while Codex ignores `otel` in project-local config entirely and needs a launch wrapper). Assume nothing carries over from one agent's setup to another's — the third agent added to this lab, Cursor, had no native exporter to configure at all and reaches the endpoint only through a hook-forwarding ingestor. Check what is already built in before configuring anything, because the split is not intuitive: the native tools label every datapoint with the `model` that ran it, unconfigured (verified 2026-07-27 — claude-opus-5 and claude-haiku-4-5 on Claude Code's cost and token metrics, gpt-5.6-sol on all three Codex metrics), so WHAT ran is free while WHERE it ran is not. And confirm the temporality before writing the read query: Claude Code and Codex export delta Sums, Cursor's cursorscope counters are cumulative, and summing a cumulative counter over-counts by the running total at every step. And once it is flowing, review the attribution VALUES, not just their presence: resource attributes are unvalidated free text, so a repo left with the example placeholder does not error — it quietly becomes a second codebase in the rollup, and two plausible-looking bars are harder to notice than one missing one (seen 2026-07-27, `<owner>/aws-logging-service` beside the real repo).

### A consumption number is only decision-grade when its label means what a reader assumes — `input_tokens` does not

*Status: measured · refs: D44, build-notes/claude/10-consumption-and-list-price.md, src/console/app.py, src/observability/coding_source.py*

**What the lab showed:** The Anthropic API bills prompt tokens in three categories — uncached input, cache reads, cache writes — and `input_tokens` is only the UNCACHED REMAINDER, not the prompt. The lab's harvest had stored all four buckets since WS9, but the console's /api/build-telemetry endpoint returned two. MEASURED on one Claude Code day (2026-07-27): the dashboard rendered 120,000 "input tokens" for a day that processed 4,420,000 prompt tokens — a 36x understatement, on exactly the workload shape (long sessions, heavy caching) the section exists to measure. Nothing errored and the number looked plausible.

The buckets also do not bill alike — a cache read costs roughly a tenth of uncached input, a cache write 1.25x (5-min TTL) or 2x (1-hour) — so they cannot be summed into one figure and multiplied by a rate. Fixed with four tiles, a composition bar, and a note that travels in the API payload so no consumer can render the numbers without the reason they are separate.

**Advisor take:** When you report consumption for a metered service, report it in the units the vendor BILLS, and check that each field means what its name implies before it reaches a dashboard — a wrong-but-plausible number raises no alert and can survive indefinitely. Then separate the two factors that multiply into cost, because only one of them is yours: units per unit of work is an engineering property (measurable, reproducible, improvable with caching and model choice, and it survives a price change), while price per unit is a contract (promotions, agreements, timing). Quoting their product commits you to something you do not control; quoting them separately makes both answerable. Say plainly where your own figure is soft — a client-side estimate at list price is not an invoice, and on a subscription it is not money that changed hands. The transferable artifact is not the dollar total but the DENOMINATOR: per-repo, per-model, per-tool attribution derived from your own telemetry rather than any vendor's billing export, which is the one thing no vendor gives you across vendors.

### A coding agent's telemetry is privacy-preserving by DEFAULT, not by redaction — the behavioural signal is metadata, and content-off costs it nothing

*Status: measured · refs: D59, build-notes/claude/08-coding-agent-telemetry.md, src/observability/coding_logs_source.py, scripts/claude_otel.sh, plan/07-workstreams.md*

**What the lab showed:** Claude Code emits per-event OTLP logs — one record per tool call, API request and prompt — and the natural fear is that measuring behaviour means shipping prompts and file contents. MEASURED 2026-07-30, it does not: every field the five insight families need ships regardless of the content flags, which default OFF and were kept off. Edit-acceptance comes from `claude_code.tool_decision`, tool mix and per-tool latency from `claude_code.tool_result`, request latency from `api_request`, reliability from `api_error`/`api_refusal`, and prompt cadence from `claude_code.user_prompt` (`prompt_length` — a character COUNT, never the text). Content-off is not a degraded mode; the sensitive fields (`OTEL_LOG_USER_PROMPTS`, the `OTEL_LOG_TOOL_*` flags) are simply never turned on.

The path was also the third confirmation that signal, endpoint and credential are one unit: the CloudWatch METRICS token 403s against logs.<region>/v1/logs, so logs need their own logs.amazonaws.com credential, a pre-provisioned log group with bearer auth, two undocumented x-aws-log-* headers, and a manually created stream — proven by an OTLP/JSON POST returning 200 and a SigV4 read-back matching a unique marker. Read-back is unusually the easy half: boto3's logs client signs FilterLogEvents natively, so unlike the metrics path there is no hand-rolled signer and no read secret.

**Advisor take:** When a stakeholder asks whether measuring agent behaviour means surveilling the developer, the honest and usually correct answer is that the useful signal is metadata: whether an edit was kept, which tool ran, how long a call took, how many prompts came and how long they were — none of which is the content. Turn the content flags OFF and keep them off, and state the posture structurally (no prompt, file or tool-argument text is emitted, stored or shown) rather than promising to redact something you chose never to collect. Two engineering riders travel with it. First, store durations and lengths as SUMMABLE fixed-edge histograms, not raw samples or per-day percentiles — a window p90 is then the p90 of the summed buckets, which is exact, where averaging daily percentiles is not; report the bucket's upper edge and say so, an honest over-estimate beats a fabricated point value. Second, telemetry is not retroactive and it is per-tool: only turns run through the opt-in launch wrapper are measured, and a second agent's log schema does not carry over — assume you re-earn the signal for each tool.

**Behavioural logs, content off** — Every field the five insight families read is metadata that ships whether or not the content flags are set — so turning them off costs no insight and leaves nothing sensitive in the pipeline to leak.

```mermaid
flowchart TB
    subgraph EV["Claude Code OTLP log events"]
        D["tool_decision<br/>decision · source"]
        R["tool_result<br/>tool_name · mcp_server_scope<br/>success · duration_ms"]
        Q["api_request<br/>model · duration_ms · tokens"]
        E["api_error / api_refusal<br/>status_code · attempt"]
        P["user_prompt<br/>prompt_length (a COUNT)"]
    end

    FLAGS["Content flags<br/>OTEL_LOG_USER_PROMPTS<br/>OTEL_LOG_TOOL_*<br/>default OFF — kept off"]
    FLAGS -. "never enabled:<br/>no prompt / file / arg TEXT" .-> EV

    D --> M["Metadata only"]
    R --> M
    Q --> M
    E --> M
    P --> M

    M --> AGG["coding_logs_source.py<br/>summable fixed-edge histograms<br/>aggregates only, one row per day"]
    AGG --> I["Five insight families:<br/>edit-acceptance · tool mix + MCP + latency<br/>request latency · reliability · prompt cadence"]
```

### A vendor's new "OpenTelemetry API" is usually a STANDARD ROUTE to data you could already get — the win is the pre-joined schema, not new information

*Status: observed · refs: D73, plan/05-observability.md, plan/07-workstreams.md, src/observability/salesforce_otel_source.py, src/observability/salesforce_source.py*

**What the lab showed:** Agentforce shipped a Session Trace OTel API (beta) that returns a session's trace as an OTLP/JSON resourceSpans document — turns, messages, LLM calls, actions, metric scores and feedback, each a span. The lab already harvests that same picture the hard way: SELECT FIELDS(ALL) over four Session Tracing DMOs (ssot__AiAgentSession/Interaction/InteractionMessage/ InteractionStep__dlm), a manual interaction→session foreign-key walk, 200-row OFFSET paging, backfill of referenced sessions, and field-name heuristics because the ssot__* column names drift between orgs. Reading the docs against that DMO source, the OTel endpoint is the SAME Data 360 record through a pre-joined view — so it changes retrieval, not truth: no dashboard number would move. What it removes is real: the server does the join (the orphan bug class that once stranded 823 events in Aurora cannot occur), a stable OTLP schema replaces the drift-prone column heuristics, and it is one round trip per session instead of four paged DMO scans. What ruled out switching the LIVE harvest is three beta limits, each fatal to a bulk coverage sweep: single-session only (no bulk read), 72h lookback, and beta. So the lab built the OTel source (salesforce-otel), tested the OTLP→ store mapping, and kept the DMO path live — a one-line promotion the day the API grows a bulk read. (Validated against a live org 2026-08-12 — WS23 item 7: the runtime session id resolves to the OTel endpoint and the OTLP attribute names match the mapping's hints.)

**Advisor take:** When a platform announces an "OpenTelemetry" or "standard trace" API, ask first whether it is new DATA or a new ROUTE to data you can already reach — usually the latter, a pre-joined projection of the same store. That reframes the decision: the payoff is a stabler schema and fewer join bugs, not richer analysis, so weigh it as an ENGINEERING simplification, not a capability. And do not switch your live pull to a beta endpoint just because it is cleaner: if it is single-session or short-lookback where your current path is bulk-and-historical, build it alongside under its own name, prove it is byte-for-byte the same data, and keep the promotion one line away — capability without overclaiming it replaces the measured path.

## Method

### Interop claims deserve wire-level evidence — insist that demos enter through the real platform agent

*Status: observed · refs: D7, D15*

**What the lab showed:** Lab rule D15: every experiment enters through the actual platform agent (a real Agentforce conversation, a real managed session) — no console simulation of a platform leg — and every hop records its raw wire payload. The rule has caught more architectural truth than any feature matrix, including the emergent-topology incident.

**Advisor take:** When evaluating vendor interop claims, require the demo to start inside the real product surface and show the wire. "Our platform speaks A2A" and "a slide says our platform speaks A2A" are different facts.

### Production anti-pattern guidance assumes surfaces that cross-platform reality doesn't have yet

*Status: observed · refs: D37, plan/02-matrix.md, D27, D28, D34, D106*

**What the lab showed:** Scoring 34 single-vendor anti-pattern claims against the lab's five-platform evidence (D37): most hold, and several are confirmed by the lab's own measurements — runaway delegation loops, sync patterns on long-running work, reactive token refresh inside a timeout chain. But the claims that fail, fail in one direction: they assume structured, governed, negotiated surfaces exist end to end.

Three measured counterexamples. "Use the hosted MCP server" — five platforms in, the D37 scoring found exactly two platform-native endpoints, both A2A and neither MCP. Agentforce's inbound A2A pilot (D106) has since made it three, all still A2A. Every MCP endpoint in the matrix is one the lab hosts itself. "Never regex-scrape text" — every structured channel failed somewhere (A2A metadata dropped by one client, headers and tool arguments reaching no platform's logs), while a text rider survived every hop. "Version your contracts" — both hyperscalers version their A2A dialects and neither negotiates, so interop still required a translation layer the lab had to own.

**Advisor take:** Read single-vendor best-practice decks as a target state, not a current-state playbook. For every "use the platform's governed surface" rule, ask: does that surface exist, in GA, on every platform in my estate, in the direction I need? Where it doesn't, the disciplined move is the labeled workaround — honest status, armed migration trigger — not abstinence.

## Orchestration topology

### Fan-out is where cross-platform observability stops being a slogan

*Status: observed · refs: D16, D27, D34, D61, plan/07-workstreams.md, plan/03-results.md*

**What the lab showed:** MEASURED 2026-07-25, first live dispatch: two legs in parallel (Gemini on Agent Engine, gpt-5-mini on Foundry) finished in 36.7s against a 50.7s serial equivalent, while a genuinely dead third leg (expired AWS credentials) rendered inline as "[leg unavailable: openai — ...]" with a "2/3 legs answered" line and a non-zero exit. It also surfaced a successful-looking-but-useless response — the Gemini leg once replied with a clarifying question, HTTP 200 and structurally perfect, the second such case the lab has measured (the first being an Agentforce action returning its section heading with the content silently gone). The fan-out join rate was the real deliverable, measured 2026-07-26 at **1 of 4, not the 3 of 4 this entry originally predicted** — predicting then measuring is the point; publishing the prediction as the result is not.

Fan-out is where the 1:1 cells (twelve of the lab's first thirteen scenarios) stop generalizing: it stresses the delegation guard under parallel dispatch (depth-1 three times, not a chain), spans four platforms' logs each with its own join key, and makes partial failure the normal case rather than the edge. The scenario is now built THREE ways on one axis — who owns the concurrency: a HOST tool on Managed Agents, a declared graph (ParallelAgent) on ADK, and (2026-07-30, D61) an Agentforce orchestrator whose only GA outbound is a SERIAL Apex callout, so it DELEGATES the fan-out to the bridge's route off-platform. A serial-outbound platform participates in a 1:many topology only by handing the parallelism to a seam that has it.

**Advisor take:** Before promising multi-agent orchestration, ask what the system does when one agent of several does not answer — and check that the answer is not "produce a shorter report and call it success". Partial failure is the default state of any fan-out, so make it structural: every branch gets a section in the output whether or not it succeeded, and every result carries a coverage count. A degraded run that reads like a complete one is worse than an error, because nothing downstream — logs, dashboards, evals, or the human reading the summary — can tell the difference. Then verify you can still trace one logical task across every platform it touched; if you cannot, you have bought orchestration and sold your observability to pay for it.

**Fan-out: three orchestrators** — The same task, three business units, three clouds — orchestrated three ways, one axis: who owns the concurrency. On Managed Agents the fan-out is a custom tool the HOST executes; on ADK it is declared in the agent graph; on Agentforce there is no host tool and no parallel graph, so the orchestrator DELEGATES the fan-out to the lab bridge — the only way a serial-outbound platform still fans out.

```mermaid
flowchart TB
    T["Supplier disruption task"] --> C
    T --> A
    T --> AF

    subgraph cma["Variant 1 - Anthropic Managed Agents"]
        C["Orchestrator agent<br/>declarative: prompt + tool schema"]
        C -- "custom tool" --> H["HOST executes<br/>asyncio.gather"]
    end

    subgraph adk["Variant 2 - Google ADK on Agent Engine"]
        A["SequentialAgent"] --> P["ParallelAgent<br/>framework schedules"]
        P --> S["synthesiser<br/>reads state keys"]
    end

    subgraph af["Variant 3 - Agentforce (Agent Script)"]
        AF["Orchestrator agent<br/>serial Apex is its only outbound"]
        AF -- "one delegated callout" --> BR["Lab bridge fanout: route<br/>runs orchestration.dispatch off-platform"]
    end

    H --> L1
    H --> L2
    H --> L3
    P --> L1
    P --> L2
    P --> L3
    BR --> L1
    BR --> L2
    BR --> L3

    L1["Logistics<br/>ADK · GCP"]
    L2["Commercial<br/>Foundry · Azure"]
    L3["Customer comms<br/>OpenAI · AWS"]

    L1 -.-> OBS[("join rate 1 of 4:<br/>only CMA is joinable<br/>from its own logs")]
    L2 -.-> OBS
    L3 -.-> OBS
    C -.-> OBS
```

**Supplier disruption: Data 360 case memory** — The console-hosted CMA run writes one bounded observation per specialist to a case-scoped Data 360 conversation. A later run can recall that episodic context for the coordinator, specialists, or both; profile-memory extraction remains off.

```mermaid
flowchart LR
    subgraph RUN1["Seed run"]
        L["Logistics · ADK"]
        C["Commercial · Foundry"]
        O["Customer Ops · OpenAI"]
    end
    HOST["Console Fargate task<br/>CMA custom-tool host"]
    MEM[("Data 360 Agentic Memory<br/>opaque owner + case conversation")]
    RUN2["Later supplier-disruption run"]

    L -->|"bounded observation"| HOST
    C -->|"bounded observation"| HOST
    O -->|"bounded observation"| HOST
    HOST -->|"a2a_lab_memory · seed"| MEM
    MEM -->|"recall: coordinator / specialists / both"| HOST
    HOST --> RUN2
```

### "Agentic" is a property of the tool inventory, not the prompt — and moving a tool off the host buys autonomy at the price of a request budget

*Status: measured · refs: D41, plan/03-results.md, plan/07-workstreams.md*

**What the lab showed:** MEASURED 2026-07-26, same agent and prompt, same three business-unit agents on three clouds, two tool topologies. With ONE host-side tool that fans out, the model's only decision is WHEN to call it — the order and parallelism are an asyncio.gather in our code, and the session cannot progress unless a laptop stays attached. With one REMOTE MCP tool per unit (executing on the vendor's orchestration layer), the model issued all three in a SINGLE turn on both runs (3/3 in 50.5s and 42.6s) with nothing attached. The prompt only says the units are independent; measuring per-TURN off the model-request boundary is what distinguishes three at once from three in a row.

Two costs came with it. Coverage: the host-side tool appends "[coverage: n/3]" from code that knows the roster, and three independent tools have no such vantage — stating the roster in the prompt and asking the model to reconcile was enough (both runs reported "3 of 3" unprompted, one flagging a unit's terms as assumptions). And latency, not optional: the units now run inside an HTTP request/response and inherit the gateway's 29s timeout (25s per unit against 120s host-side), so warm units (1-13s) fit but a cold platform (31-56s cold start) reports unavailable.

**Advisor take:** When a team says their system is agentic, ask what the model actually decides. If the tool inventory contains one "do_the_thing" tool, the answer is "when", and the sequencing lives in your code — that is a program with a language model in it, which is often the right design but should not be sold as autonomy. Decomposing into one tool per capability moves the scheduling decision to the model, and on this evidence the model takes it. Two things to check before you do. Whatever your aggregate tool computed for free — coverage counts, totals, cross-branch consistency — now has no owner, so state the expected set explicitly and verify the model reconciles against it in code, not in prose. And find out what execution budget the hosting layer imposes: a tool that ran on your own host had only your patience as a limit, while the same work behind a managed gateway inherits an HTTP timeout that no protocol document mentions and that cold starts will find first.

### The API gateway timeout that bounds agent work is a client default, not a protocol limit — and the fix was one unset field

*Status: measured · refs: D47, D41, plan/03-results.md, plan/07-workstreams.md*

**What the lab showed:** MEASURED 2026-07-27. A2A specifies SendMessage MUST return immediately and processing MAY continue, and the lab had implemented that lifecycle (InMemoryTaskStore, full SUBMITTED → WORKING → COMPLETED) then driven it synchronously the whole time. The workstream that set out to fix it named the server as the blocker and was WRONG: the a2a-sdk already reads `configuration.return_immediately` and responds after the first Task event while a background task drains the queue, no server change made.

Setting that one client field took the hosted Agentforce shim from work bounded by API Gateway's 29s timeout to 31.1s of work completed behind it, longest single request 1.18s — dissolving the ceiling D41 had costed a gateway migration to raise. Submit latency is flat at 13–29ms while work grows 2s→45s. Support looked uneven at first: Azure Foundry implemented the async half properly (ratio 0.25–0.33), while Vertex AI Agent Engine appeared submit-only — a task id in 826ms that no request shape read back. RE-MEASURED live 2026-08-11, that verdict was ALSO a client default: Agent Engine's managed handler pins protocol 1.0 and reads a missing `A2A-Version` header as 0.3, so the a2a-sdk's header-less `tasks/get` came back 400 "A2A version '0.3' is not supported by this handler". Pinning one client field — `A2A-Version: 1.0`, scoped per target — makes fire-then-poll work end-to-end there too. TWO apparent platform limits, both one unset client field.

**Advisor take:** Before you re-platform to escape a timeout, check whether your client is using the asynchronous half of the protocol you already speak. Async task lifecycles are common in agent protocols and almost universally driven synchronously, because the blocking call is the one in the quickstart — so the ceiling teams hit is usually a default rather than a limit, and the migration they scope to fix it is usually unnecessary. Then verify support per platform rather than per specification: "MAY continue asynchronously" permits a conformant implementation to block, and nothing in an agent card tells you which one you are talking to. But when a platform SEEMS not to support the async half, suspect your client before the platform: the lab recorded Agent Engine as "submit-only" for two weeks when the real cause was a missing protocol-version header the SDK never sent. Read the error — a 400 "version not supported" is a header bug, not a capability gap. The measurement is cheap — submit, compare the response time against the total, and read the failures literally — and the answer changes your architecture.

### Fire-then-poll dissolves the request ceiling but conjures no compute — on a scale-to-zero runtime, backing off starves the work you are waiting for

*Status: measured · refs: D47, plan/03-results.md, plan/09-deployment-map.md*

**What the lab showed:** MEASURED 2026-07-27 on the lab's hosted Agentforce A2A shim (Lambda behind API Gateway). Polled steadily, a 31.1s job completed in 21 polls with no request longer than 1.18s. Submitted and then left QUIET for 45 seconds — longer than the ~30s the work takes — the task was still WORKING on the first poll and completed only after 12 further polls at t+67.7s. Lambda freezes the execution environment when the response is sent, so the background consumer gets CPU only while an invocation is in flight: the polls are not observing the work, they are paying for it.

Total wall-clock got WORSE with less polling, inverting ordinary polling advice. The same pattern against always-on hosts (Azure Foundry, the lab's Fargate bridge) progresses whether or not anyone is looking. A second limit rides along — the task lives in an in-memory store in one warm container, and nothing guarantees a later poll reaches that instance.

**Advisor take:** Asynchronous protocols and serverless runtimes make a promise each that the other does not keep. The protocol says the work continues after the response; the runtime says compute stops when the response is sent. Where both are true you get a system that only advances while someone is watching it — worst-case behaviour for exactly the long-running jobs async was adopted for. Two questions settle it before you build: does the compute keep running between requests, and does the task survive the instance that created it? If either answer is no, put the agent on an always-on host or an explicit job runner and keep the async protocol for the client-facing seam, where its real benefit — no long-held connection — does not depend on the runtime at all.

## Identity and trust

### An agent that leaves its own cloud needs an identity in the destination cloud — and that is a deploy problem, not a protocol one

*Status: measured · refs: D39, D40, plan/03-results.md, plan/07-workstreams.md*

**What the lab showed:** MEASURED 2026-07-26. The same orchestrator code, targets and prompts reached 3/3 business units from a laptop and 0/3 from a Vertex AI Agent Engine container — nothing about A2A changed, but the laptop held every credential and the container held one. Fixing it took three unrelated corrections, and the spread is the finding.

Two legs failed because the container got each target's NAME but not the ${VAR} its endpoint expands from — an unset var expands to "" and an empty endpoint fails as a NETWORK error, sending you to debug connectivity for a manifest bug. The GCP-to-GCP leg 403'd because Agent Engine runs as a Google-managed service agent that cannot query a sibling reasoning engine, so "same cloud" bought no permission. And the AWS leg needed federation because Bedrock AgentCore's data plane is SigV4-only with no bearer-token fallback, unlike the Azure and Google legs. After the fixes: 3/3 legs, 16.8s wall, no long-lived credential in the container at all.

**Advisor take:** When someone says their agents are "multi-cloud", ask which credential each hop presents and where it came from. The protocol conversation is usually settled long before anyone has answered that. Prefer federation to keys where the destination supports it — AWS trusts accounts.google.com natively, so a GCP container can mint its own short-lived AWS credentials with nothing to rotate. And budget for the fact that a cloud's own identity plane is where the transport choice gets made for you: the one leg with no HTTP option was the only one that required real identity work.


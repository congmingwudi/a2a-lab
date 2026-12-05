# Deployment map — where everything runs, and why

**What this file is for.** `plan/01-architecture.md` answers *how the code is
shaped* (the two seams, the protocol mapping, the trace layer).
`plan/00-decisions.md` answers *why each choice was made*, one decision at a
time, in the order they happened. Neither answers the question you actually ask
when you open a cloud console: **what is deployed, where, and why there.**

That question got harder on 2026-07-26, when the Path A bridge moved to ECS
Fargate behind an ALB while every other hosted component stayed on Lambda
behind API Gateway. Two components, same account, opposite hosting decisions —
which is correct, and confusing, unless the reason is written down next to the
picture.

**How to read it.** Ten levels, each a diagram plus what it is and why it is
that way. L0 is the whole estate on one screen. L6 maps repo files to deployed
artifacts. Read down until you have the detail you need, then stop.

- **L0** — the estate: the console drives seven agent platforms across five clouds
- **L0.5** — the same estate as a call graph: who reaches whom
- **L1** — AWS: four hosting shapes, four different reasons
- **L2** — Path A end to end: Salesforce reaches out
- **L3** — Path B end to end: the platforms reach into Salesforce
- **L4** — identity: who authenticates as what, and which way federation runs
- **L5** — observability: eight interiors, one store
- **L5.5** — DNS: the public hostnames, and what each one is for
- **L5.7** — scheduled and long-running processes (the async inventory)
- **L5.8** — the cross-region Zero Copy path: data residency and a real latency measurement
- **L6** — code → deployment: which file becomes which running thing

**What this is written from.** The deploy scripts in this repo and the measured
results in `plan/03-results.md` — not generated from live cloud state. Every
number is one the lab recorded, and "Checking reality" at the end gives the
commands that print what is actually deployed right now. Every file named
below links to the source.

---

## L0 — The estate: the console drives seven agent platforms across five clouds

```mermaid
flowchart TB
  subgraph DRV["THE LAB CONSOLE — the driver"]
    direction LR
    C1["Experiments · Protocol calls<br/>Run All, multi-turn, wire traces"]
    C2["Observability · Insights<br/>Architecture · Lab Guide"]
    C3["ECS Fargate · ALB<br/>console-lab · faces-lab"]
  end

  subgraph SF["SALESFORCE — Agentforce"]
    SF1["Agents: one twin per platform<br/>+ Research Assistant + Supply Orchestrator"]
    SF2["In: Agent API · MCP shim · A2A shim"]
    SF3["Out: Apex invocable to the bridge"]
    SF4["Obs: Data Cloud session-tracing DMOs"]
    SF5["Data 360 Zero Copy + Tableau Next<br/>federates the obs store (WS19/D69)"]
  end

  subgraph ANT["ANTHROPIC — Managed Agents"]
    AN1["Agents: researcher · brief · obs analyst<br/>cost sentinel · fan-out orchestrator"]
    AN2["In/Out: REST · MCP · A2A"]
    AN3["Obs: sessions + per-session events"]
  end

  subgraph GCP["GOOGLE CLOUD — Vertex AI Agent Engine"]
    G1["Agents: researcher · logistics<br/>supply orchestrator (ADK)"]
    G2["In/Out: A2A native (preview)"]
    G3["Obs: Cloud Logging + billing meters"]
  end

  subgraph AZ["MICROSOFT AZURE — AI Foundry"]
    Z1["Agents: researcher · commercial"]
    Z2["In/Out: A2A, Entra-only"]
    Z3["Obs: App Insights gen_ai spans"]
  end

  subgraph OAI["OPENAI — Agents API (WS35/D123)"]
    O1["Agent: saved research agent<br/>provider-run managed sessions"]
    O2["In: Agents API sessions · Out: ask_agentforce<br/>required action, executed lab-side"]
    O3["Obs: session history + OTLP trace export"]
  end

  subgraph HK["HEROKU — LangGraph (WS4/D77)"]
    H1["Agent: LangGraph ReAct twin<br/>one web dyno, 3 faces by path"]
    H2["In/Out: REST · MCP · A2A (fire-then-poll)"]
    H3["Obs: LangSmith run trees"]
  end

  subgraph AWS["AWS — the lab's OWN infrastructure, and three agents"]
    direction TB
    A1["Agents: Claude + OpenAI + Strands SDK twins<br/>Bedrock AgentCore, IAM data plane"]
    A2["Bridge — Path A's front door<br/>ECS Fargate, per-target timeout (45s default)"]
    A3["Protocol faces ×14<br/>REST · MCP · A2A, one process"]
    A4["Shims + fan-out<br/>Lambda + API Gateway"]
    A5[("Aurora Postgres<br/>traces · obs · briefs · state")]
    A6["Scheduled: harvest 6h · brief watcher<br/>credential expiry"]
  end

  DRV ==>|"runs every experiment"| SF
  DRV ==> ANT
  DRV ==> GCP
  DRV ==> AZ
  DRV ==> AWS
  DRV ==> HK
  DRV ==> OAI

  SF <-->|"consults, both directions"| ANT
  SF <--> GCP
  SF <--> AZ
  SF <--> AWS
  SF <--> HK
  SF <--> OAI

  SF4 -.->|"harvested"| A5
  AN3 -.-> A5
  G3 -.-> A5
  Z3 -.-> A5
  H3 -.-> A5
  O3 -.-> A5
  A5 -.->|"reads"| DRV
  A5 -.->|"Zero Copy, 5432/TLS"| SF5
```

**What you are looking at.** The console at the top is not a viewer — it is the
**driver**: every experiment in this lab is fired from it, over the protocol the
experiment names, and every hop's raw wire bytes come back to it. Below it are
the seven agent platforms, each showing the three things that actually matter for
interop: **what agents live there**, **which protocols it speaks in and out**,
and **what its own execution logs expose**. OpenAI appears in two shapes: its
Agents SDK twin runs on AgentCore inside AWS, and since WS35 (D123) a saved
Agents API agent runs provider-hosted in OpenAI's own project — the same
SDK-vs-managed split Claude shows between AgentCore and Managed Agents.

**The two asymmetries worth seeing immediately.** Salesforce sits in the middle
of the platform row because it is the hub every other platform consults, in both
directions — that is the lab's subject. And **AWS is not a peer**: it holds three
agent twins like the others, but it also holds the lab's own infrastructure — the
bridge Path A depends on, the fourteen protocol faces, the shims, the fan-out
server, the Postgres store every observability number comes from, and the
scheduled jobs that keep it current. The dotted lines are that store filling up:
each platform's *interior* record of the runs the console drove, harvested back
into one place. The one dotted line running the *other* way — Aurora back to
Salesforce — is WS19/D69: Data 360 federates that same store by **Zero Copy**
(no ETL) so a Tableau Next dashboard can show cross-platform agent traffic to a
Salesforce analyst, over the identical rows the console reads at the wire level.

**Why spread across five clouds at all.** Not for redundancy — because the
subject *is* cross-platform interop. An agent on each vendor's own home turf is
the experiment (Heroku hosts LangGraph because WS4's subject is the open-source
framework on its own PaaS, not another AWS container — D77); running everything as containers in one cloud would test our
containers, not the platforms. The levels below take this apart: L0.5 the same estate
as a call graph, L1 the four AWS hosting shapes and why each, L2 and L3 the two call paths end to end, L4
identity, L5 observability, L5.5 DNS, L5.7 the scheduled processes, L5.8 the
cross-region Zero Copy path, L6 which file becomes which running thing.

## L0.5 — The same estate as a call graph: who reaches whom

L0 answers *what is where*. This answers *what talks to what* — the same
components, drawn by the paths between them rather than by the boundaries around
them. Both are worth having: the first is the one to open with, this is the one
to point at when somebody asks how a request actually gets from Salesforce to a
Google agent.

```mermaid
flowchart TB
  subgraph SF["Salesforce production org"]
    AF["Agentforce agents<br/>one twin per platform"]
    APEX["Apex invocable<br/>A2ALabInvokeRemoteAgent"]
  end

  subgraph AWS["AWS — us-east-1<br/>the lab's runtime account"]
    BRIDGE["Bridge<br/>ECS Fargate + ALB"]
    RUNTIMES["Claude + OpenAI + Strands agents<br/>Bedrock AgentCore"]
    SHIM["Agentforce A2A/MCP shim<br/>Lambda + API Gateway"]
    FANOUT["Fan-out MCP server<br/>Lambda + API Gateway"]
    OBS["Obs harvest + obs MCP<br/>Lambda + Aurora"]
    CONSOLE["Lab console<br/>ECS Fargate, rule on the bridge ALB"]
    FACES["Fourteen protocol faces<br/>ECS Fargate, one process, by path"]
    WATCH["Brief watcher<br/>ECS Fargate, no inbound path"]
  end

  subgraph GCP["GCP — us-central1"]
    ADK["ADK agents on<br/>Vertex AI Agent Engine"]
  end

  subgraph AZ["Azure — eastus"]
    FOUNDRY["Foundry prompt agents<br/>Agent Service"]
  end

  subgraph ANT["Anthropic platform"]
    CMA["Managed Agents<br/>agent + scheduled deployment"]
  end

  subgraph OAI["OpenAI platform"]
    OAIAGENT["Agents API saved agent<br/>managed sessions (WS35/D123)"]
    OAIAPI["Responses API<br/>(stored 30 days)"]
  end

  subgraph HK["Heroku — team sfdc-ta"]
    LG["LangGraph agent, 3 faces by path<br/>one web dyno (D77)"]
    LSM["LangSmith<br/>run trees"]
  end

  subgraph MULE["MuleSoft — CloudHub 2.0 us-east-1"]
    BROKER["Agent Fabric broker<br/>Omni Gateway agent-network-shared-gw (WS10)<br/>STOPPED since 2026-10-20"]
  end

  subgraph LAP["The laptop — dev only"]
    LOCAL["run_local.sh stack<br/>dev convenience only"]
    TUNNEL["cloudflared tunnel"]
  end

  APEX -->|"HTTPS, Named Credential"| BRIDGE
  BRIDGE --> RUNTIMES
  BRIDGE --> ADK
  BRIDGE --> FOUNDRY
  BRIDGE --> AF
  BRIDGE --> LG
  BRIDGE -->|"openai-agents-api (reverse)"| OAIAGENT
  CONSOLE -->|"openai-agents-api (forward)"| OAIAGENT
  LG -->|"consult"| SHIM
  CONSOLE -.->|"A2A ingress /broker1/ · stopped"| BROKER
  BROKER -.->|"consult (unproven end to end)"| FACES
  RUNTIMES -->|"consult"| SHIM
  ADK -->|"consult"| SHIM
  ADK -.->|"trace hops, federated (D130)"| OBS
  FOUNDRY -->|"consult"| SHIM
  CMA -->|"MCP tools"| FANOUT
  SHIM --> AF
  FANOUT --> ADK
  FANOUT --> FOUNDRY
  FANOUT --> RUNTIMES
  OBS -.->|"pull logs"| AF
  OBS -.-> CMA
  OBS -.-> ADK
  OBS -.-> FOUNDRY
  OBS -.->|"Strands: AWS/Bedrock meters<br/>+ runtime access log"| RUNTIMES
  OBS -.->|"OpenAI: GET /v1/responses/{id}<br/>for ids the lab captured"| OAIAPI
  OBS -.->|"LangSmith runs (WS4/D77)"| LSM
  OBS -.->|"Agents API sessions · turns · traces"| OAIAGENT
  TUNNEL -.-> LOCAL
```

**What you are looking at.** Eight places hold something the lab depends on
(Salesforce, AWS, GCP, Azure, Anthropic, OpenAI, Heroku and MuleSoft). OpenAI
hosts the saved Agents API agent and its managed sessions (WS35/D123); its
Responses API is only read, by the harvest. One more place — the laptop — no
longer holds anything on a live call path.

**Read it by following one arrow.** Path A starts at the Apex invocable and ends
wherever `config/targets.yaml` points the bridge that day, which is the whole
argument for having a bridge: switching a platform or a protocol is a config
edit, not a Salesforce redeploy. Path B is the return direction — each platform's
agent consulting Agentforce through the hosted shim — and the fan-out server is
the one-to-many case, where a single model turn reaches three clouds. There are
now **two** one-to-many paths: the fan-out MCP server for the Managed Agents
orchestrator, and — for the Agentforce orchestrator (D61) — the bridge's own
`fanout:` route, which runs the same three legs off-platform when an Apex callout
targets `fanout:supplier-disruption` (the delegated topology). Both reuse
`orchestration.dispatch()`; the bridge route exists because Agentforce's only GA
outbound is a serial Apex callout that cannot fan out on-platform.

**Why it is spread like this.** Not for redundancy; deliberately, because the
lab's subject *is* cross-platform interop. An agent on each major platform, each
in its vendor's own native home, is the experiment. The alternative — running
everything as containers in one cloud — would test our containers, not the
platforms.

**The asymmetry the arrows make obvious:** AWS is not just a peer. Almost every
line passes through something the lab itself hosts there — the bridge, the shim,
the fan-out server, the observability store — while GCP, Azure and Anthropic hold agents and nothing else; Heroku hosts the LangGraph dyno (D77) and MuleSoft hosts the Agent Fabric broker (WS10), whose gateway has been stopped since 2026-10-20.

**The dotted lines mark observation, local development, and unproven or inactive
paths.** The observability job pulls each platform's own record on a schedule;
the console-to-broker line is inactive while the MuleSoft gateway is stopped,
and the broker-to-faces consult remains unproven end to end.

---

## L1 — AWS: four hosting shapes, four different reasons

```mermaid
flowchart LR
  subgraph GW["API Gateway HTTP API — 30s hard ceiling"]
    SHIM["a2alab-af-shim<br/>Lambda · work measures 10-19s"]
    FAN["a2alab-fanout-mcp<br/>Lambda · sync legs 25s (gateway-bound)<br/>async worker 135s fn timeout / 120s leg budget (D75)"]
    OMCP["a2alab-obs-mcp<br/>Lambda · SQL reads"]
  end

  subgraph ALB["Application Load Balancer — idle timeout 120s"]
    BR["a2alab-bridge<br/>ECS Fargate · ARM64 · 512/1024<br/>per-target timeout, 45s default"]
    CON["a2alab-console<br/>ECS Fargate · host-header rule on the bridge ALB"]
    FAC["a2alab-faces<br/>ECS Fargate · host-header rule on the bridge ALB"]
  end

  subgraph FG["ECS Fargate — no load balancer"]
    BRF["a2alab-briefs<br/>reuses the faces image, serves nothing (D52)"]
  end

  subgraph AC["Bedrock AgentCore Runtime — no public HTTP"]
    ACC["a2alab_claude<br/>claude-agent-sdk container"]
    ACO["a2alab_openai<br/>openai-agents container"]
    ACS["a2alab_strands<br/>strands-sdk container (D66)"]
  end

  subgraph SCHED["EventBridge — no front door at all"]
    HARV["a2alab-obs-harvest<br/>Lambda · every 6h"]
  end

  STORE[("Aurora Serverless v2<br/>obs store, Data API")]
  SEC[("Secrets Manager<br/>one secret per seam")]

  SHIM --> SEC
  FAN --> SEC
  BR --> SEC
  CON --> SEC
  FAC --> SEC
  BRF --> SEC
  ACC --> SEC
  ACO --> SEC
  ACS --> SEC
  HARV --> STORE
  CON -.->|"Harvest button · async invoke"| HARV
  OMCP --> STORE
```

**What you are looking at.** Four hosting shapes in one account (the Fargate
shape covers four services, one of them with no load balancer), and the shape
is chosen by **what the component's work costs in seconds**, not by preference.

| Shape | Who | Why this one |
|---|---|---|
| Lambda + API Gateway HTTP API | shim, fan-out MCP, obs MCP | Cheapest thing with a public URL. Its integration timeout maxes at **30s and is not adjustable** — fine, because the *synchronous* work of each finishes well inside it. The fan-out MCP's async fire-then-poll worker is the exception: it self-invokes (`InvocationType='Event'`) **off** the gateway path and runs under a separate, larger **function timeout of 135s** sized for a **120s per-leg budget** (D75), because outlasting this 30s ceiling is the whole point of the async lane. |
| ECS Fargate + ALB | **the bridge**, plus the console and the faces as host-header rules on the same ALB (WS13) | Path A's bridge budget is **45s by default** (action ~85-90s → Apex 110s → bridge 45s), raised per target in `config/targets.yaml` to 65–110s. An HTTP API would have silently cut 15s off the lab's sync research depth. An ALB's `idle_timeout` is a settable attribute — set to **120s** on every deploy so a console edit cannot reintroduce the ceiling. The console and faces share the bridge's ALB, so they add no second load balancer. |
| ECS Fargate, no front door | the brief watcher `a2alab-briefs` (D52, WS13) | A long-running watcher that serves nothing: it reuses the faces image and has no ALB or target group. |
| Bedrock AgentCore Runtime | Claude + OpenAI + Strands self-hosted agents | The point of D26: an agent runtime with an **IAM data plane and no public HTTP endpoint**. Callers use `invoke_agent_runtime` with SigV4; there is no URL to leak. |
| EventBridge → Lambda | obs harvest | The enabled six-hour schedule invokes it; the hosted console's Harvest button can also invoke it asynchronously. It pulls platform logs and writes Aurora. |

**The rule to take away:** *host to the measured ceiling, not the observed
average.* Six of six pathways through the hosted bridge measured **1.2–12.6s**
— every one would have fit an API Gateway. The ALB is there for the delegating
turns the 45s budget exists to cover, not for the median call.

**The trap this shape hides.** Federation is not portable across AWS compute
types. The AWS→GCP federation built for the fan-out **Lambda** failed on
**Fargate**: google-auth's default AWS supplier looks at `AWS_ACCESS_KEY_ID`
env vars, then EC2 IMDS. Lambda sets the env vars; Fargate sets neither, because
an ECS task's credentials come from `$AWS_CONTAINER_CREDENTIALS_RELATIVE_URI`.
Same code, same role, same pool, different compute shape, stops working. Fixed
by delegating to **botocore**, which resolves all of them.

---

## L2 — Path A end to end: Salesforce reaches out

```mermaid
flowchart LR
  USER(["User in Agentforce"]) --> AFA["Agentforce agent<br/>A2ALab Research Assistant"]
  AFA -->|"action"| APEX["Apex A2ALabInvokeRemoteAgent<br/>callout timeout 110s"]
  APEX -->|"Named Credential<br/>A2ALab_Bridge"| DNS["bridge-lab.agenticthings.com<br/>Cloudflare proxied, Full strict"]
  DNS --> ALBX["ALB a2alab-bridge<br/>idle timeout 120s"]
  ALBX --> BRX["Fargate task :8100<br/>bridge per-target timeout<br/>45s default · up to 110s per targets.yaml"]
  BRX -->|"per config/targets.yaml"| T1["claude-rest / openai-rest<br/>Fargate faces, x-lab-token"]
  BRX --> T2["google-adk-a2a<br/>Agent Engine, federated"]
  BRX --> T3["foundry-*-a2a<br/>Entra service principal"]
  BRX --> T4["agentforce-rest<br/>Agent API"]
  CON["Agentforce agent<br/>A2ALab Customer Memory<br/>(D121 / WS33)"] -->|"before_reasoning · every turn"| MAPEX["Apex A2ALabMemoryTurn<br/>callout timeout 20s, fail-open"]
  MAPEX -->|"POST /memory/turn<br/>fixed registration + mapped owner"| DNS
  BRX -->|"JWT-bearer → a360 token<br/>memory ECA (D83)"| MEM["Data 360 tenant<br/>Agentic Memory /api/v1/agentic/*"]
  T1 -.->|"memory seam, per-run toggle (D91/D104)<br/>Claude + OpenAI customer agents"| MEM
  CMA["Console Fargate task<br/>CMA host-side fan-out"] -.->|"case seed/recall (D102)<br/>verified user + case conversation"| MEM
  CMA -.->|"ring up a purchase (D118)<br/>Ingestion API A2ALab_POS"| POSDMO["Data 360 A2ALab_POS_Order<br/>real-time graph<br/>A2ALab_Test_C360Copy"]
  POSDMO -.->|"GetContext ~2 s after ingest"| MEM
```

**What you are looking at.** The one path that starts *inside* Salesforce.
Agentforce's outbound is REST-only, so Apex calls one endpoint — the bridge —
and the bridge fans out to whatever `config/targets.yaml` says. **Switching the
protocol or the target platform needs no Salesforce redeploy.** That indirection
is the whole reason the bridge exists.

**The budget chain is the design.** Every number is measured, not assumed:
Agentforce action ~85–90s (measured 2026-07-25, not the ~60s long assumed) →
Apex callout 110s → bridge client timeout → agent-side caps. The bridge
timeout is 45s by default (the REST/MCP/A2A clients' `DEFAULT_TIMEOUT`), and a
target's `options.timeout` in `config/targets.yaml` raises it: 65s for the A2A
platform targets, 75s for `openai-agents-api`, 110s for the AgentCore runtimes;
`submit_poll` targets (LangGraph) run under the 100s bridge async budget
(`src/orchestration/runner.py`). Each layer should sit inside the one above it,
and the ALB's 120s idle timeout sits above all of it — but the 110s AgentCore
caps now *equal* the Apex callout rather than sitting inside it, so those cells
have no margin and a slow turn is cut by Apex, not the bridge.

**Memory uses the same door again (D121/WS33).** The new customer-memory Agentforce
agent runs `A2ALabMemoryTurn` (20s callout, fail-open) before every reasoning pass through the
`A2ALab_Bridge` Named Credential. The bridge accepts only `A2ALab_Memory_Case` and owners in
`A2ALAB_MEMORY_CUSTOMER_MAP`, applies the same D107 generation conversation and quarantine as the
generic faces, and emits traced `agentic-memory` hops. The old concierge registration remains
retired; this live route does not recreate it or use Agentforce native memory actions.

**The Claude and OpenAI faces reach the same tenant themselves (D91/D104/D105).** The generic memory
seam (`src/interop/memory_adapter.py`) wraps both platform faces in the faces task
and calls the tenant directly under shared registration `A2ALab_Memory_Case`, using the same
memory ECA identity the bridge holds (the faces secret carries it since
2026-10-17). It is dormant: only a run whose experiment **Memory** toggle is on
sends `metadata["memory"]`, so the dashed edge carries traffic only for those
runs, each call an `agentic-memory` hop like the bridge's. The faces secret's `A2ALAB_MEMORY_CUSTOMER_MAP`
maps each allow-listed demo customer to its CRM Contact id, which is the memory owner (D117);
there is no synthetic-owner fallback. Claude/OpenAI remain distinct execution-trace participants,
not semantic-memory partitions. The registration carries the AM01 profile DMO and the real-time
`A2ALab_Test_C360Copy` graph (Customer360 plus in-store POS orders, D118; the tracked definition replaces it once it builds), so GetContext
returns the customer's live CRM record and recent orders beside memory. CRM-sourced fields still
follow the CRM connector's ~10-minute ingestion schedule (D105 follow-up); POS orders arrive
through the Ingestion API and are served ~2 s after ingest (plan/03-results.md).

**The console rings up purchases (D118).** The customer-memory experiments' operator-only purchase
row posts one allow-listed catalog order from the console task to the Data 360 Ingestion API
(connector `A2ALab_POS`), for the server-resolved Contact id. It signs as the memory ECA until the
POS caller has its own identity (WS32 item 11), so the console needs no new secret today.

**The CMA host reaches the tenant too (D102).** The host-side custom-tool
variant of `supplier-disruption-cma` executes inside the console task. Its
optional two-run case-memory arm therefore loads the memory ECA identity from
`a2alab/runtime/console`, not from faces: seed writes one validated specialist
observation per leg, and a later recall reads the case conversation for the
verified signed-in user. Profile-memory extraction stays off for these
operational registrations, and the off arm makes no memory call.

**What is still manual here, deliberately:** TLS and DNS. The cutover moved
`bridge-lab.agenticthings.com` from the Cloudflare tunnel to the ALB. It is a
Salesforce-visible hostname, so it was verified on the ALB's own hostname over
HTTP first — a DNS change against a known-good target rather than a deploy and
a hope.

---

## L3 — Path B end to end: the platforms reach into Salesforce

```mermaid
flowchart LR
  subgraph HOSTS["Each agent, in its own vendor's home"]
    C["Claude agent<br/>Managed Agents or AgentCore"]
    O["OpenAI agent<br/>AgentCore"]
    S["Strands agent<br/>AgentCore (Bedrock)"]
    A["ADK agent<br/>Agent Engine"]
    F["Foundry agent<br/>Agent Service"]
  end
  C -->|"ask_agentforce (default)"| AAPI
  O -->|"ask_agentforce (default)"| AAPI
  S -->|"ask_agentforce (default)"| AAPI
  A -->|"ask_agentforce (default)"| AAPI
  C -->|"ask_agentforce_a2a<br/>channel radio, D28"| SHIMX
  O -->|"ask_agentforce_a2a<br/>channel radio, D28"| SHIMX
  S -->|"ask_agentforce_a2a<br/>channel radio, D28"| SHIMX
  A -->|"ask_agentforce_a2a (A2A 1.0)"| SHIMX
  F -->|"A2A 0.3 dialect"| SHIMX
  C -->|"ask_agentforce_a2a_native<br/>channel radio, D109"| AFN
  O -->|"ask_agentforce_a2a_native"| AFN
  S -->|"ask_agentforce_a2a_native"| AFN
  A -->|"ask_agentforce_a2a_native"| AFN
  AFN["Agentforce native inbound A2A (pilot)<br/>api.salesforce.com/einstein/ai-agent/a2a<br/>a2a_lab_af_a2a ECA, no lab shim (D106)"]
  AFN --> AFT
  SHIMX["a2alab-af-shim<br/>Lambda behind API Gateway<br/>+ wiretap + 0.3 to 1.0 compat"]
  AAPI["Agentforce Agent API (GA)<br/>default channel"]
  SHIMX -->|"Agent API"| AFT["Agentforce twin agent<br/>one per calling platform, D25"]
  AAPI --> AFT
  AFT --> CRM[("Salesforce data")]
```

**What you are looking at.** The mirror of Path A. Agentforce has no GA
inbound MCP or A2A surface, so the lab supplies one: a shim that speaks A2A on
the outside (the `a2alab-af-shim` Lambda is A2A-only; the MCP shim is hosted as the
`agentforce-mcp` face on the Fargate faces task — `agentforce-mcp-hosted`, reached
under `A2ALAB_MODE=hosted`, with `:8021` as its local twin — and the faces task
also serves an `agentforce-a2a` face; the platform-native A2A callers and the
`ask_agentforce_a2a` channel use the Lambda, which carries the wiretap and the
0.3→1.0 compat, D28) and
the Agent API on the inside. Foundry reaches Agentforce only through it. Every
self-hosted backend (Claude managed/sdk/AgentCore, OpenAI, Strands, ADK) defaults
to `ask_agentforce` over the GA Agent API; the console's channel radio (D28, D109,
`src/interop/af_channel.py`) switches a run to one of two other channels —
`ask_agentforce_a2a` through this shim, or `ask_agentforce_a2a_native` straight to
Agentforce's own inbound A2A pilot endpoint with no lab shim (D106), authenticated
by the `a2a_lab_af_a2a` ECA and free of the shim's 29 s gateway wall.

**Why the shim is hosted rather than local.** Two platform-native A2A callers
(Foundry, and Agent Engine) must reach a public endpoint, and pointing them at a
laptop through a tunnel would make the experiment about the tunnel. Hosting it
also bought the **wiretap**: the shim records the raw inbound A2A envelope, which
is the only place the lab can see what a vendor's A2A client actually sends.

**Two things the shim absorbs that are worth naming:**
- **Dialect translation.** Foundry speaks A2A **0.3**; Agent Engine requires
  **1.0**. `interop/servers/a2a_compat.py` translates, so neither vendor has to
  be wrong for the other to work.
- **The 29s gateway wall.** The shim is on API Gateway (the HTTP API's hard
  ceiling is 30s; the Lambda is capped one second under it at 29s, so 29s is the
  operative bound), and Foundry's A2A tool does **not** retry — so a cold twin
  session behind that ceiling fails the tool call outright. The lab's answer is
  two-layered. A **warm-up path** (`config/targets.yaml agentforce-a2a-shim`
  sets `warmup: true` + `warmup_delegated_platform: foundry`) pre-creates the
  twin session so the first real turn is not cold. And a **one-shot retry in our
  own `FoundryClient`** (`src/platforms/foundry/client.py` re-issues
  `responses.create` on a `tool_user_error` / `Failed Dependency`, so the second
  turn rides the warmed shim session). We cannot change Foundry's A2A-tool retry
  behaviour, but the *client turn* — the part that is ours — is retried once.

**Every calling platform gets its own Agentforce twin** (D25), so each
experiment stays a closed two-platform system rather than four platforms
sharing one agent's session history.

---

## L4 — Identity: who authenticates as what, and which way federation runs

```mermaid
flowchart TB
  HUMAN(["The ONE runtime human login<br/>AWS SSO<br/>(provisioning also: gcloud · sf · heroku)"])
  HUMAN --> SM[("Secrets Manager<br/>a2alab/runtime/*<br/>a2alab/obs/harvest<br/>a2alab/obs/reader|writer (Aurora)")]

  subgraph AWSID["AWS workloads — role identity, no stored keys"]
    TR["bridge task role"]
    FT["console · faces · briefs task roles<br/>a2alab/runtime/console|faces|briefs"]
    LR["lambda roles<br/>shim · fanout · obs harvest · obs MCP<br/>(obs MCP bearer token still in function env)"]
    AR["AgentCore runtime roles"]
  end
  SM --> TR
  SM --> FT
  SM --> LR
  SM --> AR

  subgraph SFID["Salesforce — one External Client App PER caller"]
    E0["a2a_lab_app<br/>shared: bridge + brief writer (D90)"]
    E1["a2a_lab_claude"]
    E2["a2a_lab_openai"]
    E3["a2a_lab_shim"]
    E4["a2a_lab_obs"]
    E5["a2a_lab_memory<br/>JWT-bearer → a360 CDP token<br/>(plan/18)"]
    E7["a2a_lab_tab_embed<br/>web scope → frontdoor (WS19)"]
    E8["a2a_lab_employee<br/>JWT-bearer, named user<br/>Employee memory arms (D95/D96)"]
    E9["a2a_lab_af_a2a<br/>client credentials + a2a_api_pilot<br/>native inbound A2A pilot (D106)"]
  end
  subgraph SFU["Run-as — one integration user per job, never the admin (D86, D90, D96)"]
    U1["agent_caller<br/>empty bundle"]
    U2["obs<br/>Data Cloud User"]
    U3["memory<br/>Data Cloud + Context runtime"]
    U4["briefs<br/>brief writer object access"]
    U5["tab_embed<br/>Platform license, Tableau Next Consumer"]
    U6["employee<br/>Salesforce license + Agentforce PSL"]
    U7["af_a2a_agent<br/>Einstein Agent license<br/>ONE agent's Digital Agent User (D106)"]
  end
  E0 -.-> U4
  E1 -.-> U1
  E2 -.-> U1
  E3 -.-> U1
  E4 -.-> U2
  E5 -.-> U3
  E7 -.-> U5
  E8 -.-> U6
  E9 -.-> U7
  TR --> E0
  TR --> E4
  TR --> E5
  FT -->|"all three: console, faces, brief writer (D90)"| E0
  FT -->|"console + faces only (briefs: a2a_lab_app alone)"| E4
  FT -->|"console: case preflight + seed/recall (D102), customer-memory list/reset (D107); faces: Claude + OpenAI customer-memory seam (D91/D104)"| E5
  AR -->|"claude runtime"| E1
  AR -->|"openai runtime"| E2
  AR -->|"strands runtime: no own app, shared"| E0
  AR -->|"all three runtimes: a2a-native channel (D106)"| E9
  FT -->|"console + faces: a2a-native channel (D106)"| E9
  LR -->|"shim Lambda"| E3
  LR -->|"harvest Lambda"| E4
  FT -->|"console only: frontdoor embed (WS19)"| E7

  subgraph FED["Federation — direction matters"]
    G2A["GCP to AWS:<br/>AWS trusts accounts.google.com<br/>ONE role: AgentCore invoke<br/>+ trace-store write (D130)"]
    A2G["AWS to GCP:<br/>pool + provider + mapping<br/>+ condition + impersonation<br/>FIVE objects, ONE pool<br/>4 bound roles"]
  end
  TR -.-> A2G
  LR -.->|"fan-out Lambda (D41)"| A2G
  FT -.->|"console task role"| A2G
  AR -.-> A2G
  A2G --> ADKX["Agent Engine"]
  ADKX -.-> G2A
  ADKX -.->|"Agent Engine: a2a-native channel (D106)"| E9
  G2A --> AWSID

  subgraph OPS["Operational agents — not experiments"]
    EXP["expiry_report.py<br/>collector: AWS, Entra, GCP, ACM<br/>in the 6h harvest Lambda (WS14)"]
    CANA["credential analyst<br/>one Claude API call · ad-hoc<br/>judgment, never arithmetic"]
    EXP --> CANA
  end
  SM -.-> EXP

  subgraph PUB["Console — three audiences, one surface (WS10 SP1 adds the third)"]
    ANON["anonymous visitor<br/>titles, notes, screenshots<br/>NO console deep links"]
    OPER["signed-in operator<br/>+ deep links into each<br/>vendor console"]
    MACH["machine caller<br/>POST /oauth/token<br/>client_credentials, short-lived JWT<br/>no new host, same console task"]
  end
  SM -.->|"env_sync.py<br/>.env lives here too"| OPER

  MULE["MuleSoft Omni Gateway + AgentScript broker<br/>agent-network-shared-gw (edge 1.13.5)<br/>cloudhub-us-east-1, Production<br/>STOPPED since 2026-10-20 · WS10 on hold<br/>broker deployed; rewrite + re-smoke pending"]
  MULE -->|"client_credentials"| MACH
```

**What you are looking at.** The rule from D39, scoped to the runtime/data
plane: **at runtime, AWS SSO is the only interactive human login the lab's data
plane needs.** AWS-hosted components generally fetch each other platform
credential as a service identity from Secrets Manager — never an `az login`,
never a `gcloud auth`, never a value that exists only in someone's `.env`
(enforced by `observability/credentials.py`). Four hosted components are
exceptions. The Heroku LangGraph dyno (WS4/D77) carries its Salesforce client
credentials and a static IAM key as Heroku config vars
(`deploy/heroku/deploy_langgraph.sh`). The Vertex AI Agent Engine agents (WS2/WS8)
carry `SF_CLIENT_SECRET`, `SF_AF_A2A_CLIENT_SECRET` (D106), `AZURE_CLIENT_SECRET`
and the shim token as Agent Engine env vars copied from `.env` by
`deploy/adk/deploy_adk.py`; only their AWS identity is federated (D40). That
federated role invokes the AgentCore legs and writes the containers' trace hops
to Aurora (`write-trace-store`, writer secret only, D130). On AWS
itself, the obs MCP Lambda (`a2alab-obs-mcp`, D23) still holds
`A2ALAB_OBS_MCP_TOKEN` in its own function env (`interop.secret_env` already
supports moving it into a runtime secret). The Foundry RemoteA2A project
connection copies `A2ALAB_TOKEN` from `.env` into its `x-lab-token` CustomKeys
credential (`deploy/foundry/provision_foundry.py`); it does not read Secrets
Manager at runtime. Provisioning is the deliberate
exception, on the Google side only: the AWS→GCP federation
(`deploy/bridge/gcp_federation.sh`, `deploy/fanout/provision_gcp_federation.py`)
drives the `gcloud` CLI under the operator's own Google login (`gcloud auth
login`). Standing up the Foundry agent (`deploy/foundry/provision_foundry.py`)
needs no `az login`: it runs as the lab's Entra service principal from `.env`,
explicitly and with no interactive fallback (D39). Credential-expiry
collection is no longer an exception: since WS14 it runs in the 6-hourly harvest
Lambda under the same service identities, and only the credential analyst's
`messages.create` interpretation stays operator-triggered (see "It is ad-hoc, not
scheduled" below).

**Why per-caller Salesforce apps.** One shared External Client App held the
*union* of four callers' needs. Splitting it into four apps was not about a
shorter scope list — Salesforce attributes client-credentials calls to the
**app**, so one shared app made every lab caller look like one integration user
in the org's own audit trail. The modelling error showed up as an observability
failure. The lab now holds seven client-credentials External Client Apps
(`a2a_lab_app`, `a2a_lab_claude`, `a2a_lab_openai`, `a2a_lab_shim`, `a2a_lab_obs`,
`a2a_lab_tab_embed`, and `a2a_lab_af_a2a` — the native inbound A2A pilot caller,
which carries the `a2a_api_pilot` scope and runs as one agent's own Digital Agent
User, D106; `a2a_lab_app` is deliberately shared by the bridge and the brief
writer, D90) plus two JWT-bearer ECAs (`a2a_lab_memory`,
`a2a_lab_employee`, D95/D96), each pre-authorizing its own run-as user. `a2a_lab_af_a2a` is held by the three
AgentCore runtimes, the console and faces tasks and the Agent Engine deployment for
the native A2A channel; the Strands runtime has no app of its own and rides
`a2a_lab_app`. The
`tab_embed` app's frontdoor exchange itself signs a JWT-bearer assertion as its
user (WS19), so it straddles the two groups. Each hosted ECS service has its own
task role and runtime secret. Four AWS roles are bound into the one AWS→GCP
federation pool (`a2alab-aws`): the fan-out Lambda (D41,
`deploy/fanout/provision_gcp_federation.py`), the bridge task
(`deploy/bridge/gcp_federation.sh`), the console task
(`deploy/console/gcp_federation.sh`) and the shared AgentCore execution role
(`deploy/agentcore/gcp_federation.sh`). The faces task role is deliberately not
bound, because nothing in the faces calls Agent Engine
(`deploy/faces/deploy_faces.sh`).

**The third console audience (WS10 SP1).** `POST /oauth/token` is a **new
inbound seam on the existing console task** — it needs no new host, no new
ECS service, and no new secret; it reads the same `A2ALAB_JWT_PRIVATE_KEY` the
console already holds for `/api/login`, and is exempt from the console JWT
gate for the identical reason `/api/login` is: it *is* the credential
exchange (D36's public-surface rule extended to a machine caller). The caller
is the MuleSoft **Omni Gateway** `agent-network-shared-gw` — a managed
`large` gateway on `cloudhub-us-east-1`, provisioned in
Production (upgraded in place to `edge 1.13.5`, the first runtime that
ships the auto-applied Agent Fabric policies — see plan/15). As of
2026-09-01 the agent-network **broker** is **deployed**: `build` + `publish`
+ `deploy` succeeded, creating all six agent-connection API instances and
the 1-hop AgentScript broker (at the gateway ingress `/broker1/`).
So `mule-broker-a2a` in `config/targets.yaml` (status `via-fabric`,
plan/02-matrix.md) has a deployed endpoint, live only while the gateway runs.
**The gateway has been STOPPED since 2026-10-20 (checked 2026-11-04) and WS10 is
on hold**, so `/broker1/` is currently unreachable. Honestly: the console→broker
**ingress** hop worked while the gateway ran (2026-09-01), and the lab-side A2A path (minted-JWT
auth → face → completed task) is proven live. The broker's `TASK_STATE_FAILED`
was diagnosed (plan/15) as the broker script itself, not the egress:
`broker1.agent` echoed `@executor.consult.output`, and AgentScript executors do
not expose an output, so the graph threw in ~1s before calling any face. The
broker is rewritten as a fixed `trigger → executor → echo` sequence (it still
fires `consultClaude` and echoes a fixed text). Relaying the face's actual answer
needs an LLM orchestrator, which this org cannot use (0 LLMs, Model Wallet
disabled). The rewritten broker's publish/deploy and re-smoke are held for the
operator, so the consult is still not proven end to end.

**Why the federation box is lopsided.** AWS trusts `accounts.google.com`
natively and needs **one** role. Google needs **five** objects before it will
trust AWS at all. "Keyless federation" costs very different amounts depending on
direction, and Google's side is where the identity is *shaped* rather than
merely accepted.

**The last file that broke the rule, and how it was closed.** D39 says every
credential is a service identity fetched with the one human login — but `.env`
itself was a plaintext file holding every platform's keys, existing on exactly
one laptop. Losing it would not lose the code; it would lose the ability to run
or deploy it. It is now stored in Secrets Manager alongside the others and moved
with `scripts/env_sync.py pull|push|diff`, so onboarding is **clone →
`aws sso login` → `env_sync.py pull`**. `.env.example` stays the checked-in
contract describing what each key means; only the values live in the secret, and
only for identities the secret's IAM policy already admits.

Two related rules make that safe rather than merely convenient:

- **No environment identifier is hardcoded in the repo** — no account ids, no
  project ids, no SSO profile name, and no `${VAR:-default}` fallbacks, which
  are hardcodes that only reveal themselves on someone else's machine. Shell
  reads `${VAR:?set VAR in .env}` so a missing value fails at the top instead of
  quietly targeting the wrong cloud. A test fails the build if an AWS account id
  or profile name reappears in a tracked file.
- **AWS shell deploys check their target account.** `deploy/aws_preflight.sh`
  resolves the session with `sts get-caller-identity` and rejects a mismatch
  when `A2ALAB_AWS_ACCOUNT_ID` is set. If it is unset, the script warns and
  continues; `deploy/adk/provision_aws_federation.py` does not call this shell
  preflight. Set the expected account before deploying to make the check strict.
- **The console's public surface names no accounts either.** `/api/scenarios`
  and `/api/targets` are unauthenticated — the landing exhibit renders from
  them — and they carried the vendor console deep links, which is where the
  Salesforce org's my-domain, the GCP project id and an Azure tenant id all
  live. An anonymous caller now gets the component titles, notes and
  screenshots; the links resolve only for a signed-in caller, and the UI says
  *"sign in to open"* rather than *"not yet available"*, which would be a claim
  about the lab instead of a statement about the viewer.

### Credential health: a collector, and an agent above it

Every credential in the estate expires, and the dangerous ones expire quietly.
`scripts/expiry_report.py` queries each provider for the date it already knows —
the CloudWatch metrics key from IAM, the Entra app secret, GCP service-account
keys, and the Cloudflare origin certificate imported into ACM for Path A's Full
(strict) hop. It runs **inside the 6-hourly harvest Lambda** as of WS14,
authenticating as service identities rather than anyone's login, and publishes to
`lab.lab_state` for the console to read. The operator's own SSO session is
deliberately **not** among the credentials it reports: once the lab was fully
hosted that became a deploy-time credential on one machine, and listing it beside
credentials whose expiry would take the LAB down made a personal login look like
production risk. Anything no API will answer for (Salesforce
ECA secrets, the tunnel credential) is **declared** in
`config/credentials.yaml` and labelled as such, so an intention never reads as a
measurement.

Above it sits the **credential analyst** — one Claude API call, and the lab's
first agent doing operations rather than experiments. It is handed the
measured report and asked what a threshold cannot answer: what to rotate first,
what each failure would look like, and what the report does not cover. On its
first run it found something neither the script nor the operator had noticed —
the GCP key and the Entra secret expire within days of each other next July, so
that is one coordinated rotation rather than two events — and flagged that the
no-expiry GCP key is the only credential that will never prompt anyone.

Four design choices, each deliberate:

- **The collector is deterministic and the agent never computes a date.** D22's
  rule (ETL below, interpretation above) applied to credentials. The agent's
  instructions forbid citing any number not in the report.
- **It is a plain API call, not a Managed Agent — and it was built both ways.**
  The first version was a Managed Agent and it worked; then the shape was
  checked against what that abstraction is for. Hosted tool execution: no tools.
  Scheduled deployments: cannot be scheduled, see the next bullet. Session
  state: one shot. Managed sandbox: unused. What it cost was real —
  `agents.create` + `sessions.create` + `events.send` + idle detection, a setup
  step, a state file, an agent object to version, and a bug that existed only
  because of the extra surface. A single `messages.create` is the same model,
  the same prompt, the same data, in one round trip. D44 records the three tests
  it failed and names the cost sentinel as the counter-example that passes them;
  the moment collection moves server-side, this should go back.
- **It is ad-hoc, not scheduled** — a deliberate choice, no longer a
  constraint. The original reason was that collection needed the operator's own
  AWS SSO session, `az` login and `gcloud` ADC, so a cron in Anthropic's sandbox
  would report "cannot query" every night. WS14 removed that: **collection now
  runs hosted in the 6-hourly harvest Lambda under service identities** (see the
  collector paragraph above), so the trigger this section set ("the moment
  collection moves server-side, this should go back") is now met for the
  *collector*. What stays manual is the **analyst's `messages.create`** — the
  interpretation step — kept operator-triggered on purpose: a rotation readout
  is judgment a person acts on, not a nightly line nobody reads, and firing the
  model on a schedule would spend tokens producing advice with no one at the
  keyboard. Nothing runs the analyst unless a person starts it.
- **It is fed, not tooled.** The obs analyst reads its store through a hosted
  MCP server; this one does not, because putting "which secrets expire when"
  behind an internet-reachable endpoint to save a copy-paste is a poor trade.
- **Read-only.** An agent that could rotate credentials across four clouds could
  lock the lab out of itself.

Operators reach it from the console's Control Panel → **Infrastructure** →
**Credentials Expiry Analysis** (its own `creds` view, operator-only). It shows
the measured table and the analyst's last brief, and the **Analyze** button sits
in that section's header, the same place Observability's Analyze lives.

**Two things that generalise past this lab.** First: **a repo scrub is not a
boundary — the API is.** The identifiers were removed from the source and were
still being served by a public endpoint, because the endpoint assembled them at
runtime from `.env`. Anything derived from configuration has to be checked at
the edge it is served from, not only where it is written.

Second: **the same identifier can be necessary in one place and decoration in
another.** The Foundry console URL carried `?tid=<tenant-id>`, a sign-in hint
the browser does not need when the session is already in that tenant — so it
was stripped. `AZURE_TENANT_ID` remains in `.env`, because the Entra service
principal genuinely authenticates with it. Removing an identifier is only cheap
when you can tell those two cases apart; the test is whether anything stops
working without it.

---

## L5 — Observability: eight interiors, one store

```mermaid
flowchart LR
  subgraph SRC["Each platform's own execution log"]
    S1["Salesforce STDM"]
    S2["Anthropic sessions"]
    S3["OpenAI"]
    S4["Cloud Logging"]
    S5["App Insights"]
    S8["AWS/Bedrock meters<br/>+ AgentCore access log<br/>(strands, WS5/D67)"]
    S9["LangSmith run trees<br/>(langgraph, WS4/D77)"]
    S10["OpenAI Agents API<br/>sessions + OTLP traces<br/>(WS35/D123)"]
  end
  subgraph CODE["Coding agents — NOT a platform"]
    S6["Claude Code + Codex + Cursor + Kiro<br/>METRICS to CloudWatch<br/>(coding; Cursor via cursorscope, Kiro via .kiro/hooks)"]
    S7["Claude Code OTLP LOGS<br/>to CloudWatch log group<br/>(coding-logs, WS16)"]
  end
  HARV2["a2alab-obs-harvest<br/>Lambda, every 6h<br/>+ scripts/obs_harvest.py"]
  S1 --> HARV2
  S2 --> HARV2
  S3 --> HARV2
  S4 --> HARV2
  S5 --> HARV2
  S8 --> HARV2
  S9 --> HARV2
  S10 --> HARV2
  S6 --> HARV2
  S7 --> HARV2
  HARV2 --> PG[("Aurora — hosted store")]
  HARV2 --> LITE[("traces/lab.db — local")]
  PG --> CONSOLE["Console: Observability<br/>+ Coding Agents Telemetry"]
  LITE --> CONSOLE
  PG --> ANALYST["Obs analyst (D23)<br/>on demand — paused cron, Analyze button<br/>reads via a2alab-obs-mcp, brief kind=observability"]
  PG --> SENT["Cost sentinel (WS12)<br/>daily, same MCP server<br/>brief kind=cost"]
  PG -. "Zero Copy, 5432/TLS<br/>as lab_reader (WS19/D69)" .-> DC["Salesforce Data 360<br/>+ Tableau Next<br/>(eu-central-1 tenant)"]
  OTLIVE["Agentforce Session Trace<br/>OTel API (beta, WS23/D73)"] -. "LIVE per-request read<br/>/api/obs/otel-trace<br/>(never written to the store)" .-> CONSOLE
```

**What you are looking at.** Harvest-and-cache (D18) for every *stored* view: the
console reads the pulled-into-Aurora store, not the platform APIs, so it is fast,
offline-capable, and shows the same thing twice. The one deliberate live proxy is
the WS23/D73 **Session Trace** tab, which reads the beta Agentforce Session Trace
OTel API per request (`/api/obs/otel-trace` → `SalesforceOtelSource.fetch_trace`,
a live `GET …/einstein/audit/otel/{session-id}`) and **never** writes the store —
so the eight harvested interiors are cached, and that one tab alone is a live read.
D122 gives each parsed span an Explain drill-down (hierarchy, duration, attributes,
events/links and exact raw span) while retaining the complete raw session below it;
the live route and optional OTel harvest use the same parser.

**The one deliberate exclusion.** `coding` and `coding-logs` share the harvest
seam and the store but are **not** columns in the coverage panel. Every column
there is an agent platform whose interior the lab harvests; Claude Code, Codex,
Cursor and Kiro are the tools that *built* the lab (Cursor added 2026-07-31, D64;
Kiro added 2026-08-04, WS5/D67 — extra `@resource.tool`s inside `coding`, not new
sources). They get their own console section instead —
**Coding Agents Telemetry**, under the **DevOps** category (WS17/D60), with two
peer tabs (D57): **Cost** reads the `coding` metrics (WS9) and **Behaviour**
reads the `coding-logs` log signal (WS16/D59). The two are distinct obs-store
platforms so they harvest and read independently: `coding` is PromQL over the
CloudWatch metrics store, `coding-logs` is SigV4 `FilterLogEvents` over a
CloudWatch **log group**. The behavioural signal is metadata only — content flags
off end to end, so no prompt, file or tool-argument text is ever emitted.

**Two agents read this store, and only one of them earns the shape.** The
observability analyst runs on demand; the **cost sentinel** (WS12/D44) runs
**daily** (`0 7 * * *`, America/New_York — moved from weekly and resumed on
2026-07-30, D44 addendum) over the coding-agent telemetry and explains what
moved. Both reach the store through the same `a2alab-obs-mcp` server and write to
the same `lab.obs_briefs` table, separated by a `kind` column — one store, one
reader, one migration. Both **ship paused** because a scheduled firing bills a
real session; the sentinel is now resumed on purpose so the console shows a fresh
brief each morning, and its Pause/Resume/Run controls are in the console.

The sentinel is the counter-example to the credential analyst above. That one
was demoted to a plain API call because it had no tools, no possible schedule
and no state. The sentinel has all three — the delta is a SQL question, the
collection already runs in `a2alab-obs-harvest` rather than on a laptop, and
day-over-day needs history. Same lab, same rule, opposite answer.

**The obs rule that keeps biting:** registering a source in
`scripts/obs_harvest.py` is *half* the job. The hosted Lambda
(`observability/lambda_handlers.py`) and its bundle (`deploy/obs/build_zips.sh`)
need the same entry and the client library — or the platform reads "blocked"
hosted forever while local looks fine. **Proven again on 2026-07-27** (D46): the
`coding` source existed locally for two days while Aurora held zero rows,
because the deployed bundle predated it *and* the execution role had no PromQL
grant — and an unauthorized read surfaces as the friendly "no coding metrics
yet, switch the exporters on" status, so empty and forbidden look identical.

**The store now holds two things that are not telemetry**, both because a hosted
console cannot read a laptop's filesystem (WS13):

- `lab.lab_state` — key/value, for artifacts the console *renders* but does not
  *produce*. The credential expiry snapshot lives here. Since WS14 the 6-hourly
  `a2alab-obs-harvest` Lambda writes it on every full sweep (`_refresh_expiry` in
  `src/observability/lambda_handlers.py`, running the same
  `scripts/expiry_report.py` that `deploy/obs/build_zips.sh` bundles). It
  authenticates as the function's service identities (the GCP key, the Entra app
  secret, and its role's `a2alab-obs-expiry` IAM/ACM grant), not anyone's login.
  `scripts/expiry_report.py --write` is still a manual refresh path: it writes
  `.a2alab/expiry.json` and the store. The console reads the store first.
- `lab.fanout_tasks` — the durable half of A2A fire-then-poll (WS11/D47). On a
  function runtime, in-memory task state is per-instance and background work is
  frozen between invocations, so a submit/check pair that keeps state in the
  process is broken in two separate ways.

**The store is being given a second reader that is not a lab component
(WS19/D69), and its AWS-side prerequisites are in.** Salesforce **Data 360** will
federate `lab.trace_events` (and the other `lab.*` tables) by **Zero Copy** — no
ETL, no second schema — so **Tableau Next** can draw the aggregate,
Salesforce-side view of the same rows the console shows at the wire level. This
is the one reader that does **not** use the RDS Data API: the Zero Copy connector
logs in with username/password over **5432**, so it needs network reach the
hosted design deliberately never granted. State as of 2026-08-07:
- **Done.** `lab_reader`'s federation posture (read-only, 15s
  `statement_timeout`, a 15-connection cap) is codified in
  `observability.pg.ROLE_GRANTS` and applied live by `pg_migrate.py` — so a
  runaway Tableau query is bounded and a query storm cannot exhaust the
  scale-to-zero cluster.
- **Applied live (2026-08-08).** `deploy/obs/deploy_datacloud_ingress.sh` opened a
  **scoped, TLS-only** 5432 rule on `a2alab-aurora-sg` for the **Data Cloud
  tenant's** egress IPs — the tenant is in **eu-central-1** (Frankfurt,
  co-located with the EU55 org), so the federation runs cross-region
  (eu-central-1 → the us-east-1 cluster) and the allowlisted CIDRs are the
  tenant's, not the core org's (EU55) nor the cluster's. Server-side TLS
  (`rds.force_ssl=1`) is enforced via a custom cluster parameter group (`--tls`).
  **The IP source is NOT `ip-ranges.salesforce.com`** (that is the Salesforce
  app-fabric range — `155.226.152.0/23` — which the connector does not egress
  from; pinning it was D69's error, corrected in **D70**). The connector egresses
  from the AWS-native Hyperforce NAT `/32`s published in the **"IP Addresses Used
  by Data 360 Services"** article — 12 eu-central-1 `/32`s now pinned in
  `config/salesforce_ip_ranges.yaml` and on the SG, two of them (`3.64.2.81`,
  `18.198.9.100`) confirmed by a VPC flow-log capture of the successful test's
  probe.
- **Exactly the pinned set, enforced (2026-10-29).** Until 2026-10-29 the SG also
  held a `/32` that predated WS19. When the cluster was provisioned on
  2026-07-17/18 (D23), the SG "allowlist[ed] the lab host only"
  (`plan/04-runbooks.md` §8): the operator's own egress, for the direct `psycopg`
  path (`A2ALAB_PG_DSN`). Every lab component later moved to the Data API, and the
  rule outlived its purpose for three months. `--verify` checked only that the
  pinned CIDRs were *present*, so it kept passing. The architecture sweep found
  the rule, and CloudTrail plus the D23 runbook traced its origin. It was
  revoked, and `--verify` now also fails on any CIDR on the port that is not in
  `config/salesforce_ip_ranges.yaml`, so the "only the pinned set" claim is
  checked rather than asserted.
- **Done (WS19 item 5).** The Data 360 connection `A2A_Lab_Obs_Aurora` is created
  and live (Setup UI — the connector has no documented create-body REST path,
  D70).
- **Done (WS19 item 6 data layer, 2026-08-09).** The whole Zero-Copy chain was
  built **headless** via the Data 360 SSOT REST API (`sf api request rest`, Core
  token) — DMO creation is not UI-only. **Two** Zero-Copy DMOs, two grains of the
  same `lab.trace_events` table, both **Direct_Access** (Data 360 queries Aurora
  on demand; nothing materialized into the tenant):
  - **Hop grain** — view `lab.trace_events_zc` (scalars only, no jsonb → residency
    is structural) → stream `A2A_Lab_Trace_Events_K` → DMO
    `A2A_Lab_Trace_Event__dlm` (PK `event_key__c`), federating the raw wire hops.
  - **Trace grain** — view `lab.trace_rollup_zc` (one row per trace_id, aggregation
    pushed into Aurora) → stream `A2A_Lab_Trace_Rollup` → DMO
    `A2A_Lab_Trace_Rollup__dlm` (PK `trace_id__c`), federating 960 traces. This
    second DMO exists because the Tableau Semantics calc dialect has **no
    FIXED/LOD** (D71) — two-level trace-latency aggregation can't be a
    semantic-model calc, so it is computed in Postgres and federated as its own
    grain. Both views live in `observability.pg.DDL` and ship via `pg_migrate.py`.
    **Gotcha:** the DLO→DMO mapping API refuses a composite PK and reflects the
    base table's real PK regardless of what is declared, so a PK-free **view** is
    the only streamable shape (D71).
- **Done (WS19 item 6, in-org surface, 2026-08-09).** The Tableau Next dashboard
  is embedded in a new in-org Lightning app, **A2A Lab** (`CustomApplication
  A2A_Lab` → `CustomTab A2A_Lab_Traffic` → `FlexiPage A2A_Lab_Traffic`, AppPage,
  native `analytics_embedding:dashboard` component). Deployed to the production org
  via `sf project deploy`. The console's "Open in Salesforce" deep link points at
  the in-org tab `<my-domain>.lightning.force.com/lightning/n/A2A_Lab_Traffic` — an
  App Builder page that carries the licence + asset-share context the runtime needs
  (a viewer needs a Tableau Next perm set *and* Data Cloud User, and the asset must
  be shared in Tableau Next), so it renders where the raw dashboard view can 504.
- **Done (WS19 item 6, inline embed, 2026-08-09).** The console renders the
  dashboard **inline** for the owner via the **Tableau Next Embedding SDK** (pinned
  CDN build), no login step. The console backend mints the session server-side:
  a **JWT-bearer assertion** (signed *as* the `a2alab.tabembed` integration user, a Salesforce Platform
  user holding Tableau Next Consumer, Data Cloud User and `A2A_Lab_Access` (the tab) behind the `A2ALab_Tab_Embed` gate, which is the
  `a2a_lab_tab_embed` ECA's run-as (D90)) is exchanged at `/services/oauth2/token`
  for a token, then at `/services/oauth2/singleaccess` for a short-lived
  **frontdoor URL**, which the SDK takes as `authCredential`. The SF credential
  never reaches the browser; only the single-use frontdoor URL does. JWT-bearer is
  required because `/singleaccess` needs the **`web`** scope and Salesforce's
  client-credentials flow only ever issues `api` (passing `scope=web` is rejected) —
  the JWT flow runs in the run-as user's context and so carries the ECA's `web`
  grant. `a2a_lab_tab_embed` is the ECA holding that scope. Owner-only in two
  agreeing places — the `embed` block in `/api/config` and the
  `/api/tableau/frontdoor` endpoint that mints per-render — same D36 posture as the
  deep link; the operator and viewers get the screenshot. The console's external
  origin is on the org **CORS allowlist** (`CorsWhitelistOrigin` metadata).
  **Headless:** the ECA (settings, scopes, policies, and the JWT public cert on the
  global-OAuth settings) deploys as metadata; the RS256 signing key is a local PEM
  shipped into the console's Secrets Manager secret. The one manual part is
  retrieving the consumer secret from Setup → App Manager, and JWT-bearer no longer
  uses it — so this seam is effectively fully headless.
- **Pending (items 6–7):** the remaining semantic model + Tableau viz build-out
  (UI-only, D71) and the **EU→US** cold-render latency measurement (L5.8 number →
  plan/03).

**This federation is cross-region — see L5.8.** The store is in us-east-1, and
the Data Cloud tenant that federates it is in eu-central-1, co-located with the
core org on EU55 (both EU). L5.8 takes that apart: org and tenant are in-region
(the normal customer shape), only the tenant↔store hop is cross-region (and it is
the customer-representative one), why Zero Copy makes a cross-region shape a data-residency
*story* rather than a violation, and why the dashboard's load time is a real
end-to-end latency measurement worth showing.

**Schema changes go through `scripts/pg_migrate.py`**, which connects as the
table owner and now also applies `ROLE_GRANTS` (WS19) right after the DDL.
`pg_backfill.py` moves rows and cannot ALTER — the split that D46 exists to
record.

---

## L5.5 — DNS: the public hostnames, and what each one is for

```mermaid
flowchart LR
  subgraph CF["Cloudflare — proxied, Full (strict)"]
    H1["bridge-lab"]
    H2["console-lab"]
    H3["faces-lab"]
    H4["claude-*-lab (3)"]
  end

  ALB["ALB a2alab-bridge<br/>:443, *.agenticthings.com origin cert"]
  TUN["cloudflared tunnel<br/>local dev only"]
  HK["a2a-lab-langgraph-&lt;hash&gt;.herokuapp.com<br/>Heroku-assigned domain (WS4/D77)<br/>NOT a Cloudflare record"]

  H1 --> ALB
  H2 --> ALB
  H3 --> ALB
  H4 --> TUN

  ALB -->|"default action, no rule"| BR["a2alab-bridge<br/>Path A"]
  ALB -->|"host-header rule, prio 20"| CON["a2alab-console"]
  ALB -->|"host-header rule, prio 30"| FAC["a2alab-faces<br/>14 faces by path"]

  HK --> DYN["Heroku web dyno<br/>3 langgraph faces by path"]
```

Every **AWS-fronted named** entrance in this map is a **CNAME in Cloudflare, proxied
(orange), with SSL/TLS mode Full (strict)** — and, since the WS13 cutover, three
of the six Cloudflare records point at the *same* ALB. Recorded here because
such a hostname is the one piece of the AWS estate no script creates: each is a
hand-made record, and a lab that is otherwise fully deployed still has six
manual DNS steps hiding in it. The **one exception among lab-named hosts is the LangGraph platform**
(WS4/D77, live 2026-08-17): its public entrance
`a2a-lab-langgraph-<hash>.herokuapp.com` is a **Heroku-assigned domain created by
`deploy/heroku/deploy_langgraph.sh`** — Heroku's randomized default domain
(`<app>-<12-hex>.herokuapp.com`, assigned at app creation; the exact origin lives
in `A2ALAB_LANGGRAPH_BASE` in `.env`) — not a Cloudflare record, and not manual.
The table covers seven lab-named public hostnames: six hand-made Cloudflare
CNAMEs and one Heroku-assigned domain produced by a deploy script. The shim,
fan-out MCP and obs MCP also have AWS-assigned API Gateway endpoints, created
by their deploy scripts; those endpoints are outside this named-host map.

| Hostname | Points at | Serves | Created |
|---|---|---|---|
| `bridge-lab` | ALB `a2alab-bridge` | Path A — the Apex callout's Named Credential target. **Salesforce-visible**, so this is the one to change carefully | 2026-07-26 (WS7 item 7) |
| `console-lab` | the same ALB | The lab console, routed by a host-header rule (priority 20) | 2026-07-28 (WS13 item 1) |
| `faces-lab` | the same ALB | All fourteen protocol faces, rule priority 30, addressed by **path**: `/<target-name>/...` | 2026-07-28 (WS13 item 2) |
| `claude-rest-lab`, `claude-mcp-lab`, `claude-a2a-lab` | the `cloudflared` tunnel | Local development only. Superseded for hosted use by `faces-lab`; kept because the tunnel is now a dev convenience rather than the front door | M6 |
| `a2a-lab-langgraph-<hash>.herokuapp.com` (`A2ALAB_LANGGRAPH_BASE`) | Heroku web dyno | The three LangGraph faces (REST/MCP/A2A) by path; the AWS bridge reaches its A2A face for reverse Path A | 2026-08-17 by `deploy/heroku/deploy_langgraph.sh` (WS4/D77) — the only lab-named entrance a script creates |

**Why three hostnames and one load balancer.** The ALB terminates TLS on :443
with the imported Cloudflare Origin certificate for `*.agenticthings.com`, so
every lab hostname is already covered and a new face needs **no new
certificate** — just a listener rule and a target group. The bridge stays the
listener's *default action* and carries no rule, which is what makes adding a
face safe: a malformed host condition can only make the new face unreachable,
never Path A.

**Why `faces-lab` is one record and not fourteen.** Fourteen faces addressed by
hostname would be fourteen hand-made DNS records and fourteen listener rules.
Addressed by path they are one of each (D51), and the mount prefix is the target
name — so `claude-mcp` lives at `https://faces-lab.../claude-mcp/mcp`.

**The corporate-proxy caveat (resolved 2026-10-14).** Until then, every
`*.agenticthings.com` host was unreachable from the work laptop with Zscaler
connected. This was a Zscaler *category* block ("Miscellaneous or Unknown",
CATEGORY_DENIED), not a DNS block or a deployment fault. It looked like a domain
that would not resolve: tunnel DNS timed out, and even a hostname that never
existed hung 30s (plan/03-results.md). The domain was recategorized through
Zscaler Site Review, and since then `console-lab`, `faces-lab` and `bridge-lab`
are reached directly with the proxy on. The test for success is the
`Server: cloudflare` header, not the resolved address
(plan/19-zscaler-domain-unblock.md). The ALB `Host:`-header route stays the way
to check DNS or Cloudflare themselves, and it is how every cutover in this file
was checked.

---

## L5.7 — Scheduled and long-running processes (the async inventory)

**Why this exists.** Everything else in this file is request-shaped: something
calls, something answers. The processes below are the ones **nobody calls** —
they fire on a clock, poll in a loop, or run for minutes after the request that
started them has returned. They are the easiest things in the estate to forget,
the hardest to notice when they stop, and they spend money while nobody is
watching. This is the one place they are all listed.

```mermaid
flowchart LR
  subgraph CLK["Clocks"]
    EBS["EventBridge Scheduler<br/>rate(6 hours) UTC"]
    ANT["Anthropic scheduled<br/>deployments (cron)"]
  end
  subgraph LOOP["Always-on loops"]
    BW["a2alab-briefs<br/>poll every 60s"]
  end
  subgraph WORK["What they drive"]
    HARV["Lambda a2alab-obs-harvest<br/>9 sources (7 platforms + 2 coding) -> Aurora"]
    BRIEF["Brief agent session<br/>-> Salesforce record"]
    ANLY["Obs analyst -> lab.obs_briefs"]
    COST["Cost sentinel -> lab.obs_briefs"]
  end
  EBS --> HARV
  ANT --> BRIEF
  ANT --> ANLY
  ANT --> COST
  BW -->|"services the stalled tool call"| BRIEF
```

| # | Process | Where it runs | Cadence | State (2026-07-30) | What it writes |
|---|---|---|---|---|---|
| 1 | **Observability harvest** | Lambda `a2alab-obs-harvest`, fired by **EventBridge Scheduler** `a2alab-obs-harvest-6h` | `rate(6 hours)`, UTC | **ENABLED** | `lab.obs_sessions`, `obs_events`, `obs_harvest` — eight agent-platform sources (Salesforce, Anthropic, OpenAI SDK, the OpenAI Agents API — WS35/D123 — ADK, Foundry, Strands — WS5/D67 — and LangGraph via LangSmith — WS4/D77) + the two coding sources (`coding` metrics, `coding-logs` behaviour, WS16), ten harvest sources in all. The three **infra metrics** sources (`infra-aws/gcp/azure` → `lab.infra_metrics`, Track B, 2026-08-11) ride the same Lambda but are **opt-in** — the `infra` group, not the 6h sweep — so they are collected on demand, not on this schedule |
| 2 | **Account brief agent** (D16) | Scheduled Claude Managed Agent | `0 6 * * *`, America/Denver | **active** | an `A2ALab_Account_Brief__c` in Salesforce, via a host-side tool |
| 3 | **Brief watcher** (D52) | ECS service `a2alab-briefs` | poll loop, `A2ALAB_BRIEF_POLL_S` = 60s | **running 1/1** | services #2's stalled tool call; `lab.lab_state` serviced-set |
| 4 | **Observability analyst** (D23) | Scheduled Claude Managed Agent | `0 6 * * *`, America/New_York (**paused**, so on-demand only) | **paused** | `lab.obs_briefs` with `kind='observability'` |
| 5 | **Cost sentinel** (WS12/D44) | Scheduled Claude Managed Agent | `0 7 * * *`, America/New_York | **active** (daily since 2026-07-30, D44 addendum) | `lab.obs_briefs` with `kind='cost'` |

**Always-on but request-shaped**, listed so the inventory is complete: the four
ECS services (`a2alab-bridge`, `-console`, `-faces`, `-briefs`) all run 1/1.
Only `-briefs` does work with no caller.

**Three things this table is for, each of which it has already caught:**

- **The harvest schedule is in EventBridge *Scheduler*, not EventBridge
  *Rules*.** They are different services with different APIs, and
  `aws events list-rules` returns nothing for it — which reads exactly like "no
  schedule exists". If you go looking, `aws scheduler list-schedules`.
- **One of the five is paused.** The observability analyst (#4) *is* a scheduled
  cron deployment (`0 6 * * *`, America/New_York — see row #4) but is created
  **paused** (`setup_obs_analyst.py` calls `deployments.pause` right after
  `deployments.create`), so it never fires on its clock and runs only on demand
  via `scripts/obs_analysis.py run` or the console **Analyze** button. It
  had not produced a brief since **2026-07-18**, eleven days, and
  nothing surfaced that: the console's brief panel showed the newest brief of
  *any* kind, so the cost sentinel's build-cost brief appeared in the
  Observability section and looked like the analyst had changed subject (D56).
  The cost sentinel (#5) was itself paused until 2026-07-30 and is now daily —
  which is why the console's newest cost brief before then was a *manual* 7/28
  firing, and why a demo reader took the panel for "not provisioned" (D44
  addendum).
- **#2 and #3 are one mechanism split across two clouds.** The Anthropic cron
  fires a session that then *stalls* awaiting a host-side Salesforce write; the
  ECS watcher is the half that finishes it. Neither is useful alone, and
  reading either row on its own gives the wrong picture of what runs.

**When adding a scheduled or long-running process, add a row here.** The test
of whether something belongs is not "is it a cron" — it is **"if this stopped,
how would anyone find out?"** Every row above answers that with "they would
not", which is the reason to write them down.

---

## L5.8 — The cross-region Zero Copy path: data residency, and a real latency measurement

```mermaid
flowchart LR
  subgraph EU["EU — Frankfurt"]
    ORG["Core Salesforce org<br/>a2a-lab prod (instance EU55)"]
    DC["Data Cloud tenant<br/>CDP2-AWS-PROD3-EUCENTRAL1<br/>(AWS eu-central-1)<br/>Data 360 Zero Copy connection"]
    TAB["Tableau Next dashboard"]
    ORG --- DC
    DC --- TAB
  end

  subgraph US["AWS us-east-1 (Virginia)"]
    PG[("Aurora Postgres<br/>lab.* obs store<br/>as lab_reader, 5432/TLS")]
  end

  TAB -->|"query, in-region<br/>org ↔ tenant, both EU"| DC
  DC -->|"Zero Copy federation<br/>EU → US, live SQL<br/>NO ETL, NO copy"| PG
  PG -.->|"rows, US → EU<br/>the return trip the<br/>dashboard waits on"| TAB
```

**What you are looking at.** One dashboard render crosses **two regions on two
continents**: a Tableau Next query originates in the **EU** (the core org on
EU55 and its Data Cloud tenant in eu-central-1, co-located in Frankfurt), which
federates the rows live by **Zero Copy** from Aurora in the **US** (us-east-1) —
no ETL, no second copy, the query reaches the source table over 5432/TLS as
`lab_reader`. The dotted line is the return trip, and its round-trip time is the
number this level exists to measure.

**Org and tenant are co-located; only the store is cross-region — and that is
the customer-representative leg.** Being precise here is what makes the story
credible rather than a happy accident:

- **Org (EU) and tenant (EU) are co-located — the normal customer shape.** A real
  customer's Data Cloud tenant is provisioned in, or aligned to, its org's region
  for residency; an EU org gets an EU tenant. This lab matches that: the core org
  is on EU55 and the Data Cloud tenant is `CDP2-AWS-PROD3-EUCENTRAL1`
  (eu-central-1), both in Europe. (An earlier read of this estate mistakenly
  placed the tenant in ca-central-1 — that was a *different* org used to prove the
  IP-source method; see D70. The lab's real tenant is EU, and org↔tenant is
  in-region.) **The D69/D70 lesson still bites:** the 5432 allowlist targets the
  *tenant's* region (eu-central-1), read from its home-org instance name — not the
  org's EU55 label and not the cluster's us-east-1 — and the IPs come from the
  *Data 360 Services* article, not the `ip-ranges.salesforce.com` app-fabric
  manifest.
- **Tenant (EU) ↔ store (US) is the real, customer-representative hop.** Customer
  source systems live wherever they live; a tenant federating a cross-region data
  source over Zero Copy is a normal production shape. This leg is the genuine
  cross-continent round trip worth generalising from — one honest hop, not a
  provisioning artifact.

**Why this supports a data-residency conversation.** The point Zero Copy makes is
that the rows **never leave us-east-1** — Data Cloud does not ingest or store a
copy in the EU; it queries the source table in place and streams results for the
life of the query. So a customer with "the data stays in region X" as a hard
constraint can still get a Salesforce-native tenant and Tableau dashboards on top
of data physically pinned to another region. The lab is a concrete instance of
that conversation: an EU-run dashboard over data that is physically in the US, no
copy made.

**Why the latency number is worth showing.** "How does *your* product perform
across regions?" is one of the most common customer questions, and it is usually
answered with a diagram and a shrug. This estate answers it with a **measurement**
nobody has to model: the wall-clock time for the Tableau Next dashboard to render
is the true EU → US → back round trip, over a live Zero Copy federation
rather than a pre-materialised extract. If that render is *reasonable* — and it is
this setup's whole bet that it will be — then it is direct evidence that
cross-region, even cross-continent, agent-observability federation is not the
latency problem it is assumed to be. **Record the measured render time in
`plan/03-results.md`** once the dashboard exists (WS19 item 6), the same way every
other budget number in this file is measured rather than assumed — a modelled
number would defeat the entire point of having a real environment.

## L6 — Code → deployment: which file becomes which running thing

```mermaid
flowchart LR
  subgraph REPO["This repo"]
    R1["src/bridge/"]
    R2["src/platforms/claude/sdk_backend.py"]
    R3["src/platforms/openai/"]
    R12["src/platforms/strands/<br/>(backend: Kiro-built)"]
    R4["src/platforms/agentforce/a2a_shim.py"]
    R5["src/fanout_mcp/"]
    R6["src/observability/"]
    R7["src/platforms/adk/"]
    R8["src/platforms/foundry/core.py"]
    R9["src/console/ + src/platforms/guide/"]
    R11["src/faces/"]
    R13["src/platforms/langgraph/<br/>(WS4/D77 — LIVE on Heroku 2026-08-17)"]
    R14["src/briefs/ (the watcher)"]
    R15["mulesoft/agent-network/"]
    R10["salesforce/"]
  end
  R1 -->|"deploy/bridge/deploy_bridge.sh"| D1["ECS service a2alab-bridge"]
  R2 -->|"deploy/agentcore/deploy.sh claude"| D2["AgentCore a2alab_claude"]
  R3 -->|"deploy/agentcore/deploy.sh openai"| D3["AgentCore a2alab_openai"]
  R12 -->|"deploy/agentcore/deploy.sh strands"| D12["AgentCore a2alab_strands"]
  R4 -->|"deploy/shim/build_zip.sh + deploy_shim.sh"| D4["Lambda a2alab-af-shim"]
  R5 -->|"deploy/fanout/build_zip.sh + deploy_fanout.sh"| D5["Lambda a2alab-fanout-mcp"]
  R6 -->|"deploy/obs/build_zips.sh + deploy_harvest.sh / expose_mcp.sh"| D6["Lambdas obs-harvest + obs-mcp"]
  R7 -->|"deploy/adk/deploy_adk.py"| D7["Agent Engine x3"]
  R8 -->|"deploy/foundry/provision_foundry.py"| D8["Foundry agents"]
  R9 -->|"deploy/console/deploy_console.sh"| D9["ECS service a2alab-console<br/>(rule on the bridge ALB)"]
  R11 -->|"deploy/faces/deploy_faces.sh"| D11["ECS service a2alab-faces<br/>(rule on the bridge ALB)"]
  R13 -->|"deploy/heroku/deploy_langgraph.sh"| D13["Heroku app · team sfdc-ta<br/>(one Basic web dyno, 3 faces · LIVE)"]
  R14 -->|"deploy/briefs/deploy_briefs.sh"| D14["ECS service a2alab-briefs<br/>(reuses faces image, no ALB · D52)"]
  R15 -->|"anypoint-cli-v4 agent-network build/publish/deploy"| D15["MuleSoft Agent Fabric broker<br/>(Omni Gateway, WS10)"]
  R10 -->|"Salesforce DX MCP deploy"| D10["Production org"]
```

**The full mapping, including what each deploy actually creates:**

| Repo path | Deploy command | Becomes | Where |
|---|---|---|---|
| `src/bridge/` | `deploy/bridge/deploy_bridge.sh` | ECR image + task/service `a2alab-bridge`, ALB, roles, and secret `a2alab/runtime/bridge`. D121's live `POST /memory/turn` requires the memory ECA identity/key plus `A2ALAB_MEMORY_CUSTOMER_MAP`; D112 requires plain `A2ALAB_MEMORY_DATA_SPACE`. Source changes require a full bridge image rebuild. The task role also invokes the Claude, OpenAI, and Strands AgentCore runtimes | AWS |
| `src/platforms/claude/` (sdk backend) | `deploy/agentcore/deploy.sh claude` | AgentCore runtime `a2alab_claude` + secret `a2alab/runtime/claude` | AWS |
| `src/platforms/openai/` | `deploy/agentcore/deploy.sh openai` | AgentCore runtime `a2alab_openai` + secret `a2alab/runtime/openai` | AWS |
| `src/platforms/strands/` | `deploy/agentcore/deploy.sh strands` | AgentCore runtime `a2alab_strands` + secret `a2alab/runtime/strands` (Salesforce client id/secret + `BRIDGE_TOKEN` for the ADK bridge route + `AF_SHIM_TOKEN`; no model API key — the model runs on Bedrock via the runtime IAM role) + `bedrock:InvokeModel` on the runtime role. **LIVE 2026-08-04** (WS5/D66): Kiro delivered the `strands-sdk` backend (`plan/12`), the runtime is created, and `strands-to-agentforce` runs against it — model `claude-haiku-4-5` on Bedrock via the runtime IAM role (no API key), matched to the Claude AgentCore twin so only the SDK differs. The D25 Strands-paired Agentforce twin (`A2ALab_Research_Assistant_Strands`, `SF_STRANDS_AGENT_ID`) is provisioned and active, so `ask_agentforce` consults it directly. **WS5 cross-hyperscaler (2026-08-11):** the runtime now also carries `ADK_A2A_ENDPOINT`, `A2ALAB_BRIDGE_URL` and `BRIDGE_TOKEN` for the Strands → Google ADK cell, exposed as two tools — `ask_google_adk` (native-direct: the runtime role `a2alab-agentcore` federates into GCP, keyless, no lab server in the path) and `ask_google_adk_bridge` (via the already-federated bridge, both wire payloads captured). The direct route needs `deploy/agentcore/gcp_federation.sh strands` run once and `google-auth` in the image (added to `strands.Dockerfile` — it is not pulled by the `strands`/`aws` extras). Remaining caveat: `platform_ref` (Bedrock request-id) comes back null at this SDK version | AWS |
| `src/platforms/agentforce/` (shim) + `deploy/shim/handler.py` | `build_zip.sh` then `deploy_shim.sh` | Lambda `a2alab-af-shim` + API Gateway HTTP API + secret `a2alab/runtime/shim` | AWS |
| `src/fanout_mcp/` | `build_zip.sh` then `deploy_fanout.sh` | Lambda `a2alab-fanout-mcp` + API Gateway + secret `a2alab/runtime/fanout-mcp` | AWS |
| `src/observability/` | `deploy/obs/build_zips.sh` then `deploy_harvest.sh` / `expose_mcp.sh` | Pre-provisioned Lambdas `a2alab-obs-harvest` (enabled EventBridge six-hour schedule) and `a2alab-obs-mcp`; these scripts update function code and configuration, while `expose_mcp.sh` creates the API Gateway and its role if absent. The harvest secret is `a2alab/obs/harvest`. Its role has base policy `a2alab-obs-access` plus managed inline grants `a2alab-obs-promql`, `a2alab-obs-coding-logs`, `a2alab-obs-strands` and `a2alab-obs-expiry` (WS14). **WS16:** the harvest role also needs `logs:FilterLogEvents` on `/a2alab/coding-agents/otlp` for the `coding-logs` source (owned by `deploy_harvest.sh`) — same shape as the PromQL grant. **WS5/D67:** and `a2alab-obs-strands` (`cloudwatch:GetMetricStatistics` for the `AWS/Bedrock` meters + `logs:FilterLogEvents` on `/aws/bedrock-agentcore/runtimes/*` for the Strands runtime access log). **Track B (Moirai exploration, 2026-08-11):** `infra_source.py` adds the `infra-aws`/`infra-gcp`/`infra-azure` sources (config `config/infra_metrics.yaml` → `lab.infra_metrics`); they ride the same Lambda and reuse the existing identities — the CloudWatch `GetMetricData` grant is already present (from `coding`), and GCP/Azure use the harvest secret's key + Entra SP. Opt-in (`infra` group), never in the 6h sweep | AWS |
| `src/obs_mcp/` | `deploy/obs/expose_mcp.sh` (`--code` for code alone) | Function code for `a2alab-obs-mcp`. **Nothing pushed this zip until 2026-07-27** — `expose_mcp.sh` built the API and left the code to a hand-run `update-function-code`. **D131:** the same function also serves `/web/mcp`, a read-only (`query_obs_store` only) route for the ChatGPT web connector, authorized by short-lived `obs:read` tokens that the hosted console's `/oauth/obs/*` issuer mints (`src/console/obs_oauth.py`); `--code` also writes the three `A2ALAB_OBS_OAUTH_*` vars onto the function. `/web/mcp` reads as its own Postgres role `lab_web_reader` (secret `a2alab/obs/web-reader`, five-table allow-list, created by `scripts/setup_obs_web_reader.py`), never `lab_reader`. The analyst's bearer route at `/` is unchanged | AWS |
| `observability/pg.py` `DDL` + `ROLE_GRANTS` | `scripts/pg_migrate.py` | Schema changes in Aurora `a2alab`, run as the **table owner**, plus (WS19/D69) `lab_reader`'s federation posture — read-only, 15s `statement_timeout`, `CONNECTION LIMIT 15`, SELECT on `lab.*` + default privileges. `pg_backfill.py` (rows only) connects as `lab_writer`, which cannot ALTER | AWS |
| `config/salesforce_ip_ranges.yaml` | `deploy/obs/deploy_datacloud_ingress.sh` | WS19/D69+D70: a scoped, TLS-only **5432 ingress** rule on SG `a2alab-aurora-sg` for the Data Cloud tenant's egress `/32`s (eu-central-1 → the us-east-1 cluster) — the one path the Data API design avoided, for the Zero Copy connector only. The D23 lab-host `/32` left over from provisioning was revoked on 2026-10-29 (L5). The IPs come from the **"IP Addresses Used by Data 360 Services"** article, NOT `ip-ranges.salesforce.com` (D70). `--verify` checks that every pinned `/32` is authorized on the SG and that nothing unpinned is (the article has no JSON manifest to diff); `--tls` associates a custom cluster parameter group (`rds.force_ssl=1`); `--revoke` takes it back down. The Data 360 connection itself is created in the Setup UI (WS19 item 5, D70), not here | AWS |
| `src/platforms/adk/` | `deploy/adk/deploy_adk.py` | Agent Engine deployments `a2alab-adk-researcher`, `a2alab-supply-orchestrator-adk`, `a2alab-logistics-agent`. Trace sink `jsonl,postgres`: hops land in Aurora through the federated role (D130) | GCP |
| — | `deploy/adk/provision_aws_federation.py` | GCP→AWS trust: one IAM role (`a2alab-adk-fanout`) with two inline policies — `invoke-agentcore-runtimes` (the fan-out's AWS leg) and `write-trace-store` (Data API + writer secret, so the Agent Engine containers' hops reach the hosted trace store; D130) | AWS |
| — | `deploy/fanout/provision_gcp_federation.py` | AWS→GCP: pool, provider, mapping, condition, impersonation | GCP |
| — | `deploy/agentcore/gcp_federation.sh strands` | AWS→GCP: binds the Strands **AgentCore runtime's** execution role (read off the live runtime) into the existing `a2alab-aws` pool as one more `principalSet` member — the native-direct half of the Strands → Google ADK cell (WS5). No new pool: same trust-with-an-account, one more bound role, same as the bridge/console federation | GCP |
| `src/platforms/foundry/core.py` | `deploy/foundry/provision_foundry.py`, `provision_leg_agent.py` | Foundry agents + RemoteA2A connection to the shim + inbound A2A | Azure |
| `src/console/` + `src/platforms/guide/` | `deploy/console/deploy_console.sh` | ECR image + task def + ECS service `a2alab-console` on cluster `a2alab`, target group + **host-header rule on the bridge's existing ALB** (no second load balancer), roles `a2alab-console-task` / `-exec`, secret `a2alab/runtime/console`. D102 adds the memory ECA identity/key because the CMA host-side supplier-memory arm executes here. D107 carries the validated `A2ALAB_MEMORY_CUSTOMER_MAP` (since D117, demo customer → CRM Contact id) in this secret, and the deploy's `SECRETS` set keeps it off the plain task definition, for operator-only profile-memory listing/deletion/reset; the ids never reach the browser or the agents (WS32 items 12-13). D122 separates verified deletion from re-materialized quarantine rows and adds per-span Explain drill-down over the live Agentforce OTLP document without replacing its raw payload. D112 carries required `A2ALAB_MEMORY_DATA_SPACE` as plain deployment configuration and exposes only that safe name in the console. The deploy fails before rewriting the secret if the memory signing key is absent. Off mode makes no memory call. Deployed 2026-07-28; `console-lab` DNS cut over to the ALB the same day (see L5.5), the tunnel kept only for local dev | AWS → Salesforce Data 360 |
| `docs/architecture/*.drawio` → `src/console/static/arch/*.svg` + `manifest.json` | `uv run python scripts/arch_drawio.py build <level> && … stamp <level>` (then the console deploy) | D113 draw.io twins of this file's levels: the console's Architecture section opens each level on its drawing, with a Mermaid tab beside it. The stamp is the sha256 of the level's mermaid fence, so a level edited here since its stamp opens on Mermaid, flagged stale, until it is redrawn (`/architecture-sweep` Drawings phase). Static files in the console image; full rebuild | AWS (console image) |
| `src/console/static/estate3d/` + `src/console/estate3d.py` | (part of `deploy/console/deploy_console.sh`) | WS39/D129 the **3D world** of the estate: one self-contained page at `/views/estate-3d` (three.js + world-atlas vendored and inlined, no CDN), embedded in the Architecture section's "3D world" row with narrated tours and a Regions map. Facts live only in `estate.js`, pinned by `tests/unit/test_estate3d.py` and the architecture-sweep `3D` phase. Public route (an iframe cannot send the bearer header), repo content only. Ships in the console image; full rebuild | AWS |
| `src/console/app.py` `/api/track` + `lab.usage_events` | (part of `deploy/console/deploy_console.sh`; table via `scripts/pg_migrate.py`) | WS18/D62 usage analytics: the console's own `POST /api/track` proxy writes anonymous rows to Aurora `lab.usage_events` (as `lab_writer`) and **forwards** each event to the external AWS logging service below. Ships in the console image; no separate deploy. Needs `A2ALAB_LOGGING_API_URL`/`_KEY` in the console secret | AWS |
| `src/orchestration/gate.py` + `src/platforms/jev/` | (part of `deploy/console/deploy_console.sh`) | WS26/D82 Jev unit gate for `supplier-disruption-cma` (the *Unit gate* radio): the console calls TypeSafe's hosted `POST /v1/systemone` (`api.typesafe.ai`) once per gated run, before any leg dispatches — a new **outbound** dependency, not a new deployed component. Needs `TYPESAFE_API_KEY` in the console secret; without it the gate fails open, visibly. Not in the remote fan-out Lambda (`deploy/fanout/build_zip.sh` does not bundle `src/platforms`; the runner imports the gate lazily). Full rebuild — `src/` and `config/` are baked by `COPY` | AWS → TypeSafe |
| — (external, not this repo) | operator's existing `aws-logging-service` (custom Lambda + API Gateway, us-west-2) | The Slack log sink the Claude/Codex hooks already post to; `/api/track` forwards to it fire-and-forget for the operator's cross-project notifications. An outbound **edge**, not a component this repo deploys (D62) | AWS |
| `src/faces/` (the protocol faces) | `deploy/faces/deploy_faces.sh` | ECR image + task def + ECS service `a2alab-faces`, target group + host-header rule on the bridge's ALB, roles `a2alab-faces-task` / `-exec`, secret `a2alab/runtime/faces` (memory ECA identity/key, the environment-only verified-subject map `A2ALAB_MEMORY_OWNER_MAP`, and the demo-customer → CRM Contact id `A2ALAB_MEMORY_CUSTOMER_MAP` that sets the memory owner, D117). Required `A2ALAB_MEMORY_DATA_SPACE` is plain deployment configuration shared by registration, writes and GetContext reads (D112). The deploy fails before rewriting the secret if the memory signing key is absent. The per-run seam wraps Claude and OpenAI customer-memory agents (D104), binding both `aid` and `xid`. D122 returns its complete display-redacted context in response evidence while the model continues to receive the full owner/profile-masked context; this changes Python baked into the image, so deployment requires a full rebuild. **One process serves all fourteen, addressed by path** (the three strands faces still run the stub — the live Strands turn runs on the AgentCore runtime, not the faces task; the faces image would need the `strands` extra + `STRANDS_BACKEND` to serve the real backend, WS5/D66). | AWS → Salesforce Data 360 |
| `src/briefs/` (the watcher) | `deploy/briefs/deploy_briefs.sh` | ECS service `a2alab-briefs` on the shared cluster, roles `a2alab-briefs-task` / `-exec`, secret `a2alab/runtime/briefs`. **Reuses the faces image**, no ALB, no target group — it serves nothing | AWS |
| `src/platforms/langgraph/` | `deploy/heroku/deploy_langgraph.sh` | Heroku container app in team `sfdc-ta` (`HEROKU_APP`/`HEROKU_TEAM`/`HEROKU_API_KEY` from `.env`): one **web dyno** running `python -m platforms.langgraph --protocol all`, which reuses the faces multiplexer to serve all three langgraph faces (`/langgraph-rest`, `/langgraph-mcp/mcp`, `/langgraph-a2a`) behind one `$PORT`. Image carries the `langgraph` + `aws` extras and pushes as a Docker **schema2** manifest (buildx `oci-mediatypes=false,push=true` — Heroku's registry rejects the OCI manifest Docker 29's containerd store emits). The lab's **first non-AWS-hosted platform** (D77). **LIVE 2026-08-17** (app `a2a-lab-langgraph`, `LANGGRAPH_BACKEND=langgraph`, one Basic dyno); the `langgraph-*-hosted` twins + hosted-mode remap are uncommented in `config/targets.yaml`. **Cross-cloud trace sink LIVE 2026-08-19 (WS4 item 9):** the dyno now runs `A2ALAB_TRACE_SINK=postgres` and writes its hops to the shared Aurora store **off-VPC via the rds-data Data API** (an HTTPS AWS call, no VPC peering) — authenticated by a static scoped AWS access-key config var held under dedicated `A2ALAB_HEROKU_AWS_*` names (so `source .env` never shadows the operator's SSO locally), acting as the `lab_writer` role via the writer-secret swap. Proven end to end by the forward delegation trace `verify-fwd-1787158072` (5 hops incl. the agentforce-api leg) landing in `lab.trace_events`. Flipping the sink was a config-only `--skip-build` re-release | Heroku |
| `mulesoft/agent-network/` | `ANYPOINT_ENV=Production anypoint-cli-v4 agent-network project build\|publish\|deploy --gateway agent-network-shared-gw` | Registers the six agent descriptors + a 1-hop AgentScript broker on the Omni Gateway (WS10 SP1). **Deployed to Production 2026-09-01** on `edge 1.13.5` — all six agent-connection API instances (`claudeConn`, `openaiConn`, `strandsConn`, `guideConn`, `agentforceConn`, `langgraphConn`) + the broker at ingress `/broker1/`. The Production gateway has been **STOPPED since 2026-10-20** (live `status: STOPPED`, checked 2026-11-04), so `/broker1/` and the six connection instances are not serving; WS10 is on hold (2026-11-04) and restarting the gateway is operator-held. The `edge 1.9.16` runtime the gateway shipped with lacked builds for the auto-applied Agent Fabric policies (`tracing` 1.1.1 + siblings), so the deploy 400'd until the gateway was edited in place to `edge 1.13.5` (plan/15). **Open:** the original broker's `TASK_STATE_FAILED` was its own unsupported `@executor.consult.output` reference (plan/15), not the egress; `broker1.agent` is rewritten as a fixed sequence with no LLM step, and its publish/deploy plus `scripts/mule_broker_smoke.py` re-run are operator-held — not yet proven end to end | MuleSoft CloudHub 2.0 (us-east-1) |
| `salesforce/` | Salesforce DX MCP deploy | Apex `A2ALabInvokeRemoteAgent`, Named/External Credentials, External Client Apps | Salesforce |
| `salesforce/.../classes/A2ALabCreateFollowUpCase.cls` + `aiAuthoringBundles/A2ALab_Research_Assistant_OpenAI/` + `permissionsets/A2ALab_Agent_Actions` | `sf project deploy start` for Apex/permissions, then `sf agent validate authoring-bundle`, `sf agent publish authoring-bundle -n A2ALab_Research_Assistant_OpenAI`, and `sf agent activate` | D104 terminal CRM action for the customer-memory recall story. The OpenAI agent recalls governed Data 360 context, but only an explicit current-turn request invokes Agentforce to create one exact-Account Case. Apex performs the write in user mode; a scoped generated-number reader survives queue reassignment. **v3 active 2026-11-02; draft live action, published unknown-Account, and delegated no-callback acceptance passed.** | Salesforce |
| `salesforce/.../aiAuthoringBundles/A2ALab_Supply_Orchestrator` | `sf agent validate\|publish\|activate` | Agent Script orchestrator bundle in the prod org (WS8 variant 3, D61). Fans out by **delegating** to the bridge's `fanout:` route; reuses `A2ALabInvokeRemoteAgent` — no new Apex, no new Named Credential | Salesforce |
| `src/bridge/app.py` `_fanout()` | (part of `deploy/bridge/deploy_bridge.sh`) | The bridge's `fanout:<scenario>` verb route — one Apex callout runs the three legs off-platform via `orchestration.dispatch()`. Ships with the bridge image; not a separate deploy (D61) | AWS |
| `salesforce/.../applications/A2A_Lab.app` + `tabs/A2A_Lab_Traffic.tab` + `flexipages/A2A_Lab_Traffic.flexipage` | `sf project deploy` | The in-org **A2A Lab** Lightning app: the Tableau Next dashboard over the live Zero-Copy federation plus the standard Agent Configuration navigation tab used by the memory experiments. The memory Details component opens it at `/lightning/app/c__A2A_Lab/n/standard-Agents`; the dashboard's owner-only link remains separate | Salesforce |
| `observability.pg.DDL` views `lab.trace_events_zc` + `lab.trace_rollup_zc` | `scripts/pg_migrate.py` (Aurora) then SSOT REST (`sf api request rest`) | Two **Zero-Copy DMOs** (`A2A_Lab_Trace_Event__dlm` hop grain, `A2A_Lab_Trace_Rollup__dlm` trace grain), Direct_Access — Data 360 federates Aurora live, nothing materialized (WS19/D71). The second grain exists because Tableau Semantics has no FIXED/LOD | Aurora → Salesforce Data 360 |
| `src/console/app.py` `/api/tableau/frontdoor` + `tableau_next.embed` in `/api/config` | (part of `deploy/console/deploy_console.sh`) | WS19/D111 owner-only **inline** Tableau Next embeds: one JWT-bearer/frontdoor browser session renders the Agent Interop Traffic dashboard and, when `TABLEAU_CONSUMPTION_DASHBOARD_API_NAME` is configured, the separate Digital Wallet Agent & Data 360 Consumption dashboard. Signs as the ECA run-as user → `/services/oauth2/token` → `/singleaccess` → short-lived frontdoor URL → SDK `authCredential`. Needs `SF_CLIENT_ID_TAB_EMBED` + `SF_TAB_EMBED_RUNAS_USER` in plain env + the RS256 key (`A2ALAB_TAB_EMBED_JWT_KEY`, from the local PEM) in the console secret. Ships in the console image; full rebuild (static baked by `COPY`) | AWS |
| `salesforce/.../externalClientApps/a2a_lab_tab_embed.eca` + `extlClntAppGlobalOauthSets` (carries the JWT public cert) + `extlClntAppOauth{Settings,Policies}` | `sf project deploy` (all four files) | The `web`-scoped ECA whose JWT-bearer-as-user token drives the frontdoor exchange (WS19). Run-as = `a2alab.tabembed`, a Salesforce Platform integration user holding Tableau Next Consumer, Data Cloud User (the dashboard queries run as the viewer) and `A2A_Lab_Access` (the deep-link tab), pre-authorized through the `A2ALab_Tab_Embed` gate (D90). **Fully headless** — the cert attaches via the `certificate` field on global-OAuth settings (Metadata API v60+); JWT-bearer needs no consumer secret | Salesforce |
| `scripts/setup_jwt_eca.py` preset `memory` → ECA `a2a_lab_memory` (rendered from `.env` into a scratch SFDX project, **never committed**) | `uv run python scripts/setup_jwt_eca.py create memory` (`--validate` = check-only; `verify memory` = both legs) | plan/18 Phase 0: the JWT-bearer ECA whose run-as token (`api` + `cdp_ingest_api` + `cdp_profile_api` + `cdp_query_api`, plus `refresh_token`, which JWT bearer demands even though it never refreshes) is exchanged at `/services/a360/token` for the Data 360 tenant token the Agentic Memory `/api/v1/agentic/*` APIs take. Run-as = the operator admin until D86 (2026-10-14) moved it to a dedicated API-only integration user (`setup_agentic_memory.py user`, Salesforce Integration license). The policy now pre-authorizes the `A2ALab_Memory_Integration` permission set, deployed from `salesforce/…/permissionsets/`, not the admin profile. Key at `.a2alab/memory_jwt_private.pem`. Gated by `identity_preflight.py`. Deployed 2026-10-12 | Salesforce |
| `scripts/integration_users.py` + `salesforce/.../permissionsets/A2ALab_{Agent_Caller,Briefs_Integration,Brief_Writer,Obs_Integration,Tab_Embed}` + `scripts/render_eca_metadata.py` (policies, **never committed**, D88) | `sf project deploy` the permission sets, `uv run python scripts/integration_users.py <user> --apply`, then `render_eca_metadata.py write` + deploy the six policies (`plan/04-runbooks.md` §11) | D90: the run-as users of the six client-credentials ECAs, one per job. `agent_caller` (claude/openai/shim, empty bundle), `briefs` (`a2a_lab_app`, the brief writer's measured object access), `obs` (Data Cloud User), and `tab_embed` (Platform license, Tableau Next Consumer). Each app's policy pre-authorizes its user's empty gate permission set, not the System Administrator profile | Salesforce |
| `scripts/integration_users.py af_a2a_agent` + `salesforce/.../oauthcustomscopes/a2a_api_pilot` + `permissionsets/A2ALab_AF_A2A_Inbound` + `render_eca_metadata.py` preset `af_a2a` (**never committed**, D88) + `scripts/publish_agent.py` | `sf project deploy start` the scope and gate, `integration_users.py af_a2a_agent --apply`, `render_eca_metadata.py write af_a2a` + deploy its four files, then `publish_agent.py A2ALab_Research_Assistant_Script --publish --activate` | D106/WS29: the caller app for the Agentforce **native inbound A2A pilot** (`api.salesforce.com/einstein/ai-agent/a2a/<bot_id>`, target `agentforce-a2a-native`). Client credentials, JWT-based tokens, OAuth custom scope `a2a_api_pilot` attached via `commaSeparatedCustomScopes`. Run-as is `A2ALab_Research_Assistant_Script`'s OWN Digital Agent User, moved off the agent user ten agents shared (the pilot runs every caller as that one user). The bundle names that user by placeholder, rendered at publish. Scope, gate, user and ECA deployed 2026-11-03; agent republished and first inbound run measured 2026-11-03 (plan/03-results.md); the consumer secret ships, through each deploy script's runtime secret, to the faces, the three AgentCore runtimes and the ADK Agent Engine env, so that their `ask_agentforce_a2a_native` tools can call the endpoint (D109, the console's `a2a-native` channel). A runtime has it only once it has been redeployed after D109 (WS29 item 17) | Salesforce |
| `scripts/setup_agentic_memory.py` + `config/agentic_memory_probe_{identity_resolution,customer_graph}.json` → agentic setups, profile foundation and Agent Configuration registrations | `setup --apply`; Data 360 DLO→DMO mapping; identity resolution and data graph from the two `config/agentic_memory_probe_*.json` bodies (first built with the community `sf data360` CLI, which was retired from this machine 2026-11-12; a rebuild must port those two steps to SSOT REST, see `build-notes/tooling-inventory.md`); `configure <alias> --apply`; guarded `delete <alias>… [--apply]` (dry-run default); `status` / `wait`; `extraction`; `probe` | Connect API `/ssot/agentic/*` (v66/v67) plus SSOT REST. The setup provisions filtered AgenticConnector DLO memberships, space-prefixed DMOs/indexes and generated `AgenticConversation`/`AgenticUser` graphs; the profile foundation adds Contact Point Email mapping, identity resolution and Unified Individual. `A2ALabMemoryProbe` uses READY `A2ALab_MemoryProbe_C360V2`, whose qualifier references match the custom DMO's mapped `*1__c` fields; it carries day-zero artifacts and is attached to the ACTIVE probe registration. **Registration deletion irreversibly removes its memories.** | Salesforce (Data 360) |
| `scripts/setup_pos_stream.py` + `config/agentic_memory_customer_pos_graph.json` + `src/interop/pos.py` | `uv run python scripts/setup_pos_stream.py build [--phase dmo\|ingest\|map\|rel\|graph] [--apply]` (dry-run default), then `setup_agentic_memory.py configure case-memory --apply` | WS32/D118: Ingestion API connector `A2ALab_POS` (object `pos_purchase`), its data stream to DMO `A2ALab_POS_Order__dlm`, the relationship to Individual, and the tracked real-time data graph (not yet buildable; `A2ALab_Test_C360Copy` is attached to `A2ALab_Memory_Case` meanwhile). Writers: the console's purchase route and `scripts/pos_context_probe.py`. No hosted component of its own | Salesforce (Data 360) |
| `salesforce/…/classes/A2ALabMemoryTurn*.cls` + `aiAuthoringBundles/A2ALab_Customer_Memory_Agentforce/` | deploy the Apex class/test with `RunSpecifiedTests`, then `scripts/publish_agent.py A2ALab_Customer_Memory_Agentforce --publish --activate` after explicit approval | D121/WS33 live third Agent Memory experiment. Agent Script native memory is off; its deterministic hook addresses the existing `A2ALab_Memory_Case` registration with External owner, generation, and correlation variables. BotDefinition id becomes `SF_MEMORY_AGENT_ID` | Salesforce |
| `salesforce/…/aiAuthoringBundles/A2ALab_Memory_Native_{Flag,Action}/` + `scripts/memory_arms.py` | publish/activate, then `setup_agentic_memory.py register native-{flag,action} --apply` | Completed D84/D92 experimental arms. Their Agent Configuration registrations and stored memories were deleted 2026-11-03; definitions remain for recreation | Salesforce |
| `salesforce/…/aiAuthoringBundles/A2ALab_Memory_Employee_{Flag,Action}/` + `permissionsets/A2ALab_Employee_Agent_User` + `scripts/memory_arms.py` | publish/activate, provision Employee caller, then `setup_agentic_memory.py register employee-{flag,action} --apply` | Completed D95/D96 Employee-agent arms. Their Agent Configuration registrations and stored memories were deleted 2026-11-03; bundles, caller setup and registration definitions remain for recreation | Salesforce |
| `salesforce/…/permissionsets/A2ALab_Consumption_Tagging_Installer` | `sf project deploy start -m PermissionSet:A2ALab_Consumption_Tagging_Installer -o a2alab-prod`, then `sf org assign permset --name GenieAdmin --name A2ALab_Consumption_Tagging_Installer --target-org a2alab-prod` | D108 direct installer prerequisites: standard Data Cloud Architect plus a least-privilege `AppFrameworkManageTemplate` grant | Salesforce |
| Digital Wallet Consumption Tagging app state | Org-managed UI configuration: six groups, 38 tags, 144 successful resource/tag assignments; verify in `/lightning/n/standard-ConsumptionTags` | D110 attribution baseline. Assign only active Agentforce action versions. Managed AgenticConnector streams, the customer graph, and its generated transforms are visible but currently fail Save with `Unknown error` | Salesforce |
| `salesforce/.../flexipages/A2A_Lab_Home.flexipage` | `sf project deploy` | The in-org **A2A Lab Home** App Builder page (default tab of the A2A Lab app): lab intro, the in-org supporting components (Agentforce agents; Zero-Copy observability → Tableau Next), and a link out to the console (WS19). Deploys headless | Salesforce |
| `salesforce/.../corsWhitelistOrigins/https_console_lab_agenticthings_com.corsWhitelistOrigin` | `sf project deploy` | CORS allowlist entry for the console origin so the Embedding SDK's browser calls to the org are permitted (WS19). Deploys headless | Salesforce |
| `salesforce/.../iframeWhiteListUrlSettings/IframeWhiteListUrlSettings.iframeWhiteListUrlSettings` | `sf project deploy` | Adds the console origin to the org's **Trusted Domains for Inline Frames** (Setup → Session Settings → Clickjack Protection; `context=LightningOut`), which drives Salesforce's **`frame-ancestors`** CSP so the Embedding SDK — rendering via Lightning Out in an **iframe** — is not browser-blocked (who may *frame the org*). NOT a field on `SecuritySettings`, but carried by the dedicated `IframeWhiteListUrlSettings` metadata type, so it ships **headless** (validated check-only 2026-08-13; D72 earlier wrongly called this UI-only). One of three allowlists for the embed; see D72 | Salesforce |
| `salesforce/.../cspTrustedSites/A2A_Lab_Console.cspTrustedSite` | `sf project deploy` | CSP Trusted Site (`context=LightningOut`) governing **`frame-src`/`connect-src`/`img-src`/`style-src`/`font-src`/`media-src`** on the framed Lightning Out content — what the dashboard *itself* may load (its own iframes, data calls, images, fonts). A DIFFERENT direction than the `frame-ancestors` row above; the embed needs both, exactly as the built-in Slack integration ships both (WS19, **D72**). Deploys headless | Salesforce |
| `.claude/settings.local.json` + `scripts/codex_otel.sh` | — | OTLP exporter config; **metrics** land in CloudWatch (read by `coding`) | laptop → AWS |
| `.cursor/hooks.json` + `scripts/cursor_otel.sh` | `cursor_otel.sh` (once, per credential rotation) | Cursor has no native exporter — hooks forward to the **cursorscope** ingestor, which exports **metrics** to the same CloudWatch endpoint (read by `coding` as `tool=cursor`, D64). Cumulative counters | laptop → AWS |
| `.kiro/hooks/` + `scripts/kiro_otel.sh` | `kiro_otel.sh` (once, per credential rotation) | Kiro has no native exporter — a stateless per-hook forwarder posts OTLP JSON **directly** to the CloudWatch managed metrics endpoint (no ingestor, unlike Cursor's cursorscope; read by `coding` as `tool=kiro`, WS5/D67). **Delta** Sums — sessions/tools/file-ops only, no cost/token (hooks don't expose them) | laptop → AWS |
| `scripts/setup_cw_logs_otlp.py` + `scripts/claude_otel.sh` | `setup_cw_logs_otlp.py --apply` (once) | `logs.amazonaws.com` service credential + CloudWatch **log group** `/a2alab/coding-agents/otlp` (bearer auth) + token in Secrets Manager `a2alab/telemetry/cw-logs-api-key`; the launch wrapper exports Claude Code's **log** events there (read by `coding-logs`, WS16) | laptop → AWS |
| `.env` (gitignored) | `scripts/env_sync.py push` | Secrets Manager secret `A2ALAB_ENV_SECRET` — every platform credential, the account ids, the project ids | AWS |
| `scripts/credential_analyst.py` | — (no deploy step) | **No dedicated hosted component** — one `messages.create` per run, started by a person: either the console's operator-only Analyze button (`POST /api/credentials/analyze` runs the script as a subprocess inside the hosted console's Fargate task — `scripts/` is in the image via `COPY scripts`, and `ANTHROPIC_API_KEY` is in the task secret) or the CLI on a laptop. Collection (`expiry_report.collect()`) is server-side in the 6-hourly harvest Lambda (WS14) | console Fargate (AWS — us-east-1) or laptop → Anthropic API |
| `scripts/setup_cost_sentinel.py`, `scripts/cost_sentinel.py` | `setup_cost_sentinel.py` | Managed Agent "A2ALab Cost Sentinel" + daily scheduled deployment (`0 7 * * *` America/New_York — shipped weekly-and-paused, moved to daily and resumed 2026-07-30, D44) + its own vault on the obs MCP server | Anthropic |

**What is still on the laptop, and whether that is a problem:**

| Still local | Problem? |
|---|---|
| The console (`:8200`) and the Lab Guide | **No longer local** — on ECS Fargate since 2026-07-28 (WS13 item 1); `console-lab` DNS cut over to the ALB the same day (L5.5). `cloudflared` stays for local development only. |
| The protocol faces (`:8001`–`:8003`, `:8011`–`:8013`, `:8021`/`:8023`, `:8031`–`:8033`, `:8041`–`:8043`, `:8051`–`:8053`) | No — the fourteen faces in `src/faces/__init__.py` have hosted twins on the Fargate service `a2alab-faces` (WS13 item 2), addressed by path under `A2ALAB_FACES_BASE`; the three LangGraph faces (`:8051`–`:8053`) have theirs on Heroku instead (`deploy/heroku/deploy_langgraph.sh`, `A2ALAB_LANGGRAPH_BASE`, WS4/D77). `A2ALAB_MODE=hosted` remaps to both (D55/D68). The `*-agentcore` runtimes are separate cells reached by IAM invoke, not the twins. The local copies are the dev loop. |
| `cloudflared` tunnel | Reduced to a dev convenience — the bridge left it on 2026-07-26 and the console on 2026-07-28 (both now ALB host-header routes, L5.5). Only the three direct protocol hostnames (`claude-rest-lab`, `claude-mcp-lab`, `claude-a2a-lab`) still reach the laptop through it. `deploy/tunnel/config.yml` still lists `bridge-lab` and `console-lab` ingress rules, but those DNS records point at the ALB, so the rules are dead; re-pointing the records at the tunnel would put the laptop back on the live path. Hosted use goes through `faces-lab`. |
| The brief watcher (`python -m briefs --watch`) | **No longer local** — on ECS Fargate as service `a2alab-briefs` since 2026-07-28 (D52 / WS13 item 3), running 1/1, reusing the faces image. The copy in `run_local.sh` is the dev loop, not a live-path dependency. |

### How this got here: local first, then hosted, one component at a time

That table is a progress bar, and it is worth reading as one. Every component
above started as a process on a laptop reached through a tunnel, and each moved
out only once there was a reason and a measurement:

| When | What moved | What forced it |
|---|---|---|
| Start | everything local, tunnel-fronted | fastest way to get a real cross-platform call working at all |
| D26 | Claude + OpenAI agents → AgentCore | a self-hosted agent that only exists on a laptop cannot be demonstrated as a *runtime* |
| D28 | Agentforce shim → Lambda | two platform-native A2A callers must reach a public endpoint; pointing them at a tunnel makes the experiment about the tunnel |
| D23 | observability store → Aurora, harvest → Lambda | a 6-hourly pull cannot depend on a laptop being awake |
| D41 | fan-out legs → remote MCP server | host-side tools need a laptop attached for the whole run |
| WS7 item 7 | **the bridge → Fargate + ALB** | it was the last thing on Path A's live call path; the ALB was needed because the 45s budget would not fit a gateway |
| D52 (2026-07-28) | **the brief watcher → Fargate service `a2alab-briefs`** | the last laptop dependency on a live path; a poll loop, so a service not a Lambda. The estate is now fully hosted. |

The order was not planned up front. Each move was triggered by a specific thing
the local version could not do, which is why the hosting shapes differ — they
were chosen against different constraints, years of architecture-review advice
about "consistency" notwithstanding. Keeping the sequence visible is the point:
it shows a lab that earned its way to hosted rather than starting there.

---

## Checking reality

The diagrams above describe intent as committed to the repo. These commands
print what the accounts actually hold right now:

```sh
# AWS — the four shapes
aws ecs describe-services --cluster a2alab --services a2alab-bridge \
  --query 'services[0].{status:status,running:runningCount,task:taskDefinition}'
aws elbv2 describe-load-balancers --names a2alab-bridge \
  --query 'LoadBalancers[0].DNSName'
aws lambda list-functions --query "Functions[?starts_with(FunctionName,'a2alab')].FunctionName"
aws bedrock-agentcore-control list-agent-runtimes --query 'agentRuntimes[].agentRuntimeName'
aws secretsmanager list-secrets --query "SecretList[?starts_with(Name,'a2alab')].Name"

# The one that matters for Path A's budget — must print 120
aws elbv2 describe-load-balancer-attributes --load-balancer-arn "$(aws elbv2 \
  describe-load-balancers --names a2alab-bridge --query 'LoadBalancers[0].LoadBalancerArn' \
  --output text)" --query "Attributes[?Key=='idle_timeout.timeout_seconds'].Value"

# GCP / Azure
gcloud ai reasoning-engines list --region us-central1
az account show

# The lab's own answer: every caller identity proving it can still do its job
uv run python scripts/identity_preflight.py
```

`scripts/identity_preflight.py` is the closest thing to a live map: it makes
every caller identity mint its own token and run its own call, and fails if any
cannot.

---

## Why not, in one place

The choices above that look inconsistent until you know what drove them:

| "Why didn't you…" | Because |
|---|---|
| …put the bridge on API Gateway like everything else? | 30s hard ceiling vs a 45s measured budget. The ALB's idle timeout is settable; the gateway's is not. |
| …put the shim on Fargate too, for consistency? | Its work measures 10–19s. Consistency is not a reason to pay for a load balancer. |
| …run all the agents in one cloud? | Then the lab tests our containers, not the platforms. Each agent lives in its vendor's native home on purpose. |
| …give the AgentCore runtimes a public URL? | They have an IAM data plane instead. There is no URL to leak, and callers are authorized by role. |
| …use one Salesforce connected app? | Salesforce attributes client-credentials calls to the app, so one app makes every caller look like one user in the audit trail. |
| …store platform keys in the task definitions? | D39. Task definitions carry a secret ARN; the values are fetched at start from Secrets Manager. |
| …automate the TLS/DNS cutover? | It is a Salesforce-visible hostname. Verified on the ALB's own hostname first, then one DNS change against a known-good target. |
| …give the console a CDN front door so it works behind the corporate proxy? | Tried and reverted 2026-07-27. It worked — but it solved the wrong problem. The corporate Zscaler was blocking the whole domain by URL category (*Miscellaneous or Unknown*, which showed up as DNS timeouts: even a hostname that never existed hung 30s), so no front door could fix the *domain*. What actually hurt was the laptop being on the runtime path, which is WS13. The domain block was fixed at its cause on 2026-10-14 by recategorizing the domain (plan/19-zscaler-domain-unblock.md), and every `*.agenticthings.com` host now loads with the proxy on. |
| …keep sqlite as the console's observability store? | D49. It was, and that was the bug: the hosted harvest wrote Aurora, the local harvest wrote `traces/lab.db`, and the console read only the file — so the dashboard showed the laptop's copy while the authoritative one drifted. Postgres is the source of truth now, chosen in one place, with sqlite kept only for offline work on a snapshot. |
| …size the MuleSoft Omni Gateway down once it was unblocked? | It can't be: the shared-space managed gateway `agent-network-shared-gw` only comes in `small`/`large` (no `medium`), and the entitlement that unblocked provisioning admits `large` only — a fixed buy-side sizing cost for a single-lab-sized workload, and exactly the number the WS10 build-vs-buy comparison is scoped to quantify rather than absorb quietly. |
| …make the brief watcher an EventBridge Lambda? | That is what WS13 item 3 assumed, and it was the wrong shape. Its work is a poll LOOP, and a Lambda would need a third zip carrying the Anthropic SDK, httpx and the Salesforce client — another bundle to build and keep in step (D46's whole subject). The faces image already contains the code and every dependency, so the watcher is that image with a different command, at ~$4/month. |
| …run each protocol face as its own service? | D51. Fourteen Fargate tasks (~$125/month) to run fourteen `uvicorn`s, when every face is an ASGI app that `build_app()` already returns without a server. One process serves all fourteen, addressed by PATH rather than by fourteen hostnames — fourteen DNS records somebody creates by hand, against one, for no behavioural difference. It also sidesteps ECS's limit of five target groups per service. |
| …give the console its own load balancer? | A second ALB is ~$16/month for nothing. The bridge's already terminates TLS on :443 with the `*.agenticthings.com` origin cert, so an extra face costs a target group, a **host-header rule** and a task. The bridge stays the listener's default action and carries no rule, so a wrong host pattern can only make the console unreachable — it cannot break Path A. |
| …trust that a deploy which passes its own runbook is verified? | D48. The console's first hosted run passed every check — image, secret, rule, stable service, `/healthz` 200 — while serving every `/api` surface unauthenticated, because its runtime secret was created, shipped and never loaded, and the auth middleware treats a missing token as *auth is off*. A valid-token check proves nothing when all tokens are accepted; the negative test is the one that finds it. |
| …make the credential analyst a Managed Agent like the other two? | It was one, and it was demoted (D44). Its work is one round trip over a report a person just collected — no tools, no schedule, no state. The agent object, setup step and state file were surface with nothing behind them. |
| …keep the Aurora 5432 ingress closed, since everything uses the Data API? | Closed to AWS compute is the design (WS19/D69). At D23 provisioning the SG also allowlisted the operator's lab host for a direct `psycopg` path. That `/32` was revoked on 2026-10-29 once nothing used it (L5). The Salesforce Data 360 Zero Copy connector is the one reader that *cannot* use the Data API — it logs in with username/password over 5432 — so M10 opens one scoped path for the connector: TLS-only, the Data Cloud tenant's 12 pinned eu-central-1 `/32`s, as `lab_reader` with a 15s timeout and a 15-connection cap. No lab code opens a 5432 socket; the exception exists solely for the connector, and `pg.py`'s posture note was rewritten in the same change so the code no longer claims a closed door it no longer has. |
| …host the LangGraph agent on AWS with the others, or on LangGraph Platform as WS4 first scoped? | D77. The operator chose Heroku, so it is the lab's first non-AWS host — the point of WS4 is the open-source *framework*, not another AWS container. Heroku gives a web dyno exactly one HTTP port, so rather than three apps we serve all three protocols behind one port with the faces multiplexer (`--protocol all`). Its traces land in the shared Aurora store because the rds-data **Data API is an HTTPS AWS call reachable off-VPC** — a scoped access-key config var, no VPC peering (provisioned 2026-08-19, so the dyno now traces to `postgres`; see WS4 item 9). And LangGraph Platform's native A2A/MCP is the one thing we give up by self-serving, but LangSmith observability is host-agnostic, so WS4's queryable-SaaS column survives the move. |

## Presenter notes

Prep and delivery notes for the lab owner. The console renders this section
**only** for a signed-in reviewer (`config/users.yaml`, `reviewer: true`) — it
is not part of the document a reader or colleague sees.

**Before presenting this page**

- The map is written from the deploy scripts, not from live state. Run the
  "Checking reality" commands first if it has been a while — the one that
  matters most is the ALB idle timeout, because a silent reset to 30s takes
  Path A's 45s budget with it and the diagrams would still claim 120s.
- `uv run python scripts/identity_preflight.py` is the fastest single proof the
  estate is healthy: every caller identity mints its own token and makes its own
  call. If it passes, L4 is true as drawn.
- Warm the shim before any live Path B demo. Foundry's A2A tool does not retry,
  so a cold twin session behind the 29s gateway ceiling fails the tool call
  outright — and it fails as a *fabricated* answer, not an error.
- AWS SSO expires. Run `aws sso login` (the profile comes from `AWS_PROFILE` in
  `.env`) with Zscaler ON. Since the 2026-10-14 recategorization
  (plan/19-zscaler-domain-unblock.md), `*.agenticthings.com` is reachable with the
  Zscaler client connected, so the local console needs no VPN toggle.

**Questions this deck reliably gets, and the answer that lands**

- *"Why is one component on Fargate when everything else is Lambda?"* — Do not
  answer with preference. Answer with the number: the bridge's budget is 45s,
  an HTTP API's ceiling is 30s and is not adjustable, an ALB's is an attribute.
  Then the general rule: host to the measured ceiling, not the observed average.
- *"Isn't four clouds over-engineered?"* — The subject of the lab is
  cross-platform interop. Running every agent as our own container in one cloud
  would test our containers, not the platforms. Say that before the diagram
  invites the question.
- *"How do you keep this document true?"* — `CLAUDE.md` requires updating it in
  the same change as any deploy, and the honesty sweeps audit the claims. Be
  honest that the convention alone was not sufficient: the 2026-07-27 sweep
  found five stale claims across the record.
- *"What is still on a laptop?"* — Nothing on a live path, and say so plainly.
  The brief watcher was the last laptop dependency; since 2026-07-28 (D52, WS13
  item 3) it runs as the ECS Fargate service `a2alab-briefs` (the faces image
  with a different command, no inbound path). The copy in `scripts/run_local.sh`
  is the dev loop only. Pretending the estate was always hosted would cost
  credibility, so tell the move as a decision: a poll loop became a service, not
  a Lambda.

**Where the story is strongest**

L1 is the slide that earns the most respect from infrastructure people: two
components, same account, same team, opposite hosting decisions, each driven by
what its work costs in seconds. L4's lopsided federation box is the second —
"keyless federation" costing five objects in one direction and one in the other
is concrete in a way architecture diagrams usually are not.

## WS35 OpenAI Agents API pair (deployed 2026-12-01)

- The saved `gpt-6-astra` agent and its managed sessions run in the OpenAI
  project. The lab bridge and console run the native `openai-agents-api` client
  in ECS Fargate, with the dedicated runtime key in each service's Secrets
  Manager secret and the saved agent ID/config hash in environment configuration.
- The dedicated `A2ALab_Research_Assistant_OpenAI_API` Agentforce twin is
  published and active in the org selected by `SF_TARGET_ORG`. Its Apex actions
  read Accounts and create/update Cases only on explicit requests. A created
  Case is shared back to the requesting agent user when assignment automation
  moves it to a queue; updates still use user-mode query and DML.
- Forward calls go from the console directly to the saved OpenAI agent; its
  `ask_agentforce` required action runs in the lab host and calls the twin.
  Reverse calls go from the twin's Apex action through the existing bridge to
  the saved agent. The 44.6-second live reverse turn included a 31.8-second
  external action, within the Apex action budget.
- The observability harvest and MCP Lambdas carry the new source and query
  code. The separate read-only `OPENAI_AGENTS_API_HARVEST_KEY` is in the
  harvest secret (`OPENAI_AGENTS_API_HARVEST_KEY_NAME` in `.env` is an
  operator label naming which project key that is; no code reads it); a targeted hosted run collected 10 sessions, 140 events,
  and 44 spans with complete history, usage, and trace coverage. The
  Credentials Expiry Analysis reports both OpenAI project keys as no-expiry.

## Related


- `plan/01-architecture.md` — the code's shape: the two seams, protocol mapping
- `plan/00-decisions.md` — D20 tunnel, D21 AWS account, D23 hosted obs, D26
  AgentCore, D28 hosted shim, D39 one human login, D40 federation, D41 fan-out
- `plan/03-results.md` — the measured numbers every budget here is built on
- `plan/07-workstreams.md` — WS7 (what is left to host), WS11 (the next change)
- `plan/04-runbooks.md` — how to deploy and recover each piece
- `plan/15-aws-account-deploy-migration.md` — what redeploying this AWS column into
  another account takes, a like-for-like cost model, and cheaper hosting shapes

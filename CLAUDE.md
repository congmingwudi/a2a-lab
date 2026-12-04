# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A2A Interop Lab: cross-platform agent-to-agent experiments across Salesforce Agentforce, Claude (Managed Agents + AgentCore sdk), OpenAI (AgentCore), Google ADK (Vertex AI Agent Engine), and Microsoft Foundry, with each direction runnable over REST, MCP, and the A2A protocol — same scenario, protocols compared side by side with raw wire payloads recorded. `plan/` is the source of truth: decision log (ADRs) in `plan/00-decisions.md`, architecture and protocol mapping rules in `plan/01-architecture.md`, the honest protocol matrix in `plan/02-matrix.md`, runbooks in `plan/04-runbooks.md`, the observability plan (M11: cross-platform agent execution logs pulled into the console) in `plan/05-observability.md`, the Codex build brief for the OpenAI agents-sdk backend in `plan/06-openai-codex-handoff.md` (D24 — that one file is the contract; the `agents-sdk` backend and its tests are Codex's to write, everything else OpenAI-related is ours), the multi-platform buildout roadmap in `plan/07-workstreams.md` (WS1–WS12 — the platform pairs, then fan-out orchestration (WS8), build telemetry (WS9), hosted completion (WS7), Agent Fabric (WS10), A2A fire-then-poll (WS11) and the cost sentinel (WS12); the console/exhibit backlog lives at the end of the same file), the operator runbooks in `plan/10-operations.md` (rotating passwords and the JWT keypair, code-vs-config deploys, moving the brief watcher, and what to check when the console looks broken), the delivery record in `plan/11-delivery.md` (how the Jira board is generated from the workstreams, and what the importer refuses to invent — D58), the joint Claude Code + Codex workflow in `plan/16-joint-agent-workflow.md` (propose → critique → settle → implement → cross-review, model allocation by station, artifacts per agent — D79; first applied to WS25, scoped in D80), the Jev System-One experiments in `plan/17-jev-system-one.md` (TypeSafe's calibrated decision model as a confidence gate in front of the supplier-disruption fan-out, and a calibration study over the lab's own wire data — D82/WS26), the Data 360 Agentic Memory and Context plan in `plan/18-agentic-memory-context.md` (one shared memory across every lab platform — Agentforce via Apex actions first, then SDK adapters / a generic REST seam for the rest; the memory ECA, the `default` agentic setup and `A2ALab_Memory_Concierge` are registered via `scripts/setup_jwt_eca.py` + `scripts/setup_agentic_memory.py`; the concierge v1 ran a `before_reasoning` memory hook through the bridge's `POST /memory/turn` (D83) — its registration was retired 2026-11-03, so that route is historical until re-registered; the live memory work is the faces' memory seam and the customer-memory experiments (D91/D104/D107)), the Zscaler unblock plan in `plan/19-zscaler-domain-unblock.md` (why `*.agenticthings.com` was unreachable from the corporate laptop — a "Miscellaneous or Unknown" category block, not a threat listing — and the recategorization that fixed it 2026-10-14), and the published field insights in `plan/08-insights.md` — generated, don't edit: the sources are `config/insights.yaml` and `config/diagrams.yaml` (mermaid diagrams attached to insight ids — a chip on each insight tile in the console opens the diagram, and the export embeds it as a ```mermaid fence; regenerate with `uv run python scripts/export_insights.py`).

The evidence-only guided-console contract is `plan/20-console-presentation-mode.md` (D116/WS31):
presentation scenes hand off to the authoritative Run/Details experiments and never invent live evidence.

**D121 correction (2026-11-13):** the historical `/memory/turn` sentence above now applies only
to the retired concierge registration. WS33 makes that bridge verb live for
`A2ALab_Customer_Memory_Agentforce`, fixed to the shared `A2ALab_Memory_Case` registration, the
same allow-listed customer owner, and the same D107 generation as the Claude/OpenAI experiments.

**D127 project-view correction (2026-12-02):** Jira is retired as the active
workstream management tool after the lab site's inactivity deactivation. This A2A
Lab Project reads `plan/07-workstreams.md` plus dated status in
`config/workstream_status.yaml`, shows workstreams without story rows, and hosts
finished What's Next plans. Add a status-register row for each new workstream;
review status evidence in the Claude `architecture-sweep` workflow. Publish
status changes with a full console image rebuild. Jira sync is archival.

## Commands

```sh
uv sync --all-extras                 # install (Python 3.11+, uv-managed). Plain `uv sync`
                                     # PRUNES extras: the adk tests then skip and the
                                     # foundry/adk harvests fail on missing client libs.
uv run pytest                        # unit + loopback e2e; live tests deselected by default
uv run pytest tests/unit/test_bridge.py            # one file
uv run pytest tests/unit/test_bridge.py -k name    # one test
uv run pytest -m live                # tests needing real credentials (marker: live)
uv run ruff check . && uv run ruff format .        # lint / format (line-length 100)

scripts/run_console.sh               # the console ALONE against the hosted lab — the
                                     # default dev loop since WS13. A2ALAB_MODE=hosted makes
                                     # it resolve every target to its hosted twin, so nothing
                                     # else needs to run here. Publishing is separate and
                                     # deliberate: deploy/console/deploy_console.sh
scripts/run_local.sh                 # full local stack (17 faces, bridge, console = 19
                                     # processes). Needed only when changing an ADAPTER rather
                                     # than the console; almost all have a hosted twin now —
                                     # LangGraph's 3 faces went live on Heroku 2026-08-17 (D77),
                                     # so recheck config/targets.yaml `hosted:` for the exact
                                     # hosted/local ratio before quoting one
uv run python scripts/matrix.py      # run every runnable protocol cell → appends plan/03-results.md
uv run python scripts/sf_smoke.py    # Agentforce go/no-go (needs SF_* in .env)
uv run python scripts/identity_preflight.py  # prove every caller identity can still do its job (D37/F6)
uv run python scripts/obs_harvest.py # pull platform execution logs → traces/lab.db (M11)
uv run python scripts/obs_harvest.py coding coding-logs  # the coding-agent telemetry: `coding`
                                     # is the OTLP metrics (cost/tokens, WS9), `coding-logs` the
                                     # behavioural log signal (edit-acceptance, tool mix, latency,
                                     # WS16/D59). Same pull as the Harvest button in the console's
                                     # Coding Agents Telemetry section (DevOps category → Cost /
                                     # Behaviour tabs). BOTH are pulled by the unqualified sweep
                                     # (default_sweep = all sources minus INFRA, so ten: eight
                                     # platform sources — OpenAI SDK + Agents API count as
                                     # two — + coding + coding-logs), but are popped from
                                     # /api/obs/summary so they are never a COVERAGE COLUMN — the
                                     # guarantee is display-layer, they are the tools that built
                                     # the lab, not agent platforms.
uv run python scripts/obs_harvest.py infra  # Track B (Moirai exploration): cross-cloud
                                     # INFRASTRUCTURE metrics → lab.infra_metrics. Three sources
                                     # (infra-aws/gcp/azure) read config/infra_metrics.yaml and
                                     # pull CloudWatch / GCP Cloud Monitoring / Azure Monitor
                                     # RUNTIME metrics (Fargate/Aurora/Lambda, Vertex, Foundry) as
                                     # a dense regular grid — the SRE sibling of the M11 agent-log
                                     # harvest. Opt-in and — UNLIKE coding, which the default
                                     # sweep DOES pull — genuinely excluded from it: the three
                                     # INFRA sources are the only sources default_sweep holds out
                                     # (infrastructure is not a platform column).
scripts/claude_otel.sh               # launch Claude Code with the behavioural LOGS exporter on
                                     # (WS16): opt-in wrapper, content flags OFF, own logs
                                     # credential; a plain `claude` exports metrics only.
                                     # setup_cw_logs_otlp.py --apply provisions the credential +
                                     # log group once.
uv run python scripts/trace_import.py # rebuild lab.db trace tables from the JSONL archive
uv run python scripts/setup_managed_agent.py       # once: provisions the Managed Agents agent
uv run python scripts/obs_analysis.py run          # fire the hosted obs analyst (D23)
uv run python scripts/cost_sentinel.py run         # fire the weekly cost sentinel (WS12/D44);
                                     # setup_cost_sentinel.py provisions it, created PAUSED
uv run python scripts/pg_backfill.py               # copy local lab.db ROWS → hosted Aurora
uv run python scripts/pg_migrate.py                # apply observability.pg DDL as the table
                                     # OWNER (needs A2ALAB_PG_MASTER_SECRET_ARN). The only
                                     # path that can ALTER: lab_writer cannot, and pg_backfill
                                     # used to swallow that as "assuming provisioned" (D46).
deploy/obs/build_zips.sh                           # rebuild the obs Lambda bundles (D23);
                                     # SHIP them with deploy/obs/deploy_harvest.sh [--code]
                                     # and deploy/obs/expose_mcp.sh [--code] — building is
                                     # not deploying, which is how the MCP function ran
                                     # hand-pushed code for three days (D46)
deploy/agentcore/deploy.sh <claude|openai>         # build/push/create-or-update an AgentCore runtime (D26)
deploy/adk/deploy_adk.py                           # deploy/update the ADK agent on Vertex AI Agent Engine (WS2)
uv run python deploy/foundry/provision_foundry.py  # provision/update the Foundry agent + connection + inbound A2A (WS3)
deploy/shim/build_zip.sh && deploy/shim/deploy_shim.sh  # hosted Agentforce A2A shim on Lambda (D28)
uv run python deploy/fanout/provision_gcp_federation.py # once: AWS->GCP workload identity (D41)
deploy/fanout/build_zip.sh && deploy/fanout/deploy_fanout.sh  # the remote MCP fan-out server (D41)
uv run python scripts/run_fanout.py --orchestrator cma-mcp    # model-scheduled fan-out (D41)
uv run python scripts/jev_gate_eval.py [--compare haiku]   # WS26/D82 Experiment B: score the
                                     # Jev unit gate alone over config/jev_situations.yaml
                                     # (author-labelled); run_fanout.py --gate jev runs it live
uv run python scripts/jev_calibration.py extract|run      # WS26/D82 Experiment C: is Jev
                                     # calibrated on lab.db's wire data? Writes only under
                                     # traces/jev/ (gitignored — quotes CRM text); --record
                                     # appends aggregates to plan/03
uv run python scripts/export_insights.py           # config/insights.yaml + diagrams.yaml → plan/08-insights.md
uv run python scripts/arch_drawio.py status|check|build [L..]|stamp L..  # D113: the draw.io
                                     # twins of plan/09's levels (docs/architecture/*.drawio →
                                     # src/console/static/arch/*.svg). stamp = "matches the CURRENT
                                     # mermaid"; a stale level opens on Mermaid in the console.
                                     # D114: the same verbs cover every other console figure
                                     # (index.html *_DIAGRAM constants + config/diagrams.yaml →
                                     # docs/diagrams/<id>.drawio → static/diagrams/<id>.svg);
                                     # the browser detects a stale figure by hash.
                                     # Needs draw.io Desktop's CLI.
PYTHONPATH=src uv run python -m console.estate3d /tmp/a2a-estate-3d.html  # D129/WS39: build the
                                     # 3D estate world offline (the console serves the same page at
                                     # /views/estate-3d); shoot.js in that dir renders every view +
                                     # tour step headless — see src/console/static/estate3d/README.md
python3 scripts/handoff.py status <batch> --agent claude  # the baton between coding agents (D79):
                                     # whose move, which station, which files. Verbs propose /
                                     # review / built / respond; settle + deployed are the
                                     # operator's. State: build-notes/handoffs/<batch>.json.
                                     # Same skill for every agent: skills/handoff (symlinked
                                     # into .claude/skills and .agents/skills).
uv run python scripts/jira_sync.py [--apply]       # HISTORICAL WS15/D58 board mirror;
                                     # inactive since D127. Not a delivery step.
```

`A2ALAB_MODE=hosted` in .env remaps `claude-rest`/`openai-rest` (and the other localhost faces) to their hosted Fargate-faces twins wherever clients are resolved (bridge, tools, console runs; matrix.py is exempt) — the local↔hosted dev switch (D26). The remap reaches the *faces*, not AgentCore (D55/D68); the `*-agentcore` cells are reached directly by IAM invoke and are exempt from the remap. Restart the stack after flipping.

Code under `src/` is imported without a package prefix (`from interop import ...`); tests add `src/` to `sys.path` via conftest, and scripts run with `PYTHONPATH=src` (run_local.sh does this). Config comes from `.env` (see `.env.example`).

## Architecture — the two seams

Everything hangs off two abstractions sharing the canonical `AgentRequest`/`AgentResponse` models (`src/interop/models.py`):

- **Inbound** — `interop.adapter.AgentAdapter`: an agent we host implements `handle(AgentRequest) -> AgentResponse` once; `serve(adapter, protocol, port)` mounts it behind REST (`:8001`), MCP (`:8002`), or A2A (`:8003`) via `src/interop/servers/`.
- **Outbound** — `interop.clients.base.RemoteAgentClient`: `ask(AgentRequest) -> AgentResponse`, one client per protocol (`rest.py`, `mcp.py`, `a2a.py`) plus the platform-native `AgentforceClient`. Clients are resolved by target name through `interop.registry.Registry`, driven by `config/targets.yaml` (each target has an honest `status`: native / via-bridge / via-shim / blocked-beta — keep it honest, it feeds plan/02-matrix.md).

Because both seams share the same models, the loopback e2e suite (`tests/e2e/test_loopback.py`) proves all three client×server pairings against a deterministic EchoAdapter with no external platforms.

A platform = one directory under `src/platforms/<name>/` contributing an `AgentAdapter` and/or a `RemoteAgentClient`, plus entries in `config/targets.yaml`. Nothing in `interop/` or other platforms changes when adding one.

### Key components

- `src/platforms/claude/` — one adapter (`core.py`), two backends selected by `CLAUDE_BACKEND`: `managed_backend.py` (Anthropic Managed Agents beta, the default) and `sdk_backend.py` (self-hosted claude-agent-sdk, the fallback and the AgentCore containerization path). Nothing outside the adapter knows which backend runs. Path B (`ask_agentforce`) is a host-side custom tool under managed, an in-process SDK MCP tool under sdk — Salesforce credentials never enter the managed sandbox.
- `src/platforms/agentforce/` — GA Agent API client (`client.py`) plus MCP (`:8021`) / A2A (`:8023`) shims proxying to the Agent API (Agentforce has no GA MCP/A2A inbound). The AWS-hosted shim (D28, Lambda) additionally captures raw inbound A2A envelopes (wiretap) and translates the 0.3 dialect (`interop/servers/a2a_compat.py` — Foundry speaks 0.3, Agent Engine requires 1.0).
- `src/platforms/foundry/` — Microsoft Foundry prompt agent (gpt-5-mini): platform-side Agentforce consult via Foundry's A2A tool → hosted shim; incoming A2A enabled (second platform-native A2A endpoint, Entra-only). `core.py` instructions are pushed by the provision script.
- `src/bridge/` (`:8100`) — Path A: Agentforce's outbound is REST-only, so its Apex callout hits the bridge, which fans out to any target/protocol per `config/targets.yaml` — switching protocol needs no Salesforce redeploy.
- `src/console/` (`:8200`) — lab console: groups trace events by trace_id, protocol badges, raw request/response, SSE live tail.

### Delegation guard (D27)

Every delegation seam (the three `ask_agentforce` tool paths and the bridge) stamps outbound requests with the standard rider + `metadata["delegation"]` from `src/interop/delegation.py`, and refuses onward delegation at depth ≥ `A2ALAB_MAX_DELEGATION_DEPTH` (default 1) — this is what stops circular agent-to-agent chains. New delegation paths (new platforms' tools, new outbound seams) must go through `delegation.delegate()` / `delegation.allowed()`.

### Trace layer (core requirement)

Every hop appends a `TraceEvent` with the **raw wire bytes** to `traces/YYYY-MM-DD.jsonl` (`src/interop/trace.py`). REST captures at handler level; MCP/A2A use the WireTap ASGI middleware (`src/interop/servers/wiretap.py`) because the JSON-RPC envelopes live inside the frameworks. Trace correlation rides `X-Trace-Id` (REST), a tool argument (MCP), and `metadata.trace_id` (A2A). New code paths must record trace events; tests get an isolated trace dir via the autouse fixture in `tests/conftest.py`.

## Salesforce side

Org metadata (Apex invocable `A2ALabInvokeRemoteAgent` + test, named/external credentials) lives in `salesforce/`, strictly namespaced `A2ALab*` — it deploys to the user's **production org**, so Apex deploys require test runs with ≥75% coverage. Deploys go through the Salesforce DX MCP server registered in `.mcp.json` (use those MCP tools for org auth, metadata deploys, Apex tests); the raw `sf` CLI is the documented fallback in plan/04-runbooks.md.

## Conventions

- **Headless first — "it must be the UI" is a conclusion you EARN, never assume.** Before configuring or performing any action by hand, prove there is no headless path: (1) check our OWN past work — `grep` the repo for scripts, deploy commands, `plan/*.md` runbooks, ADRs and build-notes that already did this or something adjacent (the recipe is usually written down — the F6 ECA runbook in `plan/04-runbooks.md` §"To add another" builds an External Client App from four metadata files with `sf project deploy`, which is exactly the "connected apps can only be made in Setup" task that twice got wrongly called UI-only); (2) then the Salesforce surfaces — the DX MCP server in `.mcp.json` (deploy/retrieve/query/apex), the raw `sf` CLI (Metadata API deploy/retrieve, `sf api request`, Tooling API), the SSOT/Data 360 REST APIs, and the org's hosted MCP servers; (3) then the other clouds' CLIs/APIs and our deploy scripts. **"No Metadata type for X" ≠ "no API for X"** — check the REST/Tooling/SSOT surface before concluding, and **validate check-only** (`sf project deploy validate`) to test a headless attempt cheaply. A failed headless attempt is usually a wrong file or a missing field, not a platform limit — investigate the error, don't fall back to the UI. Resort to a manual UI step only when every headless avenue is exhausted, and when you do, say *which* avenues you ruled out and why. The genuinely-irreducible UI steps are few and specific (e.g. an OAuth **consumer secret** is retrievable only through Setup → App Manager → Manage Consumer Details — the key, scopes, flows and run-as user are all headless); treat any broader "UI-only" claim as unproven until you've walked the list above. See the auto-memory `check-headless-build-paths-first`.
- Decisions get an ADR entry appended to `plan/00-decisions.md`; measured results go to `plan/03-results.md` (matrix.py appends there), findings to the ledger in `plan/02-matrix.md`.
- **No environment identifier is hardcoded anywhere in this repo — they all live in `.env`.** That means AWS account ids, GCP project ids, Azure subscription/resource names, Salesforce org ids, and the SSO profile name. Not as a literal, not as a `${VAR:-default}` fallback (a fallback is a hardcode that only shows up on someone else's machine), not in a comment, and not in deployable Salesforce metadata — `A2ALab_GCP.externalCredential-meta.xml` is gitignored for exactly this reason. Use `${VAR:?set VAR in .env}` in shell and `os.environ[...]`/`--flag` defaults in Python, so a missing value fails loudly at the top instead of silently targeting the wrong cloud. `tests/unit/test_no_account_identifiers.py` enforces the AWS half. Values are synced with `uv run python scripts/env_sync.py pull|push|diff` (AWS Secrets Manager, D39). The secret-bearing files that Secrets Manager does *not* cover — `.a2alab/lab_jwt_private.pem`, the Cloudflare origin key, `f6-eca-wiring.md`, and the two `*_mcp.json` files that carry bearer tokens despite their names — are age-encrypted into a private chezmoi dotfiles repo (D45). **A new secret-shaped file under `.a2alab/` is not picked up automatically**: the daily sync only re-adds files already tracked, so it needs a one-time `chezmoi add --encrypt` (drop the path in this machine's `~/projects/chezmoi-dotfiles-setup/chezmoi-tracking/<hostname -s>/to-track.md`, or run the `chezmoi-track` skill).
- **Nothing in this repo names a cloud ACCOUNT.** Docs, code, comments and the console say `AWS — us-east-1`; never an account id, never the SSO profile name, never company-vs-personal labels on GCP/Azure. The region is what a reader needs for latency and residency; the account identifies whose cloud it is and who is paying. Concretely: write `aws sso login` (no `--profile`), take the profile from `AWS_PROFILE` in `.env`, and build ARNs from `$AWS_ACCOUNT` — which `deploy/aws_preflight.sh` sets from `aws sts get-caller-identity` and checks against `A2ALAB_AWS_ACCOUNT_ID`. **Every AWS deploy script sources that preflight**, so a wrong-account deploy fails before it creates anything; a new deploy script must source it too. The account mapping lives in the gitignored `.a2alab/accounts.md`.
- **`tmp-docs/` is never surfaced anywhere.** It is gitignored scratch space for the author's preliminary thinking before it becomes a workstream — so it must stay out of the `/api/docs` whitelist, out of the Lab Guide corpus (`src/platforms/guide/corpus.py`), and out of the doc-chip pattern. Citing a `tmp-docs/` path in a checked-in doc is fine as provenance, but say it is a local note so a reader is not hunting for a file the repo does not contain.
- **When you write UI copy or a doc, CITE the ADRs and docs it depends on by their real `D<n>` / `plan/*.md` form** — the chip mechanism below only renders references that exist, so an explanation that mentions no sources produces no chips. This is the authoring half of the rule and the half that gets skipped: the mechanism is automatic, writing the references is not.
- **Every area of the console follows one canvas template (D57) — a thing, and what is behind it.** New functionality is not a new layout; it is this shape. One `view.type` per section, reached from the Control Panel nav. **Top tabs name the THINGS in that section as peers** — Observability is `Dashboard | Observability Analysis | Cost Analysis`, not a "briefs" tab with kinds hidden inside, because nesting implies one thing is a facet of another and readers believe it. **Every tab carries a `Details` sub-tab** (the shape experiments' `Run | Details` already had): the canvas shows the thing, Details says *what produces it* (agent, script, Lambda or schedule, by name), *how it reads its inputs and as what identity*, *where the output is stored* (table and column), *what bounds it*, and any caveat that must travel with the numbers. Write Details as **markdown citing real `D<n>` and `plan/*.md`** so the chips linkify — an explanation citing nothing renders no chips. **Empty states explain themselves** ("the analyst is a paused deployment, so it only runs when you press Analyze" is information; a blank panel is a bug report waiting to be filed). A tab opens on its content, never on its Details, and the render cache key includes `view.type` + tab + sub-tab or switching silently shows the previous pane.
- **Rendered text fills its container — markdown newlines are SOFT WRAPS.** `mdToHtml` joins them with a space by default, because nearly every text surface in the console renders a hard-wrapped *document* (`plan/*.md` wraps at ~78 chars): D-chip popovers, Details panes, architecture levels, briefs. Rendering those with `<br>` per source line forces a break every 78 characters and produces a ragged column that ignores the width of its box. `opts.hardBreaks` is the opt-out, used only by the two **chat** surfaces where a model may lay something out deliberately.
- **Prose fills its box — a text-level `max-width` narrower than its container is a ragged right margin, not a design.** The *other* cause of "text doesn't fill horizontally" (distinct from soft-wraps above, and the one that actually bit on 2026-07-30): a body element carrying its own `max-width` in px — `.hero-body`, `.landing .lede`, `.reg-lede`, `.ins-explain` all capped ~760–860px inside containers 1180–1240px wide, so every paragraph stopped short of the right edge and read as broken wrapping. Flowing prose takes its width from its container; the page-level wrapper (`.hero-inner`, `.landing section`) is where a reading-width cap belongs, not the paragraph. A px `max-width` on a text element is only correct for a deliberately-bounded *widget* — a legend key, a status chip, a truncated mono cell — never for a paragraph, a lede, or a Details pane. When copy looks like it wraps early, grep the element's CSS for `max-width` before touching the text.
- **One heading language and a gray/white canvas alternation across every Details view.** Section titles in a Details pane (D57) are the console's uppercase muted strip — `.flow > h4/h5/h6` for markdown `###` (which `mdToHtml` emits as `<h6>`), `.detail > h3/h4` for hand-written panes, and `.flow .arch-head h3` / `.detail .arch-head h3` for a figure's own header — so "How this brief is produced" and "What writes this brief" read as peers, not two kinds of heading. Nesting alternates surface: the gray `.tabpanel` canvas holds **white** `.flow` sections (`.tabpanel .flow { background: var(--bg) }`), which in turn hold gray cards (`.obs-card`, `.tbl-card`); a pane that renders on the white page instead wraps in `.detail` and uses gray `.tbl-card` sections. A new section that shows a produced thing gets one of these two wrappers — it does not invent a third heading size or a same-on-same background.
- **Console state is re-entrant: a function called at both first paint and a later state change must restore as explicitly as it removes.** Two failures in one day, neither of which errored, both of which read as "the console is stuck": `applyAuthGating()` only ever *hid* controls — correct while it ran once on a fresh DOM at boot, so signing in without a page reload left the Control Panel and Lab Guide unreachable; and `sendTurn()` wrote the global `selected` and re-rendered on every turn, so each background Run All step dragged the view back and navigating away looked impossible. The same shape appears whenever a page-reload is removed, a background job is added, or a panel gains a second entry point. Ask of any such function: *if this runs twice, in the opposite order, does it put things back?*
- **Markdown surfaced in the console is explorable, never a dead end.** Any doc the UI renders (Lab Guide answers, experiment details, insight refs, the Architecture section) turns explicit references into clickable chips: `D<n>` opens the exact ADR, `WS<n>` opens the exact workstream section, and a whitelisted doc path (`plan/*.md`, `docs/*.md`, `build-notes/**/*.md`, `README.md`) opens that file rendered, via `/api/docs`. This is automatic — `linkifyDecisions` runs under a MutationObserver over every render path — so new UI that renders markdown gets it for free, but two things break it: a ref written in a form the regex doesn't match (keep `SOURCE_REF_RE`/`DOC_REF_RE`/`REF_SPLIT_RE`/`DOC_PATH_SRC` in step), and a path the `/api/docs` whitelist doesn't serve (a chip that 404s is worse than plain text). Adding a new doc tree means updating both.
- **`--skip-build` ships a new task definition against the OLD image.** Every Fargate deploy script takes it, and it only skips the image — the task definition, its env and the secret are all rewritten either way. So a **config-only** change (an env var, a rotated credential) is safe with `--skip-build`; anything touching `src/`, `config/` or a Dockerfile needs a **full rebuild**, because `COPY src ./src` and `COPY config ./config` bake those into the image. The failure mode is silent and reads as a code bug: the env is right and the code that reads it is stale. It cost three separate debugging rounds on 2026-07-28 — a renamed env var (`A2ALAB_FACES_BASE`), a new `config/targets.yaml`, and a new `identity.PRIVATE_KEY_ENV` — each shipped as "deployed" while the container ran yesterday's code. When a fix does not take effect, check the image before re-reading the code.
- **A console feature isn't shipped until the code it needs is IN the image.** The hosted console is not the repo — it is `deploy/console/Dockerfile`'s `COPY` lines and nothing else. So when a new console feature reaches for code or files at runtime — a module it imports, a config file it reads, a doc it renders — ask *is that path in the Dockerfile?* before calling it deployed. Locally everything is on disk so the gap is invisible; hosted, an un-copied dependency is a healthy container that errors on exactly the one route that needs it. This is why `/api/project` shipped as `ModuleNotFoundError: No module named 'jira_sync'` on 2026-07-30: the endpoint then imported `scripts/jira_sync.py` at request time (the D58/D60 board design, retired by D127), but the Dockerfile copied `src/ config/ plan/ docs/ build-notes/` and not `scripts/`. The fix was one `COPY scripts ./scripts`. The general test: **`grep` the new handler for `import`, `open(`, `Path(`, `read_text`, and `os.environ` reads of file paths; every path they resolve must be a `COPY` target, and every third-party import must be in the image's dependency set (`uv sync` extras + the explicit `uv pip install`s).** When a feature works locally and 404s or 500s one route hosted, check the Dockerfile before the code. Smoke-test the image locally (`docker build … && docker run …`, hit the new route) before pushing — it is faster than a rebuild-deploy-wait round trip.
- **An architectural change updates its DIAGRAMS AND ITS CONSOLE COPY in the same change, not just the plan.** The deployment-map rule below covers `plan/09`; this covers everywhere else the same fact is asserted. When a component moves host, changes identity, gains or loses a dependency, or stops being manual: update the mermaid diagram that draws it (`plan/09` levels, `config/diagrams.yaml`, and the `*_DIAGRAM` constants in `src/console/static/index.html`), **redraw the level's draw.io twin** (`docs/architecture/<level>.drawio` per `docs/architecture/STYLE.md`, then `scripts/arch_drawio.py build <level> && … stamp <level>` — D113; skip it and the console falls back to that level's mermaid, flagged stale, until `/architecture-sweep` redraws it; a console figure's twin is `docs/diagrams/<id>.drawio`, same verbs — D114), the console **Details** pane that narrates it (D57), and any `plan/*.md` prose that describes the old shape. The console is a published surface — a Details pane saying "this runs on the operator's machine" about a process that now runs on a schedule is not stale documentation, it is the console telling a visitor something false. The test: **grep the component's name across `plan/`, `config/diagrams.yaml` and `index.html` before calling the change done.**
- **Every call-path step declares `traced: true|false` (D130) — "untraced" is a claim you WRITE, never one the console infers.** A flow step in `config/scenarios.yaml` or a cell flow in `src/console/app.py` names the participants exactly as the code's `Hop(source=…, target=…)` / client `source_name` records them (hosted `-hosted` suffixes and the caller aliases are normalized; nothing else is). An untraced step says why (`why_untraced`). A traced step with no recorded hop renders as **expected hop · not recorded**, the visible form of a dropped leg, a non-persisting sink or name drift. A new experiment that invents a participant name fails `tests/unit/test_flow_trace_declarations.py`. When adding an outbound seam, also check that the process's trace sink actually persists (`A2ALAB_TRACE_SINK` in its deploy script). A container writing to `/tmp` records nothing the console can see.
- **The 3D world (`src/console/static/estate3d/estate.js`, D129) is another surface asserting the same estate.** A new hosted component, a region move, or a status change (live / on hold / planned) updates `estate.js` too, and a new experiment worth narrating gets a tour whose every step carries a D116 evidence chip and a never-rendered `evidence` source. `tests/unit/test_estate3d.py` catches the id-level drift; the architecture-sweep `3D` phase catches regions, captions and statuses.
- **Deploying anything new, anywhere, means updating `plan/09-deployment-map.md` in the same change** — it is the answer to "what is deployed, where, and why there", and it is the doc that rots fastest because a deploy script is edited without it. Concretely, a new or changed hosted component needs: its box in the L0 estate diagram and the relevant L1–L5 level, a row in the **L6 code → deployment table** (repo path → deploy command → what it creates → which cloud), and — when the hosting shape differs from its neighbours — a line in "Why not, in one place" saying what its work costs in seconds and why that ruled the shape. The console's Architecture section parses this file, so the UI follows for free. Applies to a new platform, a new Lambda/task/runtime, a new federation, or a component moving hosts.
- **When a workstream is built or changes state, update BOTH records.** Keep its scope and evidence in `plan/07-workstreams.md` (item lines or a state table), and update `config/workstream_status.yaml` with the high-level state and `updated` date. Record `completed` only when supported by the plan. The Project page reads these files inside the console image, so a full rebuild publishes changes. The Claude `architecture-sweep` reviews the register for drift. Jira sync is historical, not part of this delivery step (D127).
- Streaming is out of scope for v1 (Apex callouts are buffered). D11 scoped one A2A SSE demo as a capability comparison; it has **not** been built — the servers advertise `AgentCapabilities(streaming=True)` and the client hard-codes `ClientConfig(streaming=False)`, so don't describe streaming as exercised.
- Timeout budget for Path A is tight (Agentforce action ~85–90s **measured** 2026-07-25, plan/03-results.md — not the ~60s long assumed → Apex 110s → bridge 45s default, raised per target in `config/targets.yaml` up to 110s → `CLAUDE_ANSWER_TIMEOUT_S=100`); keep the Claude agent fast (Haiku-tier model, concise prompts, warm servers). When the action budget IS blown, Agentforce returns 200 with the delegated section present but empty — check content, not status.

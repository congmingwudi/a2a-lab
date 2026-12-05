# Runbooks — manual/credentialed steps

Everything here needs accounts or consoles the repo can't reach. Each
section ends with its verification command.

## 1. Anthropic Managed Agents (Claude backend, default)

1. Ensure `ANTHROPIC_API_KEY` is set (or `ant auth login`).
2. Provision the control-plane resources once:
   ```sh
   uv run python scripts/setup_managed_agent.py
   ```
   This creates the `a2a-lab` cloud environment and the "A2ALab Research
   Assistant" agent (full prebuilt toolset incl. web_search/web_fetch, plus
   the `ask_agentforce` custom tool for Path B) and writes the IDs to
   `.a2alab/managed.json`. Re-run with `--recreate` to version the agent.
3. **Verify:**
   ```sh
   uv run python -m platforms.claude --protocol rest --port 8001 &
   curl -s -X POST localhost:8001/invoke -H 'content-type: application/json' \
     -d '{"message": "In one sentence, what is the A2A protocol?"}'
   ```
   Watch the session live in the Anthropic Console (the trace URL pattern is
   `https://platform.claude.com/workspaces/<workspace>/sessions/<id>`).
4. Fallback / latency variant: `CLAUDE_BACKEND=sdk` (self-hosted
   claude-agent-sdk; needs the Claude Code CLI on PATH, which `uv run`
   resolves via the bundled dependency).

## 2. Salesforce org onboarding (M5) — via Salesforce MCP servers

Per decision D10, org work is driven through the **Salesforce DX MCP
server** (`@salesforce/mcp`), registered in `.mcp.json` at the repo root —
open this repo in Claude Code locally and the `salesforce-dx` MCP tools are
available. Raw `sf` CLI equivalents are noted as fallback.

1. **Authenticate the org** (one-time, browser): `sf org login web --alias
   a2alab-prod --set-default` — the MCP server reads the same auth store.
   Verify with `sf org display --target-org a2alab-prod`.

   **Always pass `-o a2alab-prod` explicitly; never rely on the default or on
   an org listing.** Two independent traps, both live on this machine as of
   2026-07-25 and both silent:
   - the CLI's global `target-org` belongs to whichever project was touched
     last (it currently reads `hls-mega-demo2-demo`), so an unqualified
     `sf project deploy` aims this lab's metadata at someone else's org;
   - the **DX MCP server lists an allow-listed subset of orgs, and
     `a2alab-prod` is not in it** — `list_all_orgs` returns only the default,
     which reads exactly like "the lab org isn't authenticated" when it is.
     Fall back to `sf org list` to see the truth; the MCP tools still accept
     `usernameOrAlias: a2alab-prod` when you pass it.
   The alias is recorded as `SF_TARGET_ORG` in `.env` so it is a lookup rather
   than a memory.
2. **External Client App** (Setup → App Manager → New External Client App):
   - OAuth: client-credentials flow enabled; scopes `api`, `chatbot_api`,
     `sfap_api`. (`refresh_token` was dropped in F3 — the client-credentials
     and JWT-bearer flows never issue one. This shared app is the
     local-development identity; per-caller apps are §11.)
   - Run-as user: the plan was a dedicated `a2alab.integration` user
     (minimal profile + Agentforce permission set; API-only if available).
     **It was never created.** Checked 2026-10-14, every client-credentials
     ECA ran as the org admin and pre-authorized the System Administrator
     profile (D86). The memory ECA moved first (§11, "Memory integration
     user"). Since 2026-10-15 this app runs as the `briefs` integration user
     and the others as theirs (§11, "Integration users", D90).
   - Record Consumer Key/Secret → `SF_CLIENT_ID` / `SF_CLIENT_SECRET` in
     `.env`; `SF_MY_DOMAIN` = the org's My Domain host.
3. **Build the agent** (Agent Script — D14): edit the authoring bundle at
   `salesforce/force-app/main/default/aiAuthoringBundles/A2ALab_Research_Assistant_Script/`,
   then `sf agent validate authoring-bundle -n A2ALab_Research_Assistant_Script -o a2alab-prod`,
   one live turn with `sf agent preview start --authoring-bundle ... --use-live-actions`
   (then `send` / `end`; the plan trace lands under `salesforce/.sfdx/agents/`) —
   validate checks names, not the types a hook binds, so a bad binding compiles and
   fails every turn once published (D89) —
   `sf agent publish authoring-bundle -n ... -o a2alab-prod`, and
   `sf agent activate --api-name A2ALab_Research_Assistant_Script -o a2alab-prod`.
   Record the agent Id (`SELECT Id, DeveloperName FROM BotDefinition`) →
   `SF_AGENT_ID`. The agent user needs the `A2ALab_Agent_Actions`
   permission set (Apex action + object read access).
4. **Go/no-go gate:** `uv run python scripts/sf_smoke.py` — token, session,
   round-trip, delete. If this fails on licensing, stop and resolve before
   any further Salesforce work.
5. **Deploy the lab metadata** (Apex invocable + test + credentials) via the
   MCP metadata tools — deploy `salesforce/force-app` to `a2alab-prod`,
   running local tests (prod requires ≥75% coverage; the MCP testing
   toolset runs `A2ALabInvokeRemoteAgentTest`). Fallback:
   `sf project deploy start -d salesforce/force-app -o a2alab-prod -l RunSpecifiedTests -t A2ALabInvokeRemoteAgentTest`.
6. **Finish the credential** — the principal (`A2ALabPrincipal`) deploys
   with the External Credential metadata; set its `BridgeToken` parameter =
   the `BRIDGE_TOKEN` value via the Connect API (no Setup clicking):
   ```sh
   sf api request rest /services/data/v62.0/named-credentials/credential \
     --method POST --body @cred.json -o a2alab-prod
   # cred.json: {"externalCredential":"A2ALab_Bridge","principalName":"A2ALabPrincipal",
   #   "principalType":"NamedPrincipal","credentials":{"BridgeToken":{"value":"<BRIDGE_TOKEN>","encrypted":true}}}
   # (PATCH instead of POST to rotate an existing value)
   ```
   Principal access for the bot user rides in the `A2ALab_Agent_Actions`
   permission set (`externalCredentialPrincipalAccesses`).
7. **The actions are declared in the Agent Script** (D14/D15): the
   authoring bundle's `customer_account_status` subagent carries both
   `get_account_summary` (Apex `A2ALabGetAccountSummary`),
   `create_follow_up_case` (Apex `A2ALabCreateFollowUpCase`, OpenAI-paired agent only), and
   `ask_external_researcher` (Apex `A2ALabInvokeRemoteAgent`) — publish +
   activate the bundle (step 3) and they're live; no Agent Builder step.

## 3. Cloudflare tunnel + DNS (M6, revised for free plan — D20)

1. Create a free Cloudflare account → **Add a site** → `agenticthings.com`
   → Free plan. Review the DNS records Cloudflare auto-imports (MX etc.)
   before proceeding.
   *(Why whole-zone: subdomain-only NS delegation of `lab.agenticthings.com`
   is an Enterprise feature and partial/CNAME setup is Business — on Free,
   the entire zone's DNS moves to Cloudflare. Hostnames are single-level
   `<svc>-lab.agenticthings.com` because free Universal SSL covers only
   `*.agenticthings.com` — a two-level `bridge.lab.…` fails the TLS
   handshake at the edge without paid Advanced Certificate Manager.)*
2. At GoDaddy (stays registrar): replace the domain's nameservers with the
   two Cloudflare assigns; wait until the Cloudflare zone shows **Active**.
3. `cloudflared tunnel login` (authorize the `agenticthings.com` zone) &&
   `cloudflared tunnel create a2a-lab`
4. Route DNS per hostname in deploy/tunnel/config.yml:
   `cloudflared tunnel route dns a2a-lab bridge-lab.agenticthings.com` (etc.)
5. Run: `cloudflared tunnel --config deploy/tunnel/config.yml run a2a-lab`
6. **Verify:** `curl https://bridge-lab.agenticthings.com/healthz`

## 4. Path A end-to-end (M6)

1. Local stack up: `scripts/run_local.sh`; tunnel up (above).
2. Agent Builder preview: ask the agent a research question → reply must
   contain Claude-generated text; watch the hops land in the console
   (http://localhost:8200).
3. **Measure the real action timeout** — done 2026-07-25, rerun with
   `uv run python scripts/probe_action_timeout.py` (it owns :8100 while it
   runs: stops the stack's bridge, runs its own with `A2ALAB_DELAY_S` set per
   probe, and restores a clean bridge at the end). Result: ~85–90s, not the
   ~60s long assumed — plan/03-results.md. Rerun it after any Salesforce
   platform update; this is a vendor-side number that can move under you.
4. Switch protocol without touching Salesforce: pass `claude-mcp` (or
   `claude-a2a`) as the action's optional Target input in Agent Builder —
   or leave the Apex default and repoint the `claude-rest` entry in
   `config/targets.yaml`. Confirm the console shows JSON-RPC envelopes on
   the bridge→claude hop.

## 5. Bedrock AgentCore (M8)

1. `docker build -f deploy/agentcore/Dockerfile -t a2alab-claude .` and
   smoke-test locally (image bundles Node for the SDK CLI).
2. `agentcore` CLI: three runtime deployments of the same image with
   `PROTOCOL=rest|mcp|a2a` and matching ports (8080/8000/9000); bridge as a
   fourth (HTTP). Inbound auth SigV4 or OAuth JWT; outbound secrets via
   AgentCore Identity.
3. Repoint the `A2ALab_Bridge` Named Credential URL from the tunnel to the
   AgentCore endpoint; rerun the matrix with the tunnel off.

## 6. DynamoDB trace table (D13 / M10 prep)

Create once per AWS account (region = the AgentCore deploy region):

```sh
aws dynamodb create-table \
  --table-name a2alab-traces \
  --attribute-definitions \
      AttributeName=trace_id,AttributeType=S \
      AttributeName=sk,AttributeType=S \
      AttributeName=day,AttributeType=S \
  --key-schema AttributeName=trace_id,KeyType=HASH AttributeName=sk,KeyType=RANGE \
  --global-secondary-indexes 'IndexName=day-index,KeySchema=[{AttributeName=day,KeyType=HASH},{AttributeName=sk,KeyType=RANGE}],Projection={ProjectionType=ALL}' \
  --billing-mode PAY_PER_REQUEST
aws dynamodb update-time-to-live --table-name a2alab-traces \
  --time-to-live-specification Enabled=true,AttributeName=expires_at
```

Enable in any lab process: `uv sync --extra aws`, then
`A2ALAB_TRACE_SINK=jsonl,dynamodb` (tee: console keeps reading files while
the table fills) or `dynamodb` alone in containers. Credentials via the
standard boto3 chain (task role on AWS, `AWS_PROFILE` locally).

M10 (later phase): point Data 360's zero-copy AWS DynamoDB connector at this
table for TableauNext reporting — see plan/00-decisions.md §M10.

## 7. Async account-brief pattern (D16)

One-time setup (after §1 and §2 are done):

1. **Deploy the Salesforce metadata** — custom object `A2ALab_Account_Brief__c`
   (+ fields), `CustomNotificationType` `A2ALab_Brief_Alert`, and the updated
   `A2ALab_Agent_Actions` permission set ship in `salesforce/force-app`.
   Note: the REST delivery runs as the External Client App's run-as user —
   verify with `/services/oauth2/userinfo`; if it is not an admin, assign
   `A2ALab_Agent_Actions` to it.
2. **Provision the Anthropic side:**
   ```sh
   uv run python scripts/setup_brief_agent.py     # agent + DAILY scheduled deployment
   ```
   Writes `.a2alab/brief.json`. Tune with `CLAUDE_BRIEF_MODEL`,
   `A2ALAB_BRIEF_ACCOUNTS`, `A2ALAB_BRIEF_CRON`, `A2ALAB_BRIEF_TZ`.
   **Cost:** each firing is a real multi-minute research session. Pause:
   `Anthropic().beta.deployments.pause('<deployment_id>')`.
3. **Keep the watcher running** — `scripts/run_local.sh` starts
   `python -m briefs --watch` automatically when `.a2alab/brief.json` and
   `SF_*` exist. Cron-fired sessions idle at the `save_account_brief` tool
   until the watcher services them, so runs fired while the host was down
   complete on the next poll.
4. **Verify:**
   ```sh
   uv run python -m briefs --run-now "Omega, Inc."   # fires the job immediately
   ```
   Expect (a) web-research hops in the console trace, (b) a new
   A2ALab Account Brief record on the account (long-text Brief__c), (c) a
   completed Task on the Account, (d) the in-app bell alert (recipients:
   `SF_ALERT_USERNAME` or active System Administrators).
5. **Downstream (M10):** index `Brief__c` for vector search in Data 360 so
   the Agentforce agent grounds account answers / sales plays in the
   latest brief.

## 8. Hosted obs store + analyst (D23 / M11.5)

Provisioned 2026-07-17 in the lab's runtime account (D21), us-east-1:
- **Aurora Postgres Serverless v2** `a2alab-obs` (engine 16.13, min ACU 0 —
  scale-to-zero; Data API enabled; publicly accessible instance
  `a2alab-obs-1`; SG `a2alab-aurora-sg` originally allowlisted the lab host
  only, for the direct `A2ALAB_PG_DSN` path. That rule was revoked on 2026-10-29
  once everything used the Data API, and since WS19 port 5432 admits only the
  pinned Data 360 `/32`s. See `deploy/obs/deploy_datacloud_ingress.sh --verify`
  and plan/09 L5).
  Database `a2alab`, schema `lab`: trace_events, obs_sessions, obs_events,
  obs_harvest, obs_briefs (all jsonb payloads).
- **Roles/secrets** (Secrets Manager): master (RDS-managed),
  `a2alab/obs/writer` (lab_writer), `a2alab/obs/reader` (lab_reader —
  default_transaction_read_only, 15s statement_timeout, and since WS19/D69 a
  `CONNECTION LIMIT 15` cap, all codified in `observability.pg.ROLE_GRANTS` and
  applied by `scripts/pg_migrate.py` as owner — no longer hand-run), and
  `a2alab/obs/web-reader` (`lab_web_reader`, D131: the ChatGPT `/web/mcp` route's
  role, `SELECT` on the five documented obs tables only; created/rotated by
  `scripts/setup_obs_web_reader.py [--rotate]`, grants in
  `observability.pg.WEB_READER_GRANTS`). The Data
  API secret ARN *is* the role selection; 5432 stays closed to AWS compute —
  the one exception is the Data Cloud connector path below (D69).
- **Lambdas** (arm64, py3.12, role `a2alab-obs-lambda`):
  `a2alab-obs-mcp` (obs_mcp/lambda_entry.handler — the MCP server; bearer
  token in env + `.a2alab/obs_mcp.json`) and `a2alab-obs-harvest`
  (observability/lambda_handlers.handler; creds from `a2alab/obs/harvest`
  secret; EventBridge schedule `a2alab-obs-harvest-6h`).
- **Public MCP endpoint = API Gateway HTTP API** `a2alab-obs-mcp`
  (`https://<api-id>.execute-api.us-east-1.amazonaws.com`), invoking the
  Lambda via integration-credentials role `a2alab-obs-apigw`. NOT a Lambda
  Function URL: the org SCP explicitly denies `lambda:AddPermission`, so a
  public (auth NONE) Function URL can never be granted invoke access — the
  symptom is an AWS-layer 403, surfacing on the Anthropic side as
  `mcp_connection_failed_error: initialize failed: access forbidden`.
  API GW's 2.0 payload format matches the Function URL event shape, so the
  handler is unchanged.
- Rebuild + update zips: `deploy/obs/build_zips.sh`, then
  `aws lambda update-function-code --function-name <fn> --zip-file
  fileb://deploy/obs/dist/<fn>.zip`.

**Finish once (public exposure needs a human):**
1. `deploy/obs/expose_mcp.sh` (profile and region come from `.env`; the
   script's preflight refuses a session in the wrong account)
   — creates the Function URL, saves it to `.a2alab/obs_mcp.json`.
2. `uv run python scripts/setup_obs_analyst.py --recreate --run` — vault +
   static_bearer credential, analyst agent (mcp_toolset → obs-store),
   nightly deployment created **paused**, then one manual smoke run.

**Ops:** `scripts/obs_analysis.py run|status|latest|pause|resume`; console
Observability section has Analyze + an Analysis brief tab. Backfill/refresh
from local sqlite: `scripts/pg_backfill.py` (writer secret ARN in env).

**Gotcha — MCP tools evaluate as `ask` by default here.** Without an
explicit `default_config: {permission_policy: {type: "always_allow"}}` on
the `mcp_toolset`, every MCP call idles the session awaiting a
`user.tool_confirmation` — which deadlocks unattended deployment runs (no
client is connected; that's the point of D23). setup_obs_analyst.py sets
it explicitly; symptom if it regresses: session idle `requires_action` on
`agent.mcp_tool_use` events, `evaluated_permission: "ask"`.

**Connecting an MCP client to the obs store (D131).** One API Gateway, two
routes, chosen by what the client can authenticate with. The base URL is `url`
in `.a2alab/obs_mcp.json` (`https://<api-id>.execute-api.us-east-1.amazonaws.com`).

| Client | URL | Auth | Runs as | Tools |
|---|---|---|---|---|
| Hosted analyst (Managed Agents vault), Claude Desktop, ChatGPT desktop custom MCP, any client that sends a static header | base URL (POST `/`; any path but `/web/mcp`) | `Authorization: Bearer <A2ALAB_OBS_MCP_TOKEN>` | `lab_reader` (+ `lab_writer` for `save_brief` and trace hops) | full set, incl. `save_brief` |
| ChatGPT **web** connector (or any OAuth-only client) | `<base>/web/mcp`, exactly | OAuth 2.1, no token to paste | `lab_web_reader` (five tables, `SELECT` only) | `query_obs_store` only |

*Bearer route.* The token is `token` in `.a2alab/obs_mcp.json` (= `A2ALAB_OBS_MCP_TOKEN`
in `.env`). It is a full credential: it can write briefs, so give it only to clients you
would trust with `save_brief`. For a client that takes a header field, set the URL to the
**root** (do not append `/web/mcp`: that route ignores the static token and returns 401)
and the header to `Authorization` = `Bearer <token>`. For a stdio-only client:

```json
{
  "mcpServers": {
    "a2a-lab-obs": {
      "command": "npx",
      "args": ["mcp-remote", "https://<api-id>.execute-api.us-east-1.amazonaws.com/",
               "--header", "Authorization: Bearer <A2ALAB_OBS_MCP_TOKEN>"]
    }
  }
}
```

*OAuth route (ChatGPT web).* Settings → Connectors → add a custom MCP server. URL
`<base>/web/mcp`, authentication **OAuth**. Leave client ID, secret and scopes empty:
ChatGPT discovers everything. It reads the protected-resource metadata, then the console's
`/.well-known/oauth-authorization-server` (issuer `A2ALAB_OBS_OAUTH_ISSUER`), and
identifies itself by its published client-ID metadata document with a signed
`private_key_jwt` assertion, so no client is registered with us. Continue opens the
console's lab sign-in page. Sign in as a lab user (`identity.authenticate`, e.g. `ana`),
and ChatGPT receives a 10-minute `obs:read` access token plus a rotating 7-day refresh
token. Codes and refresh tokens live in the one console task's memory, so **a console
redeploy or task restart signs every web connector out**: reconnect from ChatGPT's
connector settings. ChatGPT's probe of `/.well-known/openid-configuration` gets a 401;
this is harmless (OAuth AS metadata is the document that counts).

*What config the server side needs* (set once, then shipped by the deploy scripts):
`A2ALAB_OBS_OAUTH_SECRET` (≥32 chars, shared HS256 key, in the console runtime secret
and the Lambda env), `A2ALAB_OBS_OAUTH_ISSUER` (the console's public origin),
`A2ALAB_OBS_OAUTH_RESOURCE` (`<base>/web/mcp`, exactly the URL the client uses, and the
token audience), and `A2ALAB_OBS_WEB_PG_SECRET_ARN` (printed by
`scripts/setup_obs_web_reader.py`). `deploy/obs/expose_mcp.sh --code` puts the four on the
Lambda; `deploy/console/deploy_console.sh` (full build) puts the first three on the console.
If any are missing, `/web/mcp` answers 503 rather than falling back to `lab_reader`.

*Proving the web role's boundary.* Postgres rejects a write with read-only on (SQLState
25006) **and** with read-only off (`set transaction read write` → `permission denied for
table …`, 42501). A session can always switch read-only off; the privileges are the
boundary, and the read-only setting is a second layer. That was verified 2026-12-05
against the live role, and ChatGPT's own `has_table_privilege` audit matched it.

**Data 360 (M10 / WS19):** the Aurora Postgres zero-copy connector replaces the
DynamoDB one — needs the cluster endpoint reachable from the Data 360 egress IPs
and the `lab_reader` user scoped to the `lab` schema. Connection is **live in
prod** (`A2A_Lab_Obs_Aurora`, created 2026-08-08).
- **5432 ingress:** `deploy/obs/deploy_datacloud_ingress.sh` opens a scoped,
  TLS-only 5432 rule on `a2alab-aurora-sg` for the Data Cloud **tenant's** region
  (`A2ALAB_DATACLOUD_REGION`, eu-central-1 → the us-east-1 cluster; the region is
  the tenant's, read from its home-org instance name, not the core org's — the
  D69 lesson). **The IPs come from the "IP Addresses Used by Data 360 Services"
  help article, NOT `ip-ranges.salesforce.com`** — that app-fabric manifest
  (`155.226.152.0/23`) is what the connector does *not* use, and pinning it (D69)
  left Test Connection failing with "could not connect" for hours while every
  other layer was fine. D70 has the full diagnosis, including the wrong-org detour
  (a first flow-log capture was against a different org whose tenant is in
  ca-central-1; the lab's real tenant is eu-central-1, and its probe was later
  captured egressing from `3.64.2.81`/`18.198.9.100`, both ACCEPTed). CIDRs pinned
  in `config/salesforce_ip_ranges.yaml`; `--verify` checks every pinned `/32` is
  authorized on the SG (the article has no JSON manifest to diff), `--tls`
  enforces `rds.force_ssl=1`.
- **Role:** `lab_reader`'s posture is `ROLE_GRANTS` in `pg.py`, applied by
  `pg_migrate.py` (above).

**The connection is created in the Setup UI, NOT by REST** (corrected 2026-08-08,
D70 — the D69 item-4 "API-creatable" claim was wrong): the `AwsRdsAuroraPostgres`
connector has no documented `POST /ssot/connections` request body, and probing
the shape blindly against the prod org risks orphaning a real connection. Create
it at Data Cloud Setup → External Integrations → Other Connectors → New → AWS
Aurora PostgreSQL Source (Connection Name + auto-derived API Name, URL as bare
`host:port`, Database + Schema as separate fields, `lab_reader` creds). What also
stays UI-only: the Zero Copy method selection on the DLO→DMO mapping and Tableau
Next authoring. Requires the `unifiedIngestZeroCopy` org permission.

## 9. Saved audit workflows (.claude/workflows/)

Registered multi-agent sweeps — invoke from a Claude Code session by name
(the `ultracode` keyword or an explicit "run the <name> workflow" opts in;
they fan out many subagents, so they cost real tokens):

- **matrix-honesty-sweep** — one agent per cell/ledger claim in
  plan/02-matrix.md, cross-checked against config/targets.yaml,
  plan/03-results.md, and src/; claimed discrepancies pass an adversarial
  refutation stage before being reported.
- **insights-audit** — one agent per config/insights.yaml entry: measured
  numbers must trace to plan/03-results.md or a dated ADR, observed claims
  to plan/*.md, refs to docs that discuss the topic; problems are
  adversarially verified.
- **architecture-sweep** — checks architectural assertions against deploy
  scripts and live cloud state, then audits every high-level workstream status
  in `config/workstream_status.yaml` against its plan section, code, deployment
  and measured evidence. Proposed status changes get an adversarial verification
  pass; only upheld corrections are written, in one pass, with an updated date.
  Completion dates require a dated source. It also redraws stale diagram twins.
  Run after a component or workstream changes. A changed status register needs
  a full console image rebuild to appear hosted (D127).
- **workstream-honesty** — one agent per `## WS<n>` in plan/07-workstreams.md,
  each item's recorded state checked against BUILD evidence (code/config,
  deploy scripts, git, measured runs in plan/03) — drift in either direction
  (a shipped item still marked in-progress, or a done mark the code does not
  back). Drifts pass an adversarial refute stage that keeps the plan's original
  claim when uncertain. It proposes item-line edits in plan/07 but never reads
  or writes the retired Jira board. The architecture sweep owns the high-level
  dated status register. Run after a build push or before a demo.

The architecture sweep writes verified status-register corrections and diagram
twins. The other three workflows report findings; workstream-honesty proposes
item-line edits. None contacts Jira. Headless subagents cannot do interactive
auth, so keep deploys and org operations out of workflow scripts.

Codex has matching entry skills under `.agents/skills/` for each of the four
names above. They share `skills/honesty-sweeps/SKILL.md`; invoke
`$honesty-sweeps` to request multiple modes. Each inventories all claims,
challenges proposed discrepancies,
and writes the full result to the same gitignored `traces/workflows/` archive.
Its architecture mode alone may apply verified dated-status corrections and
redraw stale diagram twins; it does not deploy or contact Jira.

## 10. Lab Guide (D35)

Runs with the stack (`scripts/run_local.sh`): REST :8031, MCP :8032, A2A
:8033; console chat via the 🧭 header button (needs `ANTHROPIC_API_KEY`).
Model: `GUIDE_MODEL` (falls back to `CLAUDE_AGENT_MODEL`, then Haiku).

**Claude Desktop / any MCP client** — streamable-http with the lab token:

```json
{
  "mcpServers": {
    "a2a-lab-guide": {
      "command": "npx",
      "args": ["mcp-remote", "http://localhost:8032/mcp",
               "--header", "X-Lab-Token: <A2ALAB_TOKEN>"]
    }
  }
}
```

Two tool shapes on the one server, deliberately (the meta exhibit):
`ask` runs the whole guide loop lab-side (one call, grounded answer);
`get_decision` / `read_doc` / `list_recent_runs` / `get_trace` /
`list_briefs` / `read_brief` hand the raw lab data to the CLIENT's model.
Same question both ways = whose-model-reasons comparison, live.

Public cutover: publish :8032 through the cloudflared tunnel (D20) like
the other lab servers; x-lab-token stays the app auth.

**Prompt caching — the credit math.** The guide's grounding (persona +
README + plan/01 + plan/02 + plan/08 + the ADR index, ~57KB ≈ ~15k
tokens) is ONE system block marked `cache_control: {type: ephemeral}`.
The Anthropic API caches the request prefix up to that breakpoint (tool
definitions + that block). First turn in any 5-minute window WRITES the
cache at 1.25× the base input token price; every turn after — follow-up
questions, other visitors, the next suggested prompt — READS it at 0.1×.
So a multi-turn chat pays the ~15k-token grounding bill roughly once,
then ~1.5k-token-equivalent per turn for the same grounding: a ~90%
input-cost cut on exactly the part of the prompt that never changes.
What changes per turn (the console view-context block, the chat history,
the question) sits deliberately AFTER the breakpoint so it never busts
the cache. The tool results the model reads mid-answer (get_decision,
get_trace, …) are per-turn messages — also outside the cache, also only
as big as the question needs (that is the corpus split's other half:
stuff what every question needs, tool the long tail).

## 11. Per-caller External Client Apps (D37 / F6)

Salesforce login history attributes a client-credentials call to the
**app**, not the code path — so one shared ECA makes every lab caller look
like one integration user in the org's own audit trail. F6 gives each
hosted seam its own app. **What is and isn't in the repo:**
`ExtlClntAppGlobalOauthSettings` carries the consumer key and is never
committed — this repo is public; retrieve it when you need it. The
`ExtlClntAppOauthSettings` files (scopes only, no secret) ARE tracked under
`salesforce/force-app/main/default/extlClntAppOauthSettings/`, because the
per-caller scope split is the point of F3/F6 and keeping it in git is what
makes drift from the org visible. This is the recipe for the rest.

**The apps** (created 2026-07-24 in `a2alab-prod`), and the scope split
that makes each one least-privilege — which is where F3's scope diet
actually landed:

| ECA | Scopes | Caller |
|---|---|---|
| `a2a_lab_claude` | `Chatbot, SFApiPlatform` | Claude AgentCore runtime's `ask_agentforce` |
| `a2a_lab_openai` | `Chatbot, SFApiPlatform` | OpenAI AgentCore runtime's `ask_agentforce` |
| `a2a_lab_shim` | `Chatbot, SFApiPlatform` | hosted A2A shim Lambda (Foundry/ADK inbound) |
| `a2a_lab_obs` | `Api` | M11 harvest — the only caller that queries Data Cloud DMOs |
| `a2a_lab_app` | `Api, Chatbot, SFApiPlatform` | local development (unchanged) |

Agent callers reach `api.salesforce.com/einstein/ai-agent/v1` and need no
`Api` scope at all; only the harvest does, because it reads the DMOs
through `/services/data/vXX/query`. Separating callers is what let the
grant shrink — with one shared app the union of needs IS the grant.

**To add another** (four files per app, under `salesforce/force-app/main/default/`):

1. `externalClientApps/<name>.eca-meta.xml` — `contactEmail`,
   `description`, `distributionState Local`, `isProtected false`, `label`.
   Omit `orgScopedExternalApp`; the org generates it.
2. `extlClntAppGlobalOauthSets/<name>_glbloauth.ecaGlblOauth-meta.xml` —
   `callbackUrl`, `isClientCredentialsFlowEnabled true`, `isPkceRequired
   true`, and **`isNamedUserJwtEnabled true`**. That last one is not
   optional and is the single thing that cost a day: the vendor guide says
   to enable Client Credentials Flow *and JWT-based access tokens*, and
   without the JWT flag the app authenticates perfectly, appears in login
   history, and every Agent API call returns 404 with no hint. Everything
   else false. **Omit `consumerKey`** — it is generated on first deploy and
   cannot be set from metadata.
3. `extlClntAppOauthSettings/<name>_oauth.ecaOauth-meta.xml` —
   `commaSeparatedOauthScopes` (least privilege for that caller).
4. `extlClntAppOauthPolicies/<name>_oauthPlcy.ecaOauthPlcy-meta.xml` —
   `clientCredentialsFlowUser` (the run-as user),
   `commaSeparatedProfile`, `permittedUsersPolicyType
   AdminApprovedPreAuthorized`, `ipRelaxationPolicyType Enforce`.

Deploy all four directories together (no Apex, so no test run), then
`rm -rf` them locally — do not commit. For the six existing client-credentials
apps the policy file is rendered rather than hand-written:
`uv run python scripts/render_eca_metadata.py write [app|claude|openai|shim|obs|tab_embed]`
fills `clientCredentialsFlowUser` from each app's integration-user key in `.env`
(`SF_BRIEFS_RUNAS_USER`, `SF_AGENT_CALLER_RUNAS_USER`, `SF_OBS_RUNAS_USER`,
`SF_TAB_EMBED_RUNAS_USER`; D90) and pre-authorizes that user's gate permission set,
never the System Administrator profile. For obs/tab_embed it also fills the app file's `contactEmail`
(`SF_ECA_CONTACT_EMAIL`). Both directories are gitignored: a username names the
org, and a retrieved app file adds `orgScopedExternalApp` — the org id.
**For a JWT-bearer app, use `scripts/setup_jwt_eca.py` instead of writing the
files by hand** (add a preset): it renders the four files from `.env`,
generates the keypair + self-signed cert, deploys, retrieves the consumer key
into `.env`, and `verify` proves the grant. Note JWT bearer needs the
`RefreshToken` scope or the grant 400s "refresh_token scope is required" (plan/18). Retrieve the generated consumer key
with `sf project retrieve start -m ExtlClntAppGlobalOauthSettings:<name>_glbloauth`.
The consumer **secret** cannot be read through the Metadata API at all:
Setup → App Manager → the app → View → Manage Consumer Details.

**Wiring**: no code change. Put the pair in `.env` as
`SF_CLIENT_ID_<SEAM>` / `SF_CLIENT_SECRET_<SEAM>` (`CLAUDE`, `OPENAI`,
`SHIM`) and redeploy that seam — `deploy/agentcore/deploy.sh` and
`deploy/shim/deploy_shim.sh` ship the per-seam pair into that seam's own
Secrets Manager secret (F1), falling back to the shared app when unset.
`SF_CLIENT_ID_OBS`/`SF_CLIENT_SECRET_OBS` needs no deploy at all — the
harvest source reads it directly, so local harvests attribute correctly
the moment it is set. (The hosted harvest Lambda's secret predates F1 and
has no script path: edit it in the console or leave it shared.)

**Gate every change with `uv run python scripts/identity_preflight.py`.**
It takes each configured identity and exercises the capability it exists for
— agent callers open an Agent API session, the harvest runs a Data Cloud
query — and exits non-zero if any cannot. This is not ceremony: on
2026-07-24 the split shipped with the apps unlinked from the agents, and
every OTHER signal said it worked (deploys succeeded, tokens minted, login
history showed per-caller attribution, three scenarios returned real CRM
content because the containers still held the old credentials). An identity
is not verified by authenticating; it is verified by doing its job.

**The 404 that cost a day, and its real cause (resolved 2026-07-25).** New
per-caller apps minted tokens fine and every Agent API call 404'd. Ruled out
by test, in this order: scopes (adding `api` changed nothing), OAuth policies
(identical to the working app in every auth-relevant field), security
settings (identical), the ECA definition (both org-scoped). No metadata type
links an app to an agent, and — per the vendor guide — **no such link
exists**; two invented UI paths wasted the org admin's time before anyone
read the documentation. The cause was `isNamedUserJwtEnabled: false` on the
new apps. Bisected: enabling it alone, with least-privilege scopes
untouched, turned the shim green. Read the vendor setup guide FIRST. Each app must also be **linked to each agent** it will call — Setup
→ Agentforce Agents → the agent → Connections → add the connected app.
Until then the app mints tokens happily and every Agent API call 404s.

**Verified 2026-07-24**, all three seams live under their own apps, then
`SELECT Application, COUNT(Id) FROM LoginHistory WHERE LoginTime = TODAY
GROUP BY Application`:

```
a2a_lab_app       6     (local dev + pre-split calls)
a2a_lab_claude    2
a2a_lab_openai    2
a2a_lab_obs       1
a2a_lab_shim      1
```

Before the split every one of those rows read `a2a_lab_app`. That table is
E3's raw data — and the cheapest demo of why per-caller identity matters:
the org can finally answer "which agent asked?" without the lab telling it.

### Memory integration user (D86)

`a2a_lab_memory` (plan/18) is the first lab ECA whose run-as user is not the
admin. Its policy pre-authorizes the empty `A2ALab_Memory_Integration`
permission set, not a profile, so only the user holding that set can be the
JWT `sub`. Run each step from the repo root after `set -a; source .env; set +a`.
Every step except the first is a dry run without `--apply`:

```sh
(cd salesforce && sf project deploy start -o "$SF_TARGET_ORG" \
  -m PermissionSet:A2ALab_Memory_Integration)   # the DX project root is salesforce/
uv run python scripts/setup_agentic_memory.py user --apply    # creates the user, assigns
                                     # its bundle (USERS["memory"] in scripts/integration_users.py),
                                     # writes SF_MEMORY_RUNAS_USER
uv run python scripts/setup_jwt_eca.py create memory --validate   # check-only first
uv run python scripts/setup_jwt_eca.py create memory          # refuses an admin run-as
uv run python scripts/setup_jwt_eca.py verify memory --agent-id A2ALab_Memory_Concierge
uv run python scripts/setup_agentic_memory.py probe concierge --apply
uv run python scripts/identity_preflight.py                   # a2a_lab_memory must be green
deploy/bridge/deploy_bridge.sh --skip-build    # config only: the secret carries the new run-as
uv run python scripts/setup_agentic_memory.py ungrant --apply # drop PersonalizationUser off the admin
uv run python scripts/env_sync.py push
```

Registration removal is dry-run by default and is destructive only with
`--apply`. Deleting a registration also permanently deletes every conversation
and memory stored under it; the alias remains in `AGENTS`, so `register <alias>
--apply` can recreate an empty registration later:

```sh
uv run python scripts/setup_agentic_memory.py delete <alias> [more aliases...]
uv run python scripts/setup_agentic_memory.py delete <alias> [more aliases...] --apply
```

Until the bridge is redeployed it keeps minting as the admin. Nothing revokes
the old identity, so the steps can run in any order without an outage.
Minimizing the bundle further (remove `ContextServiceAdmin`, drop the `Api`
scope) is measured, not assumed: plan/18 Phase 0b.

### Integration users (D90)

The six client-credentials ECAs run as four integration users, one per job:
- **`agent_caller`** for `a2a_lab_claude`, `_openai` and `_shim`, whose bundle is
  empty;
- **`briefs`** for `a2a_lab_app`, holding the brief writer's object access;
- **`obs`** for `a2a_lab_obs`, holding Data Cloud User;
- **`tab_embed`** for `a2a_lab_tab_embed`, on a Salesforce Platform license with
  Tableau Next Consumer, because the frontdoor URL opens a UI session. It also
  holds Data Cloud User (the dashboard's queries run as the viewer; without it
  the embed shows "We couldn't display this content") and `A2A_Lab_Access` (the
  deep-link tab, which opens in the session the embed left in the browser).
  Measured 2026-10-16, plan/13-tableau-next-obs-dashboard.md §5.

Each is a `UserSpec` in `scripts/integration_users.py`, and each app's policy
pre-authorizes that user's gate permission set (`render_eca_metadata.py`
`POLICIES`). The bundles are measured, and `plan/03-results.md` records why each
one holds what it holds.

```sh
(cd salesforce && sf project deploy start -o "$SF_TARGET_ORG" \
  -m PermissionSet:A2ALab_Agent_Caller -m PermissionSet:A2ALab_Briefs_Integration \
  -m PermissionSet:A2ALab_Brief_Writer -m PermissionSet:A2ALab_Obs_Integration \
  -m PermissionSet:A2ALab_Tab_Embed \
  --test-level RunSpecifiedTests --tests A2ALabMemoryTurnTest)  # prod requires a test run
uv run python scripts/integration_users.py status
uv run python scripts/integration_users.py agent_caller --apply   # likewise briefs, obs, tab_embed;
                                     # each writes its SF_*_RUNAS_USER key to .env
uv run python scripts/render_eca_metadata.py write               # policies now name the gates
(cd salesforce && sf project deploy start -o "$SF_TARGET_ORG" \
  $(for n in app claude openai shim obs tab_embed; do
      printf -- '-m ExtlClntAppOauthConfigurablePolicies:a2a_lab_%s_oauthPlcy ' "$n"; done) \
  --test-level RunSpecifiedTests --tests A2ALabMemoryTurnTest)
PYTHONPATH=src:scripts uv run python scripts/identity_preflight.py  # all green, none an admin
deploy/console/deploy_console.sh --skip-build    # config only: the embed's JWT `sub`
uv run python scripts/env_sync.py push
```

- **Client-credentials needs no redeploy.** The server picks the run-as at mint
  time, so the five client-credentials seams switch the moment the policy
  deploys. Only the embed's JWT names its user client-side.
- **Proving the three Chatbot-only apps.** Their tokens cannot read their own
  profile, so for them the preflight says "not observable". The proof is
  LoginHistory, grouped by `Application, UserId`, today.
- **A new UI user needs a first password, set BY THE USER.** A UI user created
  through the API has never set one, and its first frontdoor session lands on
  ChangePassword. Two things do not clear it (measured 2026-10-16 on the tab
  embed user): `sf org generate password` refuses a user that `sf org create
  user` did not create, and an admin-set password (`POST
  /sobjects/User/{id}/password`) is temporary, so frontdoor still forces the
  change and a security question. What works: admin-set a temporary password,
  sign in once as the user in a private window, and complete ChangePassword
  with any password and answer. Nobody keeps either, because only JWT bearer
  ever signs the user in. Verify by following a minted frontdoor URL: it should
  route to `/one/one.app`, not `ChangePassword`.
- **Rollback.** Retrieve the policies before deploying (`sf project retrieve start
  -m ExtlClntAppOauthConfigurablePolicies:<name> --target-metadata-dir <dir>`).
  Re-deploying that retrieved copy restores the admin profile.

## 12. Keep the lab warm for a demo (`scripts/demo_watch.py` + `/loop`)

The hosted twins are `min_instances=0` and cold-start ~31–56s
(`config/targets.yaml`), which blows the tight Path-A action budget (~85–90s,
plan/03-results.md) if the first call of a demo lands cold. The console already
knows how to warm them; this keeps them warm on an interval so nothing goes cold
between the setup and the live call.

`scripts/demo_watch.py` is a thin driver over the console's own endpoints:
`GET /api/warmup` lists the `warmup: true` targets, `POST /api/warmup/{name}`
fires each and records its duration to `warmups.jsonl`, `GET /healthz` is the
liveness probe. It reuses those rather than composing its own ping, so its
cold-start numbers are the same ones the console publishes. One warm pass:

```sh
uv run python scripts/demo_watch.py            # table; --json for machine output
```

Wrap it in a bounded, attended watch for the length of the demo (see
build-notes/claude/13-recurring-tasks.md — a `/loop` is a *watch*, not a
*monitor*: it lives in the session and dies when you close it, which is right
here and wrong for standing SRE, that's what the scheduled analyst §8 / cost
sentinel are for):

```
/loop 10m uv run python scripts/demo_watch.py
```

Two things that will silently 401 or refuse-connect if missed (both bit on
2026-08-11):
- **The console must be running.** Against the **dev console**
  (`scripts/run_console.sh`, which sets `A2ALAB_MODE=hosted`) `:8200` warms the
  *hosted twins* a demo actually hits — the honest target, and it sidesteps any
  corporate proxy in front of the public hostname. Point elsewhere with
  `A2ALAB_CONSOLE_URL`.
- **`A2ALAB_TOKEN` must be resolvable.** `/api/warmup` is gated by
  `TokenAuthMiddleware` (unlike `/healthz`, which is exempt); the script sends
  the shared token as `X-Lab-Token` and `load_dotenv()`s so `.env` is picked up
  automatically. From a machine off the proxy against the public console (no
  `.env` there), pass both:
  ```sh
  A2ALAB_CONSOLE_URL=https://<console-host> A2ALAB_TOKEN=<token> \
    uv run python scripts/demo_watch.py
  ```

**Interval:** a full pass over the seven warmable targets is ~3.5 min (serial;
cold starts ranged 6.7s–59.4s in one measured run). Set `/loop` **above** the
pass time — `10m` keeps everything hot with headroom, and an overlapping pass is
handled anyway (a warm-up already in flight returns 409, reported as "already
warming", not a failure). `8m` rounds to `10m` under `/loop` because it does not
divide the hour cleanly.

The script exits non-zero on any failure, so a Stop-hook wired to Slack
(build-notes/claude/05) turns each pass into a walk-away signal: silence means
warm, a ping means a target went cold before you did.

**Verify:**
```sh
uv run python scripts/demo_watch.py    # exit 0 + "ALL OK", one row per target
```

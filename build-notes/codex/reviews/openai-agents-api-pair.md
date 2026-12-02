# openai-agents-api-pair — implementer notes (WS35/D123)

Status: live pair deployed; observability harvest key and final handoff review
remain. Handoff remains at `implement` until final review gates complete.

## Baseline and environment

- `python3 scripts/handoff.py status openai-agents-api-pair --agent codex`:
  implement station, Codex holder, round 0.
- Required `uv sync --all-extras && uv run pytest -q` started before edits.
  It hit proxy transport errors (`socksio` absent) and local loopback bind
  errors (`PermissionError: Operation not permitted`) under the sandbox, so
  that first baseline was interrupted after observing those failures.
- A proxy-free `pytest -q tests/unit` run after the initial edits passed:
  953 passed, 3 skipped, 2 deselected (113.62 s). Full `pytest -q` under
  the sandbox: 951 passed, 3 skipped, 6 deselected, 4 failed, 14 socket-bind
  errors; the four assertions were corrected by documenting the new source,
  matching local `.env` key declarations, and isolating the networked
  LangGraph source in the console source-map test.
- Full proxy-free `pytest -q` outside the socket-restricted sandbox passed:
  **971 passed, 3 skipped, 6 deselected** (114.43 s). Later hosted-ledger
  and trace-coverage changes passed 8 focused tests.
- A dedicated Agents API key and saved-agent ID are set locally. The separate
  `OPENAI_AGENTS_API_HARVEST_KEY` remains unset. Salesforce and hosted runtime
  are now deployed, and both scenario cards are live.

## Local changes

| Area | Change | Evidence still needed |
|---|---|---|
| Saved agent | Declarative `config/openai_agents_api.yaml` and applied `gpt-6-astra` agent with config hash/readback | Dashboard presentation and paired action run; `gpt-5-mini` was rejected |
| Client | Native `openai-agents-api` registry protocol; local SQLite and hosted Aurora `lab_state` ledgers for owner/session/idempotency/results; cross-process lease; poll/recover/cancel; D27 tool guard and 4 MiB result cap | Live required-action replay, timed cold/warm turns, cancel readback, Aurora writer readback |
| Observability | Separate `openai-agents-api` source in CLI, Lambda, console; existing obs sessions/events tables; shared OTLP parser; nullable usage and per-signal coverage in harvest detail | Multi-page live run and hosted Postgres readback; one-session OTLP export passed |
| UI/docs | Coming-soon scenarios, separate backend capability, SDK-only trace limitations, updated diagrams and identity copy | Hosted image smoke, screenshots, trace drill-down acceptance |
| Identity/packaging | Dedicated OpenAI runtime/harvest keys; existing `a2a_lab_openai` ECA for forward CRM function; runtime secrets and Lambda package updated | Secrets Manager provisioning and service-identity preflight |

The user approved the revised Agent Spec and reuse of the existing active
research-assistant run-as user. D124 records the Case create/update amendment.
The generated bundle and new user-mode Case update Apex action are locally
validated and have passed check-only validation against the correct lab org.

## Deployment runbook and remaining verification

1. Provision a dedicated runtime key and read-only harvest key in the proper
   Secrets Manager secrets. Set `OPENAI_AGENTS_API_AGENT_ID` and
   `OPENAI_AGENTS_API_CONFIG_HASH` after `setup_openai_agents_api.py --apply`
   returns readback; do not put values in source.
2. The twin has been published and activated (version 2); its BotDefinition ID
   is in local `SF_OPENAI_AGENTS_API_AGENT_ID`. Run `scripts/identity_preflight.py`
   to check the full service identity matrix.
3. Bridge and console images were rebuilt fully (`src/` and `config/` are baked in).
   Their deploy scripts source `deploy/aws_preflight.sh`. Build/deploy the
   harvest Lambda zip and obs MCP zip if its query copy changes. Verify the
   Dockerfile `COPY` paths and Python extras before pushing.
4. Run both scenarios cold and warm through the hosted console; verify no callback, answer attribution,
   action budget, session/turn IDs, idempotent second harvest, late usage,
   OTLP span rows, and dashboard session/trace drill-down. If reverse timing
   exceeds the action budget, keep it blocked per D123.
5. Update `plan/09-deployment-map.md` and architecture twins for the actual
   deployed estate. When the build is substantially done, add numbered WS35
   item lines in `plan/07-workstreams.md`, run Jira sync dry-run, then leave
   `--apply` to the operator unless expressly authorized.

## Validation so far

- `scripts/setup_openai_agents_api.py` dry run: model `gpt-5-mini`, config
  hash printed, no API call.
- New client/source focused tests, registry, obs tools and diagrams: 36 passed;
  the source/client tests after later coverage and ledger edits: 8 passed.
- `ruff check src scripts tests/unit/...` and `git diff --check`: passed.
- `uv build`: wheel and sdist succeeded; wheel includes both new modules.
- `arch_drawio.py build` and `stamp` succeeded for `obs-harvest` and
  `identity-and-secrets` after running draw.io Desktop outside the sandbox.
- Harvest Lambda zip build: succeeded; archive contains the new source,
  Salesforce OTel parser, Lambda handler, and `openai` SDK.
- The operator provisioned and locally configured a dedicated Agents API key.
  `config/credentials.yaml` now declares that key and the existing OpenAI key
  as separate no-expiry rows. `expiry_report.py --write` published a fresh
  snapshot to `lab_state/expiry`; hosted readback confirmed both rows as
  `no-expiry` / `declared`. Key values were not placed in the report.
- A read-only `beta.agents.list(limit=1)` request using the dedicated key
  succeeded before saved-agent creation.
- The first saved-agent create request rejected `gpt-5-mini` with HTTP 400:
  the model is not supported by Managed Agents. The saved definition now pins
  the documented `gpt-6-astra`; this is a second variable versus the SDK pair.
- The `gpt-6-astra` saved agent was created and read back successfully. Its ID
  and config hash were recorded in the local `.env` only. The OpenAI Agents API
  key is active; the separate read-only harvest key is still unconfigured.
- One general-research turn through `AgentsApiClient` completed live. Session
  list/readback returned an idle session; trace export returned one trace.
  A live `OpenAIAgentsSource` probe into a temporary SQLite store harvested
  one session, five events, and two OTLP spans, with history, usage, and trace
  coverage all `complete`. It temporarily used the runtime key for a read-only
  probe; the production harvest identity remains separate and unconfigured.
- The revised Agent Spec was explicitly approved. The reverse scenario has
  selectable account/research, create Case, update Case, and read-only control
  prompts in the Run page. `A2ALabUpdateCase` and its test were scaffolded
  locally. Salesforce Code Analyzer was attempted with the skill-required
  `--json` flag; this CLI version rejects that flag.
- The focused console/client/source suite passed 145 tests; Ruff, metadata XML
  parsing, and `git diff --check` passed after the selectable prompt change.
- The existing research-assistant run-as user was explicitly confirmed by the
  user. Salesforce CLI scaffolded the new authoring bundle, which passes
  `sf agent validate authoring-bundle --json` with zero warnings. Its Case
  update action uses the new Apex class. It is now deployed and previewed.
- Both directional Run pages have selectable prompts for account lookup and
  explicit Case actions. The saved OpenAI agent instructions were updated and
  read back to delegate requested Case writes once; its new config hash is in
  the local `.env` only. The forward write prompts await the Agentforce twin.
- A temporary Salesforce CLI access-token alias attempt was rejected by
  automatic approval review because it would persist a token in CLI state; no
  alias or token was stored. The user clarified that `.env`'s `SF_TARGET_ORG`
  is the production org alias for this project. It is already authenticated
  and matches `SF_MY_DOMAIN`. The global CLI target remains a different org,
  so lab commands must pass `--target-org "$SF_TARGET_ORG"` explicitly after
  loading `.env`.
- A check-only deployment of the new Apex class, test, updated factory, and
  permission set succeeded with zero component errors against `SF_TARGET_ORG`.
  Both `project deploy start --dry-run` and `project deploy validate` reported
  **zero Apex tests executed** despite `RunSpecifiedTests`; this validates
  compilation and metadata shape, not test behavior or coverage. No metadata
  was deployed.
- A check-only validation of the full five-component package, including the
  `AiAuthoringBundle`, also succeeded against `SF_TARGET_ORG`. The run-as user
  placeholder was rendered only for validation and restored afterward. Again
  zero tests ran. Scoped production deployment and activation await explicit
  user approval under `agentforce-generate`.

## Live deployment and validation (2026-12-01)

- Apex action, test, test factory, permission set, and authoring bundle deployed
  to `SF_TARGET_ORG`. The dedicated Agentforce twin is published and active at
  version 2. Its BotDefinition ID is stored only in local `.env`.
- Assignment automation moved created Cases to a queue, leaving the run-as
  user unable to update them. `A2ALabCreateFollowUpCase` now grants a manual
  edit share only on Cases its authorized user-mode insert just created.
  Salesforce `UserRecordAccess` readback then showed read/edit access. The
  follow-up user-mode update succeeded. The two Apex test classes passed 7/7.
- Live Agentforce preview confirmed account summary, Case create, Case update,
  and a read-only control. A combined CRM and outside-in question initially
  routed to general research; tightened routing sent it to account status,
  then invoked `ask_external_researcher` with the exact
  `openai-agents-api` target. The temporary HTTP 404 resolved after bridge
  deployment. Published version 2 also corrected an incorrect MCP expansion.
- Full bridge and console image rebuilds shipped the native client and live
  scenario cards. Bridge and console health endpoints returned HTTP 200.
  Direct OpenAI-to-Agentforce CRM lookup completed in 23.1 seconds with CRM
  attribution. The reverse published-agent turn completed in 44.6 seconds;
  its external action took 31.8 seconds and returned labeled synthetic demo
  research. Forward Case creation produced a Case number, and a subsequent
  update persisted High priority and Working status in Salesforce.
- The first multi-turn forward update returned the prior turn's answer because
  the managed session briefly reported idle before the new turn appeared.
  The client now waits for a distinct completed turn ID, filters answer items
  to that turn, and persists the completed turn ID in both ledger backends.
  A live retry returned the update result in 14.4 seconds. Focused Python
  tests passed 148/148; Ruff and diff whitespace checks passed.
- The harvest and MCP Lambda code was rebuilt and deployed. Agents API source
  collection remains blocked until a separate read-only
  `OPENAI_AGENTS_API_HARVEST_KEY` is placed in `.env` and the harvest secret is
  updated. The verification Lambda returned HTTP 200 and its source result was
  explicitly `blocked` with unknown coverage because that key is absent; the
  overall `ok` flag was false. The credentials report already has both OpenAI
  key rows.
- Hosted console `/api/scenarios` readback shows both cards `live` with three
  forward and four reverse selectable prompts. Both ECS services reached a
  completed rollout and HTTP 200 health. Hosted `/api/run` probes passed:
  forward CRM lookup in 23.9 s, reverse CRM plus synthetic research in 46.8 s,
  and two turns in one hosted forward conversation (18.1 s, 14.4 s) with the
  second answer correctly reflecting the second prompt. The full Salesforce
  identity preflight passed every configured caller, including `a2a_lab_openai`.
- Final full regression suite: **991 passed, 3 skipped, 6 deselected**. Full
  Ruff scan and `git diff --check` passed; `uv build` produced wheel and sdist.

No `handoff built` verb has been run. WS35 workstream lines and Jira sync still
await the final hosted console/harvest review.

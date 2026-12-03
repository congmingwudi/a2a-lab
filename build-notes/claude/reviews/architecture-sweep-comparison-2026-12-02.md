# Architecture sweep: Claude vs Codex, 2026-12-02

Runs compared (local logs, gitignored):
- **Codex:** `traces/workflows/architecture-sweep-2026-12-02T23-03-00Z.json`. Its
  remediation is `architecture-corrections-2026-12-02T23-31-51Z.json`, committed as `ad7dd59`.
- **Claude:** `traces/workflows/architecture-sweep-2026-12-03T00-18-42Z.json`, workflow
  run `wf_206bd3a5-81e`, run against the tree at `ad7dd59`. 134 agents, about 26 minutes.

## Scale and depth

| | Codex | Claude |
|---|---|---|
| Inventory | 1,039 assertions (line screen) | 79 assertions (claims judged likely to go stale) |
| Checked against primary evidence | ~12 (5 live reads + 7 stale) | 79, each with its own check agent, many with read-only AWS/MuleSoft calls |
| Verdicts | 7 stale, 5 accurate, 1,027 unverifiable | 8 stale, 71 accurate, 0 unverifiable |
| Refutation | same agent | a separate refuter per stale finding, default refuted (8 of 8 upheld) |

## Codex's 13 fixes: did they land?

Every area Codex fixed got an independent Claude verdict of **accurate**:
- MuleSoft broker stopped (L0.5)
- Harvest button invoke (L1)
- credential-locality exceptions (L4)
- public DNS hostnames (L5.5)
- obs harvest IAM row (L6)
- credential rotation (plan/10)
- the secrets/identity figure
- the customer-memory Agentforce path
- the OpenAI Agents API pair section
- the README hosted topology

So the remediation in `ad7dd59` holds up. None of the 13 came back stale.

## What Codex missed (Claude stale, all refuter-upheld)

| # | Surface | Stale claim | Codex verdict on the same line |
|---|---|---|---|
| 1 | plan/09 L0 estate | No OpenAI box for the provider-hosted Agents API agent (WS35/D123); "seven platforms" ambiguous | not inventoried as a claim |
| 2 | plan/09 L0.5 | "OpenAI's Responses API is read, not hosted on"; no bridge/console → saved-agent edges; "Seven places" should be eight | not inventoried |
| 3 | plan/09 L2 Path A | "bridge client timeout 45s" is a single number. targets.yaml sets 65 / 75 / 110 per target, and submit_poll is 100. strands-agentcore at 110 now *equals* the Apex ceiling | `plan/09:341` unverifiable |
| 4 | plan/09 L5 + L5.7 | Harvest source count is missing `openai-agents-api` | `plan/09:1104` unverifiable |
| 5 | plan/09 L6 "still on the laptop" | Faces row lists LangGraph `:8051-8053` as Fargate twins, but they are on Heroku. The tunnel config still routes bridge/console hostnames to localhost | `plan/09:1319` unverifiable |
| 6 | index.html OBS_HARVEST_DIAGRAM | Says nine sweep sources; the sweep now has ten | `index.html:4086` unverifiable |
| 7 | index.html BRIEF_META.observability | "The Agents API source reports blocked until its key and agent are configured", but it was configured and harvesting from 2026-12-01 | not inventoried |
| 8 | index.html memory scene 1 | `evidence: ["Verified", "Next build"]`, with a comment calling Agentforce the "next build". It was measured under WS33/D121 | not inventoried |

Codex's inventory **contained** four of the eight (#3–#6). Its path-existence
screen marked them unverifiable and never examined them. This is defect B in
`build-notes/claude/honesty-sweeps-b1-plan.md`: the line-screen inventory had
better coverage, but the screen did not audit. The other four (#1, #2, #7, #8) are
missing assertions, not lines. Each one is about something that should be on the
page and isn't, and a line-by-line inventory cannot find an absence.

Five of the eight have one root cause: WS35's OpenAI Agents API pair (deployed
2026-12-01) was appended as its own section of plan/09 and never folded into L0,
L0.5, L5 or the console copy.

## Workstream register

- Claude proposed and applied **WS6 in-progress → delivered** (U1/U2 shipped and
  live-verified 2026-07-24; U3–U6 not started, with no active build). The refuter
  upheld it. `config/workstream_status.yaml` row: `{status: delivered, updated: 2026-12-03}`.
  The date is the UTC date the run ended. Local time was still 2026-12-02 (MST).
- Neither run changed WS31, and both leave its register row at `delivered`. The
  WS31 items 4–7 underclaim is in plan/07, which architecture-sweep does not own.
  It is still open for the workstream-honesty corrections.
- Codex preserved WS6 at `in-progress`.

## Drawings

Claude found nothing to redraw (`arch_drawio.py` status clean after `ad7dd59`).
Fixes #1 and #2 will need the L0 / L0.5 twins redrawn when they are applied.

## Takeaway for honesty-sweeps-b1

The two methods fail in opposite ways, and each covers the other's gap:
- **Codex: wide inventory, shallow checks.** Fix it by actually auditing the
  lines it inventories (plan items 1–2).
- **Claude: deep checks on a narrower inventory.** It can miss lines, but it
  caught absences.

A useful Codex addition is a "component-coverage" pass: for each component in
the L6 table and `config/targets.yaml`, check that every level that should draw
it does.

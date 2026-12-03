export const meta = {
  name: 'workstream-honesty',
  description: 'Audit work-item state in plan/07-workstreams.md against build and measured evidence',
  whenToUse: 'After a build push or before a demo: catch workstream items whose recorded state has drifted from code, deploy, git and results',
  phases: [
    { title: 'Discover', detail: "run jira_sync's own parser to get the states the plan claims today" },
    { title: 'Audit', detail: 'one agent per workstream, each item state vs code / deploy / git / results' },
    { title: 'Verify', detail: 'adversarial refutation of each claimed drift — keep the claim if uncertain' },
    { title: 'Log', detail: 'persist the run to traces/workflows/ (gitignored)' },
  ],
}

// ── schemas ──────────────────────────────────────────────────────────────

// Discover returns only a small INDEX of workstreams — {ws, title, item_count}
// — NOT their items. The prior version echoed the entire parse_plan() output
// (many workstreams and items) back through a structured schema and the
// Discover agent reliably stalled producing that giant object. The states the
// audit compares against are still the parser's OWN computed claims (never a
// re-reading of the prose): each per-workstream Audit agent re-runs
// parse_plan() and reads its own slice, so no single agent ever round-trips all
// items. The parser is deterministic and fast, so small per-workstream parses
// are cheaper than one large echo. It reads only the repository plan.
const WS_INDEX = {
  type: 'object',
  required: ['workstreams'],
  properties: {
    workstreams: {
      type: 'array',
      items: {
        type: 'object',
        required: ['ws', 'title'],
        properties: {
          ws: { type: 'string', description: 'e.g. "WS8"' },
          title: { type: 'string' },
          item_count: { type: 'integer', description: 'len(items) — for the log line only' },
        },
      },
    },
  },
}

const WS_FINDING = {
  type: 'object',
  required: ['ws', 'epic_status_ok', 'items'],
  properties: {
    ws: { type: 'string' },
    // Does the verbatim status paragraph still describe reality? (e.g. "in
    // flight" on a workstream whose every item shipped.)
    epic_status_ok: { type: 'boolean' },
    epic_note: { type: 'string', description: 'why the status prose is or is not honest now' },
    items: {
      type: 'array',
      items: {
        type: 'object',
        required: ['n', 'summary', 'claimed_done', 'proposed_done', 'drift'],
        properties: {
          n: { type: 'integer' },
          summary: { type: 'string' },
          claimed_done: { type: 'boolean', description: 'the state the plan records today' },
          proposed_done: { type: 'boolean', description: 'the state the EVIDENCE supports' },
          // drift is either direction: an overclaim (claimed done, is not) OR an
          // underclaim (claimed not-done, evidence proves it shipped).
          drift: { type: 'boolean' },
          note: { type: 'string', description: 'one line: what the evidence shows' },
          evidence: {
            type: 'array',
            items: { type: 'string' },
            description: 'file:line, deploy script, commit sha, or plan/03 anchor',
          },
        },
      },
    },
  },
}

const VERDICT = {
  type: 'object',
  required: ['upheld', 'reason'],
  properties: {
    // upheld = the DRIFT is real: the plan's recorded state really is wrong and
    // a reader would be misled. Default false → keep the plan's claim, the
    // conservative direction (do not churn the plan on a maybe).
    upheld: { type: 'boolean' },
    reason: { type: 'string' },
  },
}

// ── Discover ─────────────────────────────────────────────────────────────
// Deterministic: the agent runs the existing plan item parser to inventory the
// recorded item states. D127 removed every live-board step from this workflow.
phase('Discover')
const found = await agent(
  'In this repo run, verbatim:\n' +
    "  uv run python -c \"import sys; sys.path.insert(0,'scripts'); import json, jira_sync; " +
    "print(json.dumps([{'ws': w['ws'], 'title': w['title'], 'item_count': len(w['items'])} " +
    'for w in jira_sync.parse_plan()]))"\n' +
    'That prints a small JSON array — one {ws, title, item_count} per workstream, NO items. ' +
    'Return {workstreams: <that array>} unchanged. Do NOT print or return the items themselves ' +
    '(the per-workstream audit re-reads those); do NOT sample or re-judge. You are a runner, ' +
    'not an auditor.',
  { schema: WS_INDEX, agentType: 'general-purpose', effort: 'low' },
)
log(`${found.workstreams.length} workstreams, ${found.workstreams.reduce((n, w) => n + (w.item_count || 0), 0)} work items to audit`)

// ── Audit → Verify ─────────────────────────────────────────────────────────
// One agent per workstream (matches insights-audit's per-insight fan-out): each
// item's evidence lives in a different place, so a per-workstream reader that
// gathers that evidence once is the honest unit. Verify runs per workstream only
// when it carries a drift, so a clean workstream costs one agent, not two.
const results = await pipeline(
  found.workstreams,
  w =>
    agent(
      `Audit workstream ${w.ws} of the A2A interop lab for DELIVERY honesty.\n` +
        'FIRST, get the plan\'s OWN computed claims for this workstream — run, verbatim:\n' +
        "  uv run python -c \"import sys; sys.path.insert(0,'scripts'); import json, jira_sync; " +
        `print(json.dumps(next(w for w in jira_sync.parse_plan() if w['ws']=='${w.ws}')))\"\n` +
        'That prints {ws, title, adrs, done, status, items:[{n, summary, state, done}]} for ' +
        `${w.ws} — this is the authoritative baseline (do NOT re-read the prose to guess states). ` +
        'For each item, claimed_done = that item\'s `done`, and its recorded state text is `state`. ' +
        'Also take the verbatim `status` paragraph from this output for the epic_status_ok check.\n' +
        'Decide proposed_done — ' +
        'the state the EVIDENCE supports — then set drift = (proposed_done !== claimed_done).\n' +
        'Evidence, in this order of authority:\n' +
        '(1) CODE/CONFIG — does the module, adapter, client, config entry or scenario the item ' +
        'names actually exist under src/ or config/ and do what the item claims?\n' +
        '(2) DEPLOY — an item claiming a HOSTED thing (a Fargate face, an AgentCore runtime, a ' +
        'Lambda, Agent Engine, Foundry, a federation) needs the deploy/ script or handler that ' +
        'creates it. Hosted-claim backed only by local code is NOT done.\n' +
        '(3) GIT — `git log --oneline` / `git show <sha>`: is there a commit that landed this? ' +
        'A commit sha or trace id in the state cell should resolve.\n' +
        '(4) MEASURED RUNS — an item claiming a number or a "measured" pass needs a recorded run ' +
        'in plan/03-results.md, a dated ADR in plan/00-decisions.md, or a measured subsection of ' +
        'plan/07 itself (later workstreams record numbers in the workstream doc — legitimate).\n' +
        'RULES, matching how this plan is kept honest:\n' +
        '• Be CONSERVATIVE. Only propose done=true when the evidence PROVES it shipped; only ' +
        'propose done=false when the evidence shows it is incomplete, blocked, or an operator ' +
        'action not yet taken. If the evidence is ambiguous, set proposed_done = claimed_done ' +
        '(no drift) — the plan gets the benefit of the doubt, we do not churn it on a maybe.\n' +
        '• "operator action", "blocked", "not started/done" are legitimately NOT done even if ' +
        'the surrounding code exists — an un-taken human step is real incompleteness.\n' +
        '• Also judge epic_status_ok: does the verbatim status paragraph still describe reality ' +
        '(e.g. "(in flight)" on a workstream whose every item shipped is dishonest)? Give the ' +
        'one-line fix in epic_note.\n' +
        'Cite file:line, a deploy script path, a commit sha, or a plan/03 anchor in evidence for ' +
        'every drift. A drift with no evidence is not a drift.',
      { phase: 'Audit', label: `audit:${w.ws}`, schema: WS_FINDING, agentType: 'general-purpose' },
    ),
  (f, w) => {
    if (!f) return f
    const drifted = (f.items || []).filter(it => it.drift)
    if (!drifted.length && f.epic_status_ok) return f // clean — no verify agent
    return agent(
      `Adversarially verify the claimed delivery drifts in workstream ${f.ws} — try to REFUTE ` +
        `each one, i.e. argue the plan's ORIGINAL recorded state was right after all.\n` +
        `Claimed drifts: ${JSON.stringify(drifted)}\n` +
        (f.epic_status_ok ? '' : `Claimed status-prose problem: ${f.epic_note}\n`) +
        'Re-gather the evidence YOURSELF — reread the cited files, re-run the cited git/deploy ' +
        'checks. A drift is upheld ONLY if the plan\'s state really is wrong and a reader would ' +
        'be misled; default upheld=false if uncertain (keep the plan as written). Judge the set ' +
        'as a whole: upheld=true iff at least one drift or the status-prose problem is real and ' +
        'material.',
      { phase: 'Verify', label: `verify:${f.ws}`, schema: VERDICT, agentType: 'general-purpose' },
    ).then(v => ({ ...f, upheld: v.upheld, verify_reason: v.reason }))
  },
)

const flat = results.filter(Boolean)
// A confirmed edit list: only drifts in workstreams whose verify pass upheld them.
// (A clean workstream never got a verify agent, so `upheld` is undefined there —
// and it has no drifts anyway, so it contributes nothing.)
const confirmed_drifts = flat
  .filter(f => f.upheld)
  .flatMap(f =>
    (f.items || [])
      .filter(it => it.drift)
      .map(it => ({
        ws: f.ws,
        item: `${f.ws}.${it.n}`,
        summary: it.summary,
        from: it.claimed_done ? 'done' : 'not done',
        to: it.proposed_done ? 'done' : 'not done',
        note: it.note,
        evidence: it.evidence || [],
      })),
  )
const epic_status_issues = flat
  .filter(f => f.upheld && !f.epic_status_ok)
  .map(f => ({ ws: f.ws, fix: f.epic_note }))

// D127: Jira is retired from active workstream management. The parser below
// still reads the plan's item shapes, but this workflow makes no board request.
// High-level dated status is reconciled by architecture-sweep; this one audits
// the detailed item claims and status prose only.
const artifact =
  `Audited ${flat.length} workstreams · ${confirmed_drifts.length} confirmed item-state drift(s) · ` +
  `${epic_status_issues.length} stale status paragraph(s). ` +
  `Apply verified corrections in plan/07, then review the high-level status in ` +
  `config/workstream_status.yaml (architecture-sweep).`
log(artifact)

const result = {
  audited: flat.length,
  confirmed_drifts,
  epic_status_issues,
  artifact,
}

// Persist this run to the gitignored archive (traces/ — never git). The workflow
// runtime has no fs and no clock, so a final agent stamps the time and writes it.
phase('Log')
await agent(
  'Persist this "workstream-honesty" workflow run to the gitignored run-log archive. ' +
    'Do EXACTLY these steps, nothing else:\n' +
    '1. Run bash: `mkdir -p traces/workflows && date -u +%Y-%m-%dT%H-%M-%SZ`\n' +
    '2. Use the timestamp it prints as TS.\n' +
    '3. Use the Write tool to create `traces/workflows/workstream-honesty-<TS>.json` with EXACTLY ' +
    'the content between the markers, verbatim (no edits, no reformatting, and drop the marker lines):\n' +
    '===BEGIN===\n' +
    JSON.stringify(result, null, 2) +
    '\n===END===\n' +
    'Reply with only the path you wrote.',
  { phase: 'Log', label: 'log-run', agentType: 'general-purpose', effort: 'low' },
)

return result

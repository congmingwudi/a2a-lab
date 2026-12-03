export const meta = {
  name: 'architecture-sweep',
  description: 'Check architecture claims and dated workstream status against deployed evidence',
  whenToUse: 'After a component or workstream changes: verify diagrams, console copy and workstream status reflect what actually shipped',
  phases: [
    { title: 'Inventory', detail: 'collect every architectural assertion — diagrams, Details panes, plan prose' },
    { title: 'Check', detail: 'one agent per assertion, against deploy scripts and live infrastructure' },
    { title: 'Verify', detail: 'adversarial refutation before anything is reported as wrong' },
    { title: 'Workstreams', detail: 'audit every dated status against plan, build and deploy evidence; verify proposed changes' },
    { title: 'Status update', detail: 'apply only verified status-register corrections in one edit pass' },
    { title: 'Drawings', detail: 'redraw + rebuild + restamp every draw.io twin whose mermaid moved on (D113)' },
    { title: '3D', detail: 'test, render and fact-check the 3D estate world and its tours (D129)' },
    { title: 'Log', detail: 'persist the run to traces/workflows/ (gitignored)' },
  ],
}

// WHY THIS IS SEPARATE FROM matrix-honesty-sweep.
//
// That sweep asks "does plan/02-matrix.md claim a cell the lab cannot back?" —
// its corpus is the matrix, its evidence is targets.yaml and recorded runs, and
// its failure mode is an OVERCLAIM about protocol support.
//
// This one asks "does any picture or panel describe a system that no longer
// exists?" — its corpus is diagrams and console copy, its evidence is deploy
// scripts and live AWS/GCP/Azure state, and its failure mode is DRIFT after a
// change that was itself correct. Folding them together would make both vaguer:
// one sweep with two evidence bases produces findings nobody knows how to act on.
//
// The pairing that matters is with the CLAUDE.md rule, not with the other sweep.
// The rule prevents drift at the moment of the change, while the author still
// remembers what moved. This catches what the rule missed, which is the only
// thing a periodic sweep can honestly claim to do.

const ASSERTIONS = {
  type: 'object',
  required: ['assertions'],
  properties: {
    assertions: {
      type: 'array',
      items: {
        type: 'object',
        required: ['where', 'claim', 'about'],
        properties: {
          where: { type: 'string', description: 'file + level/heading, e.g. "plan/09 L5.7" or "index.html OBS_ANALYST_DIAGRAM"' },
          claim: { type: 'string', description: 'what it asserts about how the lab is deployed or run' },
          about: { type: 'string', description: 'the component: a2alab-console, the brief watcher, the expiry collector, …' },
          surface: { type: 'string', description: 'plan | diagram | console-details | readme' },
        },
      },
    },
  },
}

const FINDING = {
  type: 'object',
  required: ['where', 'verdict', 'detail'],
  properties: {
    where: { type: 'string' },
    about: { type: 'string' },
    verdict: { type: 'string', description: 'accurate | stale | unverifiable' },
    detail: { type: 'string', description: 'what it says, what is actually true, and the evidence for the latter' },
    fix: { type: 'string', description: 'the specific edit — which file, which line, what it should say' },
  },
}

const DRAWIO_STATUS = {
  type: 'object',
  required: ['levels'],
  properties: {
    levels: {
      type: 'array',
      items: {
        type: 'object',
        required: ['level', 'drawn'],
        properties: {
          level: { type: 'string' },
          drawn: { type: 'boolean' },
          stale: { type: 'boolean' },
          missing_labels: { type: 'array', items: { type: 'string' } },
          svg_older_than_source: { type: 'boolean' },
        },
      },
    },
  },
}

const REDRAW = {
  type: 'object',
  required: ['level', 'redrawn', 'notes'],
  properties: {
    level: { type: 'string' },
    redrawn: { type: 'boolean', description: 'true once the .drawio matches the mermaid AND build succeeded' },
    notes: { type: 'string', description: 'what changed in the drawing, and anything you could not resolve' },
  },
}

const STAMPED = {
  type: 'object',
  required: ['stamped', 'checkOutput'],
  properties: {
    stamped: { type: 'array', items: { type: 'string' } },
    refused: { type: 'array', items: { type: 'string' }, description: 'levels stamp refused, with its reason' },
    checkOutput: { type: 'string', description: 'verbatim stdout of arch_drawio.py check' },
  },
}

const WORLD3D = {
  type: 'object',
  required: ['tests', 'shoot', 'drift'],
  properties: {
    tests: { type: 'string', description: 'pass/fail line of tests/unit/test_estate3d.py' },
    shoot: { type: 'string', description: 'last two lines of shoot.js output, or why it could not run' },
    drift: {
      type: 'array',
      items: {
        type: 'object',
        required: ['where', 'claim', 'actual', 'evidence'],
        properties: {
          where: { type: 'string', description: 'estate.js id, e.g. "FLOWS.fanout step 3" or "REGIONS.rg-eastus"' },
          claim: { type: 'string' },
          actual: { type: 'string' },
          evidence: { type: 'string', description: 'file + section that says otherwise' },
          fix: { type: 'string', description: 'exact replacement text, if any' },
        },
      },
    },
  },
}

const VERDICT = {
  type: 'object',
  required: ['stillWrong', 'why'],
  properties: {
    stillWrong: { type: 'boolean' },
    why: { type: 'string' },
  },
}

const WS_INDEX = {
  type: 'object',
  required: ['workstreams'],
  properties: {
    workstreams: {
      type: 'array',
      items: { type: 'object', required: ['ws', 'recorded'], properties: {
        ws: { type: 'string' }, recorded: { type: 'string' },
      } },
    },
  },
}

const WS_STATUS = {
  type: 'object',
  required: ['ws', 'recorded', 'proposed', 'drift', 'reason', 'evidence'],
  properties: {
    ws: { type: 'string' }, recorded: { type: 'string' }, proposed: { type: 'string' },
    drift: { type: 'boolean' }, reason: { type: 'string' },
    completed: { type: 'string', description: 'YYYY-MM-DD only if a source documents completion; otherwise empty' },
    evidence: { type: 'array', items: { type: 'string' } },
  },
}

const WS_STATUS_VERDICT = {
  type: 'object', required: ['upheld', 'reason'], properties: {
    upheld: { type: 'boolean' }, reason: { type: 'string' },
  },
}

const WS_STATUS_APPLIED = {
  type: 'object', required: ['updated', 'skipped'], properties: {
    updated: { type: 'array', items: { type: 'string' } },
    skipped: { type: 'array', items: { type: 'string' } },
  },
}

const EVIDENCE = `
Ground every judgement in what the repo and the clouds actually say, in this order:
  1. deploy/**/*.sh and deploy/**/*.py — what is CREATED, and where
  2. plan/09-deployment-map.md L6 — the code → deployment table
  3. live state, read-only: aws lambda get-function-configuration, aws ecs
     describe-services, aws scheduler list-schedules, aws events list-rules
  4. the code itself — an import, a subprocess call or a client construction
     says more about where something can run than any prose does
Never take one document as evidence for another: two docs can be wrong together,
and in this repo they usually drifted from the same change.
`.trim()

phase('Inventory')

const inventory = await agent(`
Inventory every ARCHITECTURAL ASSERTION in this repo — any statement about
where a component runs, what identity it uses, what it depends on, what
schedule fires it, or where its output is stored.

Look in:
  - plan/09-deployment-map.md — every level, including the mermaid sources
  - plan/05-observability.md, plan/01-architecture.md, plan/10-operations.md
  - config/diagrams.yaml
  - src/console/static/index.html — the *_DIAGRAM constants and every Details
    pane (BRIEF_META[].details, obsDashboardDetailsHtml, credsDetailsHtml,
    obsPipelineHtml). These are PUBLISHED copy: the console shows them to
    visitors, so a stale one is the console asserting something false.
  - README.md — the "Where it actually runs" section

Do NOT inventory docs/architecture/*.drawio or src/console/static/arch/*.svg:
they are draw.io twins of the plan/09 mermaid (D113), and their drift from it
is checked MECHANICALLY by the Drawings phase (scripts/arch_drawio.py), not
by judgement.

One entry per assertion, not per file. Prefer assertions that could plausibly go
stale: hosting, identity, schedule, storage, manual-vs-automatic. Skip pure
rationale ("why we chose X") — that is history and stays true.
`, { schema: ASSERTIONS, label: 'inventory' })

const assertions = (inventory && inventory.assertions) || []
log(`${assertions.length} architectural assertions to check`)

const findings = await pipeline(
  assertions,
  a => agent(`
Check ONE architectural assertion against reality.

WHERE: ${a.where}
SURFACE: ${a.surface || 'unknown'}
ABOUT: ${a.about}
CLAIMS: ${a.claim}

${EVIDENCE}

Decide: accurate | stale | unverifiable.

"stale" means the lab has MOVED ON and this still describes the old shape — a
component that has been hosted still called local, a manual step that now runs
on a schedule, a store that changed, an identity that changed. That is the
failure this sweep exists for.

"unverifiable" is a real answer when the evidence is not in the repo and you
cannot read the live state. Say so rather than guessing.

If stale, the fix must name the file and what the line should say instead.
`, { schema: FINDING, label: `check:${a.about}`.slice(0, 48), phase: 'Check' }),

  // Verify immediately, per assertion — a wrong "stale" finding sends someone
  // to edit a document that was right, which is worse than saying nothing.
  f => {
    if (!f || f.verdict !== 'stale') return f
    return agent(`
Try to REFUTE this claim of staleness. Default to refuted=true if uncertain.

CLAIMED STALE: ${f.where} — ${f.detail}

${EVIDENCE}

Refute it if: the document is describing a deliberately-kept local path (a
fallback, a dev loop, a fresh-checkout route); or the "current" behaviour you
would assert is itself only planned; or the assertion is about intent rather
than deployment. Confirm it only if a specific deploy script, live resource or
import proves the document describes something that is no longer how it works.
`, { schema: VERDICT, label: `verify:${(f.about || '').slice(0, 32)}`, phase: 'Verify' })
      .then(v => ({ ...f, confirmed: v ? v.stillWrong : false, refutation: v && v.why }))
  },
)

const flat = findings.filter(Boolean)
const stale = flat.filter(f => f.verdict === 'stale' && f.confirmed)
const unverifiable = flat.filter(f => f.verdict === 'unverifiable')

log(`${stale.length} confirmed stale · ${unverifiable.length} unverifiable · ${flat.length - stale.length - unverifiable.length} accurate`)

// D127: the console's dated workstream register is the active delivery view.
// Audit it as part of this sweep, with a separate evidence basis from the
// architectural assertions above. Never infer "complete" from Jira story
// arithmetic or from code merely existing; delivery and exit evidence matter.
phase('Workstreams')
const wsIndex = await agent(
  'From the repo root, list every `## WS<n> —` heading in plan/07-workstreams.md ' +
    'and its current `status` in config/workstream_status.yaml. Return only ' +
    '{workstreams:[{ws,recorded}]} sorted numerically; use recorded="missing" ' +
    'when a heading has no register row. Do not read or call Jira.',
  { schema: WS_INDEX, label: 'workstream-index', agentType: 'general-purpose', effort: 'low' },
)
const wsReviews = await pipeline(
  (wsIndex && wsIndex.workstreams) || [],
  w => agent(`
Audit the HIGH-LEVEL status of ${w.ws}, recorded as ${w.recorded}.
Read its exact section in plan/07-workstreams.md, its row in
config/workstream_status.yaml, relevant code/config, deploy record and measured
results in plan/03-results.md. Do not call Jira or count Jira stories.

Choose one status: complete = agreed scope closed; delivered = usable result
shipped but a named follow-up or exit check remains; in-progress = active build;
blocked = external entitlement, decision or dependency prevents completion;
superseded = remaining scope transferred to a named successor workstream.
If evidence is ambiguous, preserve the recorded status. A missing row is drift.
Only propose a completion date when a dated source proves it; never use today's
audit date as a substitute for an unknown historical completion date.
Set drift=true only when a change is supported, and cite exact file/section or
recorded run for every proposed change. Report reason and evidence.
`, { schema: WS_STATUS, label: `ws-status:${w.ws}`, phase: 'Workstreams', agentType: 'general-purpose' }),
  f => {
    if (!f || !f.drift) return f
    return agent(`
Try to refute this workstream status change. Re-read the cited evidence and the
workstream's explicit exit criteria. A shipped core with an open required exit
check is delivered, not complete; a deferred future experiment is not
automatically a blocker for a deliberately narrower completed scope.
Proposal: ${JSON.stringify(f)}
Default upheld=false when uncertain. Do not edit files or call Jira.
`, { schema: WS_STATUS_VERDICT, label: `verify-ws:${f.ws}`, phase: 'Workstreams', agentType: 'general-purpose' })
      .then(v => ({ ...f, upheld: !!(v && v.upheld), verification: v && v.reason }))
  },
)
const wsCorrections = wsReviews.filter(f => f && f.drift && f.upheld)
let wsApplied = { updated: [], skipped: [] }
if (wsCorrections.length) {
  phase('Status update')
  wsApplied = await agent(`
Apply ONLY these verified high-level workstream status corrections to
config/workstream_status.yaml, in one edit pass:
${JSON.stringify(wsCorrections)}

Re-read each row immediately before editing. Preserve all other fields and
workstreams. Set updated to today's UTC calendar date for a changed row. Set
completed only when the verified proposal includes a documented date; leave an
unknown completion date empty. If the source changed since review or the
correction is ambiguous, skip it and report why. Do not edit plan item states,
call Jira, or deploy the console. Validate YAML after editing and return the
updated and skipped WS ids. The console image needs a separate full rebuild to
publish these file changes.
`, { schema: WS_STATUS_APPLIED, label: 'apply-workstream-status', phase: 'Status update', agentType: 'general-purpose' })
}

log(`workstreams: ${(wsIndex?.workstreams || []).length} checked · ${wsCorrections.length} verified corrections · ${(wsApplied?.updated || []).length} applied`)

// THE DRAWINGS (D113). The phases above REPORT drift in the mermaid and copy —
// they do not edit plan/09, because a "stale" verdict is a judgement and the fix
// belongs to whoever owns the change. The draw.io twins are different: they have
// no facts of their own, only a layout of the mermaid's, so "does the drawing
// match the CURRENT mermaid?" is mechanical and safe to act on. Whatever the
// mermaid now says (fixed by hand after a previous sweep, or by the CLAUDE.md
// rule at change time), the drawing is redrawn to say the same.
//
// Redraws run in parallel — each touches only its own .drawio and .svg. Stamping
// is ONE agent at the end: `stamp` read-modify-writes the shared manifest.json,
// and parallel stamps would drop each other's entries.
phase('Drawings')
const dstatus = await agent(
  'Run `uv run python scripts/arch_drawio.py status --json` from the repo root and return its ' +
    'JSON array as `levels`, verbatim. Do nothing else.',
  { schema: DRAWIO_STATUS, label: 'drawio-status', agentType: 'general-purpose', effort: 'low' },
)
const dlevels = (dstatus && dstatus.levels) || []
const needs = dlevels.filter(
  l => l.drawn && (l.stale || (l.missing_labels || []).length || l.svg_older_than_source),
)
const undrawn = dlevels.filter(l => !l.drawn).map(l => l.level)
log(`drawings: ${needs.length} to redraw · ${undrawn.length} undrawn (mermaid-only)`)

const redraws = await parallel(
  needs.map(l => () =>
    agent(`
Bring ONE draw.io drawing back in line with its mermaid source.

${l.kind === 'figure' ? 'FIGURE' : 'LEVEL'}: ${l.level}
STATUS: ${JSON.stringify(l)}

1. Read docs/architecture/STYLE.md — the style contract (incl. "Console figures", D114). Follow it exactly.
2. ${l.kind === 'figure'
    ? `The source of facts is this figure's mermaid — print it with
   \`PYTHONPATH=src uv run python -c "from console.figures import all_figures; print(all_figures()['${l.level}'])"\`.
   Read docs/diagrams/${l.level}.drawio.`
    : `Read the "## ${l.level} —" level of plan/09-deployment-map.md; its FIRST mermaid
   fence is the source of facts. Read docs/architecture/${l.level}.drawio.`}
3. Edit the .drawio so it carries exactly the mermaid's nodes, edges, edge labels
   and subgraph titles — add what is new, REMOVE what the mermaid no longer has,
   relabel what changed. Preserve the existing hand layout wherever the facts did
   not change: this is a redraw of a diff, not a fresh drawing.
${(l.missing_labels || []).length ? `   The checker reports these mermaid labels missing from the drawing: ${JSON.stringify(l.missing_labels)}
` : ''}4. Render and LOOK: \`drawio -x -f png -s 1 -b 10 -o /tmp/arch-${l.level}.png ${l.kind === 'figure' ? 'docs/diagrams' : 'docs/architecture'}/${l.level}.drawio\`,
   then Read the PNG. Fix overlaps, clipped labels, edges crossing nodes. Look again.
5. \`uv run python scripts/arch_drawio.py build ${l.level}\`
6. \`uv run python scripts/arch_drawio.py status --json\` — confirm missing_labels is
   empty for ${l.level}. (It will still say stale: stamping happens after you.)

Do NOT run \`stamp\`. Do NOT edit the mermaid source or any file other than
${l.kind === 'figure'
  ? `docs/diagrams/${l.level}.drawio and src/console/static/diagrams/${l.level}.svg (build also
updates that figure's svg_sha256 in static/diagrams/manifest.json — expected).`
  : `docs/architecture/${l.level}.drawio and src/console/static/arch/${l.level}.svg.`}
If the mermaid itself looks wrong, say so in notes — the drawing follows it anyway.
`, { schema: REDRAW, label: `redraw:${l.level}`, phase: 'Drawings', agentType: 'general-purpose' }),
  ),
)
const redrawn = redraws.filter(r => r && r.redrawn).map(r => r.level)

let stampResult = null
if (redrawn.length) {
  stampResult = await agent(
    `Run from the repo root, in order:\n` +
      `1. \`uv run python scripts/arch_drawio.py stamp ${redrawn.join(' ')}\` — if it refuses a ` +
      `level, re-run stamp for the remaining levels one by one so one refusal does not block the rest.\n` +
      `2. \`uv run python scripts/arch_drawio.py check\`\n` +
      `Report which levels were stamped, which were refused (with the reason it printed), and the ` +
      `verbatim stdout of check. Change no files yourself.`,
    { schema: STAMPED, label: 'drawio-stamp', phase: 'Drawings', agentType: 'general-purpose', effort: 'low' },
  )
}

// THE 3D WORLD (D129). estate.js is hand-written narration of the same estate
// the levels draw, so it drifts the same way. The unit test pins its MECHANICAL
// claims (ids resolve, nothing blocked drawn live); this agent checks the
// judgement ones — regions vs plan/09, step captions vs plan/03 measurements,
// status vs workstream_status — and renders every view and tour step. Like the
// claims phases it REPORTS; it does not edit estate.js.
phase('3D')
const world3d = await agent(`
Check the 3D estate world (src/console/static/estate3d/, D129). Read its README.md first.

1. \`uv run pytest tests/unit/test_estate3d.py -q\` — report the summary line.
2. \`PYTHONPATH=src uv run python -m console.estate3d /tmp/a2a-estate-3d.html\`, then run
   shoot.js as its header says (needs playwright-core: \`npm i --prefix /tmp/est3d-pw playwright-core\`
   if NODE_PATH has none). Report its last two lines. Read 4-5 screenshots (overview, regions, two
   tour steps, one close card) and note overlapping or clipped labels as drift.
3. \`node scripts/estate3d_facts.mjs\` and compare, read-only:
   - every PLATFORMS[].rg and SITES[] region against plan/09-deployment-map.md;
   - every FLOWS[].steps[].x that quotes a number (seconds, rows, counts) against plan/03-results.md;
   - every room/platform status (live/onhold/planned) against config/workstream_status.yaml,
     config/targets.yaml status and plan/07 — on hold or blocked work must not be drawn live;
   - every step's chip (verified/unverified/waiting/limit/next) against its evidence field;
   - a hosted component in the plan/09 L6 table with no block or room in the world.
Report each mismatch in drift with the exact estate.js location and a replacement.
Change no files.
`, { schema: WORLD3D, label: 'world3d', phase: '3D', agentType: 'general-purpose' })
log(`3d: ${(world3d && world3d.drift || []).length} drift · ${world3d ? world3d.tests : 'no result'}`)

const result = {
  world3d,
  stale: stale.map(f => ({ where: f.where, about: f.about, detail: f.detail, fix: f.fix })),
  unverifiable: unverifiable.map(f => ({ where: f.where, detail: f.detail })),
  checked: flat.length,
  workstreams: {
    checked: (wsIndex && wsIndex.workstreams || []).length,
    corrections: wsCorrections,
    applied: wsApplied,
    needsConsoleRebuild: !!(wsApplied && wsApplied.updated && wsApplied.updated.length),
  },
  drawings: {
    redrawn: (stampResult && stampResult.stamped) || [],
    refused: (stampResult && stampResult.refused) || [],
    failed: redraws.filter(r => r && !r.redrawn).map(r => ({ level: r.level, notes: r.notes })),
    undrawn,
    notes: redraws.filter(Boolean).map(r => ({ level: r.level, notes: r.notes })),
    check: stampResult ? stampResult.checkOutput : 'nothing to redraw',
  },
}

// Persist this run to the gitignored archive. traces/ (never git) is the right
// home: a finding here can quote live ARNs / account ids from the cloud-state
// evidence above, which CLAUDE.md forbids committing. The workflow runtime has
// no fs and no clock, so a final agent stamps the time and writes the file.
phase('Log')
await agent(
  'Persist this "architecture-sweep" workflow run to the gitignored run-log archive. ' +
    'Do EXACTLY these steps, nothing else:\n' +
    '1. Run bash: `mkdir -p traces/workflows && date -u +%Y-%m-%dT%H-%M-%SZ`\n' +
    '2. Use the timestamp it prints as TS.\n' +
    '3. Use the Write tool to create `traces/workflows/architecture-sweep-<TS>.json` with EXACTLY ' +
    'the content between the markers, verbatim (no edits, no reformatting, and drop the marker lines):\n' +
    '===BEGIN===\n' +
    JSON.stringify(result, null, 2) +
    '\n===END===\n' +
    'Reply with only the path you wrote.',
  { phase: 'Log', label: 'log-run', agentType: 'general-purpose', effort: 'low' },
)

return result

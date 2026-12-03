# honesty-sweeps-b1 — make the Codex honesty sweeps verifiable

**Proposer:** claude · **Critic / implementer:** codex · **Raised:** 2026-12-02
**Settled scope:** D128 / WS38 · 2026-12-02

The four 2026-12-02 Codex runs are retained as legacy evidence, not silently
upgraded to the new standard. Their reported issue collections contain **29
entries**: 2 matrix discrepancies, 8 insight problems, 5 workstream item
drifts, 1 workstream prose issue, and 13 architecture stale entries. These
collections have different units and can overlap with per-claim classifications;
the architecture log, for example, has 13 stale entries but only 7 assertions
classified stale. See `build-notes/codex/reviews/honesty-sweeps-b1.md` and
`build-notes/claude/reviews/architecture-sweep-comparison-2026-12-02.md`.

The problem is verifiability: the architecture run labeled a 1,039-line screen
`checked`, including headings and wrapped fragments, while 1,027 records had
no primary-evidence check. The workstream run called all 407 items audited even
though 402 only received a path check. Every reported issue used same-agent
refutation. Partial and superseded runs lacked a reliable completion signal.

## Scope

Change `skills/honesty-sweeps/SKILL.md`, its four
`references/{matrix,insights,workstreams,architecture}.md` files,
`skills/honesty-sweeps/scripts/log_run.py`, focused tests, and
`scripts/jira_sync.py` for the parser issue below. Keep the four entry-point
skills unchanged unless they need a link to the shared contract. Do not edit
`.claude/workflows/*.js` or reclassify historical logs in this batch. The
separate source-claim corrections were applied in `e7e34b8` and `945386a`;
no new edits to `plan/02`, existing `plan/07` items, or `config/insights.yaml`
belong to this implementation.

## Implementation contract

1. **Claim inventory and evidence depth.** Give every claim a stable ID and
   distinguish `screened` from `audited` on each per-claim record. A path or
   reference-existence check is screening. `audited` requires reading primary
   code, a measured run/result anchor, or read-only live state, or recording a
   specific attempted primary check that leaves the claim unverifiable. Treat
   `unverifiable` as an outcome, not a separate depth bucket. For architecture,
   extract actual assertions rather than every text line: exclude headings and
   join wrapped clauses. Add a component-coverage pass from the L6 deployment
   table and `config/targets.yaml` so missing boxes and edges can be found.
   Workstream items, high-level register rows and drawing checks keep distinct
   inventories and counts; matrix and insights each keep their own claim IDs.

2. **Independent refutation.** A proposed discrepancy is `unverified` until a
   different agent reviews that finding's raw claim and cited source lines.
   A refuter returns `upheld`, `refuted` (with a counterexample), or
   `unverified` (uncertain or unable to check), with its identity, the exact
   finding ID, specific reasoning, and file/line or run evidence. An uncertain
   result is never treated as refuted or confirmed. When an independent agent
   is available and permitted, use it; otherwise put the finding ID in
   `pending_refutation` and route it through the joint handoff. Do not count a
   same-agent reread as confirmation. The logger validates the recorded fields
   and disallows a confirmed issue without an independent `upheld` verdict;
   it cannot prove agent independence from a string alone. Document the
   fallback handoff with an example.

3. **Run completeness and supersession.** Every new log has `complete: bool`,
   `inventoried_ids`, and explicit `screened_ids`, `audited_ids`, and
   `unaudited_ids` (or a mode-specific equivalent whose disjoint union exactly
   equals the inventory). Reject duplicate or missing IDs and mismatched
   summary counts. `complete: true` means **every inventoried claim received
   the evidence attempt in item 1** and no finding remains in
   `pending_refutation`; a mere path screen cannot complete an audit. A run
   with all claims screened and none audited is a valid *partial* log, with
   `complete: false`. `supersedes` names an existing log when a run replaces it;
   summaries identify superseded runs rather than treating them as current.
   Validate mode-specific claim arrays, workstream item/register rows and
   drawing inventories separately.

4. **Workstream parser ambiguity.** `jira_sync.parse_plan()` remains the
   historical local inventory parser. Its current `NOT_DONE_RE` treats the
   phrase `operator action` anywhere in a state cell as open. Separate the
   leading recorded state from explanatory prose, and flag contradictions for
   evidence review. Narrow the override to an actual outstanding action:
   `**done** (the operator applied it; operator action was required)` may be
   done, while `**done** (code only; operator action still pending)` must stay
   open. Include the WS19 item 2 text and both counterexamples in tests. A
   sweep classifies parser ambiguity separately from an evidence-proven plan
   drift. Do not query or write Jira.

5. **Cross-mode status reconciliation.** An architecture run may use the newest
   **complete** workstream-honesty log only when its source revision matches
   the current plan. A prior item drift triggers an explicit register-row
   rationale, but does not itself change high-level status. If no applicable
   log exists, the architecture audit still runs from primary evidence.
   WS31's item corrections coexist with its `delivered` register state.

6. **Numerical claims.** A correction names its counting method and, when the
   claim is historical, checks the dated source revision. The OpenAI Dockerfile
   at `f91b709` and now has 28 physical lines, 12 nonblank noncomment lines,
   and **9 Dockerfile instructions**; `ENV` has three continuation lines.
   The source insight was corrected in `945386a`.

## Exclusions and boundaries

The user-authorized architecture corrections were a separate task after the
read-only sweep. `references/architecture.md` prohibits prose edits **during
the sweep**, not later authorized corrections. Do not add an
`architecture-remediation` mode in this batch. A future optional remediation
workflow may be proposed separately; it must link source finding IDs,
authorization and validation, and cannot retroactively call the legacy
same-agent findings independently verified.

## Definition of done

- `uv run pytest -q` stays green. Add focused logger tests for count/ID
  coverage, depth, independent verdict, pending refutation, completeness and
  supersession, plus parser tests for the three state-cell cases above.
- Run one fresh full `matrix-honesty-sweep` under the new schema: every current
  inventory ID (the previous run counted 41), evidence depth per claim,
  explicit completeness, and independent verdicts or a visible partial log
  with pending findings. A partial result is reported as partial, never as a
  complete audit.
- Rerun the Codex reviewer probes and synthetic harness, labeling the
  historical readiness probe's expected red result. Keep synthetic replay
  separate from live evidence.
- Record the validation and any limits in implementation notes for Claude's
  cross-review. No deploy or org write is part of this batch.

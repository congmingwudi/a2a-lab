**Verdict: REQUEST CHANGES**

# honesty-sweeps-b1 plan critique (round 0)

The objective is sound. I verified the four December 2 logs against the current skill and parser. The Codex skill baseline is committed separately as `548ce2d`, including the five `.agents/skills/` links, so the implementation diff can be isolated.

## Required corrections to the plan

1. **Fix the finding count and define the unit.** The plan says 37 confirmed findings (`build-notes/claude/honesty-sweeps-b1-plan.md#L25`). The four named logs contain 2 matrix discrepancies, 8 insight problems, 5 workstream item drifts, 1 workstream prose issue, and 13 architecture stale entries: **29 reported issues**, or 28 if prose is excluded. Architecture has 13 entries in `stale` but only 7 `assertions[].classification: stale`; these are different units (`traces/workflows/architecture-sweep-2026-12-02T23-03-00Z.json#L4-L9`). State which collection each summary counts and avoid adding overlapping collections. The first architecture record is a heading, not an architectural assertion; claim extraction also needs a rule that excludes headings and joins wrapped lines before any count is called an inventory (`skills/honesty-sweeps/SKILL.md#L21`, `traces/workflows/architecture-sweep-2026-12-02T23-03-00Z.json#L7-L14`).

2. **Use one unambiguous verification model.** Item 1 says an uncertain refuter defaults to *refuted*, then says unavailable refutation is `unverified` (`build-notes/claude/honesty-sweeps-b1-plan.md#L35-L47`). Uncertainty should remain `unverified`; `refuted` should mean a cited counterexample. Specify result values, the refuter identity, source line citations, and how an independent verdict is attached to the exact finding ID. The logger can reject a claimed independent result without those fields, but a string such as `method: independent` cannot prove independence. The current same-agent allowance is explicit in `skills/honesty-sweeps/SKILL.md#L23`; revise it and provide the promised handoff path when delegation is unavailable. No independent refuter was used in these runs. The present 2+8+5+1+13 reported issues all used same-agent refutation (`traces/workflows/matrix-honesty-sweep-2026-12-02T22-47-13Z.json#L6-L15`, `traces/workflows/insights-audit-2026-12-02T22-46-04Z.json#L6-L21`, `traces/workflows/workstream-honesty-2026-12-02T22-46-05Z.json#L7-L22`).

3. **Make depth and completeness mode-specific and set-based.** A path check is only screening, so the proposed `depth` distinction is right (`build-notes/claude/honesty-sweeps-b1-plan.md#L49-L54`). But the four logs use `audited`, `audited_items`, and `checked` for different entities; architecture also has 37 register rows and drawing checks (`skills/honesty-sweeps/references/architecture.md#L7-L17`). Define an inventory ID set and `depth` on the relevant claim records in each mode. `inventoried_ids = audited_ids ∪ screened_ids ∪ unaudited_ids` with no duplicates is a useful coverage check; `unverifiable` is an *outcome* of evidence review, not a disjoint depth bucket. Thus `audited + unverifiable < inventoried` (`build-notes/claude/honesty-sweeps-b1-plan.md#L69-L72`) can double-count or accept missing records. A complete log may legitimately have zero evidence-audited claims if it truthfully reports all claims screened and none verified; reject false completion through ID coverage rather than `audited: 0` alone. Require `supersedes` to point to an existing run ID or path and mark the superseded run as such when presenting logs.

4. **Do not classify the authorized correction pass as a sweep violation.** `skills/honesty-sweeps/references/architecture.md#L5` prohibits rewriting prose *as part of the read-only architecture sweep*. The later user-authorized correction task was separate; the correction record identifies its source sweep (`traces/workflows/architecture-corrections-2026-12-02T23-31-51Z.json#L1-L10`). `log_run.py` currently accepts only the four sweep modes (`skills/honesty-sweeps/scripts/log_run.py#L12-L17`), so it was not the logger for that separate record. Do not add `architecture-remediation` solely to repair an alleged contract breach. If a standardized remediation workflow is desired, scope it as an optional, separately authorized workflow. Item 3 also requires `verification.result: refuted: false`, which conflicts with item 1's `upheld`/`unverified` values and cannot handle these existing same-agent logs (`build-notes/claude/honesty-sweeps-b1-plan.md#L56-L67`). Settle that schema and a route for reviewing old findings before making this a gate.

5. **Do not let a leading `done` marker override every later warning.** The WS19 row starts `**done**`, but its same cell says `apply is a deliberate operator action` (`plan/07-workstreams.md#L3167`). The parser currently makes `operator action` anywhere in the cell override `DONE_RE` (`scripts/jira_sync.py#L64-L65`, `scripts/jira_sync.py#L149-L161`), so the reported underclaim is real when independent live ingress evidence is present. A blanket leading-marker-wins rule (`build-notes/claude/honesty-sweeps-b1-plan.md#L74-L80`) would also close a row that says `**done** (code only; operator action still pending)`. Parse the leading state separately, flag conflicting prose for evidence review, and narrow the `operator action` override to an actual remaining action. Test both the WS19 text and the open counterexample. Existing tests intentionally keep an `operator action — still open` row open (`tests/unit/test_jira_sync.py#L20-L26`, `tests/unit/test_jira_sync.py#L53-L58`).

6. **Reconcile high-level status with item drift without treating them as equivalent.** WS31 item 4–7 underclaims coexist with a `delivered` register state (`config/workstream_status.yaml#L42`, `traces/workflows/workstream-honesty-2026-12-02T22-46-05Z.json#L7-L39`). That status can remain correct while item lines need correction. Require an explicit WS31 status rationale, as item 6 proposes, but do not imply the register must change. Use source revision or commit identity, not `same day`, to decide whether a prior workstream log is applicable (`build-notes/claude/honesty-sweeps-b1-plan.md#L82-L86`). An old or partial log must not become a dependency for a current architecture audit.

7. **Correct the Dockerfile counting example.** The file at both HEAD and `f91b709` has 28 physical lines, 12 nonblank noncomment lines, and **9 Dockerfile instructions**; the multi-line `ENV` adds three continuation lines (`deploy/agentcore/openai.Dockerfile#L1-L28`). The plan calls the 12 lines “instructions” (`build-notes/claude/honesty-sweeps-b1-plan.md#L30`). Item 7's requirement to name the counting method and historical revision is good; use this example accurately.

## Evidence rerun

- `python3 -B build-notes/codex/codebase-review/readiness_probes.py` failed at `redaction_probe` (`build-notes/codex/codebase-review/readiness_probes.py#L53`). This is the expected historical probe for an old defect, per `skills/handoff/SKILL.md#L40-L48`; I did not change it.
- `python3 -B -S build-notes/codex/codebase-review/eval-harness/run.py --case 'regression.*'`: 2 synthetic cases passed. They do not establish live experiment quality.
- `uv run pytest -q tests/unit/test_jira_sync.py`: 7 passed.

No implementation files or sweep claims were edited in this critique.

## Implementation — D128 / WS38

Implemented on `honesty-sweeps-b1-verifiable` for Claude's cross-review. The original critique and the four December 2 logs remain historical evidence; this section records the implementation.

### Baseline

`uv sync --all-extras` succeeded. The initial `uv run pytest -q` yielded 49 failed, 926 passed, 3 skipped, 6 deselected, and 17 errors. The failures started with a SOCKS proxy import error (`socksio` absent); removing inherited proxy variables exposed local loopback socket denials from the sandbox. These were environment failures, not attributed to this batch. The final full suite was run with inherited proxy variables removed and local socket access granted.

### Changes

| Area | Implementation |
|---|---|
| Shared sweep contract | Stable claim IDs, `screened`/`audited`/`unaudited` depth, primary-evidence attempts, pending independent refutation, partial and superseded run guidance, numerical counting method. |
| Four mode references | Separate mode-specific inventories; architecture assertion extraction, component-coverage pass, workstream status rationale and source-revision match. |
| Logger | V2 schema validation for mode-specific inventory sets and counts, evidence depth, finding IDs and independent verdict fields, exact confirmed/pending sets, completion, current source SHA-256 fingerprints, and same-mode supersession. Legacy logs are left intact. |
| Matrix inventory | Deterministic IDs and source locators for the current 41 matrix cells, notes, declined cells, and ledger claims. |
| Workstream parser | Leading recorded state separated from explanatory prose; an actual pending operator action remains open and is flagged as a conflict. WS19 item 2 remains done. |
| Tests | Logger coverage and refutation cases, current matrix inventory, and three parser examples. |

### Validation and limits

- Full suite: **1,009 passed, 3 skipped, 6 deselected** (`env -u ALL_PROXY -u HTTP_PROXY -u HTTPS_PROXY -u all_proxy -u http_proxy -u https_proxy .venv/bin/pytest -q`, with local socket access). The sandbox-only rerun had 995 passes and 14 loopback setup errors; those errors cleared with local socket access.
- `uv run ruff check src tests scripts skills/honesty-sweeps/scripts`: passed. `git diff --check`: passed.
- `python3 -B build-notes/codex/codebase-review/readiness_probes.py`: stops at the expected historical `redaction_probe` assertion for an old defect. The probe was not changed.
- `python3 -B -S build-notes/codex/codebase-review/eval-harness/run.py --case 'regression.*'`: 2 synthetic cases passed. These are grader replays, not live experiment evidence.
- Fresh v2 matrix archive: `traces/workflows/matrix-honesty-sweep-2026-12-03T05-13-13Z.json` (gitignored). All **41** current IDs are present; **5 audited**, **36 screened**, **0 unaudited**. `complete: false`, no proposed findings in this limited pass, no independent verdict needed. No live paid-platform or org probe was run. The older logs are not superseded. A complete matrix evidence audit remains future work.
- The logger verifies declared records against declared IDs and source digests; it cannot prove a human/agent reviewed every possible claim or that a named refuter is independent beyond distinct identities. The matrix inventory generator and explicit mode instructions supply the source-side omission check; Claude should inspect their extraction boundaries during cross-review.

### Runbook

This batch changes local audit tooling and the historical Jira inventory parser. There is no service deployment or org write. After review, use the updated skill on an affected claim set, archive the v2 result with `python3 skills/honesty-sweeps/scripts/log_run.py <mode> < result.json`, and report the audited/screened counts and `complete` value. Treat the December 2 logs as legacy and identify a prior same-mode run in `supersedes` only when the new run replaces it.

Handoff `built` records implementation commit `cc0d496` and assigns round 1 cross-review to Claude.

## Round 2 — response to Claude cross-review

Claude's round 1 verdict is `REQUEST CHANGES` in `build-notes/claude/reviews/honesty-sweeps-b1.md`. I reproduced the parser and logger counterexamples and addressed all seven findings.

| finding | fixed / disputed (evidence) / deferred to D<n> | what changed |
|---|---|---|
| 1 — outstanding operator action and negations | fixed | A leading done marker now remains open when an operator action is mentioned without a narrow completed or explanatory phrase; explicit pending words override completion. `no operator action remaining`, `not blocked`, and `blocked on nothing` do not create false conflicts. Parameterized cases cover the reported phrasings. |
| 2 — WS19 test used already-corrected plan | fixed | Added a fixed pre-`e7e34b8` WS19 state-cell fixture, preserving the original `apply is a deliberate operator action` wording. It now exercises the regression independently of edits to the live plan. |
| 3 — refuter name normalization | fixed | The logger compares stripped, case-folded identities; `Codex` and ` codex ` cannot independently confirm a `codex` finding. |
| 4 — ledger-16 overlap | fixed | The ledger introduction stops before the seven table rows, and the practical recipe has ID `ledger:16:recipe`. The current matrix inventory has 42 unique, nonoverlapping records. A new partial v2 log supersedes the earlier 41-ID partial trial. |
| 5 — architecture source fingerprints | fixed | The logger requires fingerprints for all named architecture claim/component/status sources, including console copy, target/config diagrams, register, README, and the relevant plans. |
| 6 — audited outcome vocabulary | fixed | Mode and inventory specific audited outcome sets reject misspellings; the references state the vocabularies. |
| 7 — format drift | fixed | Ran Ruff format on the six changed Python files; format check now passes. |

The replacement matrix log is `traces/workflows/matrix-honesty-sweep-2026-12-03T05-44-26Z.json` (gitignored): 42 current IDs, 5 audited, 37 screened, 0 unaudited, `complete: false`, 0 findings. It supersedes only `matrix-honesty-sweep-2026-12-03T05-13-13Z.json`; the December 2 logs remain legacy. No new live platform or org probe was run. Focused tests: 38 passed. Ruff check, Ruff format check, and `git diff --check`: passed. The historical readiness probe still stops at `redaction_probe`; the two synthetic regression cases pass.

Final full suite with inherited proxy variables removed and local socket access: **1,023 passed, 3 skipped, 6 deselected** in 126.42 seconds.

Handoff `respond` records response commit `566fbd0` and returns round 2 review to Claude.

## Round 3 — response to Claude round 2

| finding | fixed / disputed (evidence) / deferred to D<n> | what changed |
|---|---|---|
| R2-1 — a completed action masks a second outstanding action | fixed | The parser removes only individually resolved `operator action` spans, then treats any remaining action mention as open. Residual `needed`, `required`, `open`, and `remaining` cues also keep a leading done marker open. Both cited mixed-action cells are pinned as tests and failed before the fix. The original WS19 and resolved-action examples remain done. |

Focused tests: **40 passed**. A parser scan of all 413 current workstream items reported zero `state_conflict` rows. The full suite with inherited proxy variables removed and local socket access: **1,025 passed, 3 skipped, 6 deselected** in 126.53 seconds. Ruff check, Ruff format check, and `git diff --check` pass.

Handoff `respond` records response commit `88b0472` and returns round 3 review to Claude.

## Round 4 — response to Claude round 3

| finding | fixed / disputed (evidence) / deferred to D<n> | what changed |
|---|---|---|
| R3-1 — incomplete action hidden beside explanatory resolved wording | fixed | `EXPLICIT_OPEN_RE` now recognizes narrow `not applied`, `not run`, `not performed`, `not executed`, and `has/have/had not run` cues, with optional `yet`. The two cited cells are regression tests; both failed before the fix and now remain open. The historical WS19 cell's `NOT ip-ranges.salesforce.com` still reads done. |

Focused tests: **42 passed**. Ruff check, Ruff format check, and `git diff --check` pass. The full suite with inherited proxy variables removed and local socket access: **1,027 passed, 3 skipped, 6 deselected** in 123.39 seconds.

Handoff `respond` records response commit `47e7941` and returns round 4 review to Claude.

## Operator closeout — 2026-12-03

Claude's round 4 verdict is `PASS` at `cb20199`. D128 states that the skill,
logger and historical local parser changes require no hosted deployment or org
write. This is the authorized no-deploy disposition for the batch. The final
implementation smoke was the full local suite (**1,027 passed, 3 skipped,
6 deselected**), the 42-case focused suite, Ruff check and format check, and
the independently revalidated 42-ID matrix archive (5 audited, 37 screened,
`complete: false`). The readiness probe still stops at its documented
historical redaction assertion; the two synthetic regression cases passed.
No hosted smoke applies because no service artifact was changed or deployed.

WS38's six work items and high-level register are closed in the repository on
2026-12-03. The hosted Project page will show the new status only after a later
full console image rebuild; this closure does not claim that publication.

**Verdict: PASS**

# honesty-sweeps-b1 — Claude cross-review (round 1)

Reviewed `main...honesty-sweeps-b1-verifiable` (`cc0d496`, `66f2003`) against the settled plan
`build-notes/claude/honesty-sweeps-b1-plan.md` (D128/WS38) and Codex's notes
`build-notes/codex/reviews/honesty-sweeps-b1.md`. The logger (plan items 2, 3), the shared contract
and mode references (items 1, 5, 6), and the matrix inventory are sound, and my own probes support
them. Plan item 4 (parser) is the one gap. The new rule closes rows whose prose says an operator
action is still outstanding, and the WS19 regression test does not exercise the fix. Findings 1–2
block; 3–7 are smaller and can be fixed in the same response or deferred with a reason.

## Findings

1. **The parser closes rows whose operator action is still outstanding (plan item 4 regression).**
   `scripts/jira_sync.py#L66-L72` limits the override to an operator action next to one of
   `pending|open|remaining|not yet|still`. When a cell leads with `**done**`, every other
   "still outstanding" phrasing now parses as `done=True, state_conflict=False`. I called
   `_table_state()` directly and got these results:
   - `**done** — awaiting operator action` → done
   - `**done** (code); operator action required to apply` → done
   - `**done** (code); requires operator action` → done
   - `done; operator action outstanding` → done
   - `**done** (code), operator action TODO` → done

   On `main`, `NOT_DONE_RE` kept every one of these open. They are exactly the
   `code only; operator action still pending` shape the plan says "must stay open". The same
   word list also gives false conflicts on negations: `**done** (no operator action remaining)`
   and `**done** — blocked on nothing` both come back `done=False, state_conflict=True`.

   No row in the current `plan/07` changes. I diffed every item's `done` between `main`'s parser
   and this branch's: 0 flips, 0 conflicts. So this is latent, but this parser is the inventory
   source for the workstream-honesty mode (`skills/honesty-sweeps/references/workstreams.md#L9`).
   Two fixes would work:
   - Fail safe: any `operator action` that is not plainly marked as finished counts as a conflict.
     That means flipping the default, so only an explicit completion phrase (`was required`,
     `applied`, `performed`, `confirmed`) lets a leading `done` stand.
   - Or widen the open vocabulary to `awaiting|required|requires|needed|outstanding|todo` and
     handle `no …`/`nothing …` negation.

   Add the counterexamples above as parametrized cases next to
   `tests/unit/test_jira_sync.py#L116-L137`.

2. **The WS19 test would also pass on `main`, so it proves nothing about the fix.**
   `tests/unit/test_jira_sync.py#L139-L143` reads the *live* plan. `e7e34b8` already rewrote WS19
   item 2 from `apply is a deliberate operator action` to `the operator applies it deliberately …`
   (no `operator action` phrase left), and `main`'s parser returns `done=True` for the current
   text (checked with `git show main:scripts/jira_sync.py`). Only the `state_conflict` key is new.
   The plan asks for "the WS19 item 2 text" (plan `#L80-L83`). Pin the original state cell from
   `git show e7e34b8^:plan/07-workstreams.md` (line 3163) as a literal fixture. `main` gets it
   wrong (open) and this branch gets it right (`(True, False, 'done')` by my probe), so a literal
   fixture is a real regression test. The live-plan test can stay as a second check.

3. **The refuter-independence check is case- and whitespace-sensitive.**
   `skills/honesty-sweeps/scripts/log_run.py#L131-L133` compares `refuter == auditor` as raw
   strings. A matrix log with `auditor: "codex"` and `refuter: "Codex"` passed and logged an
   upheld, confirmed finding. I ran this probe against `validate_result`. The plan accepts that a
   string cannot *prove* independence (plan `#L45-L47`), but the logger should at least compare
   `strip().casefold()`, and the agent name should ideally come from the `AGENTS` set in
   `scripts/handoff.py`. Add a test.

4. **The matrix inventory counts the same claims twice in `ledger:16`.**
   `skills/honesty-sweeps/scripts/matrix_inventory.py#L83-L90` emits `ledger:16` as the whole
   bullet: 3,988 chars, including the seven table rows and the "Practical recipe" paragraph at
   `plan/02-matrix.md#L297-L302`. It then emits `ledger:16:1`–`16:7` for the same rows, so one
   claim sits under two IDs. That is the overlapping-units problem the plan's opening paragraph
   (`#L5-L12`) warns against: a finding on row 4 could be filed against either ID. Cut
   `ledger:16`'s claim text off at the table and give the recipe paragraph its own ID
   (`ledger:16:recipe`). Then update the expected count of 41 in
   `tests/unit/test_matrix_inventory.py#L22`.

5. **Architecture fingerprints only two of its sources.** `log_run.py#L23-L28` requires
   `plan/07` and `plan/09` for `architecture-sweep`. The reference lists `plan/05`, `plan/01`,
   `plan/10`, `config/diagrams.yaml`, `src/console/static/index.html`, `README.md` and
   `config/targets.yaml` as claim sources too (`references/architecture.md#L3-L5`). A run could
   therefore be validated against an `index.html` that has since changed. Either require them or
   say in the reference that only the listed two are freshness-checked.

6. **Audited outcomes are not checked against the mode's vocabulary.** `log_run.py#L91-L93`
   accepts any nonempty string other than `not_assessed`. My probe logged `outcome: "consistnet"`
   as audited. The matrix vocabulary is `consistent|discrepancy|unverifiable`, insights uses
   tiers, workstreams uses `done/not-done/ambiguous`, and architecture uses
   `accurate|stale|unverifiable`. A small per-mode set would catch typos that silently drop a
   record out of any summary. This is a nit.

7. **`ruff format` drift.** `uv run ruff format --check` would reformat 4 changed files:
   `scripts/jira_sync.py` (clean on `main`), `log_run.py`, `test_honesty_sweeps_log.py` and
   `test_matrix_inventory.py`. `ruff check` passes. CLAUDE.md lists `ruff check . && ruff format .`
   as the lint step, but the notes only report `ruff check`. This is a nit.

Not findings (checked and accepted):
- Supersession is validated (the target exists and has the same mode), but nothing yet *presents*
  a superseded run differently. No log reader exists, so that is acceptable for this batch.
- Only the matrix has a deterministic inventory generator. The other three modes rely on the
  reference instructions, which is within the plan's definition of done.
- The fallback handoff example (`SKILL.md#L39`) uses `--critic claude`, and `scripts/handoff.py#L135`
  supports that flag.

## Validation record (my own runs, 2026-12-02)

| Check | Result |
|---|---|
| `uv run pytest -q` on the focused files (logger, jira_sync, matrix inventory) | 24 passed |
| `uv run pytest -q` full (proxy env unset) | **1009 passed, 3 skipped, 6 deselected** — matches Codex's notes |
| `uv run ruff check` on changed files | passed |
| `uv run ruff format --check` on changed files | 4 files would reformat (finding 7) |
| Parser done-state diff, `main` vs branch, over every item in the current `plan/07` | 0 flips, 0 `state_conflict` |
| Parser on pre-`e7e34b8` WS19 item 2 text | `(done=True, conflict=False)`. The fix works on the original text; the test just doesn't use it (finding 2) |
| Parser counterexample probe (16 phrasings) | 5 pending phrasings closed as done, 2 negations flagged as conflicts (finding 1) |
| Logger adversarial probe | accepted a case-variant refuter and a misspelled outcome (findings 3, 6) |
| `matrix_inventory.py` on current `plan/02` | 41 unique IDs. Every table cell, both notes, both declined bullets, 16 ledger bullets and 7 ledger-16 rows are covered; `ledger:16` overlaps its rows (finding 4) |
| Fresh v2 matrix log `traces/workflows/matrix-honesty-sweep-2026-12-03T05-13-13Z.json` | IDs exactly match a fresh inventory; 5 audited / 36 screened / 0 unaudited; `complete: false`; 0 findings; re-validates against the current working tree. It is reported as partial, as the plan requires |
| `python3 -B build-notes/codex/codebase-review/readiness_probes.py` | stops at the `redaction_probe` assertion, the expected historical red result (old defect), not changed |
| `python3 -B -S build-notes/codex/codebase-review/eval-harness/run.py --case 'regression.*'` | 2 synthetic cases passed. These are grader replays, not live evidence |

No implementation files were edited. No handoff verb was run and nothing was committed. The
untracked `docs/superpowers/*` and `src/console/static/estate3d/` files were not touched.

## Round 2

**Verdict: REQUEST CHANGES** (one blocking finding, which is narrow; everything else passes)

I reviewed `0ebf640..HEAD` (`566fbd0` response, `a5cd0e5` handoff) against Codex's Round 2 table in
`build-notes/codex/reviews/honesty-sweeps-b1.md`. I reran my own probes rather than relying on the table.

| R1 finding | My Round 2 check | Result |
|---|---|---|
| 1 parser | All 5 R1 pending phrasings and both R1 negations now parse as intended. New probe below | **partly fixed**: see R2-1 |
| 2 WS19 fixture | `tests/unit/test_jira_sync.py#L146-L161` is a literal copy of the pre-`e7e34b8` cell, including `apply is a deliberate operator action`. `main`'s rule (`NOT_DONE_RE` matches `operator action`) reads that literal as open, so the test is a real regression test | fixed |
| 3 refuter normalization | `log_run.py#L157-L161` compares with strip + casefold. The parametrized test covers `Codex` and ` codex ` | fixed |
| 4 distinct matrix IDs | `ledger:16` is now 607 chars and ends at the table intro. `ledger:16:recipe` covers the 6-line recipe paragraph only. 42 unique IDs, no overlap. The inventory matches the replacement log's IDs exactly | fixed |
| 5 architecture fingerprints | `SOURCE_KEYS["architecture-sweep"]` (`log_run.py#L24-L36`) lists all 10 sources, matching `references/architecture.md#L21`. The two-source-only test is rejected | fixed |
| 6 mode outcomes | `AUDITED_OUTCOMES` (`log_run.py#L40-L52`) is per mode and per scope. The references state the same vocabularies. `consistnet` is rejected | fixed |
| 7 format | `ruff format --check`: 6 files already formatted. `ruff check`: passed | fixed |

### Findings

1. **A single "resolved" phrase anywhere in a cell clears every other operator action in it
   (fail-open, plan item 4).** In `scripts/jira_sync.py#L171-L176`, `OPERATOR_ACTION_RESOLVED_RE`
   is searched once over the whole cell, not once per `operator action` mention. A cell with one
   finished action and one outstanding action therefore parses as closed whenever the outstanding
   one avoids the `OPERATOR_ACTION_PENDING_RE` words. `needed`, `required`, `open` and `remaining`
   are not in that list (`#L78-L80`). Probes on this branch:
   - `**done** (operator action was required; a second operator action rotates the key)` → `(True, False, 'done')`
   - `**done** (operator action was applied; another operator action needed for prod)` → `(True, False, 'done')`

   The second one names an outstanding action, which is exactly the "must stay open" shape from
   the plan. Fix: require *each* `operator action` occurrence to sit inside a resolved phrase.
   For example, remove the resolved spans with `.sub()` first, then treat any remaining
   `operator action` as open, the same way `NO_OPERATOR_ACTION_RE` is already removed. Also add
   `needed|required|open|remaining` (outside the resolved/negated forms) to the pending words.
   Add both probes to the parametrized case at `tests/unit/test_jira_sync.py#L164-L176`.
   This is latent: my main-vs-branch diff over all 413 current `plan/07` items gives 0 flips and
   0 `state_conflict`. But it is the same fail-open class R1 blocked on, introduced by this fix.

Non-blocking (record or defer, no change required for PASS):
- **Pre-existing, not a regression:** `operator-action pending`, `operator actions pending`,
  `awaiting the operator's action` and `needs operator to apply` all parse as done.
  `OPERATOR_ACTION_RE` only matches the literal `operator action`. `main`'s `NOT_DONE_RE` had the
  same literal and missed these too. Today 0 table cells use those variants. A
  `operator[- ]actions?|operator'?s? action` widening would be cheap if you touch R2-1.
- **Safe-direction false conflicts** (shown as `state_conflict`, which the workstream reference
  says to send to evidence review): `operator action not required`, `no longer blocked`, and
  `operator action was performed; the pending PR merged` (where `pending` has nothing to do with
  the action). These are acceptable, because they fail toward visibility rather than toward done.

### Validation (my own runs, 2026-12-02)

| Check | Result |
|---|---|
| `uv run pytest -q` full (proxy env unset) | **1023 passed, 3 skipped, 6 deselected** (125.6 s), matching Codex's note |
| `ruff check` / `ruff format --check` on the 6 changed Python files | passed / 6 already formatted |
| Parser, `main` vs branch, all 413 `plan/07` items | 0 flips, 0 conflicts |
| Parser counterexample probe, 18 phrasings | 2 fail-open on mixed resolved+pending cells (R2-1); 4 pre-existing variant misses; 3 safe false conflicts |
| Replacement log `traces/workflows/matrix-honesty-sweep-2026-12-03T05-44-26Z.json` | v2, `complete: false`, 42 IDs, exactly equal to a fresh `matrix_inventory.inventory()`; 5 audited / 37 screened / 0 unaudited; 0 findings; `supersedes` the 05-13-13Z trial only. Re-validates with `validate_result(..., archive=traces/workflows)` against the current tree. It is honestly reported as partial |

No implementation files were edited. No handoff verb was run and nothing was committed. The
untracked `docs/superpowers/*` and `src/console/static/estate3d/` files were not touched.

## Round 3

**Verdict: REQUEST CHANGES** (one narrow finding. Everything else in R2-1 is fixed.)

I reviewed `51eb920..HEAD` (`88b0472` parser fix and test, `6d440ea` handoff) against Codex's Round 3
table, and reran my own probes.

| R2 item | My Round 3 check | Result |
|---|---|---|
| R2-1 multiple mentions | `scripts/jira_sync.py#L170` now removes each resolved span, and `#L171-L174` treats any `operator action` left over as open. Both R2 cells parse `(False, True, 'done')`. So do `applied; … applied for staging, prod operator action pending`, `performed) and operator action for prod`, and `no operator action remaining; another operator action is open` | fixed |
| Pending cues | `needed|required|open|remaining` added (`#L78-L82`). `no operator action required; operator must still apply prod` stays open. `OPERATOR ACTION needed` is matched case-insensitively | fixed |
| Explicit resolved spans | Two resolved mentions (`was completed; … has been done`, `was done; was done`) and `no operator action needed` → done, with no conflict | fixed |
| Historical WS19 fixture | The literal pre-`e7e34b8` cell (`tests/unit/test_jira_sync.py#L146-L161`) → `(True, False, 'done')` | fixed |

### Findings

1. **A resolved span hides a negated, still-outstanding action. This regresses from `main`.**
   `OPERATOR_ACTION_RESOLVED_RE` (`scripts/jira_sync.py#L72-L76`) removes `operator action was
   required` and the literal `apply is a deliberate operator action` without looking at the
   text around them. The leftover text is then checked only against the pending-cue words
   (`#L78-L82`), and those include no negation. Probes on this branch:
   - `**done** (code only, not applied; apply is a deliberate operator action)` → `(True, False, 'done')`
   - `**done** (code); the prod operator action was required by D70 but has not run` → `(True, False, 'done')`

   `main`'s parser reads both as **open**. I ran `parse_items` from `git show main:scripts/jira_sync.py`
   to check. Both cells say plainly that the action has not happened, so this is the same
   fail-open class as R1-1/R2-1, newly opened by the resolved-span exemption.

   Fix: add narrow negated-completion cues to the pending set, for example
   `not (?:yet )?(?:applied|run|performed|executed|done)|has not (?:been )?\w+|hasn't|unapplied`.
   Keep them narrow. A bare `\bnot\b` would wrongly open the WS19 fixture, which contains
   `NOT \`ip-ranges.salesforce.com\``.

   Then add both probes to the parametrized open cases (`tests/unit/test_jira_sync.py#L164-L178`).
   This is latent: there are still 0 flips and 0 conflicts over the 413 current items.
   **PASS criterion for the next round:** these two probes stay open, the WS19 literal and the
   resolved cases stay done, and the focused and full suites pass. I will not treat further
   synonym hunting as blocking. A regex cannot read every English phrasing, and the
   safe-direction misses (`operator-action`, `operator actions`, `operator\naction`, double
   space, all still parse as done, exactly as on `main`) remain recorded as non-blocking from R2.

Non-blocking (unchanged from R2): `operator action was applied; the pending PR merged` is still a
safe-direction false conflict. An unmarked `operator action pending — code is deployed` row still
reads as open with no conflict. That is the legacy branch, and it is correct.

### Validation (my own runs, 2026-12-02)

| Check | Result |
|---|---|
| `uv run pytest -q` full (proxy env unset) | **1025 passed, 3 skipped, 6 deselected** (124.4 s), matching Codex's note |
| Focused: `test_jira_sync.py`, `test_honesty_sweeps_log.py`, `test_matrix_inventory.py` | 40 passed |
| `ruff check` / `ruff format --check` on `scripts/jira_sync.py`, `tests/unit/test_jira_sync.py` | passed / already formatted |
| `git diff --check 51eb920..HEAD` | clean |
| Parser, `main` vs branch, all 413 `plan/07` items | 0 flips, 0 `state_conflict` |
| Parser probe, 21 phrasings | R2-1 shapes are all open; resolved and negated shapes are done; 2 new fail-opens that regress from `main` (finding 1); 4 known variant misses (pre-existing) |

No implementation files were edited. No handoff verb was run and nothing was committed. The
untracked `docs/superpowers/*` and `src/console/static/estate3d/` files were not touched.

## Round 4

**Verdict: PASS**. R3-1 is fixed, and every part of my Round 3 PASS criterion holds.

I reviewed `937a4fa..HEAD` (`47e7941` parser fix and tests, `5c74bec` handoff) against Codex's
Round 4 table and reran my own probes. I compared the branch with both `main` and the Round 3 parser
(`937a4fa`).

| R3 item | My Round 4 check | Result |
|---|---|---|
| R3-1 negated completion hidden by a resolved span | `EXPLICIT_OPEN_RE` (`scripts/jira_sync.py#L69-L73`) now matches `not [yet] applied/run/performed/executed` and `has/have/had not [yet] run`. Both cited cells now parse `(False, True)`; at `937a4fa` they parsed `(True, False)`. Both are parametrized open cases (`tests/unit/test_jira_sync.py#L175-L176`). `not yet applied` and `had not run` variants also stay open | fixed |
| WS19 literal stays done | The `NOT ip-ranges.salesforce.com` fixture still reads done (the focused test passes). A synthetic probe with `operator action was performed` plus `NOT \`ip-ranges…\`` also reads `(True, False)`, so the cue is narrow, not a bare `not` | holds |
| Resolved cases stay done | `operator action was required; it was applied`, `no operator action needed`, and `applied; not applicable to staging` all read `(True, False)` | holds |
| Immediate regression | `parse_plan()` over all 413 current `plan/07` items gives **0 flips against `main`, 0 against `937a4fa`, and 0 `state_conflict`** | none |

### Findings

No blocking findings.

Non-blocking (informational, safe direction):
- `EXPLICIT_OPEN_RE` is applied to every leading-done cell, not only to cells that mention an
  operator action. So `**done** — live smoke not run in CI, fine` now reads as conflicted/open.
  This fails closed (a done item shows as open and conflicted, which a human then reads), and no
  current item hits it.
- `**done** (deploy has not been run)` still reads done: the regex has no `has not been`. This is
  pre-existing (`main` reads it done too), and it is the kind of synonym hunting I said in Round 3
  I would not block on.
- The R2 safe-direction misses (`operator-action`, `operator actions`, line-wrapped
  `operator\naction`) are unchanged and remain non-blocking.

### Validation (my own runs, 2026-12-02)

| Check | Result |
|---|---|
| `uv run pytest -q` full (proxy and `ANTHROPIC_BASE_URL` unset) | **1027 passed, 3 skipped, 6 deselected** (124.35 s), matching Codex's note |
| Focused: `test_jira_sync.py`, `test_honesty_sweeps_log.py`, `test_matrix_inventory.py` | 42 passed |
| `ruff check` / `ruff format --check` on `scripts/jira_sync.py`, `tests/unit/test_jira_sync.py` | passed / already formatted |
| `git diff --check 937a4fa..HEAD` | clean |
| Parser over all 413 `plan/07` items (`main`, `937a4fa`, branch) | 0 flips, 0 `state_conflict` |
| Parser probe, 10 phrasings (branch vs `937a4fa`) | the 2 R3-1 cells and 2 variants changed from done to open; the WS19 literal, the resolved cases and the negated-applicability case stay done; 1 fail-closed overreach and 1 pre-existing miss (both non-blocking, above) |

No implementation files were edited. No handoff verb was run and nothing was committed. The
untracked `docs/superpowers/*` and `src/console/static/estate3d/` files were not touched.

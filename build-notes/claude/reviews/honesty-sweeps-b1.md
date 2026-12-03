**Verdict: REQUEST CHANGES**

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

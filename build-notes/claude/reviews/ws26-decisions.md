# Review — D125 / WS26 item 11: OpenAI Decisions vs Jev on supplier-disruption unit routing

**Reviewer:** Claude Code (independent review, 2026-12-01)
**Verdict: PASS** (three non-blocking nits below)

## Scope reviewed

I read these files directly, not only through git diff:

- `src/platforms/openai/decisions.py` (untracked, new)
- `tests/unit/test_openai_decisions_gate.py` (untracked, new)
- `scripts/jev_gate_eval.py` (diff + the whole `run()`/`_jev`/`_baseline` context)
- `src/orchestration/gate_eval.py` (`score_situation`, `aggregate`, the scoring the new path reuses)
- `src/console/static/index.html`, `fanoutControlsDetailHtml` (Supplier Disruption Details copy)
- `plan/00-decisions.md` D125, `plan/17-jev-system-one.md` new section, `plan/03-results.md`
  new entry, `plan/07-workstreams.md` WS26 item 11
- `config/jev_situations.yaml` (`supplier-insolvency` label)
- `traces/2026-12-01.jsonl`, the raw wire records for trace `4b955752fb3b431f8eb328815e0341ee`

## Tests and lint (rerun)

- `uv run pytest tests/unit -k "decisions or jev or gate or console"` gave **192 passed**
- `uv run pytest` (full default suite) gave **983 passed, 3 skipped, 6 deselected**
- `ruff check` and `ruff format --check` on the three changed Python files are clean

## Recorded result: independently reproduced from the trace

I took the `plan/03-results.md` numbers again from the raw `request_payload_raw` /
`response_payload_raw` of the 28 hops under the recorded trace id: 14 `typesafe-jev` and 14
`openai-decisions` hops, all `ok`. I matched them to `config/jev_situations.yaml` by
situation text. I did not use the script's own output:

| check | recorded | recomputed from wire |
|---|---|---|
| both answered 14/14 | yes | 14 ok hops each |
| Jev skips (p ≤ 0.1) / legs saved | 12% | 5 of 42 = 12% |
| Decisions skips / legs saved | 33% | 14 of 42 = 33% |
| Jev Brier / precision | 0.1069 / 0.57 | 0.1069 / 0.57 |
| Decisions Brier / precision | 0.0943 / 0.71 | 0.0943 / 0.71 |
| median latency Jev / Decisions | 170 / 231 ms | 170 / 231 ms |

## The wrong-skip finding: confirmed

- `supplier-insolvency`: Decisions returned `customer_comms = 0.03` (exposure 0.98, commercial
  0.61). The label is `[exposure, commercial, customer_comms]`, so this is a skip of a needed
  unit under the shared ≤0.1 band. It is the **only** wrong skip across all 42 Decisions
  cells. Decisions' other 13 skips all fall on units the label marks as not needed.
- Jev on the same situation returned 0.80 / 0.86 / 0.79, so it made no wrong skips. Jev has
  no cell ≤0.1 on any needed unit.
- The wire request shows the `customer_comms` predicate carried the full Customer operations
  remit ("Draft the key points for notifying affected customers…"). The miss is therefore
  not a malformed question. It is the model's judgement against the author's label. The
  label is defensible: "Three customer programmes depend on it." The write-up frames this
  correctly. It is one author-labelled case and a reason to investigate. It is not proof
  that Decisions is miscalibrated, and it is not a reason to promote Decisions.

## Code review

**Decisions client.** It is correct and defensive in the places that matter:
- A refusal, a non-`predicate` type, a duplicate name, an unknown name, a bool, NaN or a value
  outside [0,1], a missing answer, non-JSON and HTTP ≥ 400 each raise `DecisionsError`. None
  of them is coerced to 0. This matters: a refusal read as p=0 would become a silent
  *skip*, which is the exact failure a coverage-first gate cannot tolerate. That is the
  D125 rule, and it is implemented.
- `response_payload` is set before the status check, so error hops keep their raw bytes.
  The tests show that error hops record `status=error` and that the bearer key never
  reaches the trace.
- No environment identifier is hardcoded. The key comes from `OPENAI_API_KEY`.

**Eval script.**
- `--provider decisions` skips `_jev` entirely, so the standalone mode needs no
  TypeSafe key, as D125 promised.
- `--provider decisions --compare decisions` runs Decisions once, not twice, because the
  two triggers share one `if`.
- A failed situation prints and is excluded. The table's `situations` column is
  `len(probs)`, so the denominator the plan describes is visible in the recorded row.
- With no answers, the script now returns 1 instead of recording an empty table. That is a
  reasonable change in behaviour.

**Details copy.** It sits inside the `gate_toggle` branch, so it renders only on the
Supplier Disruption Details pane. It cites D125, WS26 and `plan/17-jev-system-one.md`, so the
chips linkify. It states that the work is evaluation-only and the labels are author
agreement, and that the live radio stays Jev. I checked the radio: `fanoutGate` offers only
`none` and `jev`. The measured numbers in the copy match the recomputed table.

## Nits (non-blocking)

1. **Order of the key check in `--compare decisions`.** `_decisions` checks
   `OPENAI_API_KEY` only after `_jev` has already made 14 TypeSafe calls. Checking both keys
   at the top of `run()` would fail before any paid call.
2. **Mismatched denominators across candidates.** If one candidate fails some situations
   and the other does not, the rows are scored over different sets, and the table does not
   flag this. The `situations` column reveals it, but a printed warning when the answered
   sets differ would help. This does not affect the recorded run, where both answered 14/14.
3. **One `plan/17` sentence is ambiguous.** "It runs locally only and needs no console task
   secret or redeploy" is true of the *evaluation*. But the new Details copy *does* need a
   full console rebuild to appear hosted, as D125 says. Saying "the evaluation needs no
   redeploy; the Details copy ships with the next full console rebuild" would remove the
   apparent contradiction.

## Remaining before WS26 item 11 can go ✅

These are operator actions and were not performed in this review:
- Rebuild and deploy the console with a full build, because `plan/` and `index.html` are
  baked into the image.
- Then flip item 11 to ✅ and run `jira_sync.py`. The item's summary text must stay exactly
  as worded, or Jira gets a duplicate.

No implementation code was edited and nothing was deployed during this review.

## Follow-up (2026-12-01): nits fixed and published

- **Nit 1, fixed.** `_missing_keys()` runs at the top of `run()`, before the trace id is
  created and before any call. Tests: `test_every_needed_key_is_checked_before_any_call` and
  `test_run_fails_before_jev_calls_when_openai_key_missing`.
- **Nit 2, fixed.** `_common()` scores every candidate on the situations ALL of them answered.
  The script prints a warning naming each candidate's failures, and `--record` writes that
  warning under the table. Usage and latency still count every answered call. Tests:
  `test_candidates_are_scored_on_the_situations_all_answered` and
  `test_matching_candidates_report_no_mismatch`. The recorded 14/14 run is unchanged.
- **Nit 3, fixed.** `plan/17` now says the evaluation needs no task secret, while the Details
  copy needs a full console rebuild.
- **Deployed:** a full rebuild to `a2alab-console:173`. It was built from a clean worktree at
  `cb08cc5`, the commit that produced the live `:172`, plus only the D125 files, with
  `A2ALAB_JWT_DIR`/`A2ALAB_STATE_DIR` pointed at the main `.a2alab`. Hosted checks: `/healthz`
  returns 200, the Details copy (including the common-set sentence) is served, and
  `/api/docs/plan/17…` and `/api/docs/plan/03…` serve the new text.
- WS26 item 11 is marked ✅ in `plan/07`. The Jira sync is NOT yet applied: `jira_sync.py --apply` failed twice on 2026-12-01 with Jira's "Site temporarily unavailable" (404 on `search/jql`). The dry run showed only this item flipping to done.

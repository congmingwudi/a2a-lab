---
name: honesty-sweeps
description: "Run the A2A lab's four evidence audits in Codex: protocol matrix, insights, workstream item state, or architecture and dated status. Use for an explicit sweep request or a relevant pre-demo or cross-review check."
---

# Honesty sweeps for Codex

This is the Codex counterpart of `.claude/workflows/*.js`. The four audits have different claim sets and evidence bases. Select the named mode the user requests; for an unspecified review, select only modes affected by the changed files or claims. A request for all four means all four, with full coverage within each mode.

| Mode | When | Instructions |
|---|---|---|
| `matrix-honesty-sweep` | Protocol cell or target claims, before a matrix demo | [matrix.md](references/matrix.md) |
| `insights-audit` | Published insights or their evidence | [insights.md](references/insights.md) |
| `workstream-honesty` | Detailed work item state after a build or before a demo | [workstreams.md](references/workstreams.md) |
| `architecture-sweep` | Hosting, identity, schedule, storage, diagrams, or dated workstream status | [architecture.md](references/architecture.md) |

Read `AGENTS.md`, `CLAUDE.md`, and the relevant reference before running. Use the current working tree as the audit subject; note uncommitted changes when they bear on a claim. Do not present an uncommitted implementation as deployed. The Claude JavaScript is useful for checking parity, but the reference here defines the Codex run.

## Common execution contract

1. Inventory **every** claim in the selected mode's source. Do not sample or cap. Keep one stable ID per claim and separate inventories for claims, workstream items/register rows, and drawings. A heading or half of a wrapped sentence is not a claim. Check for omissions as well as stale words: architecture compares component lists with the diagrams. Record SHA-256 fingerprints of the working-tree sources; `plan/07-workstreams.md` must be fingerprinted by both workstream and architecture modes.
2. Give each record `depth: screened | audited | unaudited`. A path, reference, or parser-existence check is only `screened`. `audited` means an actual primary-source read, measured run/result anchor, read-only cloud check, or a specific attempted primary check that could not answer the claim. Record that attempt in `primary_evidence: [{locator, result}]`, where result is `supports`, `contradicts`, `inconclusive`, or `inaccessible`. A document repeating another document is not corroboration. An audited claim may conclude `unverifiable`; that is an outcome, not a separate depth bucket. Do not infer a live deployment from a deploy script alone.
3. A finding is **proposed** until a different agent refutes or upholds it. When permitted, spawn an independent subagent and give it the raw claim, source and cited evidence, the exact finding ID, and an instruction to seek a counterexample; do not send the auditor's conclusion as its premise. The refuter returns `upheld`, `refuted`, or `unverified` with its own identity, finding-specific reasoning and file/line or run citations. Uncertainty stays `unverified`, never `refuted`. If an independent agent is unavailable, leave the finding in `pending_refutation`, report a partial run, and route the IDs through a joint handoff for Claude to review. Same-agent rereading can improve a proposal but cannot confirm it.
4. Apply only the edits expressly allowed by the selected mode. No Jira calls, deploys, org writes, or inferred publication. Respect unrelated working-tree changes. Architecture's status and drawing edits are part of that mode; other modes report proposed corrections.
5. Save the structured v2 result as JSON under gitignored `traces/workflows/<mode>-<UTC timestamp>.json` using the logger below. New logs have `schema_version: 2`, `auditor`, `source_fingerprints`, `complete`, and mode-specific `inventories`. Each inventory has `inventoried_ids`, one `records[]` entry per ID, and `counts` for `inventoried`, `screened`, `audited`, and `unaudited`. Record `proposed_findings`, `confirmed_findings` (IDs independently upheld), `pending_refutation` (unverified IDs), `supersedes` (an existing same-mode archive filename or null), and `limits`. `complete: true` requires every record audited and no pending finding. The logger rejects duplicate/missing IDs, mismatched counts and same-agent confirmation. Never commit a raw log; it may contain account identifiers or trace material. Report audited versus screened counts, completeness, and the log path to the user.

```sh
python3 skills/honesty-sweeps/scripts/log_run.py <mode> < result.json
```

For a broad sweep, process the inventory in bounded groups so context stays manageable, while still covering every item. The auditor must not also be its own refuter. If interrupted, log screened and unaudited IDs explicitly and set `complete: false`. Legacy logs remain historical; a new run may name one in `supersedes` but must not silently upgrade its verification.

Example fallback: a matrix run with `finding:ledger:7` proposed but no independent refuter logs that ID in `pending_refutation` and sets `complete: false`. Write a short plan listing that finding, raw claim, source lines and evidence under `build-notes/codex/`, propose a `sweep-refutation-*` batch with `python3 scripts/handoff.py propose ... --agent codex --critic claude`, and have Claude critique the finding. A later run can record Claude's cited verdict and point `supersedes` at the partial log; do not edit the old archive.

## v2 record example

```json
{
  "schema_version": 2,
  "mode": "matrix-honesty-sweep",
  "auditor": "codex",
  "source_fingerprints": {"plan/02-matrix.md": "<64-character SHA-256>"},
  "complete": false,
  "inventories": {
    "claims": {
      "inventoried_ids": ["matrix:path-a:rest"],
      "records": [{"id": "matrix:path-a:rest", "depth": "screened", "outcome": "not_assessed"}],
      "counts": {"inventoried": 1, "screened": 1, "audited": 0, "unaudited": 0}
    }
  },
  "proposed_findings": [],
  "confirmed_findings": [],
  "pending_refutation": [],
  "supersedes": null,
  "limits": ["Example is partial: no primary evidence was checked."]
}
```

Use the real digest in an actual log. An audited record includes a nonempty `primary_evidence` array and an outcome. Keep synthetic replays distinct from live evidence. For numerical corrections, state whether the number counts physical lines, noncomment lines, Dockerfile instructions, returned rows, or something else; check historical numbers at the cited commit.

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

1. Inventory **every** claim in the selected mode's source. Do not sample or cap. Keep an item count and stable identifier for each claim. Prefer deterministic parsing where the reference names a parser.
2. Audit each claim against independent primary evidence. A document repeating another document is not corroboration. Cite paths and line numbers, commit IDs, run IDs, or read-only cloud responses. State what could not be verified. Do not infer a live deployment from a deploy script alone.
3. Challenge each proposed discrepancy in a separate pass. When available and permitted, use an independent subagent with the claim, raw sources, and cited evidence, asking it to **refute** the finding. An auditor must not verify its own claim by merely repeating its conclusion. If delegation is unavailable, reread the primary evidence from scratch and mark verification as same-agent. Preserve the original claim when evidence remains ambiguous; keep unverifiable claims visible rather than silently calling them accurate.
4. Apply only the edits expressly allowed by the selected mode. No Jira calls, deploys, org writes, or inferred publication. Respect unrelated working-tree changes. Architecture's status and drawing edits are part of that mode; other modes report proposed corrections.
5. Save the complete structured result as JSON under gitignored `traces/workflows/<mode>-<UTC timestamp>.json`. Include `mode`, `audited`, per-claim findings, verification results, confirmed issues, limits, and any edits. Use the logger below with a JSON file or stdin. Never commit a raw log; it may contain account identifiers or trace material. Report the log path and a concise count summary to the user.

```sh
python3 skills/honesty-sweeps/scripts/log_run.py <mode> < result.json
```

For a broad sweep, process the inventory in bounded groups so context stays manageable, while still covering every item. Subagents may audit disjoint groups in parallel when available; one editor applies shared-file changes after verification. If interrupted, log the audited and unaudited identifiers explicitly. Do not call a partial run complete.

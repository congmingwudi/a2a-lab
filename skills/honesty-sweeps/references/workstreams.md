# Workstream honesty

Source: all workstreams and item states computed by `jira_sync.parse_plan()` from `plan/07-workstreams.md`. The parser is local and historical; importing it must not call Jira. Inventory only WS ID, title, and item count first, then read each workstream separately so the complete item array does not overwhelm one response:

```sh
uv run python -c "import sys,json; sys.path.insert(0,'scripts'); import jira_sync; print(json.dumps([{'ws':w['ws'],'title':w['title'],'item_count':len(w['items'])} for w in jira_sync.parse_plan()]))"
```

For each WS, use the parser's own `items[].done`, `items[].state`, `items[].recorded_marker`, `items[].state_conflict`, and `status` as the **recorded** claims. Use stable item IDs `WS<n>:item:<n>` and status IDs `WS<n>:status` in separate v2 inventories. A `state_conflict` is parser ambiguity, **not** plan drift; keep it visible for evidence review. Check every item against code/config, the relevant hosted deploy path, git history and cited commit IDs, and recorded measurement in `plan/03-results.md`, a dated ADR, or a measured `plan/07` section. An outstanding operator action or blocked exit stays open even if adjacent code exists. Propose done only when shipping is proved; propose not done only when incompleteness is proved. If ambiguous, keep the recorded state. Check whether the status paragraph still describes the workstream.

For every proposed item or prose drift, cite primary evidence and seek an independent verdict. Verify item findings individually; a true issue in one item does not validate other items in the same workstream. Report confirmed overclaims, underclaims and stale paragraphs only after independent upholding; keep pending IDs separate. Fingerprint `plan/07-workstreams.md` in `source_fingerprints` so the architecture sweep can determine whether this result still applies. Propose edits to `plan/07-workstreams.md`; do not apply them in this mode. `architecture-sweep` separately owns the dated high-level register in `config/workstream_status.yaml`. Never query or write Jira.

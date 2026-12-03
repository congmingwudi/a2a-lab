"""The plan → Jira parser (WS15/D58).

What is worth testing here is not the Jira API — it is the reading of the plan,
because every failure mode is silent: a shape the regex stops matching produces
an epic with no stories, which looks like a workstream with nothing in it rather
than like a broken import.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import jira_sync  # noqa: E402

TABLE_WS = """## WS99 — A workstream with a table

| # | Item | State |
|---|---|---|
| 1 | Ship the thing | **done 2026-07-28** (D41) |
| 2 | Grant the permission | **operator action — still open** |
"""

STATUS_WS = """## WS98 — A workstream written as narrative

Status 2026-07-19 (first leg live):
1. ✅ `src/interop/` built and verified — with a trailing clause (D27).
2. ⏳ Remaining: the other half.

**Credentials:** nothing new.
"""

PROSE_WS = """## WS97 — A workstream with no work items at all

**Goal:** something.

1. **A design element.** Not a status line, so not a story.
2. **Another one.** Still not a story.
"""


def parse(text: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    plan = tmp_path / "07-workstreams.md"
    plan.write_text(text, encoding="utf-8")
    monkeypatch.setattr(jira_sync, "PLAN", plan)
    return jira_sync.parse_plan()


def test_table_rows_become_items_with_their_real_state(tmp_path, monkeypatch):
    (ws,) = parse(TABLE_WS, tmp_path, monkeypatch)
    assert [i["done"] for i in ws["items"]] == [True, False]
    # "operator action" must NOT read as done just because the row is filled in.
    assert ws["items"][1]["summary"] == "Grant the permission"
    assert ws["done"] is False  # one item open ⇒ epic open


def test_statused_numbered_lines_become_items(tmp_path, monkeypatch):
    (ws,) = parse(STATUS_WS, tmp_path, monkeypatch)
    assert [i["done"] for i in ws["items"]] == [True, False]
    # The summary is the first clause; the evidence stays in the description.
    assert ws["items"][0]["summary"] == "src/interop/ built and verified"
    assert "adr-D27" in ws["adrs"]


def test_narrative_numbered_lines_are_not_items(tmp_path, monkeypatch):
    """The refusal that keeps the board honest: prose is not a work item."""
    (ws,) = parse(PROSE_WS, tmp_path, monkeypatch)
    assert ws["items"] == []
    assert ws["done"] is False  # no stories ⇒ never auto-closed


def test_epic_never_closes_on_the_word_done_in_prose(tmp_path, monkeypatch):
    """ "Everything that does not need AWS is done" is not a finished workstream."""
    text = """## WS96 — Half of it

**Status 2026-07-26.** Everything that does not need AWS is done; the one step
that does is the one that matters most.
"""
    (ws,) = parse(text, tmp_path, monkeypatch)
    assert ws["done"] is False
    assert "does not need AWS is done" in ws["status"]


def test_status_paragraph_does_not_swallow_the_items_under_it(tmp_path, monkeypatch):
    (ws,) = parse(STATUS_WS, tmp_path, monkeypatch)
    assert ws["status"] == "Status 2026-07-19 (first leg live):"


def test_every_workstream_in_the_real_plan_parses(tmp_path, monkeypatch):
    """Guards the live document: headings and item shapes still match."""
    plan = jira_sync.parse_plan()
    assert len(plan) >= 15
    numbers = [int(w["ws"][2:]) for w in plan]
    assert numbers == sorted(numbers), "workstreams must import in WS order"
    assert sum(len(w["items"]) for w in plan) >= 40, "item shapes stopped matching"
    # A workstream with neither a status paragraph nor items is one that has not
    # started (WS4 LangGraph, WS5 Strands). That is a real state and it imports
    # as a labelled epic — but it must never import as DONE, which is the way
    # this could quietly lie.
    for w in plan:
        if not w["status"] and not w["items"]:
            assert not w["done"], f"{w['ws']} has no recorded work yet but imports as done"


def test_repo_links_only_point_at_paths_that_exist(tmp_path, monkeypatch):
    root = Path.cwd()
    links = jira_sync.repo_links("built src/interop/ and scripts/nope_not_real.py", root)
    assert any(link.endswith("/src/interop") for link in links)
    assert not any("nope_not_real" in link for link in links)


def test_done_state_with_completed_operator_action_is_done(tmp_path, monkeypatch):
    text = """## WS99 — Historical action

| # | Item | State |
|---|---|---|
| 1 | Apply grant | **done** (the operator applied it; operator action was required) |
"""
    (ws,) = parse(text, tmp_path, monkeypatch)
    assert ws["items"][0]["done"] is True


def test_done_state_with_pending_operator_action_stays_open(tmp_path, monkeypatch):
    text = """## WS99 — Pending action

| # | Item | State |
|---|---|---|
| 1 | Apply grant | **done** (code only; operator action still pending) |
"""
    (ws,) = parse(text, tmp_path, monkeypatch)
    assert ws["items"][0]["done"] is False
    assert ws["items"][0]["state_conflict"] is True


def test_ws19_item_two_uses_recorded_done_marker():
    ws19 = next(ws for ws in jira_sync.parse_plan() if ws["ws"] == "WS19")
    item = next(item for item in ws19["items"] if item["n"] == 2)
    assert item["done"] is True
    assert item["state_conflict"] is False


def test_ws19_original_item_two_state_keeps_done_marker():
    # Fixed pre-e7e34b8 state cell; the old parser read "operator action" as open.
    state = (
        "**done** (scripted 2026-08-07, IP source corrected 2026-08-08 per D70; "
        "apply is a deliberate operator action) — `deploy/obs/deploy_datacloud_ingress.sh` "
        "opens 5432 on `a2alab-aurora-sg` to the tenant's **eu-central-1** egress "
        "`/32`s only, pinned in `config/salesforce_ip_ranges.yaml` from the "
        '**"IP Addresses Used by Data 360 Services"** help article — NOT '
        "`ip-ranges.salesforce.com`, whose `/23` app-fabric range the connector does "
        "not egress from (D70); `--verify` checks every pinned `/32` is authorized "
        "on the SG (the article has no JSON manifest to diff), `--tls` enforces "
        "`rds.force_ssl=1`, `--revoke` reverses. Sources `aws_preflight.sh`. NOTE: "
        "the MCP server uses the Data API, so 5432 opens to the Data Cloud CIDRs "
        "alone, not the MCP server"
    )
    assert jira_sync._table_state(state) == (True, False, "done")


@pytest.mark.parametrize(
    "state",
    [
        "**done** — awaiting operator action",
        "**done** (code); operator action required to apply",
        "**done** (code); requires operator action",
        "done; operator action outstanding",
        "**done** (code), operator action TODO",
        "**done** (code only; operator action still pending)",
        "**done** (operator action was applied; another operator action needed for prod)",
        "**done** (operator action was required; a second operator action rotates the key)",
        "**done** (code only, not applied; apply is a deliberate operator action)",
        "**done** (code); the prod operator action was required by D70 but has not run",
    ],
)
def test_done_marker_with_outstanding_operator_action_stays_open(state):
    assert jira_sync._table_state(state) == (False, True, "done")


@pytest.mark.parametrize(
    "state",
    [
        "**done** (no operator action remaining)",
        "**done** — blocked on nothing",
        "**done** (the operator applied it; operator action was required)",
    ],
)
def test_done_marker_with_resolved_or_negated_action_stays_done(state):
    assert jira_sync._table_state(state) == (True, False, "done")

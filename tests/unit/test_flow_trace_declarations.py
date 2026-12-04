"""D130: every planned call-path step declares whether the lab records it.

The console used to INFER "platform-interior · untraced" from a missing
exact-name match between a recorded hop and a flow step. Any drift — a hosted
twin name, a memory client that records under its own name, a bridge caller
mislabelled as Apex — then rendered a traced leg as untraced, silently. Now:

1. every flow step (config/scenarios.yaml and the console's cell flows) carries
   an explicit ``traced: true|false``;
2. an untraced step says why (``why_untraced``), so the claim is reviewable;
3. a traced step names a source and a target that the code actually records —
   checked against a hop-name vocabulary harvested from src/ (string literals
   that appear as ``source=`` / ``target=`` / ``source_name=`` / ``target_name=``
   in calls, plus every target registered in config/targets.yaml).

A new experiment whose flow invents a participant name fails (3) here instead
of shipping as a ghost hop in the console.
"""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from console.app import cell_details, load_scenarios

REPO = Path(__file__).resolve().parents[2]
CALLER_ALIASES = {"client", "caller", "remote-caller"}

# Participant names recorded through a path the AST harvest cannot see
# (assigned from a variable or a constant in another module, or recorded by a
# platform-side shim). Each entry names the place that records it.
RECORDED_ELSEWHERE = {
    "agentforce-apex": "bridge/app.py caller_of(): a token-bearing call with no "
    "x-a2alab-caller header is the Apex action",
    "foundry": "the hosted shim records Foundry's inbound A2A call under the caller "
    "platform its delegation rider names",
}


def _harvest_names() -> set[str]:
    names: set[str] = set()
    keys = {"source", "target", "source_name", "target_name", "caller"}
    for path in (REPO / "src").rglob("*.py"):
        if "console" in path.parts:
            continue  # the console DECLARES flows; harvesting it would be circular
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg in keys and isinstance(kw.value, ast.Constant):
                        if isinstance(kw.value.value, str):
                            names.add(kw.value.value)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # source_name: str = "foundry-client" — a client's default name
                args = node.args.args + node.args.kwonlyargs
                defaults = [None] * (len(node.args.args) - len(node.args.defaults))
                defaults += list(node.args.defaults) + list(node.args.kw_defaults)
                for a, d in zip(args, defaults):
                    if a.arg in keys and isinstance(d, ast.Constant) and isinstance(d.value, str):
                        names.add(d.value)
            elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                if isinstance(node.value.value, str) and any(
                    isinstance(t, ast.Name) and t.id in {"TARGET", "SOURCE"} for t in node.targets
                ):
                    names.add(node.value.value)
    targets = yaml.safe_load((REPO / "config/targets.yaml").read_text())["targets"]
    names |= set(targets)
    return names


def _norm(name: str) -> str:
    n = str(name).lower().strip()
    if n.endswith("-hosted"):
        n = n[: -len("-hosted")]
    return "remote-caller" if n in CALLER_ALIASES else n


def _scenario_steps():
    for sid, scen in load_scenarios(REPO / "config/scenarios.yaml").items():
        for i, step in enumerate(scen.get("flow") or []):
            yield f"{sid}#{i}", step


def _cell_steps():
    targets = yaml.safe_load((REPO / "config/targets.yaml").read_text())["targets"]
    for name, spec in targets.items():
        t = SimpleNamespace(
            name=name,
            platform=spec.get("platform"),
            protocol=spec.get("protocol"),
            status=spec.get("status", "native"),
            options=spec.get("options") or {},
        )
        for i, step in enumerate(cell_details(t)["flow"]):
            yield f"cell:{name}#{i}", step


ALL_STEPS = list(_scenario_steps()) + list(_cell_steps())


@pytest.mark.parametrize("where,step", ALL_STEPS, ids=[w for w, _ in ALL_STEPS])
def test_every_flow_step_declares_traced(where, step):
    assert isinstance(step.get("traced"), bool), (
        f"{where} ({step['source']} → {step['target']}) must declare traced: true|false (D130)"
    )
    if step["traced"] is False:
        assert (step.get("why_untraced") or "").strip(), (
            f"{where}: an untraced step must say why (why_untraced) — D130"
        )


def test_traced_steps_name_recorded_participants():
    vocab = {_norm(n) for n in _harvest_names()} | {_norm(n) for n in RECORDED_ELSEWHERE}
    bad = [
        f"{where}: {step['source']} → {step['target']}"
        for where, step in ALL_STEPS
        if step.get("traced")
        and not (_norm(step["source"]) in vocab and _norm(step["target"]) in vocab)
    ]
    assert not bad, (
        "traced flow steps name a participant no code records — the console would draw "
        "them as missing hops (D130). Use the names the Hop/TraceEvent calls use:\n  "
        + "\n  ".join(bad)
    )


def test_console_tags_from_declaration_not_protocol():
    html = (REPO / "src/console/static/index.html").read_text()
    assert 'h.protocol === "internal"\n' not in html
    assert "function traceTagHtml(step)" in html
    assert "_missing: ins.step.traced === true" in html
    assert 'replace(/-hosted$/, "")' in html

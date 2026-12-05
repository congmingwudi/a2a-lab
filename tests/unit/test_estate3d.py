"""The 3D world of the estate (D129/WS39) must not tell a visitor something false.

estate.js is hand-written narration, so these tests hold its MECHANICAL claims to the repo:
every id it names exists, every tour ends on something a visitor can really run, nothing
blocked is drawn live, and no audience string leaks internals (ADR/workstream numbers, repo
paths, env names, account-shaped ids). The subtler drift (regions, captions vs measured
results) is the architecture-sweep 3D phase's job.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import subprocess
from functools import cache
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
EST = ROOT / "src" / "console" / "static" / "estate3d"
INDEX = ROOT / "src" / "console" / "static" / "index.html"

FLOW_IDS = {"path-a", "path-b", "fanout", "fire-poll", "memory", "openai-agents-api", "zero-copy"}
CHIPS = {"verified", "unverified", "waiting", "limit", "next"}
STATUSES = {"live", "onhold", "planned"}
INTERNAL = re.compile(
    r"\bD\d{2,3}\b|\bWS\d+\b|AM-API-\d+|\bSR-\d+|\.py\b|\.md\b|\.ya?ml\b|A2ALAB_|\b\d{12}\b"
)
# keys that are references or machinery, never rendered to a visitor
NOT_RENDERED = {
    "evidence",
    "id",
    "target",
    "component",
    "scenario",
    "handoff",
    "f",
    "l",
    "p",
    "rg",
    "env",
    "role",
    "status",
    "s",
    "chip",
    "doc",
    "refs",
    "a",
    "b",
    "kind",
    "c",
    "color",
    "at",
    "bars",
    "x",
    "z",
    "y",
    "maxW",
    "lon",
    "lat",
    "radius",
    "n",
    "dashed",
    "w",
    "countries",
    "cols",
}
# a step's caption is also key "x" — rendered. Handle steps explicitly below.

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


@cache
def facts() -> dict:
    out = subprocess.run(
        ["node", str(ROOT / "scripts" / "estate3d_facts.mjs")],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


@cache
def targets() -> dict:
    return yaml.safe_load((ROOT / "config" / "targets.yaml").read_text())["targets"]


@cache
def scenarios() -> set[str]:
    return set(yaml.safe_load((ROOT / "config" / "scenarios.yaml").read_text())["scenarios"])


def arch_level_ids() -> set[str]:
    from console.architecture import load

    return {lv["id"] for lv in load()["levels"]}


def walk(obj, where="estate"):
    """Yield (where, key, value) for every scalar in the facts tree."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                yield from walk(v, f"{where}.{k}")
            else:
                yield where, k, v
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{where}[{i}]")


def rooms(f):
    for pl in f["PLATFORMS"]:
        for b in pl["blocks"]:
            yield pl, b, None
            for fl in b.get("floors") or [{"rooms": b.get("rooms", [])}]:
                for r in fl["rooms"]:
                    yield pl, b, r


def test_estate_refs_resolve():
    f, l6 = facts(), (ROOT / "plan" / "09-deployment-map.md").read_text()
    seen = 0
    for where, k, v in walk(f):
        if k == "target":
            assert v in targets(), f"{where}: target {v!r} is not in config/targets.yaml"
        elif k == "scenario":
            assert v in scenarios(), f"{where}: scenario {v!r} is not in config/scenarios.yaml"
        elif k == "component":
            assert v in l6, f"{where}: component {v!r} is not named in plan/09"
        else:
            continue
        seen += 1
    assert seen > 40  # the world really is wired to the registry, not free text


def test_every_link_and_tour_hop_is_drawn():
    f = facts()
    ids = {pl["id"] for pl in f["PLATFORMS"]}
    for pl, b, r in rooms(f):
        ids.add((r or b)["id"])
    pairs = {(a, b) for a, b, *_ in f["LINKS"]}
    for a, b, kind, *_ in f["LINKS"]:
        assert a in ids and b in ids, f"link {a}->{b} names a node that is not drawn"
        assert kind in f["LINKS_KINDS"]
    for fl in f["FLOWS"]:
        for s in fl["steps"]:
            assert s["f"] in ids, f"{fl['id']}: step focuses {s['f']!r}, which is not drawn"
            for a, b in s.get("l", []):
                assert (a, b) in pairs, f"{fl['id']}: tour lights {a}->{b}, which is not a link"
    sites = {s["id"] for s in f["SITES"]}
    regions = {g["id"] for g in f["REGIONS"]}
    assert all(s["rg"] in regions for s in f["SITES"])
    assert all(pl["rg"] in regions for pl in f["PLATFORMS"])
    assert all(h["a"] in sites and h["b"] in sites for h in f["HOPS"])


def test_every_flow_hands_off_to_something_real():
    f = facts()
    assert {fl["id"] for fl in f["FLOWS"]} == FLOW_IDS
    levels = arch_level_ids()
    for fl in f["FLOWS"]:
        handoffs = fl.get("handoffs") or [fl["handoff"]]
        for h in handoffs:
            assert h.get("scenario") in scenarios() or h.get("level") in levels, fl["id"]
        assert fl["steps"] and all(s["chip"] in CHIPS for s in fl["steps"]), fl["id"]
        assert all(s.get("evidence") for s in fl["steps"]), f"{fl['id']}: a step cites nothing"
    memory = next(fl for fl in f["FLOWS"] if fl["id"] == "memory")
    assert [h["scenario"] for h in memory["handoffs"]] == [
        "customer-memory-claude",
        "customer-memory-openai",
        "customer-memory-agentforce",
    ]
    assert "same customer" in memory["close"]
    assert any(s["f"] == "af-memory" for s in memory["steps"])


def test_estate_status_never_overclaims():
    f, t = facts(), targets()
    for pl, b, r in rooms(f):
        node = r or b
        st = node.get("s") or pl.get("status") or "live"
        assert st in STATUSES, f"{node['id']}: unknown status {st!r}"
        tgt = node.get("target")
        if tgt and t[tgt].get("status") == "blocked-beta":
            assert st != "live", f"{node['id']}: blocked-beta target drawn live"
        if "mule" in node["id"] or (tgt or "").startswith("mule"):
            assert st == "onhold" or pl.get("status") == "onhold", node["id"]
    # the stopped MuleSoft gateway and the blocked native-A2A pilot are never live
    by_id = {(r or b)["id"]: (r or b) for _, b, r in rooms(f)}
    assert by_id["af-native-a2a"].get("s") == "onhold"
    assert by_id["mule-broker"].get("s") == "onhold"


def test_audience_strings_carry_no_internals():
    f = facts()
    checked = 0
    for fl in f["FLOWS"]:
        for audience in [fl.get("close", ""), *(h.get("label", "") for h in fl.get("handoffs", []))]:
            assert not INTERNAL.findall(audience), f"{fl['id']}: {audience!r}"
            checked += 1
        for s in fl["steps"]:
            for k in ("t", "x"):
                assert not INTERNAL.findall(s[k]), f"{fl['id']}: step {k}: {s[k]!r}"
                checked += 1
    rest = {k: v for k, v in f.items() if k != "FLOWS"}
    for where, k, v in walk(rest):
        if k in NOT_RENDERED or not isinstance(v, str):
            continue
        assert not INTERNAL.findall(v), f"{where}.{k}: {v!r}"
        checked += 1
    assert checked > 100


def test_no_account_shaped_ids_anywhere_in_the_world():
    for p in (EST / "estate.js", EST / "app.js", EST / "template.html"):
        text = p.read_text()
        assert not re.search(r"\b\d{12}\b", text), p.name
        # the sibling lab labelled its AWS account by the SSO profile name; we never do
        profile = os.environ.get("AWS_PROFILE", "").strip().lower()
        if profile:
            assert profile not in text.lower(), p.name


# ---------------------------------------------------------------- the page


def make_client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("A2ALAB_TRACE_DIR", str(tmp_path))
    import console.app as console_app

    importlib.reload(console_app)
    return TestClient(console_app.create_console_app(None))


def test_estate3d_page_inlines_everything(tmp_path, monkeypatch):
    # public: an <iframe src> cannot send the bearer header (no auth on this request)
    r = make_client(tmp_path, monkeypatch).get("/views/estate-3d")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    html = r.text
    # three.js itself mentions window.__THREE__, so look for the bare template markers
    for marker in ("__THREE__", "__ESTATE__", "__APP__", "__WORLD__"):
        assert f">{marker}<" not in html
    assert "as of __DATE__" not in html
    assert "<script src=" not in html and "cdn" not in html.lower()
    assert "export const FLOWS" in html and "export function start" in html


def test_estate3d_page_has_webgl_fallback():
    from console.estate3d import page

    html = page()
    assert 'id="nogl"' in html and "Architecture levels" in html


def test_estate3d_refuses_a_script_closer(tmp_path, monkeypatch):
    import console.estate3d as e3

    bad = tmp_path / "estate.js"
    bad.write_text("const s = '</script>';")
    monkeypatch.setitem(e3.SOURCES, "__ESTATE__", bad)
    e3._cache.clear()
    with pytest.raises(ValueError):
        e3.page()
    e3._cache.clear()


def test_estate3d_handoff_is_parent_safe():
    js = (EST / "app.js").read_text()
    assert "window.parent !== window" in js and "openExperiment" in js and "archNav" in js


def test_vendor_files_match_recorded_hashes():
    import hashlib

    readme = (EST / "README.md").read_text()
    for name in ("three.module.min.js", "countries-110m.json"):
        digest = hashlib.sha256((EST / "vendor" / name).read_bytes()).hexdigest()
        assert digest in readme, f"{name}: hash not recorded in estate3d/README.md"


# ---------------------------------------------------------------- the console entry


def test_arch_3d_render_key_includes_sub():
    html = INDEX.read_text()
    assert 'mainKey = `arch:${view.level || "*"}:${view.sub || ""}`' in html
    assert "archNav(event, '3d')" in html and "arch3dSub(" in html


def test_arch_3d_details_cites_sources():
    html = INDEX.read_text()
    start = html.index("ARCH_3D_DETAILS = `")
    seg = html[start : html.index("`;", start)]
    for ref in (
        "D129",
        "D116",
        "plan/09-deployment-map.md",
        "plan/20-console-presentation-mode.md",
    ):
        assert ref in seg


def test_tour_buttons_are_not_shadowed_by_the_next_build_chip():
    # the "Next build" evidence chip carries class `next`; a bare `#tour .next`
    # selector found the chip first and the tour could never reach its close card
    js = (EST / "app.js").read_text()
    assert "'#tour .next'" not in js and "'#tour .prev'" not in js
    assert "'#tour .row .next'" in js


def test_handoff_deep_links_into_the_console():
    # full-screen tab (not embedded): the close card navigates the top window to
    # /#open=scenario:<name> or /#arch=<level>; the console reads it at boot and
    # holds it through sign-in
    js, html = (EST / "app.js").read_text(), INDEX.read_text()
    assert "'#open=' + encodeURIComponent('scenario:'" in js and "'#arch='" in js
    assert "consoleDeepLink" in js and "window.consoleDeepLink" in html
    assert "readDeepLink();" in html and "applyDeepLink();" in html

# Estate 3D World Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A narrated 3D world of the A2A lab estate (plus a Regions world map) as a view in the
console's Architecture section, kept honest by a unit test and a new architecture-sweep phase.

**Architecture:** Port dcunited-dc1's three.js engine (`lab/systems3d/app.js`, facts-free, entry
`start(THREE, E, WORLD)`) unchanged in shape, write a new facts file `estate.js` for this estate,
inline everything into one self-contained page with a small Python module, serve it from the
console, and iframe it from the Architecture section. Tours end by calling the parent console's
`openExperiment('scenario', id)` (same-origin) or opening an Architecture level.

**Tech Stack:** three.js r170 (vendored), world-atlas 2.0.2 TopoJSON (vendored), FastAPI, vanilla
JS in `src/console/static/index.html`, pytest, node + `playwright-core` for the screenshot check.

**Spec:** `docs/superpowers/specs/2026-12-02-estate-3d-world-design.md`

## Global Constraints

- Prior art is read-only: `/Users/ryan.cox/projects/dcunited-dc1/lab/systems3d/` and `lab/lab/systems3d.py`. Copy from it, never edit it.
- No environment identifiers anywhere (account ids, project ids, org ids, SSO profile, subscription names). Regions only.
- Audience strings (everything rendered: names, captions `t`/`x`, `d`, `facts`, `note`, `lines`, legend, template chrome) carry no internal refs. The forbidden pattern is `\bD\d{2,3}\b|\bWS\d+\b|AM-API-\d+|\bSR-\d+|\.py\b|\.md\b|\.ya?ml\b|A2ALAB_|\b\d{12}\b`. Internal provenance goes only in an `evidence:` field, and the engine never renders that field.
- Claim chips are `Verified`, `Unverified`, `Waiting for fix`, `Known limit`, `Next build` (plan/20 contract). Each tour step has exactly one `chip`.
- A tour never shows a live result. Its last step carries `handoff: { scenario: '<scenarios.yaml key>' }` or `handoff: { level: '<plan/09 level id>' }`.
- A timing in a caption must appear in `plan/03-results.md` or plan/09, and is phrased "measured ~N s".
- One public copy. Visibility is the same as the Architecture section. No scrub pass.
- Files live under `src/console/static/estate3d/` (already in the image via `COPY src ./src`).
- Line length 100; `uv run ruff check . && uv run ruff format .` clean.

## Review Focus

1. **The parent console is absent** (offline single file, or the page opened directly at its URL). A handoff step must show a "open this in the lab console" link, not throw. Pinned by `shoot.js` offline run (Task 4) asserting no page errors on the last tour step.
2. **No WebGL** (projector laptop, locked-down browser). The page shows a plain message pointing at the Architecture levels instead of a blank canvas. Pinned by `test_estate3d_page_has_webgl_fallback` (Task 2).
3. **A scenario renamed or removed in `scenarios.yaml`.** CI fails naming the dangling id. Pinned by `test_estate_refs_resolve` (Task 1).
4. **Switching World → Regions → Details and back.** The tab shows the right pane, not the cached previous one (D57 render-key rule). Pinned by `test_arch_3d_render_key_includes_sub` (Task 3).
5. **A target goes `blocked-beta`, or the MuleSoft gateway stays stopped.** The world must not draw it live. Pinned by `test_estate_status_never_overclaims` (Task 1).

---

## File Structure

| Path | Responsibility |
|---|---|
| `src/console/static/estate3d/vendor/three.module.min.js` | three.js r170, copied unmodified from dc1 |
| `src/console/static/estate3d/vendor/countries-110m.json` | world-atlas countries, copied unmodified |
| `src/console/static/estate3d/app.js` | engine, ported from dc1; facts-free |
| `src/console/static/estate3d/estate.js` | the ONLY estate facts: platforms, links, flows, regions, sites, hops |
| `src/console/static/estate3d/template.html` | chrome + inline markers |
| `src/console/static/estate3d/shoot.js` | headless console-error + screenshot check (sweep-only) |
| `src/console/static/estate3d/README.md` | what it is, how to edit, vendor provenance (SHA-256, licence) |
| `src/console/estate3d.py` | inliner: `page() -> str`; `python -m console.estate3d [out.html]` |
| `scripts/estate3d_facts.mjs` | node: imports `estate.js`, prints it as JSON for the Python test |
| `tests/unit/test_estate3d.py` | consistency, honesty and page tests |
| `src/console/app.py` | route `GET /views/estate-3d` |
| `src/console/static/index.html` | Architecture "3D world" entry, World/Regions/Details |
| `.claude/workflows/architecture-sweep.js`, `skills/honesty-sweeps/references/architecture.md`, `skills/honesty-sweeps/scripts/log_run.py` | the 3D phase |
| `plan/00-decisions.md`, `plan/07-workstreams.md`, `config/workstream_status.yaml`, `plan/09-deployment-map.md`, `CLAUDE.md` | records |

---

### Task 1: Estate facts + consistency test

**Files:**
- Create: `src/console/static/estate3d/estate.js`, `scripts/estate3d_facts.mjs`, `tests/unit/test_estate3d.py`

**Interfaces:**
- Produces: `estate.js` ES module exporting the same names dc1's engine destructures: `PRODUCTS, LINKS_KINDS, ENVS, PLATFORMS, LINKS, FLOWS, REGIONS, SITES, HOPS`. It also exports `AS_OF_NOTE` (a string). Schema deltas from dc1:
  - every `PLATFORMS[].blocks[]` entry and every room carries exactly one of `target:` (a `config/targets.yaml` top-level target key), `component:` (a string that appears verbatim in plan/09's L6 table), or `scenario:`;
  - each block has `region:` (a `REGIONS[].id`);
  - `PLATFORMS[].role` is one of `cloud | salesforce | vendor | onhold`, replacing dc1's `home | companion | aws | ghost` (Task 2 maps the colours);
  - statuses are `s: 'live' | 'onhold' | 'planned'`;
  - `FLOWS[].steps[]` adds `chip` and `evidence`, and the last step adds `handoff`.
- `ENVS` becomes the estate's "districts" (the camera presets): `salesforce`, `aws`, `gcp`, `azure`, `heroku`, `vendors`, `mulesoft`.
- `scripts/estate3d_facts.mjs`: `node scripts/estate3d_facts.mjs` prints `JSON.stringify` of all exports to stdout.
- Test helper: `facts() -> dict` in the test module runs that node script via `subprocess` (`pytest.skip` if `node` is missing).

Content to write (from plan/09 L0–L5.8, `config/targets.yaml` `hosted:`, plan/09 "WS35 OpenAI Agents API pair"):
- **Regions:** AWS `us-east-1` (Virginia); GCP `us-central1`; Azure `eastus`; Salesforce org and Data 360 tenant `eu-central-1` (Frankfurt; plan/09 L5.8 — confirm against L5.8 text); MuleSoft CloudHub `us-east-1`; Heroku (read the region from plan/09 / `deploy/` for the LangGraph app); Anthropic and OpenAI as "vendor API (global)" with no map pin claim beyond "vendor-hosted". Each `REGIONS[].note` says where a reader can see it.
- **Seven FLOWS, ids fixed:**

| id | name | handoff |
|---|---|---|
| `path-a` | Agentforce reaches out | `{scenario: 'agentforce-to-claude'}` |
| `path-b` | A platform consults Agentforce | `{scenario: 'claude-to-agentforce'}` |
| `fanout` | One question, many agents | `{scenario: 'supplier-disruption-cma'}` |
| `fire-poll` | Fire now, collect later | `{scenario: 'account-brief-async'}` |
| `memory` | One customer, two agents, one memory | `{scenario: 'customer-memory-claude'}` |
| `openai-agents-api` | OpenAI's saved agent and its Agentforce twin | `{scenario: 'openai-agents-api-to-agentforce'}`; its penultimate step narrates the reverse direction (`agentforce-to-openai-agents-api`, "measured ~45 s live turn" from plan/09) |
| `zero-copy` | Data that never leaves its region | `{level: 'L5.8'}` |

- MuleSoft gateway blocks: `s: 'onhold'`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_estate3d.py`:

```python
def test_estate_refs_resolve():
    f = facts(); targets = set(yaml.safe_load(Path("config/targets.yaml").read_text())["targets"])
    scenarios = set(yaml.safe_load(Path("config/scenarios.yaml").read_text())["scenarios"])
    l6 = Path("plan/09-deployment-map.md").read_text()
    for ref in all_refs(f):            # yields ("target"|"component"|"scenario", value, where)
        kind, val, where = ref
        ok = {"target": val in targets, "scenario": val in scenarios, "component": val in l6}[kind]
        assert ok, f"{where}: {kind} {val!r} does not exist"

def test_every_flow_hands_off_to_something_real():
    f = facts(); assert {fl["id"] for fl in f["FLOWS"]} == {
        "path-a","path-b","fanout","fire-poll","memory","openai-agents-api","zero-copy"}
    for fl in f["FLOWS"]:
        h = fl["steps"][-1]["handoff"]
        assert h.get("scenario") in scenarios() or h.get("level") in arch_level_ids()
        assert all(s["chip"] in CHIPS for s in fl["steps"])

def test_estate_status_never_overclaims():
    # blocked-beta targets never drawn live; MuleSoft blocks are onhold
    ...assert block["s"] != "live" for every block whose target status == "blocked-beta"
    ...assert every block with component containing "MuleSoft" or "mulesoft" has s == "onhold"

def test_audience_strings_carry_no_internals():
    for where, text in audience_strings(facts()):   # skips keys: evidence, id, target, component,
        assert not INTERNAL.findall(text), where      # scenario, region, handoff, f, l, p, rg
```

`arch_level_ids()` uses `console.architecture.load()["levels"]` ids. `CHIPS` is the five chip strings, and `INTERNAL` is the Global Constraints regex. Check the real top-level keys of `targets.yaml`/`scenarios.yaml` and adjust the two loaders to match.

- [ ] **Step 2:** Run `uv run pytest tests/unit/test_estate3d.py -v`. Expected: FAIL (estate.js missing).
- [ ] **Step 3:** Write `scripts/estate3d_facts.mjs` (dynamic `import()` of `src/console/static/estate3d/estate.js` via a `file://` URL), then write `estate.js` with the content above.
- [ ] **Step 4:** Run the same command. Expected: 4 passed.
- [ ] **Step 5:** Commit: `git add src/console/static/estate3d/estate.js scripts/estate3d_facts.mjs tests/unit/test_estate3d.py && git commit -m "WS39: estate 3D facts + consistency tests"`

### Task 2: Engine, template, inliner, route

**Files:**
- Create: `src/console/static/estate3d/{app.js,template.html,README.md,vendor/*}`, `src/console/estate3d.py`
- Modify: `src/console/app.py` (add the route beside `/api/architecture`, ~line 1744)
- Test: `tests/unit/test_estate3d.py`

**Interfaces:**
- Consumes: Task 1's `estate.js` exports.
- Produces: `console.estate3d.page() -> str` (mtime-cached; raises `ValueError` if a source contains `</script`). Route `GET /views/estate-3d` returns it as `text/html`. `window.__estate` debug hook with the same members as dc1's `window.__dc1` (`select, startFlow, goView, next, fly, flow`).

- [ ] **Step 1: Failing tests**

```python
def test_estate3d_page_inlines_everything(tmp_path, monkeypatch):
    html = make_client(tmp_path, monkeypatch).get("/views/estate-3d").text
    assert "__THREE__" not in html and "__ESTATE__" not in html and "__APP__" not in html
    assert "<script src=" not in html and "cdn" not in html.lower()   # self-contained

def test_estate3d_page_has_webgl_fallback():
    assert 'id="nogl"' in page() and "Architecture levels" in page()

def test_estate3d_handoff_is_parent_safe():
    js = Path("src/console/static/estate3d/app.js").read_text()
    assert "window.parent !== window" in js and "openExperiment" in js
```

`make_client` reuses the `make_app` pattern from `tests/unit/test_console.py:19`.

- [ ] **Step 2:** Run the tests and verify they fail.
- [ ] **Step 3:** Copy the dc1 vendor files unmodified and record their `shasum -a 256` values plus licences (three.js r170 MIT, world-atlas 2.0.2 ISC) in `README.md`. Port `app.js`:
  - replace the dc1 role vocabulary (`ROLE_COL`, `ROLE_TXT`, `Y`, the AWS placement at line ~102, the legend at ~604–610) with `cloud/salesforce/vendor/onhold`;
  - drop the Org ID row (~476);
  - render a chip on the tour card;
  - on the last step, replace "Next" with "Try it live". That button calls `window.parent.openExperiment('scenario', id)` or `window.parent.archNav(null, level)` when `window.parent !== window`, else shows "Open this in the lab console";
  - rename `__dc1` to `__estate`;
  - add a WebGL probe that shows `#nogl` ("This 3D view needs WebGL. The Architecture levels show the same estate.").

  Write `template.html` from dc1's, with the brand line "A2A Interop Lab · the estate · as of __DATE__" and no dc1 toggles (keep the room labels toggle). Write `estate3d.py` modelled on dc1 `lab/lab/systems3d.py` without `public`/scrub. Add the route.
- [ ] **Step 4:** Run `uv run pytest tests/unit/test_estate3d.py -v`. Expected: all pass.
- [ ] **Step 5:** Commit `"WS39: estate 3D engine, inliner and /views/estate-3d"`.

### Task 3: Architecture section entry

**Files:**
- Modify: `src/console/static/index.html`, in `renderArchSide` (~8898), `archHtml` (~8916), `archNav` (~10068), and the render dispatch (~12209)
- Test: `tests/unit/test_console.py`

**Interfaces:**
- `view = { type: "arch", level: "3d", sub: "world" | "regions" | "details" }`
- `window.arch3dSub(sub)` switches the sub-view
- `archNav(ev, "3d")` opens the World sub-view (a tab opens on its content, never Details)
- The render key is `arch:${view.level||"*"}:${view.sub||""}`
- World and Regions are one iframe `src="/views/estate-3d#view=world|regions"`; the iframe is kept and the parent posts `goView` via `contentWindow.__estate.goView(...)` (same-origin) when it is loaded
- Details is markdown through `mdToHtml` citing D129, D116, `plan/09-deployment-map.md`, `plan/20-console-presentation-mode.md`: what produces the world (the hand-written `estate.js`), what checks it (the unit test plus the architecture-sweep 3D phase), where it is stored, and the caveat "the world is a teaching picture; the levels below are the reference"

- [ ] **Step 1: Failing tests**

```python
def test_arch_3d_render_key_includes_sub():
    html = INDEX.read_text()
    assert 'mainKey = `arch:${view.level || "*"}:${view.sub || ""}`' in html
    assert 'archNav(event, \'3d\')' in html and 'arch3dSub(' in html

def test_arch_3d_details_cites_sources():
    seg = html_between("ARCH_3D_DETAILS = `", "`;")
    for ref in ("D129", "D116", "plan/09-deployment-map.md", "plan/20-console-presentation-mode.md"):
        assert ref in seg
```

- [ ] **Step 2:** Run them and verify they fail.
- [ ] **Step 3:** Implement. Make "3D world" the first side-list row, above "All levels", styled as `.obs-plat`. Put the iframe in `.arch-figure` with `height: 72vh`. Add `allow="fullscreen"` and use the existing Full screen button pattern.
- [ ] **Step 4:** Run `uv run pytest tests/unit/test_console.py tests/unit/test_estate3d.py -v`. Expected: pass. Then `scripts/run_console.sh`, open Architecture → 3D world, run every tour, and switch the sub-views (Review Focus 4).
- [ ] **Step 5:** Commit `"WS39: Architecture → 3D world view"`.

### Task 4: Screenshot check + architecture-sweep 3D phase

**Files:**
- Create: `src/console/static/estate3d/shoot.js`
- Modify: `.claude/workflows/architecture-sweep.js` (new `phase('3D')` after `Drawings`, `meta.phases` entry, a `world3d` key in `result`); `skills/honesty-sweeps/references/architecture.md` (a `## 3D world` section); `skills/honesty-sweeps/scripts/log_run.py` (`"architecture-sweep": {"claims", "register", "drawings", "world3d"}`) and its test `tests/unit/test_honesty_sweeps_log.py`

**Interfaces:**
- `shoot.js` is dc1's, adapted:
  - env `EST3D_HTML` (default `/tmp/a2a-estate-3d.html`) and `EST3D_SHOTS`;
  - it waits on `window.__estate`;
  - for each of the 7 flows it steps through to the last step and screenshots, then does the same for `goView('regions')` and a mobile 390×844 overview;
  - it exits non-zero if any console error or page error occurs.
- Sweep phase schema `WORLD3D = {tests, shoot, drift:[{where, claim, actual, evidence, fix}]}`. The agent:
  1. runs `uv run pytest tests/unit/test_estate3d.py`;
  2. writes the page with `uv run python -m console.estate3d /tmp/a2a-estate-3d.html` (PYTHONPATH=src) and runs `shoot.js`;
  3. checks every `REGIONS`/block `region` against plan/09 prose and `deploy/` scripts, every `s:` against plan/09 + `config/workstream_status.yaml`, every caption timing against `plan/03-results.md`, and every caption against the plan/20 evidence contract;
  4. checks coverage: each hosted component in plan/09 L6 is either in `estate.js` or listed as intentionally omitted;
  5. **reports** drift as proposed edits and never edits `estate.js`.

  Each drift item is refuted by a second agent (`phase: '3D'`, same pattern as the Verify phase) before it is reported.

- [ ] **Step 1: Failing test.** In `tests/unit/test_honesty_sweeps_log.py`, a v2 architecture log without a `world3d` inventory is rejected and one with it is accepted (copy the existing architecture fixture, then add `world3d`).
- [ ] **Step 2:** Run `uv run pytest tests/unit/test_honesty_sweeps_log.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `log_run.py`, the reference doc section, the workflow phase and `shoot.js`.
- [ ] **Step 4:** Run the test again; expected PASS. Then `PYTHONPATH=src uv run python -m console.estate3d /tmp/a2a-estate-3d.html && NODE_PATH=$(npm root -g) node src/console/static/estate3d/shoot.js`. Expected output: `no console errors`. Install `playwright-core` globally if missing, with operator OK. Open the shots and eyeball every tour's last step and the Regions view.
- [ ] **Step 5:** Commit `"WS39: estate 3D screenshot check + architecture-sweep 3D phase"`.

### Task 5: Records + image smoke

**Files:** `plan/00-decisions.md` (append D129), `plan/07-workstreams.md` (append `## WS39 — Estate 3D world (raised 2026-12-02, D129)` with items = Tasks 1–4), `config/workstream_status.yaml` (`WS39: {status: in-progress, updated: 2026-12-02}`), `plan/09-deployment-map.md` (L6 row for `src/console/static/estate3d/` + `src/console/estate3d.py` → part of `deploy/console/deploy_console.sh` → "the 3D world page at `/views/estate-3d`" → AWS), `CLAUDE.md` (Commands: `PYTHONPATH=src uv run python -m console.estate3d out.html`; Conventions: "`estate.js` is hand-written; change it in the same change as a component's region/status; the sweep's 3D phase reports drift"), `src/console/static/estate3d/README.md`.

- [ ] **Step 1:** Write the records. The ADR cites D57, D113, D116 and plan/20.
- [ ] **Step 2:** Run `uv run pytest && uv run ruff check . && uv run ruff format --check .`. Expected: green (this also runs `test_architecture.py` over the new L6 row, and the no-account-id guard over new tracked files after `git add`).
- [ ] **Step 3:** Image smoke: `docker build -f deploy/console/Dockerfile -t a2alab-console:est3d . && docker run --rm -p 8299:8200 --env-file .env a2alab-console:est3d`, then `curl -s localhost:8299/views/estate-3d | grep -c "A2A Interop Lab"`. Expected: `1`. Use the temp `DOCKER_CONFIG` workaround if `docker login`/keychain hangs.
- [ ] **Step 4:** Commit `"WS39/D129: records for the estate 3D world"`. Deploying (`deploy/console/deploy_console.sh`, full rebuild) is the operator's call; report it as pending.

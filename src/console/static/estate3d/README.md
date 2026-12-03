# estate3d — the lab estate as a 3D world (D129 / WS39)

A navigable 3D picture of the A2A lab estate with narrated tours of the experiments'
call paths and a Regions world map, served at `/views/estate-3d` and embedded in the
console's Architecture section ("3D world"). Built for live demos with visitors; the
plan/09 levels stay the reference.

| File | What it is |
|---|---|
| `estate.js` | **The only file holding estate facts.** Hand-written: districts, platforms, buildings, rooms, links, the seven tours, regions, sites and hops. |
| `app.js` | The engine (scene, layout, picking, camera, tours, regions). No facts. Ported from the operator's dcunited-dc1 `lab/systems3d/` (a local sibling repo). |
| `template.html` | The page shell, with markers `console/estate3d.py` fills in. |
| `shoot.js` | Headless screenshot + console-error check, run by the architecture-sweep 3D phase. |
| `vendor/` | Third-party code, copied unmodified (below). |

## Rules for `estate.js`

- Change it **in the same change** as a component's region, host or status.
- Every building or room carries what it depicts: `target:` (a `config/targets.yaml` key),
  `scenario:` (a `config/scenarios.yaml` key) or `component:` (a name in plan/09's L6 table).
- Tour captions follow plan/20's evidence contract (D116): only backed claims, one chip per
  step (`verified | unverified | waiting | limit | next`), an internal `evidence:` field that
  is never rendered, no internal refs in audience text, and a closing handoff to the real
  experiment or architecture level.
- Regions only, never accounts.

`tests/unit/test_estate3d.py` enforces the mechanical half; the architecture-sweep 3D phase
reports the rest (regions vs plan/09, captions vs `plan/03-results.md`).

## Write the offline file / check it

```sh
PYTHONPATH=src uv run python -m console.estate3d /tmp/a2a-estate-3d.html
# headless check (needs playwright-core in some NODE_PATH and a chromium headless shell)
NODE_PATH=<dir>/node_modules EST3D_HTML=/tmp/a2a-estate-3d.html node src/console/static/estate3d/shoot.js
```

## Vendored

| File | Source | Licence | SHA-256 |
|---|---|---|---|
| `vendor/three.module.min.js` | three.js r170, `unpkg.com/three@0.170.0/build/three.module.min.js` | MIT | `08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7` |
| `vendor/countries-110m.json` | world-atlas 2.0.2, `countries-110m.json` (Natural Earth, public domain) | ISC | `2516c915867c7baf18ddec727aec46c315541a07cfb3d79a6559b05d5e94eee8` |

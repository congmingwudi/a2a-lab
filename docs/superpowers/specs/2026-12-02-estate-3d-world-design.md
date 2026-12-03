# Estate 3D world — design (WS39 / D129, proposed)

## Intent

A third way to see the Architecture section: the A2A lab estate as a navigable 3D world, with
**narrated guided tours** of how each experiment's call path travels across the platforms, and a
**Regions** view placing every component on a world map. It is for **live demos with visitors**:
a presenter walks an audience through the estate as a story, then lands on the real experiment
to run it. The Architecture section's levels stay the reference; the world is the storytelling
lens over the same facts.

Prior art is the operator's own dcunited-dc1 lab (`lab/systems3d/` in that repo — a local
sibling project, not in this repo): orgs as floating platforms, products as glass buildings,
features as lit rooms, arcs with moving particles for flows, guided tours, a Regions world map,
click-to-inspect panels, and a sweep phase that checks the hand-written estate file for drift.

## Goals

- One self-contained page (three.js + world atlas inlined, no CDN) served by the console and
  embedded as a view in the Architecture section, also writable as one offline HTML file.
- The estate: each **cloud/vendor is a platform** (AWS us-east-1, GCP us-central1, Azure
  eastus, Salesforce org + Data 360 tenant, Heroku, MuleSoft CloudHub, Anthropic, OpenAI);
  each **hosted component is a building** (console, bridge, faces, shim, AgentCore runtimes,
  Agent Engine, Foundry agent, LangGraph app, harvest Lambdas, Aurora…); each **face/protocol
  endpoint is a room** (REST / MCP / A2A). Status (live / on-hold / planned) is visible, with
  on-hold things (e.g. the stopped MuleSoft gateway) drawn as such.
- **Narrated tours**, seven to start: Path A (Agentforce reaches out via the bridge),
  Path B (a platform consults Agentforce), the supplier-disruption fan-out, A2A fire-then-poll,
  customer memory continuity (Claude teaches → OpenAI recalls), the OpenAI Agents API pair
  (saved agent ↔ its dedicated Agentforce twin, both directions), and the cross-region Zero
  Copy path. Each step moves the camera, lights the hop, and shows a short caption written for a
  visitor. The last step hands off to the authoritative experiment in the console.
- **Regions view**: the same components on a world map, numbered arcs for cross-region hops,
  with the L5.8 lesson (org + tenant in-region, store cross-region) told honestly.
- The **architecture-sweep** gains a **3D** phase that keeps the world true.

## Non-goals

- No live data in the world: no live traffic, no live run results, no timings beyond those
  already recorded in `plan/03-results.md`.
- Not a replacement for plan/09 levels, Details panes, or the presentation mode in plan/20.
- No edits to dcunited-dc1.

## Anti-goals (failure even if it works)

- The world tells a visitor something false: a component in the wrong region, a
  stopped component shown live, a hop that doesn't exist, a claimed measurement no result backs.
- Audience copy leaking internals: ADR/workstream numbers, repo paths, env var names, account
  ids, org ids.
- A feature that only works locally: files not in the console image.

## Constraints

- **Evidence contract from plan/20 (D116) applies to every tour caption**: only behaviour backed
  by config, a trace, a repeatable measured result, or a labelled open question; claim strength
  shown with the same chips (Verified, Unverified, Waiting for fix, Known limit, Next build); no
  internal references in audience copy; a tour never fakes a live result and ends in a handoff to
  the real experiment.
- No environment identifiers anywhere (CLAUDE.md) — so unlike dc1 there is one copy, no
  scrubbed/raw pair. Regions only, never accounts.
- Deployed via the console image: `src/console/static/` is already under `COPY src ./src`; the
  builder confirms nothing else is needed and smoke-tests the image route.
- D57 canvas template: the view gets a Details sub-tab saying what produces the world (a
  hand-written `estate.js`), what it is checked against, and its caveats, citing real `D<n>`
  and `plan/*.md`.
- Vendored third-party code is recorded with source + SHA-256 + licence (three.js r170 MIT,
  world-atlas 2.0.2 ISC), copied unmodified from dc1's vendor dir.

## Approaches considered

- **A — port dc1's engine, hand-write the estate, guard with a consistency test (chosen).**
  Narration stays human-quality and the layout is staged for a demo; a unit test fails CI when
  `estate.js` names a target/scenario that config lacks or misstates a status; the sweep's 3D
  phase catches the subtler drift (regions vs plan/09, captions vs measured results).
- B — generate the world from config. Structure can't drift, but narration can't be generated
  and an algorithmic layout is hard to stage for a story.
- C — a scene type inside the plan/20 presentation mode. Reuses scene nav, but couples a large
  three.js page to an already-13k-line `index.html` and loses the offline single file.

## Decided shape

- `src/console/static/estate3d/`: `estate.js` (the only file holding estate facts),
  `app.js` (ported from dc1: scene, layout, picking, camera, tours, regions — no facts),
  `template.html`, `vendor/`, `README.md`, and a headless `shoot.js` check.
- A small Python module (dc1's `lab/lab/systems3d.py` pattern) inlines the sources into one page,
  cached by mtime; a console route serves it; `python -m` writes the offline file.
- Architecture section: a new "3D world" entry (alongside the levels) with sub-views World /
  Regions / Details; the page is iframed same-origin.
- `estate.js` entries carry the ids they claim to depict (`target:` ids from
  `config/targets.yaml`, `scenario:` ids from `config/scenarios.yaml`, a `region:`), so the
  unit test and the sweep can compare mechanically.
- Unit test (`tests/unit/`): every referenced target/scenario exists; statuses agree; no
  internal-reference patterns (`D\d+`, `WS\d+`, repo paths, env-var shapes) in audience strings;
  no account-id shapes.
- Architecture-sweep: a **3D** phase in `.claude/workflows/architecture-sweep.js` and
  `skills/architecture-sweep/SKILL.md` — checks components, statuses and regions against
  `targets.yaml`, `plan/09` and deploy scripts, and tour captions against `plan/03-results.md`
  and plan/20's contract; runs the unit test and `shoot.js`; reports drift as proposed edits
  (never applies narration edits unasked).
- Records: D129 in `plan/00-decisions.md`, WS39 in `plan/07-workstreams.md` and
  `config/workstream_status.yaml`, plan/09 mentions the view (it adds no deployed component),
  CLAUDE.md gets a one-line command + convention.

## Settled after builder check (author's calls, flagged for review)

- **Ids and sources of truth.** Each `estate.js` entry carries one of `target:` (a
  `config/targets.yaml` key), `scenario:` (a `config/scenarios.yaml` key) or `component:` (a
  name that must appear in plan/09's L6 code → deployment table). Non-target buildings
  (Aurora, harvest Lambdas, MuleSoft gateway, Data 360, Anthropic/OpenAI) use `component:`. The
  unit test checks all three resolve.
- **Regions** live only in `estate.js` (`region:`). `targets.yaml` gets no schema change; the
  sweep's 3D phase checks regions against plan/09 prose and deploy scripts.
- **Status vocabulary.** The world uses live / on-hold / planned. The unit test enforces only the
  mechanical part: a `blocked-beta` target is never drawn `live`. Everything else about
  status is up to the sweep.
- **Tours → handoffs.** Path A → `agentforce-to-claude` experiment; Path B →
  `claude-to-agentforce`; fan-out → `supplier-disruption-cma`; fire-then-poll →
  `account-brief-async`; memory → `customer-memory-claude` (the teach/recall pair);
  **OpenAI Agents API pair** (the latest experiment, WS35; plan/09 "WS35 OpenAI
  Agents API pair") → `openai-agents-api-to-agentforce`, with a closing step showing the
  reverse direction (`agentforce-to-openai-agents-api`, measured 44.6 s live turn); Zero Copy has
  no runnable experiment, so it ends on the Architecture L5.8 level. Every `handoff:` is a
  scenario id or an arch level id, and the test checks it resolves.
- **Caption provenance.** Audience strings show the chip only. Each step carries an internal
  `evidence:` field (D-numbers, plan/03 rows) that is never rendered. The no-internals test
  scans rendered fields and skips `evidence:`. A timing appears in a caption only if it exists
  in `plan/03-results.md` (that is the sweep's check), and it is phrased as "measured ~45 s", not
  as a promise.
- **Visibility.** The world has the same visibility as the Architecture section: public, since
  the repo is open source and the estate holds no ids. The offline file is therefore safe to
  share by construction.
- **Nav.** "3D world" is a peer entry above the levels in the Architecture side list
  (`view.type="arch"`, `view.level="3d"`, `view.sub` = world | regions | details). The render
  cache key includes the sub-view. Without WebGL the page shows a plain message pointing at the
  levels.
- **Prior art is JS-only here.** The inliner and the vendor provenance are written fresh: the
  dc1 Python module lives at `lab/lab/systems3d.py`, beside its sources rather than inside them,
  and is reference only. SHA-256 values and licences go in `estate3d/README.md`.
- **`shoot.js`** runs only in the sweep, not in CI.

## Left to the builder

Exact layout coordinates and colours; which per-step chips each caption carries (from the
evidence); the precise set of buildings (derived from plan/09 L0/L1 + targets.yaml `hosted:`);
whether `shoot.js` runs via Playwright MCP or node `playwright-core`.

## Builder's calls (2026-12-02)

The choices made while building, unattended, are recorded in D129 (`plan/00-decisions.md`) under **Builder's calls**.

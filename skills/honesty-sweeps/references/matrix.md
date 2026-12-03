# Matrix honesty sweep

Source: `plan/02-matrix.md`, including every protocol cell, backend note, declined cell, and findings-ledger claim. Use `skills/honesty-sweeps/scripts/matrix_inventory.py` for stable IDs and source line locators; read the **current** claim text after parsing. Do not copy IDs or verdicts from an old log. Retain exact claimed status, latency, and notes. Compare with `config/targets.yaml` and `config/scenarios.yaml`.

For each record, check:

- Target exists and its `native`, `via-bridge`, `via-shim`, or `blocked-beta` status matches the claim.
- Every numerical or measured claim resolves to a recorded run in `plan/03-results.md`, a dated ADR in `plan/00-decisions.md`, or a measured section of `plan/07-workstreams.md`.
- `src/` implements the implied client, server, and platform path; a cell described as working today has a live scenario where applicable.
- Hosted claims have the corresponding creation path under `deploy/` and, when live state is accessible, the actual resource. A local implementation alone does not prove hosting.
- A blocked or unsupported claim is also drift if code, config, and evidence now support it.

Classify an audited record as `consistent`, `discrepancy`, or `unverifiable`; a screened record stays `not_assessed`. A material mismatch first enters `proposed_findings`, then `confirmed_findings` only after independent refutation upholds it. State how each numerical claim was counted and check dated historical claims at the relevant commit. Do not edit the matrix during this sweep. Use the shared v2 inventory and count schema; report audited, screened, unaudited, confirmed, pending and `complete` separately.

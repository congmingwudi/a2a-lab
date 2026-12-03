# Matrix honesty sweep

Source: `plan/02-matrix.md`, including every protocol cell and findings-ledger claim. Inventory one record per direction × protocol or ledger row, retaining exact claimed status, latency, and notes. Compare with `config/targets.yaml` and `config/scenarios.yaml`.

For each record, check:

- Target exists and its `native`, `via-bridge`, `via-shim`, or `blocked-beta` status matches the claim.
- Every numerical or measured claim resolves to a recorded run in `plan/03-results.md`, a dated ADR in `plan/00-decisions.md`, or a measured section of `plan/07-workstreams.md`.
- `src/` implements the implied client, server, and platform path; a cell described as working today has a live scenario where applicable.
- Hosted claims have the corresponding creation path under `deploy/` and, when live state is accessible, the actual resource. A local implementation alone does not prove hosting.
- A blocked or unsupported claim is also drift if code, config, and evidence now support it.

Classify each record as `consistent`, `discrepancy`, or `unverifiable`. Report a discrepancy only for a material mismatch that would mislead a reader, with specific evidence. Refute every proposed discrepancy against the cited files. Do not edit the matrix during this sweep. Result fields: `audited`, `consistent`, `confirmed_discrepancies`, `unverifiable`, and per-record findings with verification.

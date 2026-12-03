# Insights audit

Source: every entry of `config/insights.yaml`. Inventory each insight ID and each checkable atomic claim in headline, evidence, and advisory, including numbers, dates, named incidents, and verification-date parentheticals. Use stable IDs such as `<insight-id>:evidence:2`; do not count a refs-existence screen as an evidence audit. Do not sample.

For each insight:

- A `measured` number needs a resolving run, trace, or plan anchor and must be reproducible in principle. Name the counting method and source revision when correcting a number. Evidence can live in `plan/03-results.md`, a dated ADR, a measured section of `plan/07-workstreams.md`, `plan/05-observability.md`, or `build-notes/`.
- An `observed` claim needs documented observation in `plan/` or `build-notes/`.
- Every ref must resolve to an existing, relevant path, ADR, or run ID. A nearby discussion in another file can soften an unsupported claim into a refs gap, but does not make a dead cited ref valid.
- Check current code and config for facts that were true when written but have since been superseded.

Assign each audited claim's `outcome` and the insight's `artifact_tier`: `measured` when the artifact resolves and numbers are reproducible in principle; `observed` when an artifact existed and is documented but cannot now be reproduced; `hypothesis` when no backing artifact resolves or a cited ref is dead; `unverifiable` when the primary check cannot answer the claim. Record `dead_refs`. Put problems and tier demotions in `proposed_findings`; only independently upheld ones enter `confirmed_findings`. A refuted or pending problem cannot lower the published tier in this mode. Include the sentence “The critic demoted N of M insights (H to hypothesis), and caught K citing a ref that no longer resolves,” counting only confirmed results. Do not edit `config/insights.yaml`; the run reports corrections. Use the shared v2 inventory and count schema, with separate per-insight and per-claim counts in the narrative summary.

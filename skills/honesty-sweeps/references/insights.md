# Insights audit

Source: every entry of `config/insights.yaml`. Inventory ID, declared status, refs, and each checkable claim in headline, evidence, and advisory, including numbers, dates, named incidents, and verification-date parentheticals. Do not sample.

For each insight:

- A `measured` number needs a resolving run, trace, or plan anchor and must be reproducible in principle. Evidence can live in `plan/03-results.md`, a dated ADR, a measured section of `plan/07-workstreams.md`, `plan/05-observability.md`, or `build-notes/`.
- An `observed` claim needs documented observation in `plan/` or `build-notes/`.
- Every ref must resolve to an existing, relevant path, ADR, or run ID. A nearby discussion in another file can soften an unsupported claim into a refs gap, but does not make a dead cited ref valid.
- Check current code and config for facts that were true when written but have since been superseded.

Assign `artifact_tier`: `measured` when the artifact resolves and numbers are reproducible in principle; `observed` when an artifact existed and is documented but cannot now be reproduced; `hypothesis` when no backing artifact resolves or a cited ref is dead. Record `dead_refs`. Refute every proposed problem and tier demotion. Report all confirmed problems and every confirmed downgrade from declared to artifact tier. Include an artifact sentence: “The critic demoted N of M insights (H to hypothesis), and caught K citing a ref that no longer resolves.” Do not edit `config/insights.yaml`; the run reports corrections. Result fields: `audited`, `backed`, `confirmed_problems`, `demotions`, `artifact`, and per-insight findings with verification.

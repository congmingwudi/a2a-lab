"""The Codex sweep archive must reject inflated counts and unverified findings."""

from __future__ import annotations

import importlib.util
import hashlib
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "skills/honesty-sweeps/scripts/log_run.py"
ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("honesty_log_run", SCRIPT)
assert SPEC and SPEC.loader
log_run = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(log_run)


def result(*, depth: str = "audited", complete: bool = True) -> dict:
    record = {"id": "matrix:a", "depth": depth, "outcome": "consistent"}
    if depth == "audited":
        record["primary_evidence"] = [{"locator": "config/targets.yaml:12", "result": "supports"}]
    else:
        record["outcome"] = "not_assessed"
    return {
        "schema_version": 2,
        "mode": "matrix-honesty-sweep",
        "auditor": "codex",
        "source_fingerprints": {
            "plan/02-matrix.md": hashlib.sha256(
                (ROOT / "plan/02-matrix.md").read_bytes()
            ).hexdigest()
        },
        "complete": complete,
        "inventories": {
            "claims": {
                "inventoried_ids": ["matrix:a"],
                "records": [record],
                "counts": {"inventoried": 1, "screened": 0, "audited": 1, "unaudited": 0},
            }
        },
        "proposed_findings": [],
        "confirmed_findings": [],
        "pending_refutation": [],
        "supersedes": None,
        "limits": [],
    }


def finding(verdict: str = "upheld", refuter: str = "claude") -> dict:
    return {
        "id": "finding:1",
        "claim_id": "matrix:a",
        "detail": "The matrix calls this native, but the target is a shim.",
        "verification": {
            "finding_id": "finding:1",
            "result": verdict,
            "refuter": refuter,
            "reason": "The configured target goes through the shim endpoint.",
            "evidence": ["config/targets.yaml:12"],
        },
    }


def test_valid_complete_run(tmp_path):
    log_run.validate_result(result(), "matrix-honesty-sweep", tmp_path)


@pytest.mark.parametrize("wrong", [0, 2])
def test_rejects_inflated_or_deflated_audit_count(tmp_path, wrong):
    data = result()
    data["inventories"]["claims"]["counts"]["audited"] = wrong
    with pytest.raises(ValueError, match="audited"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_rejects_duplicate_or_missing_inventory_ids(tmp_path):
    data = result()
    data["inventories"]["claims"]["inventoried_ids"] = ["matrix:a", "matrix:a"]
    with pytest.raises(ValueError, match="duplicate"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)
    data["inventories"]["claims"]["inventoried_ids"] = ["matrix:a", "matrix:b"]
    with pytest.raises(ValueError, match="coverage"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_screened_claim_cannot_complete_run_or_claim_verdict(tmp_path):
    data = result(depth="screened")
    data["inventories"]["claims"]["counts"].update(screened=1, audited=0)
    with pytest.raises(ValueError, match="complete"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)
    data["complete"] = False
    log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)
    data["inventories"]["claims"]["records"][0]["outcome"] = "consistent"
    with pytest.raises(ValueError, match="not_assessed"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_audited_claim_requires_primary_evidence_attempt(tmp_path):
    data = result()
    data["inventories"]["claims"]["records"][0]["primary_evidence"] = []
    with pytest.raises(ValueError, match="primary_evidence"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_same_agent_cannot_confirm_finding(tmp_path):
    data = result()
    data["proposed_findings"] = [finding(refuter="codex")]
    data["confirmed_findings"] = ["finding:1"]
    with pytest.raises(ValueError, match="independent"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


@pytest.mark.parametrize("refuter", ["Codex", " codex "])
def test_same_agent_case_or_whitespace_variant_cannot_confirm(tmp_path, refuter):
    data = result()
    data["proposed_findings"] = [finding(refuter=refuter)]
    data["confirmed_findings"] = ["finding:1"]
    with pytest.raises(ValueError, match="independent"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_pending_refutation_is_partial_and_not_confirmed(tmp_path):
    data = result(complete=False)
    data["proposed_findings"] = [finding(verdict="unverified", refuter="")]
    data["pending_refutation"] = ["finding:1"]
    log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)
    data["complete"] = True
    with pytest.raises(ValueError, match="complete"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)
    data["complete"] = False
    data["confirmed_findings"] = ["finding:1"]
    with pytest.raises(ValueError, match="confirmed"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_independent_refutation_tracks_exact_finding(tmp_path):
    data = result()
    data["proposed_findings"] = [finding()]
    data["confirmed_findings"] = ["finding:1"]
    log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)
    data["proposed_findings"][0]["verification"]["finding_id"] = "finding:other"
    with pytest.raises(ValueError, match="finding_id"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_supersedes_existing_log_of_same_mode(tmp_path):
    old = tmp_path / "matrix-honesty-sweep-old.json"
    old.write_text('{"mode":"matrix-honesty-sweep"}')
    data = result()
    data["supersedes"] = old.name
    log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)
    data["supersedes"] = "missing.json"
    with pytest.raises(ValueError, match="supersedes"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_requires_mode_specific_inventories(tmp_path):
    data = result()
    data["mode"] = "architecture-sweep"
    data["source_fingerprints"] = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in log_run.SOURCE_KEYS["architecture-sweep"]
    }
    with pytest.raises(ValueError, match="register"):
        log_run.validate_result(data, "architecture-sweep", tmp_path)


def test_rejects_fingerprint_that_does_not_match_current_source(tmp_path):
    data = result()
    data["source_fingerprints"]["plan/02-matrix.md"] = "0" * 64
    with pytest.raises(ValueError, match="fingerprint"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_architecture_requires_all_claim_sources(tmp_path):
    data = result()
    data["mode"] = "architecture-sweep"
    data["source_fingerprints"] = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in ("plan/07-workstreams.md", "plan/09-deployment-map.md")
    }
    with pytest.raises(ValueError, match="source_fingerprints lacks"):
        log_run.validate_result(data, "architecture-sweep", tmp_path)


def test_rejects_misspelled_audited_outcome(tmp_path):
    data = result()
    data["inventories"]["claims"]["records"][0]["outcome"] = "consistnet"
    with pytest.raises(ValueError, match="invalid audited outcome"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)


def test_refuted_verdict_needs_counterexample(tmp_path):
    data = result()
    data["proposed_findings"] = [finding(verdict="refuted")]
    with pytest.raises(ValueError, match="counterexample"):
        log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)
    data["proposed_findings"][0]["verification"]["counterexample"] = (
        "The source uses a bridge target, not a shim."
    )
    log_run.validate_result(data, "matrix-honesty-sweep", tmp_path)

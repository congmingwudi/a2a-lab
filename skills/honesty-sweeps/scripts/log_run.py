"""Validate and archive one Codex honesty sweep result (D128/WS38)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys


MODES = {
    "matrix-honesty-sweep": {"claims"},
    "insights-audit": {"claims"},
    "workstream-honesty": {"items", "status"},
    "architecture-sweep": {"claims", "register", "drawings"},
}
SOURCE_KEYS = {
    "matrix-honesty-sweep": {"plan/02-matrix.md"},
    "insights-audit": {"config/insights.yaml"},
    "workstream-honesty": {"plan/07-workstreams.md"},
    "architecture-sweep": {
        "plan/01-architecture.md",
        "plan/05-observability.md",
        "plan/07-workstreams.md",
        "plan/09-deployment-map.md",
        "plan/10-operations.md",
        "config/diagrams.yaml",
        "config/targets.yaml",
        "config/workstream_status.yaml",
        "src/console/static/index.html",
        "README.md",
    },
}
DEPTHS = {"audited", "screened", "unaudited"}
EVIDENCE_RESULTS = {"supports", "contradicts", "inconclusive", "inaccessible"}
VERDICTS = {"upheld", "refuted", "unverified"}
AUDITED_OUTCOMES = {
    "matrix-honesty-sweep": {"claims": {"consistent", "discrepancy", "unverifiable"}},
    "insights-audit": {"claims": {"measured", "observed", "hypothesis", "unverifiable"}},
    "workstream-honesty": {
        "items": {"done", "not_done", "ambiguous", "unverifiable"},
        "status": {"accurate", "stale", "ambiguous", "unverifiable"},
    },
    "architecture-sweep": {
        "claims": {"accurate", "stale", "unverifiable"},
        "register": {"accurate", "stale", "unverifiable"},
        "drawings": {"current", "stale", "missing", "unverifiable"},
    },
}
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
ROOT = Path(__file__).resolve().parents[3]


def _object(value: object, label: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _items(value: object, label: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    return value


def _ids(value: object, label: str) -> list[str]:
    ids = _items(value, label)
    if any(not isinstance(item, str) or not item.strip() for item in ids):
        raise ValueError(f"{label} must contain nonempty string IDs")
    if len(ids) != len(set(ids)):
        raise ValueError(f"{label} contains duplicate IDs")
    return ids


def _evidence(value: object, label: str) -> None:
    entries = _items(value, label)
    if not entries:
        raise ValueError(f"{label} requires at least one primary_evidence attempt")
    for entry in entries:
        item = _object(entry, label)
        locator = item.get("locator")
        if not isinstance(locator, str) or not locator.strip():
            raise ValueError(f"{label} needs a source locator")
        if item.get("result") not in EVIDENCE_RESULTS:
            raise ValueError(f"{label} needs a supported evidence result")


def _inventory(mode: str, scope: str, value: object) -> tuple[set[str], dict[str, str], bool]:
    inventory = _object(value, f"inventories.{scope}")
    ids = _ids(inventory.get("inventoried_ids"), f"{scope}.inventoried_ids")
    records = _items(inventory.get("records"), f"{scope}.records")
    record_ids: list[str] = []
    depths: dict[str, str] = {}
    for raw in records:
        record = _object(raw, f"{scope}.record")
        rid = record.get("id")
        if not isinstance(rid, str) or not rid.strip():
            raise ValueError(f"{scope}.record needs an ID")
        record_ids.append(rid)
        depth = record.get("depth")
        if depth not in DEPTHS:
            raise ValueError(f"{scope}.{rid} has invalid depth")
        depths[rid] = depth
        outcome = record.get("outcome")
        if depth == "audited":
            _evidence(record.get("primary_evidence"), f"{scope}.{rid}.primary_evidence")
            if not isinstance(outcome, str) or outcome not in AUDITED_OUTCOMES[mode][scope]:
                raise ValueError(f"{scope}.{rid} has invalid audited outcome: {outcome}")
        elif outcome != "not_assessed":
            raise ValueError(f"{scope}.{rid} must use outcome not_assessed at depth {depth}")
    _ids(record_ids, f"{scope}.record IDs")
    if set(ids) != set(record_ids):
        raise ValueError(f"{scope} inventory coverage differs from record IDs")
    counts = _object(inventory.get("counts"), f"{scope}.counts")
    expected = {"inventoried": len(ids)}
    expected.update({depth: sum(d == depth for d in depths.values()) for depth in DEPTHS})
    for key, number in expected.items():
        if type(counts.get(key)) is not int or counts[key] != number:
            raise ValueError(f"{scope}.counts.{key} must equal {number}")
    return set(ids), depths, all(depth == "audited" for depth in depths.values())


def _findings(data: dict, depths: dict[str, str]) -> bool:
    proposals = _items(data.get("proposed_findings"), "proposed_findings")
    confirmed = set(_ids(data.get("confirmed_findings"), "confirmed_findings"))
    pending = set(_ids(data.get("pending_refutation"), "pending_refutation"))
    seen: set[str] = set()
    upheld: set[str] = set()
    unverified: set[str] = set()
    auditor = data["auditor"]
    for raw in proposals:
        finding = _object(raw, "proposed_finding")
        fid = finding.get("id")
        if not isinstance(fid, str) or not fid.strip():
            raise ValueError("proposed_finding needs an ID")
        if fid in seen:
            raise ValueError("proposed_findings contains duplicate IDs")
        seen.add(fid)
        claim_id = finding.get("claim_id")
        if claim_id not in depths:
            raise ValueError(f"{fid} refers to a missing claim_id")
        if not isinstance(finding.get("detail"), str) or not finding["detail"].strip():
            raise ValueError(f"{fid} needs a detail")
        verification = _object(finding.get("verification"), f"{fid}.verification")
        verdict = verification.get("result")
        if verdict not in VERDICTS:
            raise ValueError(f"{fid} has an invalid verification result")
        if verdict == "unverified":
            unverified.add(fid)
            continue
        if verification.get("finding_id") != fid:
            raise ValueError(f"{fid} verification finding_id does not match")
        refuter = verification.get("refuter")
        if (
            not isinstance(refuter, str)
            or not refuter.strip()
            or refuter.strip().casefold() == auditor.strip().casefold()
        ):
            raise ValueError(f"{fid} needs an independent refuter")
        if not isinstance(verification.get("reason"), str) or not verification["reason"].strip():
            raise ValueError(f"{fid} independent verdict needs a reason")
        citations = _ids(verification.get("evidence"), f"{fid}.verification.evidence")
        if not citations:
            raise ValueError(f"{fid} independent verdict needs evidence")
        if verdict == "refuted":
            counterexample = verification.get("counterexample")
            if not isinstance(counterexample, str) or not counterexample.strip():
                raise ValueError(f"{fid} refuted verdict needs a counterexample")
        if verdict == "upheld":
            if depths[claim_id] != "audited":
                raise ValueError(f"{fid} cannot be confirmed from a screened claim")
            upheld.add(fid)
    if confirmed != upheld:
        raise ValueError("confirmed_findings must equal independently upheld findings")
    if pending != unverified:
        raise ValueError("pending_refutation must equal unverified finding IDs")
    return not pending


def validate_result(result: object, mode: str, archive: Path, source_root: Path = ROOT) -> dict:
    """Validate a v2 log without mutating it; legacy logs remain readable archives."""
    data = _object(result, "result")
    if mode not in MODES or data.get("mode") != mode:
        raise ValueError("result mode does not match argument")
    if data.get("schema_version") != 2:
        raise ValueError("schema_version 2 is required for new logs")
    if type(data.get("complete")) is not bool:
        raise ValueError("complete must be a boolean")
    if not isinstance(data.get("auditor"), str) or not data["auditor"].strip():
        raise ValueError("auditor must identify the agent")
    fingerprints = _object(data.get("source_fingerprints"), "source_fingerprints")
    if not SOURCE_KEYS[mode] <= fingerprints.keys():
        raise ValueError(f"source_fingerprints lacks required {mode} sources")
    for source, digest in fingerprints.items():
        if (
            not isinstance(source, str)
            or not isinstance(digest, str)
            or not SHA256_RE.fullmatch(digest)
        ):
            raise ValueError("source_fingerprints must map paths to SHA-256 hex digests")
        relative = Path(source)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("source_fingerprints must use repo-relative paths")
        target = source_root / relative
        if not target.is_file():
            raise ValueError(f"source_fingerprints missing source: {source}")
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest != actual:
            raise ValueError(f"source fingerprint differs from current working tree: {source}")
    inventories = _object(data.get("inventories"), "inventories")
    if set(inventories) != MODES[mode]:
        missing = MODES[mode] - set(inventories)
        raise ValueError(
            f"inventories for {mode} need {', '.join(sorted(missing)) or 'only expected scopes'}"
        )
    global_ids: set[str] = set()
    all_depths: dict[str, str] = {}
    fully_audited = True
    for scope, inventory in inventories.items():
        ids, depths, complete_scope = _inventory(mode, scope, inventory)
        if global_ids & ids:
            raise ValueError("inventory IDs must be globally unique")
        global_ids |= ids
        all_depths.update(depths)
        fully_audited &= complete_scope
    findings_resolved = _findings(data, all_depths)
    if data["complete"] and (not fully_audited or not findings_resolved):
        raise ValueError("complete run requires all claims audited and no pending refutation")
    supersedes = data.get("supersedes")
    if supersedes is not None:
        if not isinstance(supersedes, str) or Path(supersedes).name != supersedes:
            raise ValueError("supersedes must be an archive filename")
        prior = archive / supersedes
        if not prior.is_file():
            raise ValueError("supersedes must name an existing log")
        try:
            previous_mode = json.loads(prior.read_text(encoding="utf-8")).get("mode")
        except (ValueError, OSError) as exc:
            raise ValueError("supersedes must name a readable JSON log") from exc
        if previous_mode != mode:
            raise ValueError("supersedes must name a log of the same mode")
    _items(data.get("limits"), "limits")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=sorted(MODES))
    args = parser.parse_args()
    try:
        data = json.load(sys.stdin)
        archive = Path("traces/workflows")
        validate_result(data, args.mode, archive)
    except (ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    archive.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    for suffix in range(1000):
        name = f"{args.mode}-{stamp}"
        if suffix:
            name += f"-{suffix}"
        path = archive / f"{name}.json"
        try:
            with path.open("x", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            print(path)
            return 0
        except FileExistsError:
            continue
    parser.error("too many logs created in one second")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

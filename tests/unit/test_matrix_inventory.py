"""The matrix inventory includes cells, notes, ledger rules and declined cells."""

from __future__ import annotations

import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "skills/honesty-sweeps/scripts/matrix_inventory.py"
SPEC = importlib.util.spec_from_file_location("matrix_inventory", SCRIPT)
assert SPEC and SPEC.loader
matrix_inventory = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(matrix_inventory)


def test_current_matrix_inventory_has_stable_unique_ids():
    root = Path(__file__).resolve().parents[2]
    records = matrix_inventory.inventory(root / "plan/02-matrix.md")
    ids = [record["id"] for record in records]
    assert len(ids) == len(set(ids)) == 44
    assert "matrix:path-b:a2a" in ids
    assert "note:path-b-backend" in ids
    assert "note:path-c-wrapper" in ids
    assert "matrix:path-c:openai-agents-api-agentforce-agent-api" in ids
    assert "matrix:path-c:agentforce-openai-agents-api" in ids
    assert "ledger:16:7" in ids
    assert "ledger:16:recipe" in ids
    assert any(item.startswith("declined:") for item in ids)
    assert all(
        record["claim"] and record["locator"].startswith("plan/02-matrix.md:") for record in records
    )
    ledger_intro = next(record["claim"] for record in records if record["id"] == "ledger:16")
    assert "| 1 | Graph type" not in ledger_intro
    assert "Practical recipe" not in ledger_intro

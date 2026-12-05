"""Deterministic claim inventory for plan/02-matrix.md (D128/WS38)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[3]
PLAN = ROOT / "plan/02-matrix.md"
TABLE_SECTIONS = {
    "Path A — Agentforce → Claude": "path-a",
    "Path B — Claude → Agentforce": "path-b",
    "Path C — Agentforce ↔ OpenAI (M9)": "path-c",
    "Local loopback cells (protocol plumbing proof, no external platforms)": "loopback",
    "Cross-cloud — Google ADK ↔ Microsoft Foundry (WS3 capstone)": "cross-cloud",
}


def _slug(value: str) -> str:
    value = re.sub(r"[`*]", "", value).lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def _claim(lines: list[str]) -> str:
    return " ".join(line.strip() for line in lines if line.strip())


def _record(kind: str, ident: str, line: int, claim: str) -> dict[str, str]:
    return {
        "id": f"{kind}:{ident}",
        "locator": f"plan/02-matrix.md:{line}",
        "claim": claim,
    }


def _sections(lines: list[str]) -> dict[str, tuple[int, int]]:
    heads = [(i, line[3:].strip()) for i, line in enumerate(lines) if line.startswith("## ")]
    return {
        title: (start + 1, heads[n + 1][0] if n + 1 < len(heads) else len(lines))
        for n, (start, title) in enumerate(heads)
    }


def _bullets(lines: list[str], start: int, end: int, kind: str) -> list[dict[str, str]]:
    starts = [i for i in range(start, end) if lines[i].startswith("- ")]
    records = []
    for n, pos in enumerate(starts, 1):
        stop = starts[n] if n < len(starts) else end
        ident = str(n) if kind == "ledger" else _slug(lines[pos][2:].split("—")[0])
        records.append(_record(kind, ident, pos + 1, _claim(lines[pos:stop])))
    return records


def inventory(path: Path = PLAN) -> list[dict[str, str]]:
    """Return every matrix cell, prose note, ledger rule, and declined cell."""
    lines = path.read_text(encoding="utf-8").splitlines()
    sections = _sections(lines)
    records: list[dict[str, str]] = []
    for title, prefix in TABLE_SECTIONS.items():
        start, end = sections[title]
        for pos in range(start, end):
            line = lines[pos].strip()
            if not line.startswith("|") or not line.endswith("|"):
                continue
            cells = [cell.strip() for cell in line.split("|")[1:-1]]
            if len(cells) < 2 or cells[0] in {"Cell", "---"}:
                continue
            if set(cells[0]) <= {"-", ":", " "}:
                continue
            records.append(_record("matrix", f"{prefix}:{_slug(cells[0])}", pos + 1, line))

    for title, marker, ident in [
        ("Path B — Claude → Agentforce", "Claude backend note:", "path-b-backend"),
        ("Path C — Agentforce ↔ OpenAI (M9)", "Same table shape", "path-c-wrapper"),
    ]:
        start, end = sections[title]
        pos = next(i for i in range(start, end) if lines[i].startswith(marker))
        stop = next((i for i in range(pos + 1, end) if not lines[i].strip()), end)
        records.append(_record("note", ident, pos + 1, _claim(lines[pos:stop])))

    start, end = sections["Considered and declined (cells we chose not to run, and why)"]
    records.extend(_bullets(lines, start, end, "declined"))
    start, end = sections["Findings ledger (grow as measured)"]
    ledger = _bullets(lines, start, end, "ledger")
    table_start = next(i for i in range(start, end) if re.match(r"\s*\|\s*#\s*\|", lines[i]))
    ledger[-1]["claim"] = _claim(
        lines[int(ledger[-1]["locator"].rsplit(":", 1)[1]) - 1 : table_start]
    )
    records.extend(ledger)
    for pos in range(start, end):
        match = re.match(r"\s*\|\s*(\d+)\s*\|", lines[pos])
        if match:
            records.append(_record("ledger", f"16:{match.group(1)}", pos + 1, lines[pos].strip()))
    recipe_start = next(
        i for i in range(table_start, end) if lines[i].startswith("  Practical recipe")
    )
    recipe_end = next((i for i in range(recipe_start + 1, end) if not lines[i].strip()), end)
    records.append(
        _record("ledger", "16:recipe", recipe_start + 1, _claim(lines[recipe_start:recipe_end]))
    )
    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError("matrix inventory IDs are not unique")
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=PLAN)
    args = parser.parse_args()
    print(json.dumps(inventory(args.path), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

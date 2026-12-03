"""Persist one complete Codex honesty sweep result in the ignored local archive."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys


MODES = {
    "matrix-honesty-sweep",
    "insights-audit",
    "workstream-honesty",
    "architecture-sweep",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=sorted(MODES))
    args = parser.parse_args()
    result = json.load(sys.stdin)
    if not isinstance(result, dict):
        parser.error("result must be a JSON object")
    if result.get("mode", args.mode) != args.mode:
        parser.error("result mode does not match argument")
    result["mode"] = args.mode
    archive = Path("traces/workflows")
    archive.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    for suffix in range(1000):
        name = f"{args.mode}-{stamp}"
        if suffix:
            name += f"-{suffix}"
        path = archive / f"{name}.json"
        try:
            with path.open("x", encoding="utf-8") as handle:
                json.dump(result, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            print(path)
            return 0
        except FileExistsError:
            continue
    parser.error("too many logs created in one second")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

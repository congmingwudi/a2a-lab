"""The 3D world of the lab estate as ONE self-contained page (D129/WS39).

``static/estate3d/template.html`` carries five markers; this module replaces them with the
vendored three.js, the hand-written estate facts (``estate.js``), the engine (``app.js``), the
world atlas and today's date, so the page needs no CDN and can be saved as a single offline
file. The console serves it at ``/views/estate-3d``; the Architecture section iframes it.

    PYTHONPATH=src uv run python -m console.estate3d /tmp/a2a-estate-3d.html
"""

from __future__ import annotations

import datetime as _dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "static" / "estate3d"
SOURCES = {
    "__THREE__": ROOT / "vendor" / "three.module.min.js",
    "__ESTATE__": ROOT / "estate.js",
    "__APP__": ROOT / "app.js",
    "__WORLD__": ROOT / "vendor" / "countries-110m.json",
}
TEMPLATE = ROOT / "template.html"
_MARKERS = re.compile("|".join(list(SOURCES) + ["__DATE__"]))
_cache: dict[str, object] = {}


def _stamp() -> tuple[float, ...]:
    return tuple(p.stat().st_mtime for p in (TEMPLATE, *SOURCES.values()))


def page() -> str:
    """The inlined page, rebuilt only when a source file changes."""
    stamp = _stamp()
    if _cache.get("stamp") == stamp:
        return _cache["html"]  # type: ignore[return-value]
    parts = {k: p.read_text(encoding="utf-8") for k, p in SOURCES.items()}
    for k, text in parts.items():
        # an inlined '</script' would end its <script type="text/plain"> early
        if "</script" in text.lower():
            raise ValueError(f"{SOURCES[k].name} contains '</script' and cannot be inlined")
    parts["__DATE__"] = _dt.date.fromtimestamp(max(stamp)).isoformat()
    # one pass, so a marker-shaped string inside an inlined source is never re-substituted
    html = _MARKERS.sub(lambda m: parts[m.group(0)], TEMPLATE.read_text(encoding="utf-8"))
    _cache.update(stamp=stamp, html=html)
    return html


def main(argv: list[str]) -> None:
    out = Path(argv[1] if len(argv) > 1 else "a2a-estate-3d.html")
    out.write_text(page(), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv)

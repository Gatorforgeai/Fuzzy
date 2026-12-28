"""Acceptance probe for fuzzy/viewer_spark_css.py (Wave 3A)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.viewer_spark_css import SPARK_DECK_CSS, get_spark_deck_css


def main() -> int:
    css = get_spark_deck_css()
    assert isinstance(css, str) and css == SPARK_DECK_CSS and len(css) > 1200
    assert css.count("{") == css.count("}") and css.count("{") >= 20
    low = css.lower()
    assert "</style" not in low and "<script" not in low
    assert "http://" not in low and "https://" not in low and "@import" not in low
    for cls in (
        ".topbar", ".pill", ".btn", ".tabs", ".tab", ".card", ".spark-card",
        ".lead-text", ".variation-box", ".triage-bar", ".intent-btn",
        ".intent-reject", ".intent-nominated", ".intent-confirmed",
        ".note-box", ".voice-btn", ".member-drawer", ".member-card",
        ".param-panel", ".matrix-table", ".modal-backdrop", ".modal-box",
        ".six-grid", ".hidden",
    ):
        assert cls in css, f"missing CSS selector {cls}"
    print("PROBE viewer_spark_css.py: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

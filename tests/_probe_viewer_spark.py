"""Deterministic acceptance probe for fuzzy/viewer_spark.py (Wave 3C)."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.viewer_spark import render_spark_deck_html, write_spark_deck_viewer


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> int:
    deck = {
        "deck_id": "test-pool",
        "title": "Test Spark Deck </script><img src=x onerror=alert(1)>",
        "mode": "exploratory_pooled",
        "run_ids": ["r1", "r2"],
        "prompt_text": "Design offline audio features <!-- comment -->",
        "hard_constraints": ["Offline only"],
        "sparks": [
            {
                "spark_id": "SP-001",
                "n_fuzzy": 2,
                "residual_state": "S3",
                "representative_parent": ["r1", "F-001"],
                "lead_text": "Add 15/30/60/120s rewind toggle </script> safely.",
                "members": [{"parent_id": "r1::F-001", "verifier_tier": "V0", "verified": True}],
            }
        ],
        "params_1a_u": [],
        "params_1a_c": [],
        "state_counts": {"S3": 1},
        "stats": {"total_input_draws": 10, "total_sparks": 1, "reading_reduction_ratio": 0.9},
    }
    html_out = render_spark_deck_html(deck, live_api="/api/spark/test-pool", saved_state={"sparks": {}})
    _assert("<!DOCTYPE html>" in html_out, "missing DOCTYPE")
    _assert("</script><img" not in html_out, "XSS </script> leaked unescaped!")
    _assert("id=\"spark-deck-data\"" in html_out, "missing bootstrap data tag")
    # Ensure embedded JSON parses cleanly even when input contained </script> and <!--
    import json as _json
    marker = '<script id="spark-deck-data" type="application/json">'
    s_idx = html_out.index(marker) + len(marker)
    e_idx = html_out.index("</script>", s_idx)
    parsed_boot = _json.loads(html_out[s_idx:e_idx])
    _assert("<!-- comment -->" in parsed_boot["deck"]["prompt_text"], "comment roundtrip failed")
    _assert("</script>" in parsed_boot["deck"]["sparks"][0]["lead_text"], "script-tag roundtrip failed")
    for req_id in (
        "btn-blind", "btn-htail", "btn-prompt", "btn-briefs", "save-status",
        "prompt-drawer", "tab-deck", "tab-matrix", "tab-overview", "panel-1a",
        "sort-select", "filter-select", "search-input", "spark-list",
        "modal-backdrop", "modal-confirmed-list", "btn-confirm-export",
    ):
        _assert(f'id="{req_id}"' in html_out, f"missing DOM id: {req_id}")

    with tempfile.TemporaryDirectory() as tmp:
        out_p = write_spark_deck_viewer(deck, Path(tmp) / "deck.html")
        _assert(out_p.is_file() and out_p.stat().st_size > 10000, "written HTML too small")

    print(f"PROBE viewer_spark.py: PASS (html_len={len(html_out)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

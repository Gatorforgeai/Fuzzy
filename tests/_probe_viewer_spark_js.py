"""Deterministic acceptance probe for fuzzy/viewer_spark_js.py (Wave 3B)."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.viewer_spark_js import SPARK_DECK_JS, get_spark_deck_js


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> int:
    js = get_spark_deck_js()
    _assert(isinstance(SPARK_DECK_JS, str) and js == SPARK_DECK_JS, "SPARK_DECK_JS mismatch")
    _assert(len(js) >= 4000, f"SPARK_DECK_JS too short: {len(js)}")

    low = js.lower()
    for bad in ("</script", "eval(", "http://", "https://"):
        _assert(bad not in low, f"forbidden token in JS: {bad!r}")

    for req in (
        "spark-deck-data",
        "btn-blind",
        "btn-htail",
        "btn-briefs",
        "tab-deck",
        "tab-matrix",
        "tab-overview",
        "modal-backdrop",
        "generate-briefs",
        "SpeechRecognition",
        "NEEDS RE-VERIFICATION",
        "confirmed",
        "nominated",
        "scrollY",
    ):
        _assert(req in js, f"missing required JS token: {req!r}")

    # Verify JS syntax cleanly with node --check when available
    node = shutil.which("node")
    if node:
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(js)
            tmp_path = Path(tf.name)
        try:
            res = subprocess.run([node, "--check", str(tmp_path)], capture_output=True, text=True)
            _assert(res.returncode == 0, f"node --check failed:\n{res.stderr}")
        finally:
            tmp_path.unlink(missing_ok=True)

    print(f"PROBE viewer_spark_js.py: PASS (len={len(js)}, node_checked={bool(node)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Deterministic acceptance probe for fuzzy/preflight.py (FUZZY-F02-PREFLIGHT)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.preflight import aggregate_scout_results, build_scout_messages, lint_prompt  # noqa: E402


def main() -> None:
    bad = lint_prompt("   ")
    assert bad.status == "BLOCK" and bad.blockers

    vague = lint_prompt("Design a part")
    assert vague.status in ("WARN", "BLOCK") and (vague.warnings or vague.blockers)

    good = lint_prompt(
        "Design a lightweight focuser support for a 16-inch f/4.5 telescope.\n"
        "Hard Constraints:\n"
        "1. Width must not exceed 6.7 inches.\n"
        "2. Maximum structural thickness 1.0 inch.\n"
        "3. Must support heavy night-vision eyepiece without creep."
    )
    assert good.status in ("PASS", "WARN")
    assert len(good.hard_constraints) >= 2

    msgs = build_scout_messages("Design a focuser support.")
    assert len(msgs) >= 1

    agg = aggregate_scout_results([
        {"model_id": "M1", "missing_constraints": ["Allowable optical tilt", "Eyepiece CG", "Color"]},
        {"model_id": "M2", "missing_constraints": ["allowable optical tilt", "Eyepiece CG"]},
        {"model_id": "M3", "missing_constraints": ["Allowable optical tilt"]},
    ], min_models=2)
    items = [x["item"].lower() for x in agg.shared_missing_constraints]
    assert any("tilt" in i for i in items)
    assert any("cg" in i for i in items)
    assert not any("color" in i for i in items)

    print("VERDICT: PASS", len(items))


if __name__ == "__main__":
    main()

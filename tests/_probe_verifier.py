"""Deterministic acceptance probe for fuzzy/verifier.py (FUZZY-F04-VERIFIER)."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.verifier import (  # noqa: E402
    build_blind_critic_messages,
    parse_blind_critic_response,
    verify_deterministic,
)


def main() -> None:
    ok_sw = verify_deterministic("software", "Solution:\n```python\ndef add(a, b):\n    return a + b\n```\n")
    assert ok_sw.passed and ok_sw.score > 0.5

    bad_sw = verify_deterministic("software", "Solution:\n```python\ndef broken(:\n    pass\n```\n")
    assert not bad_sw.passed and bad_sw.issues

    bad_rec = verify_deterministic("recipe", "Bake the cheesecake at 950 F for 5 minutes with 1000 g cream cheese.")
    assert not bad_rec.passed

    # FUZZY-DEF-03: Legitimate room-temperature (68 F / 20 C) and fridge (38 F / 4 C) recipe temps MUST pass!
    ok_rec = verify_deterministic("recipe", "Soften cream cheese at 68 F (20 C), bake at 425 F (218 C) for 35 minutes, then chill at 38 F (4 C) for 8 hours.")
    assert ok_rec.passed, f"Normal room/fridge recipe temps should pass: {ok_rec.issues}"
    bad_cold = verify_deterministic("recipe", "Freeze batter at -50 F for 2 hours.")
    assert not bad_cold.passed

    msgs = build_blind_critic_messages("Design a part", "Use triangulated CF rods.", ["thickness <= 1 in"])
    joined = " ".join(m["content"] for m in msgs)
    assert "triangulated CF rods" in joined

    cr = parse_blind_critic_response(json.dumps({
        "passed": True,
        "score": 0.88,
        "issues": ["Verify joint stiffness"],
        "summary": "Strong structural concept",
    }))
    assert cr.passed and abs(cr.score - 0.88) < 1e-6

    print("VERDICT: PASS")


if __name__ == "__main__":
    main()

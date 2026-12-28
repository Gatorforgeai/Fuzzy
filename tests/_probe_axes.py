"""Deterministic acceptance probe for fuzzy/axes.py (FUZZY-V20-AXES)."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.axes import (  # noqa: E402
    build_extraction_messages,
    build_schema_induction_messages,
    parse_and_ground_extraction,
    parse_axis_schema,
    sample_support_audit,
    select_stratified_schema_samples,
)


def main() -> None:
    # 1. Stratified 9-sample selection across 3 models and 4 strata
    cands = []
    idx = 0
    for m in ("M1", "M2", "M3"):
        for s in ("low", "mid", "high", "tail", "high", "tail"):
            cands.append({"candidate_id": f"F-{idx:03d}", "model_id": m, "stratum": s, "raw_text": f"{m}-{s}-{idx}"})
            idx += 1
    picked = select_stratified_schema_samples(cands, max_samples=9)
    assert len(picked) == 9
    by_m = {m: sum(1 for c in picked if c["model_id"] == m) for m in ("M1", "M2", "M3")}
    assert by_m == {"M1": 3, "M2": 3, "M3": 3}, f"expected 3 per model, got {by_m}"
    assert len({c["stratum"] for c in picked}) >= 3, "expected multiple strata represented"

    # 2. Schema induction & freeze
    msgs = build_schema_induction_messages([c["raw_text"] for c in picked], max_axes=12)
    assert len(msgs) >= 1
    raw_schema = json.dumps({
        "axes": [
            {"name": "load_path", "kind": "hard", "description": "Primary load path", "allowed_values": ["plate", "triangulated"]},
            {"name": "material", "kind": "soft", "description": "Main material", "allowed_values": ["aluminum", "petg_cf"]},
        ]
    })
    schema = parse_axis_schema(f"```json\n{raw_schema}\n```")
    assert schema.frozen is True
    assert schema.hard_axes == ["load_path"]
    assert schema.soft_axes == ["material"]

    # 3. Normalized punctuation/case/markdown grounding + hallucination rejection + schema_gaps
    candidate_text = "We use a **triangulated truss** (PETG-CF) bolted to the upper cage!"
    ext_msgs = build_extraction_messages(schema, candidate_text)
    assert len(ext_msgs) >= 1

    raw_ext = json.dumps({
        "load_path": {"value": "triangulated", "quote": "triangulated truss, PETG-CF"},
        "material": {"value": "aluminum", "quote": "CNC machined 6061 aluminum"},  # fabricated!
        "thermal_expansion": {"value": "slotted", "quote": "bolted to the upper cage"},  # post-freeze gap!
    })
    res = parse_and_ground_extraction(raw_ext, schema, candidate_text)
    assert res.decision_vector["load_path"] == "triangulated", f"normalized quote should ground: {res}"
    assert res.decision_vector["material"] == "unstated", f"fabricated quote must downgrade: {res}"
    assert "material" in res.ungrounded_axes
    assert "thermal_expansion" not in res.decision_vector
    assert "thermal_expansion" in res.schema_gaps

    # 3b. FUZZY-DEF-02: Reserved wrapper keys ('value', 'quote') must NEVER pollute schema_gaps
    flat_bad = json.dumps({"value": "triangulated", "quote": "triangulated truss", "load_path": {"value": "triangulated", "quote": "triangulated truss"}})
    res_flat = parse_and_ground_extraction(flat_bad, schema, candidate_text)
    assert "value" not in res_flat.schema_gaps and "quote" not in res_flat.schema_gaps, f"reserved keys leaked into schema_gaps: {res_flat.schema_gaps}"

    # 4. 10% deterministic support audit sampling
    ext_rows = [
        {
            "candidate_id": f"F-{i:03d}",
            "decision_vector": {"load_path": "triangulated", "material": "unstated"},
            "quotes": {"load_path": "triangulated truss", "material": ""},
        }
        for i in range(20)
    ]
    a1 = sample_support_audit(ext_rows, fraction=0.10, seed=20261225)
    a2 = sample_support_audit(ext_rows, fraction=0.10, seed=20261225)
    assert len(a1) == 2 and a1 == a2
    assert all(x["axis"] == "load_path" and x["quote"] == "triangulated truss" for x in a1)

    print("VERDICT: PASS")


if __name__ == "__main__":
    main()

"""Deterministic acceptance probe for fuzzy/synthesis.py (FUZZY-V21-SYNTHESIS)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.synthesis import (  # noqa: E402
    check_merit_sensitivity,
    compute_tier_yield,
    render_brief_markdown,
    select_body_and_tail,
    wilson_interval,
)


def main() -> None:
    # 1. Exact Wilson 95% CI check for 3/24 -> [4.3%, 31.0%]
    lo, hi = wilson_interval(3, 24)
    assert abs(lo - 0.0434) < 0.002 and abs(hi - 0.310) < 0.002, f"bad Wilson 3/24: {(lo, hi)}"

    # 2. Separate D7 metrics + D11 Open Discovery Track + Agreement Joint-Feasibility
    candidates = [
        {"candidate_id": "M1-L-001", "model_id": "M1", "stratum": "low", "raw_text": "Triangulated CF", "valid": True, "verifier_tier": "V0", "score": 0.85, "completion_tokens": 500},
        {"candidate_id": "M1-M-002", "model_id": "M1", "stratum": "mid", "raw_text": "Triangulated CF", "valid": True, "verifier_tier": "V0", "score": 0.86, "completion_tokens": 500},
        {"candidate_id": "M1-H-003", "model_id": "M1", "stratum": "high", "raw_text": "Triangulated CF", "valid": True, "verifier_tier": "V0", "score": 0.86, "completion_tokens": 500},
        {"candidate_id": "M2-M-004", "model_id": "M2", "stratum": "mid", "raw_text": "Triangulated CF", "valid": True, "verifier_tier": "V1", "score": 0.84, "completion_tokens": 500},
        {"candidate_id": "M2-H-005", "model_id": "M2", "stratum": "high", "raw_text": "Triangulated CF", "valid": True, "verifier_tier": "V1", "score": 0.84, "completion_tokens": 500},
        {"candidate_id": "M3-M-006", "model_id": "M3", "stratum": "mid", "raw_text": "Triangulated CF", "valid": True, "verifier_tier": "V1", "score": 0.83, "completion_tokens": 500},
        {"candidate_id": "M3-H-007", "model_id": "M3", "stratum": "high", "raw_text": "Triangulated CF", "valid": True, "verifier_tier": "V1", "score": 0.83, "completion_tokens": 500},
        {"candidate_id": "M2-M-008", "model_id": "M2", "stratum": "mid", "raw_text": "Aluminum plate hybrid", "valid": True, "verifier_tier": "V1", "score": 0.78, "completion_tokens": 500},
        {"candidate_id": "M2-H-009", "model_id": "M2", "stratum": "high", "raw_text": "Aluminum plate hybrid", "valid": True, "verifier_tier": "V1", "score": 0.78, "completion_tokens": 500},
        {"candidate_id": "M3-T-010", "model_id": "M3", "stratum": "tail", "raw_text": "Independent eyepiece truss", "valid": True, "verifier_tier": "V0", "score": 0.92, "completion_tokens": 500},
        # V2-only singleton WITH schema_gaps -> MUST stay in unverified_tail, NEVER enter unmapped_discoveries!
        {"candidate_id": "M1-T-011", "model_id": "M1", "stratum": "tail", "raw_text": "Magnetic levitation focuser", "valid": True, "verifier_tier": "V2", "score": 0.99, "completion_tokens": 500, "schema_gaps": ["unverified magnetic damper"]},
        # V1-verified candidate inside C1 (not medoid, not in body/tail) carrying novel schema_gaps -> MUST enter unmapped_discoveries!
        {"candidate_id": "M3-T-012", "model_id": "M3", "stratum": "tail", "raw_text": "Ring-transferred kinematic cradle", "valid": True, "verifier_tier": "V1", "score": 0.88, "completion_tokens": 500, "schema_gaps": ["independent ring-mounted load transfer"]},
    ]
    clusters = [
        {"cluster_id": "C1", "member_ids": ["M1-L-001", "M1-M-002", "M1-H-003", "M2-M-004", "M2-H-005", "M3-M-006", "M3-H-007", "M3-T-012"], "medoid_id": "M1-M-002", "is_singleton": False, "size": 8, "hard_values": {"load_path": "triangulated"}},
        {"cluster_id": "C2", "member_ids": ["M2-M-008", "M2-H-009"], "medoid_id": "M2-M-008", "is_singleton": False, "size": 2, "hard_values": {"load_path": "plate"}},
        {"cluster_id": "C3", "member_ids": ["M3-T-010"], "medoid_id": "M3-T-010", "is_singleton": True, "size": 1, "hard_values": {"load_path": "independent_truss"}},
        {"cluster_id": "C4", "member_ids": ["M1-T-011"], "medoid_id": "M1-T-011", "is_singleton": True, "size": 1, "hard_values": {"load_path": "maglev"}},
    ]
    drift_map = {
        "thickness": {"diagnosis": "convention", "modal_value": "<= 1 inch", "agreeing_models": 3, "raw_counts": {"M1": {"1in": 2}}},
        "allowable_tilt": {"diagnosis": "underspecified", "raw_counts": {}},
        "load_path": {"diagnosis": "model_prior", "raw_counts": {}},
        "thermal_slots": {"diagnosis": "reporting_asymmetry", "raw_counts": {}},
    }
    agreement_views_condorcet = {
        "agreement_joint_feasibility": {
            "joint_feasible": False,
            "joint_verified_count": 0,
            "joint_exemplar_ids": [],
            "warning": "Agreement Core Joint-Infeasibility Warning (Condorcet): no single intact candidate satisfies all core axes.",
        }
    }

    brief = select_body_and_tail(candidates, clusters, drift_map, max_tail=4, agreement_views=agreement_views_condorcet)
    assert brief.body is not None and brief.body.candidate_id == "M1-M-002"
    assert brief.body.consensus_count == 3 and brief.body.model_count == 3
    assert brief.default_markers.get("M1") == "C1"

    tail_ids = {t.candidate_id: t for t in brief.tail}
    assert "M2-M-008" in tail_ids and tail_ids["M2-M-008"].consensus_count == 1
    assert "M3-T-010" in tail_ids and tail_ids["M3-T-010"].role == "tail_spark"
    assert "M1-T-011" not in tail_ids, "V2-only singleton must NEVER be promoted to tail_spark"
    assert any(u.candidate_id == "M1-T-011" and u.role == "unverified_tail" for u in brief.unverified_tail)
    assert any("thermal_slots" in x for x in brief.reporting_asymmetries)

    # D11 Open Discovery Track checks
    unmapped_ids = {u.candidate_id: u for u in brief.unmapped_discoveries}
    assert "M3-T-012" in unmapped_ids, f"V1 schema_gaps candidate missing from Open Discovery Track: {brief.unmapped_discoveries}"
    assert unmapped_ids["M3-T-012"].role == "unmapped_discovery"
    assert "independent ring-mounted load transfer" in unmapped_ids["M3-T-012"].hard_values.get("schema_gaps", "")
    assert "M1-T-011" not in unmapped_ids, "V2-only candidate must NEVER enter Open Discovery Track"

    # D11 Joint-Feasibility fields
    assert brief.agreement_joint_feasible is False
    assert "Condorcet" in brief.agreement_joint_warning

    # 3. +/-10 pp Engineering Merit sensitivity tie check
    close_cands = [
        {"candidate_id": "A", "valid": True, "merit_components": {"requirement_satisfaction": 0.90, "robustness": 0.70, "simplicity": 0.80, "functional_quality": 0.80, "practicality": 0.80}},
        {"candidate_id": "B", "valid": True, "merit_components": {"requirement_satisfaction": 0.72, "robustness": 0.95, "simplicity": 0.80, "functional_quality": 0.80, "practicality": 0.80}},
    ]
    is_tie, winner, _ = check_merit_sensitivity(close_cands, delta=0.10)
    assert is_tie is True, f"expected sensitivity tie for close candidates, got {(is_tie, winner)}"

    # 4. Tier yield (tail uniquely discovered C3!)
    ty = compute_tier_yield(candidates, clusters)
    assert ty["tail"]["unique_families"] >= 1 and ty["tail"]["unique_yield"] > 0

    # 5. Agreement-Map-first Markdown brief (with Condorcet warning + Open Discovery Track)
    by_id = {c["candidate_id"]: c for c in candidates}
    md = render_brief_markdown(brief, by_id, task_title="Focuser Bracket")
    assert md.index("Agreement") < md.index("Open Decisions"), "Agreement Map must come before Divergence view"
    assert "Condorcet" in md and "Open Discovery Track (Unmapped V0/V1 Schema Gaps)" in md
    assert "M1-M-002" in md and "M3-T-010" in md and "M1-T-011" in md and "M3-T-012" in md

    # 6. Jointly feasible exemplar rendering + omitting Open Discovery heading when empty
    agreement_views_ok = {
        "agreement_joint_feasibility": {
            "joint_feasible": True,
            "joint_verified_count": 2,
            "joint_exemplar_ids": ["M1-M-002", "M2-M-004"],
            "warning": "",
        }
    }
    no_gap_cands = [dict(c, schema_gaps=[]) for c in candidates]
    brief_ok = select_body_and_tail(no_gap_cands, clusters, drift_map, max_tail=4, agreement_views=agreement_views_ok)
    assert brief_ok.agreement_joint_feasible is True and brief_ok.unmapped_discoveries == []
    md_ok = render_brief_markdown(brief_ok, by_id, task_title="Focuser Bracket")
    assert "VERIFIED" in md_ok and "M1-M-002" in md_ok
    assert "Open Discovery Track" not in md_ok

    print("VERDICT: PASS", brief.body.candidate_id, list(tail_ids.keys()), list(unmapped_ids.keys()))


if __name__ == "__main__":
    main()

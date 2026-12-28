"""Deterministic acceptance probe for fuzzy/drift.py (FUZZY-V21-DRIFT)."""
from __future__ import annotations

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.drift import (  # noqa: E402
    benjamini_hochberg,
    build_agreement_and_divergence_views,
    check_agreement_joint_feasibility,
    compute_axis_drift,
    compute_drift_map,
)


def main() -> None:
    # 1. Stratified mid+high filtering + equal-weight decomposition + Agreement vs Open Decisions
    samples = []
    # Include low and tail distractors that MUST be excluded from drift counts!
    for m in ("M1", "M2", "M3"):
        samples.append({"candidate_id": f"{m}-L", "model_id": m, "stratum": "low", "valid": True, "axes": {"arch": "distractor_low", "lang": "bad_low"}})
        samples.append({"candidate_id": f"{m}-T", "model_id": m, "stratum": "tail", "valid": True, "axes": {"arch": "distractor_tail", "lang": "bad_tail"}})

    # Actual mid+high samples (unequal stated counts across models to verify exact equal-weight P_bar!)
    for i in range(5):
        samples.append({"candidate_id": f"M1-M-{i}", "model_id": "M1", "stratum": "mid", "valid": True, "axes": {"arch": "ring_buffer", "lang": "rust"}})
        samples.append({"candidate_id": f"M1-H-{i}", "model_id": "M1", "stratum": "high", "valid": True, "axes": {"arch": "ring_buffer", "lang": "rust"}})
    for i in range(4):
        samples.append({"candidate_id": f"M2-M-{i}", "model_id": "M2", "stratum": "mid", "valid": True, "axes": {"arch": "actor_channel", "lang": "rust"}})
        samples.append({"candidate_id": f"M2-H-{i}", "model_id": "M2", "stratum": "high", "valid": True, "axes": {"arch": "actor_channel", "lang": "rust"}})
    for i in range(3):
        samples.append({"candidate_id": f"M3-M-{i}", "model_id": "M3", "stratum": "mid", "valid": True, "axes": {"arch": "lock_free_queue", "lang": "rust"}})
        samples.append({"candidate_id": f"M3-H-{i}", "model_id": "M3", "stratum": "high", "valid": True, "axes": {"arch": "lock_free_queue", "lang": "rust"}})

    d_map = compute_drift_map(samples, n_permutations=499, seed=42)
    arch = d_map["arch"]
    lang = d_map["lang"]

    assert "distractor_low" not in str(arch.raw_counts)
    assert "distractor_tail" not in str(arch.raw_counts)
    assert abs(arch.h_pooled - (arch.h_within_avg + arch.jsd_between)) < 1e-9
    assert abs(arch.h_pooled - math.log2(3)) < 1e-9, f"equal-weight P_bar should have H=log2(3), got {arch.h_pooled}"
    assert arch.h_within_avg < 1e-9
    assert arch.q_value < 0.05
    assert arch.diagnosis == "model_prior", f"expected model_prior, got {arch.diagnosis}"
    assert lang.diagnosis == "convention", f"expected convention, got {lang.diagnosis}"
    assert lang.modal_value == "rust" and lang.agreeing_models == 3

    views_no_cands = build_agreement_and_divergence_views(d_map)
    assert len(views_no_cands["agreement_map"]) == 1 and views_no_cands["agreement_map"][0]["axis"] == "lang"
    assert len(views_no_cands["open_decisions"]) == 1 and views_no_cands["open_decisions"][0]["axis"] == "arch"
    assert views_no_cands["agreement_joint_feasibility"]["joint_feasible"] is None

    views_with_cands = build_agreement_and_divergence_views(d_map, candidates=samples)
    jf_ok = views_with_cands["agreement_joint_feasibility"]
    assert jf_ok["joint_feasible"] is True
    assert jf_ok["joint_verified_count"] == 24
    assert len(jf_ok["joint_exemplar_ids"]) > 0 and jf_ok["warning"] == ""

    # 2. Underspecified prompt + Miller-Madow >= plug-in + binary JSD ceiling == 1.0 bit
    underspec = []
    for m in ("M1", "M2", "M3"):
        for s in ("mid", "high"):
            for _ in range(3):
                underspec.append({"model_id": m, "stratum": s, "decision_vector": {"mat": "petg_cf"}})
                underspec.append({"model_id": m, "stratum": s, "decision_vector": {"mat": "aluminum"}})
    mat = compute_axis_drift("mat", underspec, n_permutations=299, seed=42, schema_k=2)
    assert abs(mat.h_pooled - (mat.h_within_avg + mat.jsd_between)) < 1e-9
    assert mat.h_within_mm_norm >= mat.h_within_norm
    assert mat.diagnosis == "underspecified", f"got {mat.diagnosis}"

    # 3. Minimum stated draws floor (< 4 stated draws -> insufficient_data)
    thin = [
        {"model_id": "M1", "stratum": "mid", "axes": {"x": "a"}},
        {"model_id": "M1", "stratum": "high", "axes": {"x": "a"}},
        {"model_id": "M2", "stratum": "mid", "axes": {"x": "b"}},
        {"model_id": "M2", "stratum": "high", "axes": {"x": "b"}},
    ]
    r_thin = compute_axis_drift("x", thin, n_permutations=99, seed=42)
    assert r_thin.diagnosis == "insufficient_data", f"expected insufficient_data, got {r_thin.diagnosis}"

    # 4. Selective-reporting counterexample (Peer Review 1 Finding #3: 12/0, 0/12, 6/6 with 12 omitted each)
    sel = []
    for _ in range(12):
        sel.append({"model_id": "M1", "stratum": "mid", "axes": {"opt": "A"}})
        sel.append({"model_id": "M1", "stratum": "high", "axes": {"opt": "unstated"}})
        sel.append({"model_id": "M2", "stratum": "mid", "axes": {"opt": "B"}})
        sel.append({"model_id": "M2", "stratum": "high", "axes": {"opt": "unstated"}})
    for _ in range(6):
        sel.append({"model_id": "M3", "stratum": "mid", "axes": {"opt": "A"}})
        sel.append({"model_id": "M3", "stratum": "mid", "axes": {"opt": "B"}})
    for _ in range(12):
        sel.append({"model_id": "M3", "stratum": "high", "axes": {"opt": "unstated"}})
    r_sel = compute_axis_drift("opt", sel, n_permutations=299, seed=42)
    assert abs(r_sel.missing_rate - 0.50) < 1e-9
    assert abs(r_sel.jsd_between - (2.0 / 3.0)) < 1e-6, f"expected 0.667 bits, got {r_sel.jsd_between}"
    assert r_sel.reporting_asymmetry is True
    assert r_sel.diagnosis == "reporting_asymmetry", f"expected reporting_asymmetry guard, got {r_sel.diagnosis}"

    # 5. Benjamini-Hochberg monotonicity sanity
    bh = benjamini_hochberg({"a": 0.005, "b": 0.04, "c": 0.50})
    assert bh["a"] <= bh["b"] <= bh["c"] <= 1.0 and abs(bh["a"] - 0.015) < 1e-9

    # 6. Paper v2.1 §6.1 / Ratified D11: 6-module Condorcet pinball-cabinet joint-infeasibility counterexample!
    # Every model generates 12 feasible candidates (each omitting 1 of 6 modules -> 10/12 included per module).
    # All 6 modules enter Agreement Map as 'included', yet ZERO intact candidates include all 6 simultaneously!
    condorcet_cands = []
    schema_cond = {"axes": [{"name": f"mod_{i}", "allowed_values": ["included", "omitted"]} for i in range(6)]}
    cid_idx = 0
    for m in ("M1", "M2", "M3"):
        for rep in range(12):
            cid_idx += 1
            omit_idx = rep % 6
            ax_vals = {f"mod_{i}": ("omitted" if i == omit_idx else "included") for i in range(6)}
            condorcet_cands.append({
                "candidate_id": f"PIN-{cid_idx:03d}",
                "model_id": m,
                "stratum": "mid" if rep < 6 else "high",
                "valid": True,
                "axes": ax_vals,
            })
    d_cond = compute_drift_map(condorcet_cands, n_permutations=199, seed=42, schema=schema_cond)
    assert all(d_cond[f"mod_{i}"].diagnosis == "convention" for i in range(6)), (
        f"all 6 modules should be convention: {[(k, v.diagnosis, v.h_within_mm_norm) for k, v in d_cond.items()]}"
    )
    views_cond = build_agreement_and_divergence_views(d_cond, candidates=condorcet_cands)
    jf_cond = views_cond["agreement_joint_feasibility"]
    assert len(views_cond["agreement_map"]) == 6
    assert jf_cond["joint_feasible"] is False, f"Condorcet cabinet must be jointly infeasible, got {jf_cond}"
    assert jf_cond["joint_verified_count"] == 0 and jf_cond["joint_exemplar_ids"] == []
    assert "Condorcet" in jf_cond["warning"]

    # Direct helper check: invalid candidate satisfying all axes must NOT count as feasible
    invalid_only = [{"candidate_id": "BAD-1", "valid": False, "axes": {f"mod_{i}": "included" for i in range(6)}}]
    jf_inv = check_agreement_joint_feasibility(views_cond["agreement_map"], invalid_only)
    assert jf_inv["joint_feasible"] is False

    print("VERDICT: PASS")


if __name__ == "__main__":
    main()

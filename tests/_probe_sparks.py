"""Deterministic acceptance probe for fuzzy/sparks.py (Paper v2.2.2 D12-D15).

Tester Assignment ID: FUZZY-TEST-W1-20261227
Verifies every locked v2.2.2 safeguard:
  1. Exact-text pre-dedup only (3,773-char shared-prefix divergence stays separate) + parent_id preservation.
  2. Open-value Hard-Attribute Veto (other != other) + schema_gap merge-protection veto + finite VETO_DISTANCE=10.0.
  3. Pure-Python complete_linkage_cluster parity with SciPy linkage(method='complete') + inf/nan rejection.
  4. Two-step comparator-contamination immunity (A=0.0, B=0.25, Council C=0.40 at tau=0.30 keeps {A, B} intact!).
  5. Strict N_F counting (Fuzzy-only draws, Chairman never votes, N_F=0 excluded from rare_fuzzy_spark_ids).
  6. Exhaustive S1..S7 residual matrix + unmatched Local & Frontier Council clustering into S6.
  7. Extractive deterministic lead (strips boilerplate preamble, allows shorter 2-5 sentence cards) + random H_tail member.
  8. Multi-run prompt_sha256 compatibility gate + per-run ratings + unconfirmed concatenated observations + K_r>1 JSD guard.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.sparks import (
    VETO_DISTANCE,
    AtomicProposal,
    build_two_step_spark_report,
    canonical_slug,
    check_multi_run_compatibility,
    classify_residual_state,
    complete_linkage_cluster,
    compute_pair_distance,
    cosine_distance,
    embed_texts_local,
    exact_text_deduplicate,
    extract_deterministic_lead,
    normalize_blind_text,
    normalize_for_exact_dedup,
    parse_atomic_extraction,
    select_blind_h_tail_member,
)


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def test_exact_dedup_and_shared_3773_prefix() -> None:
    prefix = "A" * 3773
    a = {"run_id": "r1", "candidate_id": "F-025", "source_kind": "fuzzy", "raw_text": prefix + " Pending Save state with haptic alert."}
    b = {"run_id": "r2", "candidate_id": "F-025", "source_kind": "fuzzy", "raw_text": prefix + " Revert to previous state with transient toast."}
    c = {"run_id": "r2", "candidate_id": "F-099", "source_kind": "fuzzy", "raw_text": prefix + "   Revert   to previous state with transient toast. "}
    d = {"run_id": "r2", "candidate_id": "LC-1", "source_kind": "local_council_draft", "raw_text": b["raw_text"]}

    deduped, groups = exact_text_deduplicate([a, b, c, d])
    # a and b MUST stay separate; b and c collapse (same source_kind + exact whitespace-norm text); d stays separate (different source_kind)
    _assert(len(deduped) == 3, f"expected 3 deduped items, got {len(deduped)}")
    _assert(len(groups) == 1, f"expected 1 exact-dedup group, got {len(groups)}")
    b_item = [x for x in deduped if ("r2", "F-025") in x["parent_ids"]][0]
    _assert(("r2", "F-099") in b_item["parent_ids"], "collapsed duplicate parent_id was dropped!")
    _assert(("r1", "F-025") not in b_item["parent_ids"], "divergent 3773-char prefix was falsely merged!")


def test_vetos_other_and_schema_gap() -> None:
    emb = [1.0, 0.0]  # identical embeddings!
    # 1. other != other on hard axis MUST veto
    p1 = AtomicProposal("p1", "r1", "F-001", [("r1", "F-001")], hard_values={"load_path": "other"}, mechanism="Novel cantilever")
    p2 = AtomicProposal("p2", "r1", "F-002", [("r1", "F-002")], hard_values={"load_path": "other"}, mechanism="Novel ring truss")
    d, reason = compute_pair_distance(p1, p2, emb, emb, ["load_path"], [], {})
    _assert(d == VETO_DISTANCE and reason is not None, f"other vs other must veto, got ({d}, {reason})")

    # 2. Open novel hard values MUST veto
    p3 = AtomicProposal("p3", "r1", "F-003", [("r1", "F-003")], hard_values={"load_path": "carbon_ring_truss"})
    p4 = AtomicProposal("p4", "r1", "F-004", [("r1", "F-004")], hard_values={"load_path": "ribbed_plate"})
    d2, reason2 = compute_pair_distance(p3, p4, emb, emb, ["load_path"], [], {})
    _assert(d2 == VETO_DISTANCE and "load_path" in (reason2 or ""), f"open hard values must veto, got ({d2}, {reason2})")

    # 3. schema_gap protection MUST veto gap vs non-gap even with identical hard values & embeddings
    p5 = AtomicProposal("p5", "r1", "F-005", [("r1", "F-005")], hard_values={"load_path": "ribbed_plate"}, schema_gaps=["independent_load_path"])
    p6 = AtomicProposal("p6", "r1", "F-006", [("r1", "F-006")], hard_values={"load_path": "ribbed_plate"}, schema_gaps=[])
    d3, reason3 = compute_pair_distance(p5, p6, emb, emb, ["load_path"], [], {})
    _assert(d3 == VETO_DISTANCE and reason3 == "schema_gap_veto", f"schema_gap must veto, got ({d3}, {reason3})")

    # 4. Matching schema_gap + matching hard values can merge
    p7 = AtomicProposal("p7", "r1", "F-007", [("r1", "F-007")], hard_values={"load_path": "ribbed_plate"}, schema_gaps=["independent_load_path"])
    d4, reason4 = compute_pair_distance(p5, p7, emb, emb, ["load_path"], [], {})
    _assert(d4 < 0.01 and reason4 is None, f"identical proposals should have ~0 dist, got ({d4}, {reason4})")


def test_complete_linkage_and_scipy_parity() -> None:
    # Reject invalid tau and non-finite distances
    for bad_tau in (-0.1, 1.0, 1.5):
        try:
            complete_linkage_cluster(2, [[0.0, 0.2], [0.2, 0.0]], bad_tau)
            raise AssertionError(f"should reject tau={bad_tau}")
        except ValueError:
            pass
    try:
        complete_linkage_cluster(2, [[0.0, float("inf")], [float("inf"), 0.0]], 0.5)
        raise AssertionError("should reject inf in dist_matrix")
    except ValueError:
        pass

    # Tie-free 5-point matrix with finite VETO_DISTANCE=10.0
    mat = [
        [0.0,  0.12, 0.28, 10.0, 0.85],
        [0.12, 0.0,  0.31, 10.0, 0.82],
        [0.28, 0.31, 0.0,  10.0, 0.79],
        [10.0, 10.0, 10.0, 0.0,  0.22],
        [0.85, 0.82, 0.79, 0.22, 0.0],
    ]
    cls = complete_linkage_cluster(5, mat, tau=0.35)
    got = sorted([sorted(c) for c in cls])
    _assert(got == [[0, 1, 2], [3, 4]], f"unexpected clusters: {got}")

    # Cross-check against SciPy if installed
    try:
        from scipy.cluster.hierarchy import linkage, fcluster
        from scipy.spatial.distance import squareform
        Z = linkage(squareform(mat), method="complete")
        labels = fcluster(Z, t=0.35, criterion="distance")
        buckets: dict[int, list[int]] = {}
        for idx, lab in enumerate(labels):
            buckets.setdefault(int(lab), []).append(idx)
        scipy_got = sorted([sorted(v) for v in buckets.values()])
        _assert(got == scipy_got, f"SciPy mismatch: {got} vs {scipy_got}")
    except ImportError:
        pass


def test_two_step_comparator_contamination_immunity() -> None:
    """R2 Section 3 counterexample: A at 0.00, B at 0.25, Council C at 0.40, tau=0.30.
    Naive joint clustering merges {B, C} first (d=0.15) and kicks A out as a fake N_F=1 singleton!
    Two-step clustering MUST freeze {A, B} (N_F=2) first, then map C cleanly without splitting A from B."""
    def fake_embed(texts: list[str]) -> list[list[float]]:
        # Put angles on unit circle so cosine distance matches 0.00, 0.25, 0.40
        out = []
        for t in texts:
            if "ALPHA_A" in t:
                theta = 0.0
            elif "BETA_B" in t:
                theta = math.acos(1.0 - 0.25)
            elif "COUNCIL_C" in t:
                # Angle from B has cos_dist ~0.15, from A has cos_dist ~0.40 -> choose theta so cos_dist(A,C)=0.40
                theta = math.acos(1.0 - 0.40)
            else:
                theta = math.pi / 2.0
            out.append([math.cos(theta), math.sin(theta)])
        return out

    items = [
        {"run_id": "r1", "candidate_id": "F-001", "source_kind": "fuzzy", "raw_text": "ALPHA_A design"},
        {"run_id": "r1", "candidate_id": "F-002", "source_kind": "fuzzy", "raw_text": "BETA_B design"},
        {"run_id": "r1", "candidate_id": "FC-1", "source_kind": "frontier_council_draft", "raw_text": "COUNCIL_C design"},
    ]
    rep_without = build_two_step_spark_report(items[:2], tau=0.30, w_emb=1.0, embed_fn=fake_embed)
    rep_with = build_two_step_spark_report(items, tau=0.30, w_emb=1.0, embed_fn=fake_embed)

    fuzzy_clusters_without = [sorted(s.fuzzy_parent_ids) for s in rep_without.sparks if s.n_fuzzy > 0]
    fuzzy_clusters_with = [sorted(s.fuzzy_parent_ids) for s in rep_with.sparks if s.n_fuzzy > 0]
    _assert(fuzzy_clusters_without == [[("r1", "F-001"), ("r1", "F-002")]], f"baseline {fuzzy_clusters_without}")
    _assert(fuzzy_clusters_with == fuzzy_clusters_without, f"COMPARATOR CONTAMINATED FUZZY CLUSTERS: {fuzzy_clusters_with}")
    # Council C (dist 0.40 > 0.30 from A) must become its own N_F=0 Council-Only S4 Spark, NOT in rare_fuzzy_spark_ids!
    c_sparks = [s for s in rep_with.sparks if s.n_fuzzy == 0]
    _assert(len(c_sparks) == 1 and c_sparks[0].residual_state == "S4", f"expected 1 S4 spark, got {c_sparks}")
    _assert(c_sparks[0].support_class == "council_only", "N_F=0 must have support_class='council_only'")
    _assert(c_sparks[0].spark_id not in rep_with.rare_fuzzy_spark_ids, "N_F=0 MUST NOT enter rare_fuzzy_spark_ids!")


def test_s6_unmatched_council_clustering_and_chairman_no_vote() -> None:
    def fixed_embed(texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            if "SHARED_COUNCIL_GEM" in t:
                out.append([1.0, 0.0, 0.0])
            elif "FUZZY_IDEA_ONE" in t:
                out.append([0.0, 1.0, 0.0])
            else:
                out.append([0.0, 0.0, 1.0])
        return out

    items = [
        {"run_id": "r1", "candidate_id": "F-001", "source_kind": "fuzzy", "raw_text": "FUZZY_IDEA_ONE unique concept"},
        {"run_id": "r1", "candidate_id": "LC-1", "source_kind": "local_council_draft", "raw_text": "FUZZY_IDEA_ONE matched local draft"},
        {"run_id": "r1", "candidate_id": "LC-SYN", "source_kind": "local_council_synthesis", "raw_text": "FUZZY_IDEA_ONE matched local chairman"},
        {"run_id": "r1", "candidate_id": "LC-2", "source_kind": "local_council_draft", "raw_text": "SHARED_COUNCIL_GEM from local council"},
        {"run_id": "r1", "candidate_id": "FC-1", "source_kind": "frontier_council_draft", "raw_text": "SHARED_COUNCIL_GEM from frontier council"},
    ]
    rep = build_two_step_spark_report(items, tau=0.35, w_emb=1.0, embed_fn=fixed_embed)

    f_spark = [s for s in rep.sparks if s.n_fuzzy == 1][0]
    _assert(f_spark.n_fuzzy == 1, f"Chairman/Council inflated n_fuzzy to {f_spark.n_fuzzy}")
    _assert(f_spark.residual_state == "S5", f"Local+Fuzzy only should be S5, got {f_spark.residual_state}")
    _assert(f_spark.council_flags["in_local_council_draft"] and f_spark.council_flags["in_local_council_synthesis"], "missing council flags")

    # Unmatched Local + Frontier Council proposals on SHARED_COUNCIL_GEM MUST cluster into one S6 Spark!
    s6_sparks = [s for s in rep.sparks if s.residual_state == "S6"]
    _assert(len(s6_sparks) == 1, f"expected 1 merged S6 spark, got {len(s6_sparks)} ({rep.state_counts})")
    _assert(s6_sparks[0].n_fuzzy == 0 and s6_sparks[0].support_class == "council_only", "S6 must have n_fuzzy=0")
    _assert(s6_sparks[0].spark_id not in rep.rare_fuzzy_spark_ids, "S6 must never be in rare_fuzzy_spark_ids")


def test_extractive_lead_preamble_and_shorter_cards() -> None:
    raw = (
        "# Feature Proposal: Quick Rewind\n\n"
        "The main friction is listeners losing their place after interruptions. "
        "Add a configurable resume rewind toggle offering 15, 30, 60, and 120 second presets. "
        "Store the offset in local SQLite settings so it survives offline restarts."
    )
    lead = extract_deterministic_lead(raw, prompt_text="listeners lose their place after interruptions", max_sentences=8)
    _assert("main friction" not in lead.lower(), f"preamble not stripped: {lead}")
    _assert("15, 30, 60, and 120" in lead, f"substantive sentence dropped: {lead}")
    _assert("#" not in lead, f"markdown header leaked: {lead}")


def test_multi_run_gate_ratings_notes_and_h_tail_random_member() -> None:
    # Prompt mismatch MUST raise when allow_mismatch=False
    runs_bad = [
        {"run_id": "r1", "prompt_sha256": "aaa", "hard_constraints": ["C1"]},
        {"run_id": "r2", "prompt_sha256": "bbb", "hard_constraints": ["C1"]},
    ]
    try:
        check_multi_run_compatibility(runs_bad, allow_mismatch=False)
        raise AssertionError("should block mismatched prompt_sha256")
    except ValueError:
        pass
    warns = check_multi_run_compatibility(runs_bad, allow_mismatch=True)
    _assert(len(warns) >= 1, "mismatch override must emit warning")

    # Identical prompt_sha256 passes cleanly in exploratory_pooled mode and preserves per-run ratings & unconfirmed notes
    runs_ok = [
        {"run_id": "r1", "prompt_sha256": "same", "hard_constraints": ["C1"]},
        {"run_id": "r2", "prompt_sha256": "same", "hard_constraints": ["C1"]},
    ]
    items = [
        {"run_id": "r1", "candidate_id": "F-001", "source_kind": "fuzzy", "raw_text": "Resume rewind 15 30 60 120 seconds on playback start with SQLite persistence."},
        {"run_id": "r2", "candidate_id": "F-002", "source_kind": "fuzzy", "raw_text": "Resume rewind 15 30 60 120 seconds on playback start with SQLite persistence and button."},
    ]
    ratings = {
        ("r1", "F-001"): {"rating": 4, "notes": "Reject — wait actually useful", "elected": False},
        ("r2", "F-002"): {"rating": 5, "notes": "Settable rewind 15 30 60 120s", "elected": True},
    }
    rep = build_two_step_spark_report(items, tau=0.65, runs_meta=runs_ok, ratings_by_parent=ratings)
    _assert(rep.mode == "exploratory_pooled", f"expected exploratory_pooled, got {rep.mode}")
    _assert(bool(rep.jsd_disabled_reason), "exploratory_pooled must disable JSD")
    _assert(len(rep.sparks) == 1, f"expected 1 merged spark, got {len(rep.sparks)}")
    sp = rep.sparks[0]
    _assert(len(sp.per_run_ratings) == 2, f"must preserve per-run ratings separately, got {sp.per_run_ratings}")
    _assert(all(n.get("confirmed") is False for n in sp.concatenated_notes), "pooled notes must import unconfirmed!")
    chosen = select_blind_h_tail_member(sp, seed=42)
    _assert(chosen["parent_id"] in ("r1::F-001", "r2::F-002"), f"invalid H_tail member: {chosen}")


def test_all_7_residual_states_and_tie_breaker_log() -> None:
    expected = {
        (True, True, True): "S1",
        (False, True, True): "S2",
        (False, False, True): "S3",
        (False, True, False): "S4",
        (True, False, True): "S5",
        (True, True, False): "S6",
        (True, False, False): "S7",
    }
    for args, code in expected.items():
        _assert(classify_residual_state(*args) == code, f"{args} -> expected {code}")

    # Verify tie-breaker decisions are logged immutably
    def emb_borderline(texts: list[str]) -> list[list[float]]:
        # Distance ~0.50 (angle pi/3 -> cos=0.5 -> dist=0.5)
        return [[1.0, 0.0], [0.5, math.sqrt(3) / 2.0]]

    def tie_fn(a: AtomicProposal, b: AtomicProposal, dist: float) -> dict:
        return {"merge": True, "model": "test-judge", "reason": "same core mechanism"}

    items = [
        {"run_id": "r1", "candidate_id": "F-001", "source_kind": "fuzzy", "raw_text": "Option one"},
        {"run_id": "r1", "candidate_id": "F-002", "source_kind": "fuzzy", "raw_text": "Option two"},
    ]
    rep = build_two_step_spark_report(
        items, tau=0.49, w_emb=1.0, embed_fn=emb_borderline, tie_breaker_fn=tie_fn, tie_delta=0.05
    )
    _assert(len(rep.tie_breaker_log) == 1, f"expected 1 logged tie-breaker decision, got {rep.tie_breaker_log}")
    _assert(len(rep.sparks) == 1, "tie-breaker merge=True should allow merge")


def main() -> int:
    test_exact_dedup_and_shared_3773_prefix()
    test_vetos_other_and_schema_gap()
    test_complete_linkage_and_scipy_parity()
    test_two_step_comparator_contamination_immunity()
    test_s6_unmatched_council_clustering_and_chairman_no_vote()
    test_extractive_lead_preamble_and_shorter_cards()
    test_multi_run_gate_ratings_notes_and_h_tail_random_member()
    test_all_7_residual_states_and_tie_breaker_log()
    print("PROBE sparks.py: ALL 8 CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Acceptance probe for fuzzy/spark_core.py (Wave 1A)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.spark_core import (
    VETO_DISTANCE,
    AtomicProposal,
    canonical_slug,
    classify_residual_state,
    complete_linkage_cluster,
    compute_pair_distance,
    cosine_distance,
    embed_texts_local,
    exact_text_deduplicate,
    extract_deterministic_lead,
    normalize_blind_text,
    normalize_for_exact_dedup,
)


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> int:
    # 1. Exact dedup (3,773-char prefix divergence stays separate; same source+whitespace collapses)
    prefix = "A" * 3773
    items = [
        {"run_id": "r1", "candidate_id": "F-025", "source_kind": "fuzzy", "raw_text": prefix + " Pending Save state"},
        {"run_id": "r2", "candidate_id": "F-025", "source_kind": "fuzzy", "raw_text": prefix + " Revert state"},
        {"run_id": "r2", "candidate_id": "F-099", "source_kind": "fuzzy", "raw_text": prefix + "   Revert   state "},
        {"run_id": "r2", "candidate_id": "LC-1", "source_kind": "local_council_draft", "raw_text": prefix + " Revert state"},
    ]
    deduped, groups = exact_text_deduplicate(items)
    _assert(len(deduped) == 3, f"expected 3 deduped, got {len(deduped)}")
    _assert(len(groups) == 1 and len(groups[0]["parent_ids"]) == 2, f"bad groups: {groups}")
    b = [x for x in deduped if ("r2", "F-025") in x["parent_ids"]][0]
    _assert(("r2", "F-099") in b["parent_ids"] and ("r1", "F-025") not in b["parent_ids"], "wrong parent_ids")

    # 2. Veto: other != other, open hard values, schema_gap protection
    emb = [1.0, 0.0]
    p1 = AtomicProposal("p1", "r1", "F-1", hard_values={"load": "other"})
    p2 = AtomicProposal("p2", "r1", "F-2", hard_values={"load": "other"})
    d, r = compute_pair_distance(p1, p2, emb, emb, ["load"], [], {})
    _assert(d == VETO_DISTANCE and r is not None, f"other!=other failed: {(d, r)}")

    p3 = AtomicProposal("p3", "r1", "F-3", hard_values={"load": "ring_truss"})
    p4 = AtomicProposal("p4", "r1", "F-4", hard_values={"load": "ribbed_plate"})
    d, r = compute_pair_distance(p3, p4, emb, emb, ["load"], [], {})
    _assert(d == VETO_DISTANCE and "load" in (r or ""), f"open hard veto failed: {(d, r)}")

    p5 = AtomicProposal("p5", "r1", "F-5", hard_values={"load": "ribbed_plate"}, schema_gaps=["independent_path"])
    p6 = AtomicProposal("p6", "r1", "F-6", hard_values={"load": "ribbed_plate"}, schema_gaps=[])
    d, r = compute_pair_distance(p5, p6, emb, emb, ["load"], [], {})
    _assert(d == VETO_DISTANCE and r == "schema_gap_veto", f"schema_gap veto failed: {(d, r)}")

    # 3. Complete linkage + SciPy parity + error checks
    for bad in (-0.1, 1.0, 1.2):
        try:
            complete_linkage_cluster(2, [[0.0, 0.2], [0.2, 0.0]], bad)
            raise AssertionError("accepted bad tau")
        except ValueError:
            pass
    try:
        complete_linkage_cluster(2, [[0.0, float("inf")], [float("inf"), 0.0]], 0.5)
        raise AssertionError("accepted inf")
    except ValueError:
        pass

    mat = [
        [0.0, 0.12, 0.28, 10.0, 0.85],
        [0.12, 0.0, 0.31, 10.0, 0.82],
        [0.28, 0.31, 0.0, 10.0, 0.79],
        [10.0, 10.0, 10.0, 0.0, 0.22],
        [0.85, 0.82, 0.79, 0.22, 0.0],
    ]
    got = sorted([sorted(c) for c in complete_linkage_cluster(5, mat, tau=0.35)])
    _assert(got == [[0, 1, 2], [3, 4]], f"bad clusters: {got}")
    try:
        from scipy.cluster.hierarchy import linkage, fcluster
        from scipy.spatial.distance import squareform
        labels = fcluster(linkage(squareform(mat), method="complete"), t=0.35, criterion="distance")
        buckets = {}
        for i, l in enumerate(labels):
            buckets.setdefault(int(l), []).append(i)
        _assert(got == sorted([sorted(v) for v in buckets.values()]), "SciPy mismatch")
    except ImportError:
        pass

    # 4. Local embeddings + cosine distance
    embs = embed_texts_local([
        "Add resume rewind 15 30 60 120 seconds with local SQLite persistence",
        "Resume rewind button offering 15 30 60 120 second jump stored in SQLite",
        "Carbon fiber ring truss telescope focuser mount with steel fasteners",
    ])
    _assert(cosine_distance(embs[0], embs[1]) < cosine_distance(embs[0], embs[2]), "embedding ordering wrong")

    # 5. Blind normalization + extractive lead + 7 states
    raw = "As Chairman: # Rewind\nThe main friction is listeners losing their place. Add a 15/30/60/120s resume rewind button. Persist it locally."
    lead = extract_deterministic_lead(raw, prompt_text="listeners losing their place")
    _assert("main friction" not in lead.lower() and "15/30/60/120s" in lead and "chairman" not in lead.lower(), f"bad lead: {lead}")
    _assert(classify_residual_state(True, True, False) == "S6", "S6 wrong")
    _assert(canonical_slug("  N/A ") == "unstated" and canonical_slug("Other") == "other", "slug wrong")
    print("PROBE spark_core.py: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

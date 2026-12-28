"""Deterministic acceptance probe for fuzzy/clustering.py (FUZZY-F03-CLUSTERING)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.clustering import partition_and_cluster  # noqa: E402


def main() -> None:
    candidates = [
        {"candidate_id": "C1", "axes": {"load_path": "triangulated", "wall_mm": 3.0, "material": "petg_cf"}, "valid": True},
        {"candidate_id": "C2", "axes": {"load_path": "triangulated", "wall_mm": 3.2, "material": "petg_cf"}, "valid": True},
        {"candidate_id": "C3", "axes": {"load_path": "ribbed_plate", "wall_mm": 3.0, "material": "petg_cf"}, "valid": True},
        {"candidate_id": "C4", "axes": {"load_path": "ribbed_plate", "wall_mm": 8.0, "material": "aluminum"}, "valid": True},
        {"candidate_id": "C5", "axes": {"load_path": "independent_brace", "wall_mm": 4.0, "material": "cf_rod"}, "valid": True},
        {"candidate_id": "C6", "axes": {"load_path": "ribbed_plate", "wall_mm": 3.0, "material": "petg_cf"}, "valid": False},
    ]
    res = partition_and_cluster(
        candidates,
        hard_axes=["load_path"],
        soft_axes=["wall_mm", "material"],
        distance_threshold=0.35,
    )
    assert res.excluded_invalid_ids == ["C6"], f"invalid not excluded: {res.excluded_invalid_ids}"

    # Hard invariant: C1/C2 (triangulated) must NEVER merge with C3 (ribbed_plate) even though soft axes match!
    for cl in res.clusters:
        assert cl.medoid_id in cl.member_ids
        assert cl.size == len(cl.member_ids)
        if "C1" in cl.member_ids:
            assert "C2" in cl.member_ids
            assert "C3" not in cl.member_ids

    # C5 must be preserved as a singleton
    c5_clusters = [c for c in res.clusters if "C5" in c.member_ids]
    assert len(c5_clusters) == 1 and c5_clusters[0].is_singleton
    assert res.confirmed_cluster_count >= 1
    assert res.singleton_count >= 1
    assert res.effective_cluster_count > 1.0

    print("VERDICT: PASS", len(res.clusters))


if __name__ == "__main__":
    main()

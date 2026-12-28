__all__ = ["Cluster", "ClusteringResult", "gower_distance", "partition_and_cluster"]

import math
from dataclasses import dataclass, field
from collections import OrderedDict
from typing import Any


@dataclass
class Cluster:
    cluster_id: str
    partition_key: str
    member_ids: list[str] = field(default_factory=list)
    medoid_id: str = ""
    is_singleton: bool = False
    size: int = 0
    hard_values: dict[str, str] = field(default_factory=dict)


@dataclass
class ClusteringResult:
    clusters: list[Cluster] = field(default_factory=list)
    effective_cluster_count: float = 0.0
    confirmed_cluster_count: int = 0
    singleton_count: int = 0
    excluded_invalid_ids: list[str] = field(default_factory=list)


def _compute_numeric_ranges(candidates: list[dict], soft_axes: list[str]) -> dict[str, float]:
    """Compute max-min range for each numeric soft axis across all valid candidates."""
    ranges: dict[str, float] = {}
    for axis in soft_axes:
        values = []
        for cand in candidates:
            axes = cand.get("axes", {})
            if axis in axes and axes[axis] is not None:
                val = axes[axis]
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    values.append(float(val))
        if values:
            ranges[axis] = float(max(values) - min(values))
        else:
            ranges[axis] = 0.0
    return ranges


def _make_hard_key(candidate: dict, hard_axes: list[str]) -> tuple:
    """
    Build a collision-free, type-safe partition key as a tuple of
    (axis_name, type_tag, value_repr) for each hard axis.

    - Stated values include their Python type tag so 1 and "1" never collide.
    - Unstated/None axes contribute ("__ABSENT__", "__ABSENT__", "__ABSENT__")
      so they can match any stated value in the same position during
      compatibility checks.
    - The tuple is immune to separator injection and sentinel collisions.
    """
    parts = []
    for ha in hard_axes:
        axes = candidate.get("axes", {})
        if ha in axes and axes[ha] is not None:
            val = axes[ha]
            type_tag = type(val).__name__
            parts.append((ha, type_tag, repr(val)))
        else:
            parts.append((ha, "__ABSENT__", "__ABSENT__"))
    return tuple(parts)


def _make_partition_key_display(hard_key: tuple) -> str:
    """Produce a human-readable display string from the internal hard key tuple."""
    parts = []
    for item in hard_key:
        axis_name, type_tag, val_repr = item
        if type_tag == "__ABSENT__":
            parts.append(f"{axis_name}=__UNSTATED__")
        else:
            parts.append(f"{axis_name}={val_repr}")
    return "|".join(parts)


def _are_hard_compatible(key_a: tuple, key_b: tuple) -> bool:
    """
    Check whether two hard keys are compatible for clustering.

    Two keys are compatible iff, for every hard axis position:
      - Both sides state the same typed value, OR
      - At least one side is unstated/absent.

    Differing non-unstated values forbid compatibility.
    """
    if len(key_a) != len(key_b):
        return False
    for pos in range(len(key_a)):
        a_type = key_a[pos][1]
        b_type = key_b[pos][1]
        if a_type == "__ABSENT__" and b_type == "__ABSENT__":
            continue  # both absent -- compatible
        if a_type == "__ABSENT__" or b_type == "__ABSENT__":
            continue  # one absent, other stated -- compatible per spec
        # Both stated: must be identical
        if key_a[pos] != key_b[pos]:
            return False
    return True


def _gower_pair_distance(
    cand_a: dict,
    cand_b: dict,
    soft_axes: list[str],
    numeric_ranges: dict[str, float],
) -> float:
    """Compute Gower distance between two candidate dicts over soft axes."""
    if not soft_axes:
        return 0.0

    total_sim = 0.0
    sim_count = 0

    for axis in soft_axes:
        val_a = cand_a.get("axes", {}).get(axis)
        val_b = cand_b.get("axes", {}).get(axis)

        # If either is missing/None, skip this axis (no contribution)
        if val_a is None and val_b is None:
            continue
        if val_a is None or val_b is None:
            continue

        if isinstance(val_a, bool) or isinstance(val_b, bool):
            # Treat booleans as categorical
            sim = 1.0 if val_a == val_b else 0.0
        elif isinstance(val_a, (int, float)) and isinstance(val_b, (int, float)):
            # Numeric: similarity = 1 - |a-b| / range, clamped to [0, 1]
            rng = numeric_ranges.get(axis, 0.0)
            if rng <= 0.0:
                sim = 1.0 if float(val_a) == float(val_b) else 0.0
            else:
                raw_sim = 1.0 - abs(float(val_a) - float(val_b)) / rng
                # Clamp to [0.0, 1.0] to guard against inconsistent ranges
                sim = max(0.0, min(1.0, raw_sim))
        else:
            # Categorical: exact match
            sim = 1.0 if val_a == val_b else 0.0

        total_sim += sim
        sim_count += 1

    if sim_count == 0:
        return 1.0  # No comparable axes => maximally distant

    avg_sim = total_sim / sim_count
    # Clamp result to [0.0, 1.0]
    return max(0.0, min(1.0, 1.0 - avg_sim))


def gower_distance(
    a: dict,
    b: dict,
    soft_axes: list[str],
    numeric_ranges: dict[str, float],
) -> float:
    """
    Compute Gower distance between two candidate dicts.
    a, b: dicts with 'axes' key containing a dict of axis->value.
    Returns distance in [0.0, 1.0].
    """
    return _gower_pair_distance(a, b, soft_axes, numeric_ranges)


def _select_medoid(
    cluster_candidates: list[dict],
    soft_axes: list[str],
    numeric_ranges: dict[str, float],
) -> str:
    """
    Select medoid: the candidate in the cluster that minimizes average distance
    to all other members. Tie-break lexicographically on candidate_id.
    Uses a tolerance of 1e-9 for float equality in tie-breaking.
    """
    ids = [c["candidate_id"] for c in cluster_candidates]
    if len(ids) == 1:
        return ids[0]

    best_medoid = None
    best_avg_dist = float("inf")
    tie_eps = 1e-9

    for i, cand_i in enumerate(cluster_candidates):
        cid_i = cand_i["candidate_id"]
        avg_dist = 0.0
        pair_count = 0

        for j, cand_j in enumerate(cluster_candidates):
            if i == j:
                continue
            dist = _gower_pair_distance(
                cand_i, cand_j, soft_axes, numeric_ranges
            )
            avg_dist += dist
            pair_count += 1

        avg_dist /= pair_count

        if avg_dist < best_avg_dist - tie_eps:
            best_avg_dist = avg_dist
            best_medoid = cid_i
        elif abs(avg_dist - best_avg_dist) <= tie_eps:
            # Tie: pick lexicographically smaller id
            if best_medoid is None or cid_i < best_medoid:
                best_medoid = cid_i
                best_avg_dist = avg_dist

    return best_medoid


def _complete_linkage(
    cluster_candidates: list[dict],
    soft_axes: list[str],
    numeric_ranges: dict[str, float],
    distance_threshold: float,
) -> list[list[dict]]:
    """
    Agglomerative complete-linkage clustering within a compatible partition.
    Each sub-cluster must have max inter-member distance <= threshold.
    Returns list of sub-clusters (each a list of candidate dicts).

    When soft_axes is empty, every pair has distance 0.0 (per
    _gower_pair_distance), so all candidates coalesce into one cluster
    as long as distance_threshold >= 0.0.
    """
    n = len(cluster_candidates)
    if n <= 1:
        return [[c] for c in cluster_candidates]

    # Precompute pairwise distances
    dist_matrix: dict[tuple[str, str], float] = {}
    ids = [c["candidate_id"] for c in cluster_candidates]

    for i in range(n):
        for j in range(i + 1, n):
            cid_i = ids[i]
            cid_j = ids[j]
            d = _gower_pair_distance(
                cluster_candidates[i],
                cluster_candidates[j],
                soft_axes,
                numeric_ranges,
            )
            dist_matrix[(cid_i, cid_j)] = d
            dist_matrix[(cid_j, cid_i)] = d

    # Start each candidate in its own sub-cluster
    clusters_list: list[list[str]] = [[cid] for cid in ids]

    # Agglomerate: repeatedly merge the pair with minimum complete-link distance
    # as long as any merge keeps max distance <= threshold
    merged = True
    while merged:
        merged = False
        best_merge = None
        best_max_dist = float("inf")

        num_clusters = len(clusters_list)
        for i in range(num_clusters):
            for j in range(i + 1, num_clusters):
                # Compute max distance between members of cluster i and cluster j
                max_d = 0.0
                for ci in clusters_list[i]:
                    for cj in clusters_list[j]:
                        key = (
                            (ci, cj)
                            if ci < cj
                            else (cj, ci)
                        )
                        d = dist_matrix.get(key, 1.0)
                        if d > max_d:
                            max_d = d

                if max_d <= distance_threshold:
                    # Prefer merging pairs with lower max distance
                    # Tie-break by sorted tuple of member ids
                    key_i = tuple(sorted(clusters_list[i]))
                    key_j = tuple(sorted(clusters_list[j]))
                    merge_key = (max_d, key_i, key_j)
                    if best_merge is None or merge_key < best_merge[0]:
                        best_merge = (merge_key, i, j, max_d)

        if best_merge is not None:
            _, idx_i, idx_j, _ = best_merge
            merged_cluster = clusters_list[idx_i] + clusters_list[idx_j]
            new_clusters = [
                clusters_list[k]
                for k in range(len(clusters_list))
                if k != idx_i and k != idx_j
            ]
            new_clusters.append(merged_cluster)
            # Sort for determinism
            new_clusters.sort(key=lambda cl: sorted(cl))
            clusters_list = new_clusters
            merged = True

    # Convert back to candidate dicts
    result_subclusters = []
    id_to_candidate = {c["candidate_id"]: c for c in cluster_candidates}
    for cl in clusters_list:
        sub = [id_to_candidate[cid] for cid in cl]
        result_subclusters.append(sub)

    return result_subclusters


def partition_and_cluster(
    candidates: list[dict],
    hard_axes: list[str],
    soft_axes: list[str],
    distance_threshold: float = 0.35,
) -> ClusteringResult:
    """
    Hard-partition candidates on mutually exclusive hard axes, then apply
    complete-linkage agglomerative clustering over Gower distance within
    each compatible partition. Returns ClusteringResult with Cluster objects,
    singleton tracking, and effective cluster count K_eff = exp(H).
    """
    # --- Validation ---
    if not (0.0 <= distance_threshold <= 1.0):
        raise ValueError(
            f"distance_threshold must be in [0.0, 1.0], got {distance_threshold}"
        )

    seen_ids: set[str] = set()
    for cand in candidates:
        cid = cand.get("candidate_id")
        if cid is None:
            raise ValueError("Every candidate must have a 'candidate_id' field.")
        if cid in seen_ids:
            raise ValueError(f"Duplicate candidate_id found: {cid}")
        seen_ids.add(cid)

    # --- Separate valid and invalid ---
    valid_candidates = []
    excluded_invalid_ids = []

    for cand in candidates:
        if cand.get("valid", True):
            valid_candidates.append(cand)
        else:
            excluded_invalid_ids.append(cand["candidate_id"])

    # Sort valid candidates lexicographically for deterministic processing
    valid_candidates.sort(key=lambda c: c["candidate_id"])

    if not valid_candidates:
        return ClusteringResult(
            clusters=[],
            effective_cluster_count=0.0,
            confirmed_cluster_count=0,
            singleton_count=0,
            excluded_invalid_ids=sorted(excluded_invalid_ids),
        )

    # --- Compute numeric ranges for Gower normalization ---
    numeric_ranges = _compute_numeric_ranges(valid_candidates, soft_axes)

    # --- Build lookup dict ---
    all_candidates_lookup: dict[str, dict] = {
        c["candidate_id"]: c for c in valid_candidates
    }

    # --- Hard partition using collision-free type-safe keys ---
    # Each unique hard key becomes its own bucket. Then we merge buckets
    # that are mutually compatible (only unstated axes differ).
    # We process greedily: iterate sorted candidates, assign each to the
    # first compatible group whose stated axes match; if none match, create
    # a new group.
    #
    # For strictness and determinism, we group by exact hard key first,
    # then merge groups that are pairwise compatible via unstated-only diffs.
    exact_groups: dict[tuple, list[dict]] = OrderedDict()
    for cand in valid_candidates:
        hk = _make_hard_key(cand, hard_axes)
        if hk not in exact_groups:
            exact_groups[hk] = []
        exact_groups[hk].append(cand)

    # Build compatibility classes: groups that can merge together.
    # Two groups are mergeable if _are_hard_compatible returns True.
    # We use a union-find style greedy pass over sorted group keys.
    group_keys = sorted(exact_groups.keys())
    # Each compatible class is a list of group keys
    compatible_classes: list[list[tuple]] = []

    for gk in group_keys:
        placed = False
        for cls in compatible_classes:
            # Check if gk is compatible with ALL members of this class
            can_join = all(_are_hard_compatible(gk, member_gk) for member_gk in cls)
            if can_join:
                cls.append(gk)
                placed = True
                break
        if not placed:
            compatible_classes.append([gk])

    # --- Within each compatible class, do complete-linkage soft clustering ---
    final_clusters: list[Cluster] = []
    cluster_counter = 0

    for cls in compatible_classes:
        # Gather all candidates in this compatible class
        class_candidates = []
        for gk in cls:
            class_candidates.extend(exact_groups[gk])

        # Determine representative hard values for the cluster.
        # Use the first candidate's hard values; for unstated axes,
        # try to find a stated value from any member.
        representative_hard_values = {}
        for idx, ha in enumerate(hard_axes):
            found_stated = False
            for cand in class_candidates:
                axes = cand.get("axes", {})
                if ha in axes and axes[ha] is not None:
                    representative_hard_values[ha] = str(axes[ha])
                    found_stated = True
                    break
            if not found_stated:
                representative_hard_values[ha] = "__UNSTATED__"

        # Generate a partition display key from the first group key
        # (all in the class are compatible, so any representative works)
        first_gk = cls[0]
        partition_key_display = _make_partition_key_display(first_gk)

        subclusters = _complete_linkage(
            class_candidates,
            soft_axes,
            numeric_ranges,
            distance_threshold,
        )

        for sub in subclusters:
            member_ids = sorted([c["candidate_id"] for c in sub])
            is_single = len(member_ids) == 1

            if is_single:
                medoid_id = member_ids[0]
            else:
                medoid_id = _select_medoid(
                    sub, soft_axes, numeric_ranges
                )

            final_clusters.append(
                Cluster(
                    cluster_id=f"cluster_{cluster_counter:04d}",
                    partition_key=partition_key_display,
                    member_ids=member_ids,
                    medoid_id=medoid_id,
                    is_singleton=is_single,
                    size=len(member_ids),
                    hard_values=dict(representative_hard_values),
                )
            )
            cluster_counter += 1

    # --- Compute statistics ---
    total_clusters = len(final_clusters)
    singleton_count = sum(1 for c in final_clusters if c.is_singleton)
    confirmed_count = sum(1 for c in final_clusters if c.size >= 2)

    # Effective cluster count K_eff = exp(H) where H is Shannon entropy
    # based on cluster size proportions
    sizes = [c.size for c in final_clusters]
    total_size = sum(sizes)

    if total_clusters > 0 and total_size > 0:
        entropy = 0.0
        for s in sizes:
            p = s / total_size
            if p > 0:
                entropy -= p * math.log(p)
        k_eff = math.exp(entropy)
    else:
        k_eff = 0.0

    return ClusteringResult(
        clusters=final_clusters,
        effective_cluster_count=k_eff,
        confirmed_cluster_count=confirmed_count,
        singleton_count=singleton_count,
        excluded_invalid_ids=sorted(excluded_invalid_ids),
    )

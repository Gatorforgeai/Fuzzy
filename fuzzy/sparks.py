"""Fuzzy v0.3 two-step Spark clustering orchestrator (Paper v2.2.2 D12-D15).

Freezes Fuzzy-only Spark clusters first (immune to comparator contamination),
maps Local and Frontier Council items blindly post-freeze without inflating
N_F, clusters unmatched Council-only items into S6, computes extractive leads,
member-cited Variation Notes, 1A-U/1A-C constraint rollups, boundary audit
pairs, lossless per-run ratings, and unconfirmed prior-run observations.
"""
from __future__ import annotations

import math
from typing import Any

try:
    from fuzzy.spark_core import (
        RESIDUAL_STATES,
        VALID_SOURCE_KINDS,
        VETO_DISTANCE,
        AtomicProposal,
        Parameter1A,
        SparkCluster,
        SparkClusteringReport,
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
    from fuzzy.spark_extract import (
        build_atomic_extraction_messages,
        check_multi_run_compatibility,
        extract_proposals_heuristic,
        parse_atomic_extraction,
        select_blind_h_tail_member,
    )
except ImportError:  # pragma: no cover
    from spark_core import (
        RESIDUAL_STATES,
        VALID_SOURCE_KINDS,
        VETO_DISTANCE,
        AtomicProposal,
        Parameter1A,
        SparkCluster,
        SparkClusteringReport,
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
    from spark_extract import (
        build_atomic_extraction_messages,
        check_multi_run_compatibility,
        extract_proposals_heuristic,
        parse_atomic_extraction,
        select_blind_h_tail_member,
    )

__all__ = [
    "VETO_DISTANCE",
    "VALID_SOURCE_KINDS",
    "RESIDUAL_STATES",
    "AtomicProposal",
    "Parameter1A",
    "SparkCluster",
    "SparkClusteringReport",
    "canonical_slug",
    "normalize_for_exact_dedup",
    "exact_text_deduplicate",
    "normalize_blind_text",
    "extract_deterministic_lead",
    "embed_texts_local",
    "cosine_distance",
    "compute_pair_distance",
    "complete_linkage_cluster",
    "classify_residual_state",
    "extract_proposals_heuristic",
    "build_atomic_extraction_messages",
    "parse_atomic_extraction",
    "check_multi_run_compatibility",
    "select_blind_h_tail_member",
    "build_two_step_spark_report",
]

_TIER_RANK: dict[str, int] = {"V0": 0, "V1": 1, "V2": 2}


def _validate_unit_float(value: Any, name: str, *, upper_exclusive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite float, got {value!r}")
    f = float(value)
    if not math.isfinite(f):
        raise ValueError(f"{name} must be finite, got {value!r}")
    if upper_exclusive:
        if not (0.0 <= f < 1.0):
            raise ValueError(f"{name} must be in [0.0, 1.0), got {f}")
    else:
        if not (0.0 <= f <= 1.0):
            raise ValueError(f"{name} must be in [0.0, 1.0], got {f}")
    return f


def _safe_temp(val: Any, default: float = 0.7) -> float:
    if val is None or isinstance(val, bool):
        return default
    try:
        f = float(val)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def _coerce_proposal(raw: Any, item: dict[str, Any], idx: int) -> AtomicProposal:
    if isinstance(raw, AtomicProposal):
        return raw
    d = raw if isinstance(raw, dict) else {}
    run_id = str(d.get("run_id") or item.get("run_id") or "")
    cid = str(d.get("candidate_id") or item.get("candidate_id") or "")
    raw_pids = d.get("parent_ids") or item.get("parent_ids") or [(run_id, cid)]
    pids = [(str(p[0]), str(p[1])) for p in raw_pids if isinstance(p, (list, tuple)) and len(p) >= 2]
    if not pids:
        pids = [(run_id, cid)]
    raw_t = d["temperature"] if "temperature" in d and d["temperature"] is not None else item.get("temperature")
    raw_sc = d["score"] if "score" in d and d["score"] is not None else item.get("score")
    return AtomicProposal(
        proposal_id=str(d.get("proposal_id") or f"{run_id}::{cid}::p{idx + 1}"),
        run_id=run_id,
        candidate_id=cid,
        parent_ids=pids,
        source_kind=str(d.get("source_kind") or item.get("source_kind") or "fuzzy"),
        model_id=str(d.get("model_id") or item.get("model_id") or ""),
        stratum=str(d.get("stratum") or item.get("stratum") or "mid"),
        temperature=_safe_temp(raw_t, 0.7),
        mechanism=str(d.get("mechanism") or ""),
        raw_span=str(d.get("raw_span") or item.get("raw_text") or ""),
        hard_values=dict(d.get("hard_values") or {}),
        soft_values=dict(d.get("soft_values") or {}),
        schema_gaps=[str(g).strip() for g in (d.get("schema_gaps") or []) if str(g).strip()],
        depends_on=[str(x).strip() for x in (d.get("depends_on") or []) if str(x).strip()],
        applicability=str(d.get("applicability") or "universal"),
        sizing=dict(d.get("sizing") or {}),
        verifier_tier=str(d.get("verifier_tier") or item.get("verifier_tier") or "V2"),
        verified=bool(d.get("verified", item.get("verified", True))),
        score=_safe_temp(raw_sc, 0.0),
        prompt_revision=str(d.get("prompt_revision") or item.get("prompt_revision") or ""),
    )


def _compute_numeric_ranges(proposals: list[AtomicProposal], soft_axes: list[str]) -> dict[str, float]:
    mins: dict[str, float] = {}
    maxs: dict[str, float] = {}
    axes_seen = set(soft_axes)
    for p in proposals:
        axes_seen.update(p.soft_values.keys())
    for ax in axes_seen:
        for p in proposals:
            val = p.soft_values.get(ax)
            if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)):
                fv = float(val)
                mins[ax] = fv if ax not in mins else min(mins[ax], fv)
                maxs[ax] = fv if ax not in maxs else max(maxs[ax], fv)
    return {ax: maxs[ax] - mins[ax] for ax in mins if maxs[ax] > mins[ax]}


def _build_variation_notes(
    rep: AtomicProposal,
    others: list[AtomicProposal],
    prompt_text: str,
    limit: int = 6,
) -> list[dict[str, str]]:
    notes: list[dict[str, str]] = []
    rep_lead = extract_deterministic_lead(rep.raw_span, prompt_text, max_sentences=1, max_chars=200)
    for p in others:
        if len(notes) >= limit:
            break
        diffs: list[str] = []
        for k, v in p.hard_values.items():
            rv = rep.hard_values.get(k)
            if v is not None and str(v) != str(rv):
                diffs.append(f"{k}={v}")
        for k, v in p.soft_values.items():
            rv = rep.soft_values.get(k)
            if v is not None and str(v) != str(rv):
                diffs.append(f"{k}={v}")
        for k, v in p.sizing.items():
            if k not in rep.sizing or str(rep.sizing[k]) != str(v):
                diffs.append(f"sizing:{k}={v}")
        if not diffs:
            other_lead = extract_deterministic_lead(p.raw_span, prompt_text, max_sentences=1, max_chars=220)
            if other_lead and other_lead != rep_lead:
                diffs.append(other_lead)
        if diffs:
            notes.append({
                "parent_id": f"{p.run_id}::{p.candidate_id}",
                "note": "; ".join(diffs[:3])[:260],
            })
    return notes


def _aggregate_params_1a(
    raw_1a_records: list[tuple[dict[str, Any], str, list[tuple[str, str]]]],
) -> tuple[list[Parameter1A], list[Parameter1A]]:
    buckets: dict[tuple[str, str], dict[str, Any]] = {}
    for raw, source_kind, pids in raw_1a_records:
        if not isinstance(raw, dict):
            continue
        kind = "1A-C" if str(raw.get("kind") or "").upper() == "1A-C" else "1A-U"
        name = str(raw.get("name") or raw.get("description") or "").strip()
        slug = canonical_slug(name)
        if slug == "unstated":
            continue
        key = (kind, slug)
        entry = buckets.get(key)
        if entry is None:
            entry = {
                "kind": kind,
                "name": name[:120],
                "description": str(raw.get("description") or name).strip()[:320],
                "attached_1b_attr": str(raw.get("attached_1b_attr") or "").strip(),
                "fuzzy_pids": set(),
                "all_pids": set(),
                "council_flags": {
                    "in_local_council_draft": False,
                    "in_local_council_synthesis": False,
                    "in_frontier_council_draft": False,
                    "in_frontier_council_synthesis": False,
                },
                "quotes": [],
                "seen_quotes": set(),
            }
            buckets[key] = entry
        for pid in pids:
            entry["all_pids"].add(pid)
            if source_kind == "fuzzy":
                entry["fuzzy_pids"].add(pid)
        if source_kind == "local_council_draft":
            entry["council_flags"]["in_local_council_draft"] = True
        elif source_kind == "local_council_synthesis":
            entry["council_flags"]["in_local_council_synthesis"] = True
        elif source_kind == "frontier_council_draft":
            entry["council_flags"]["in_frontier_council_draft"] = True
        elif source_kind == "frontier_council_synthesis":
            entry["council_flags"]["in_frontier_council_synthesis"] = True
        quote = str(raw.get("quote") or "").strip()[:240]
        if quote and quote not in entry["seen_quotes"] and len(entry["quotes"]) < 5:
            entry["seen_quotes"].add(quote)
            rep_pid = f"{pids[0][0]}::{pids[0][1]}" if pids else ""
            entry["quotes"].append({"parent_id": rep_pid, "quote": quote})

    params_u: list[Parameter1A] = []
    params_c: list[Parameter1A] = []
    sorted_items = sorted(
        buckets.values(),
        key=lambda e: (-len(e["fuzzy_pids"]), -len(e["all_pids"]), e["name"].lower()),
    )
    u_idx = c_idx = 0
    for e in sorted_items:
        if e["kind"] == "1A-U":
            u_idx += 1
            params_u.append(Parameter1A(
                param_id=f"1AU-{u_idx:03d}",
                kind="1A-U",
                name=e["name"],
                description=e["description"],
                attached_1b_attr="",
                n_fuzzy_draws=len(e["fuzzy_pids"]),
                member_parent_ids=sorted(e["all_pids"]),
                council_flags=e["council_flags"],
                quotes=e["quotes"],
            ))
        else:
            c_idx += 1
            params_c.append(Parameter1A(
                param_id=f"1AC-{c_idx:03d}",
                kind="1A-C",
                name=e["name"],
                description=e["description"],
                attached_1b_attr=e["attached_1b_attr"],
                n_fuzzy_draws=len(e["fuzzy_pids"]),
                member_parent_ids=sorted(e["all_pids"]),
                council_flags=e["council_flags"],
                quotes=e["quotes"],
            ))
    return params_u, params_c


def build_two_step_spark_report(
    items: list[dict[str, Any]],
    *,
    hard_axes: list[str] | None = None,
    soft_axes: list[str] | None = None,
    prompt_text: str = "",
    tau: float = 0.55,
    w_emb: float = 0.55,
    embed_fn: Any | None = None,
    tie_breaker_fn: Any | None = None,
    tie_delta: float = 0.03,
    runs_meta: list[dict[str, Any]] | None = None,
    allow_prompt_mismatch: bool = False,
    ratings_by_parent: dict[tuple[str, str], dict[str, Any]] | None = None,
    mode: str | None = None,
) -> SparkClusteringReport:
    """Two-step blind Spark clustering per Paper v2.2.2 (D12-D15)."""
    tau_f = _validate_unit_float(tau, "tau", upper_exclusive=True)
    w_emb_f = _validate_unit_float(w_emb, "w_emb", upper_exclusive=False)
    if isinstance(tie_delta, bool) or not isinstance(tie_delta, (int, float)) or not math.isfinite(float(tie_delta)) or float(tie_delta) < 0.0:
        raise ValueError(f"tie_delta must be finite and >= 0.0, got {tie_delta!r}")
    tie_delta_f = float(tie_delta)

    h_axes = [str(a) for a in (hard_axes or []) if str(a).strip()]
    s_axes = [str(a) for a in (soft_axes or []) if str(a).strip()]
    ratings_map = ratings_by_parent or {}

    pooling_warnings = check_multi_run_compatibility(
        runs_meta or [], allow_mismatch=allow_prompt_mismatch
    )
    distinct_runs: set[str] = set()
    for rm in runs_meta or []:
        if isinstance(rm, dict) and str(rm.get("run_id") or "").strip():
            distinct_runs.add(str(rm["run_id"]).strip())
    for it in items:
        if isinstance(it, dict) and str(it.get("run_id") or "").strip():
            distinct_runs.add(str(it["run_id"]).strip())
    eff_mode = mode if mode else ("exploratory_pooled" if len(distinct_runs) > 1 else "single_protocol")

    deduped, exact_dedup_groups = exact_text_deduplicate(list(items))

    all_props: list[AtomicProposal] = []
    raw_1a_records: list[tuple[dict[str, Any], str, list[tuple[str, str]]]] = []
    draw_k_by_parent: dict[tuple[str, str], int] = {}
    draw_model_by_parent: dict[tuple[str, str], str] = {}

    for item in deduped:
        sk = str(item.get("source_kind") or "fuzzy")
        if sk not in VALID_SOURCE_KINDS:
            raise ValueError(f"Invalid source_kind {sk!r}; expected one of {sorted(VALID_SOURCE_KINDS)}")
        if "proposals" in item and item["proposals"] is not None:
            props = [_coerce_proposal(p, item, idx) for idx, p in enumerate(item["proposals"])]
            p1a = list(item.get("params_1a") or [])
        else:
            props, p1a = extract_proposals_heuristic(item, hard_axes=h_axes, soft_axes=s_axes)
        all_props.extend(props)
        item_pids = list(item.get("parent_ids") or [(str(item.get("run_id") or ""), str(item.get("candidate_id") or ""))])
        for rec1a in p1a:
            raw_1a_records.append((rec1a, sk, item_pids))
        if sk == "fuzzy":
            for pid in item_pids:
                draw_k_by_parent[pid] = draw_k_by_parent.get(pid, 0) + len(props)
                draw_model_by_parent[pid] = str(item.get("model_id") or "unknown")

    embed_texts = []
    for p in all_props:
        lead_part = extract_deterministic_lead(p.raw_span, prompt_text=prompt_text, max_sentences=4, max_chars=520) if p.raw_span else ""
        if p.mechanism and lead_part and lead_part not in p.mechanism:
            embed_texts.append(f"{p.mechanism}\n{lead_part}")
        else:
            embed_texts.append(p.mechanism or lead_part or p.raw_span[:300])
    embs = embed_fn(embed_texts) if embed_fn is not None else embed_texts_local(embed_texts)
    numeric_ranges = _compute_numeric_ranges(all_props, s_axes)

    fuzzy_idxs = [i for i, p in enumerate(all_props) if p.source_kind == "fuzzy"]
    council_idxs = [i for i, p in enumerate(all_props) if p.source_kind != "fuzzy"]

    # Step 1: Freeze Fuzzy-only clusters (immune to Council contamination)
    nf = len(fuzzy_idxs)
    fmat: list[list[float]] = [[0.0] * nf for _ in range(nf)]
    fveto: list[list[str | None]] = [[None] * nf for _ in range(nf)]
    tie_breaker_log: list[dict[str, Any]] = []

    for i in range(nf):
        pi = all_props[fuzzy_idxs[i]]
        ei = embs[fuzzy_idxs[i]]
        for j in range(i + 1, nf):
            pj = all_props[fuzzy_idxs[j]]
            ej = embs[fuzzy_idxs[j]]
            d, veto = compute_pair_distance(pi, pj, ei, ej, h_axes, s_axes, numeric_ranges, w_emb=w_emb_f)
            if veto is None and d < VETO_DISTANCE and tie_breaker_fn is not None and abs(d - tau_f) <= tie_delta_f:
                res = tie_breaker_fn(pi, pj, d)
                merge = bool(res.get("merge")) if isinstance(res, dict) else bool(res)
                tie_breaker_log.append({
                    "pair_ids": [pi.proposal_id, pj.proposal_id],
                    "raw_distance": d,
                    "decision": res,
                })
                d = max(0.0, tau_f - 1e-6) if merge else min(1.0, tau_f + 1e-6)
            fmat[i][j] = fmat[j][i] = d
            fveto[i][j] = fveto[j][i] = veto

    frozen_local = complete_linkage_cluster(nf, fmat, tau_f)
    frozen_fuzzy_clusters: list[list[int]] = [[fuzzy_idxs[k] for k in cl] for cl in frozen_local]

    # Map each Fuzzy local index -> frozen cluster index for boundary audit
    fuzzy_local_to_cluster: dict[int, int] = {}
    for cl_idx, cl in enumerate(frozen_local):
        for li in cl:
            fuzzy_local_to_cluster[li] = cl_idx

    # Step 2: Blind post-freeze Council mapping + unmatched S6 clustering
    attached_council: list[list[int]] = [[] for _ in frozen_fuzzy_clusters]
    unmatched_council: list[int] = []

    for ci in council_idxs:
        pc = all_props[ci]
        ec = embs[ci]
        best_cl = -1
        best_max_d = VETO_DISTANCE + 1.0
        for cl_idx, cl in enumerate(frozen_fuzzy_clusters):
            max_d = 0.0
            for fi in cl:
                d, _ = compute_pair_distance(pc, all_props[fi], ec, embs[fi], h_axes, s_axes, numeric_ranges, w_emb=w_emb_f)
                if d > max_d:
                    max_d = d
            if max_d <= tau_f and max_d < best_max_d:
                best_max_d = max_d
                best_cl = cl_idx
        if best_cl >= 0:
            attached_council[best_cl].append(ci)
        else:
            unmatched_council.append(ci)

    council_only_clusters: list[list[int]] = []
    if unmatched_council:
        nc = len(unmatched_council)
        cmat: list[list[float]] = [[0.0] * nc for _ in range(nc)]
        for i in range(nc):
            pi = all_props[unmatched_council[i]]
            ei = embs[unmatched_council[i]]
            for j in range(i + 1, nc):
                pj = all_props[unmatched_council[j]]
                ej = embs[unmatched_council[j]]
                d, _ = compute_pair_distance(pi, pj, ei, ej, h_axes, s_axes, numeric_ranges, w_emb=w_emb_f)
                cmat[i][j] = cmat[j][i] = d
        c_local = complete_linkage_cluster(nc, cmat, tau_f)
        council_only_clusters = [[unmatched_council[k] for k in cl] for cl in c_local]

    params_1a_u, params_1a_c = _aggregate_params_1a(raw_1a_records)

    raw_clusters: list[list[int]] = [
        frozen_fuzzy_clusters[idx] + attached_council[idx]
        for idx in range(len(frozen_fuzzy_clusters))
    ] + council_only_clusters

    built_sparks: list[tuple[tuple[Any, ...], SparkCluster]] = []
    for cl_idxs in raw_clusters:
        cl_props = [all_props[i] for i in cl_idxs]
        fuzzy_props = [p for p in cl_props if p.source_kind == "fuzzy"]
        fuzzy_pids = sorted({pid for p in fuzzy_props for pid in p.parent_ids})
        all_pids = sorted({pid for p in cl_props for pid in p.parent_ids})
        n_fuzzy = len(fuzzy_pids)

        if n_fuzzy == 0:
            support_class = "council_only"
        elif n_fuzzy <= 2:
            support_class = "rare_fuzzy"
        else:
            support_class = "recurring_fuzzy"

        c_flags = {
            "in_local_council_draft": any(p.source_kind == "local_council_draft" for p in cl_props),
            "in_local_council_synthesis": any(p.source_kind == "local_council_synthesis" for p in cl_props),
            "in_frontier_council_draft": any(p.source_kind == "frontier_council_draft" for p in cl_props),
            "in_frontier_council_synthesis": any(p.source_kind == "frontier_council_synthesis" for p in cl_props),
        }
        in_local = c_flags["in_local_council_draft"] or c_flags["in_local_council_synthesis"]
        in_frontier = c_flags["in_frontier_council_draft"] or c_flags["in_frontier_council_synthesis"]
        residual_state = classify_residual_state(in_local, in_frontier, n_fuzzy > 0)

        # Intra-cluster average distance per member for medoid/support ranking
        avg_dists: dict[int, float] = {}
        for i in cl_idxs:
            if len(cl_idxs) == 1:
                avg_dists[i] = 0.0
                continue
            tot = 0.0
            for j in cl_idxs:
                if i == j:
                    continue
                d, _ = compute_pair_distance(
                    all_props[i], all_props[j], embs[i], embs[j],
                    h_axes, s_axes, numeric_ranges, w_emb=w_emb_f,
                )
                tot += d
            avg_dists[i] = tot / (len(cl_idxs) - 1)

        ranked_idxs = sorted(
            cl_idxs,
            key=lambda idx: (
                not all_props[idx].verified,
                _TIER_RANK.get(all_props[idx].verifier_tier, 3),
                round(avg_dists[idx], 6),
                -all_props[idx].score,
                all_props[idx].run_id,
                all_props[idx].candidate_id,
                all_props[idx].proposal_id,
            ),
        )
        rep = all_props[ranked_idxs[0]]
        rep_parent = (rep.run_id, rep.candidate_id)
        lead_text = extract_deterministic_lead(rep.raw_span, prompt_text=prompt_text)
        others = [all_props[i] for i in ranked_idxs[1:]]
        variation_notes = _build_variation_notes(rep, others, prompt_text)

        # Aggregate hard_attributes, schema_gaps, intra-Spark scoped_sizing
        hard_attr_votes: dict[str, dict[str, int]] = {}
        schema_gaps_set: set[str] = set()
        scoped_sizing: dict[str, list[dict[str, Any]]] = {}
        for p in cl_props:
            for k, v in p.hard_values.items():
                slug = canonical_slug(v)
                if slug != "unstated":
                    hard_attr_votes.setdefault(k, {})
                    hard_attr_votes[k][v] = hard_attr_votes[k].get(v, 0) + 1
            for g in p.schema_gaps:
                if canonical_slug(g) != "unstated":
                    schema_gaps_set.add(g)
            for sk_key, sval in p.sizing.items():
                scoped_sizing.setdefault(sk_key, []).append({
                    "parent_id": f"{p.run_id}::{p.candidate_id}",
                    "value": sval,
                })

        hard_attrs = {
            k: sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            for k, votes in sorted(hard_attr_votes.items())
        }
        schema_gaps_list = sorted(schema_gaps_set)

        # Attach matching conditional 1A-C risks
        hard_slugs = {canonical_slug(v) for v in hard_attrs.values()}
        hard_pairs = {f"{k}={v}".lower() for k, v in hard_attrs.items()}
        cond_1a: list[dict[str, Any]] = []
        for p1c in params_1a_c:
            att = p1c.attached_1b_attr.strip()
            if att and (att.lower() in hard_pairs or canonical_slug(att) in hard_slugs or any(canonical_slug(att) in s for s in hard_slugs)):
                cond_1a.append({
                    "param_id": p1c.param_id,
                    "name": p1c.name,
                    "description": p1c.description,
                    "attached_1b_attr": p1c.attached_1b_attr,
                    "n_fuzzy_draws": p1c.n_fuzzy_draws,
                })

        members_out: list[dict[str, Any]] = []
        for idx in ranked_idxs:
            p = all_props[idx]
            rmeta = ratings_map.get((p.run_id, p.candidate_id), {})
            members_out.append({
                "proposal_id": p.proposal_id,
                "parent_id": f"{p.run_id}::{p.candidate_id}",
                "run_id": p.run_id,
                "candidate_id": p.candidate_id,
                "source_kind": p.source_kind,
                "model_id": p.model_id,
                "stratum": p.stratum,
                "temperature": p.temperature,
                "verified": p.verified,
                "verifier_tier": p.verifier_tier,
                "score": p.score,
                "support_distance": round(avg_dists[idx], 4),
                "mechanism": p.mechanism,
                "excerpt": p.raw_span[:800],
                "rating": rmeta.get("rating"),
                "notes": str(rmeta.get("notes") or ""),
                "elected": bool(rmeta.get("elected", False)),
            })

        # Roll up lossless per-run ratings & unconfirmed prior-run observations across ALL parent_ids
        per_run_ratings: list[dict[str, Any]] = []
        concatenated_notes: list[dict[str, Any]] = []
        for r_id, c_id in all_pids:
            rmeta = ratings_map.get((r_id, c_id))
            if not rmeta:
                continue
            r_val = rmeta.get("rating")
            el_val = bool(rmeta.get("elected", False))
            note_val = str(rmeta.get("notes") or "").strip()
            if r_val is not None or el_val:
                per_run_ratings.append({
                    "run_id": r_id,
                    "candidate_id": c_id,
                    "parent_id": f"{r_id}::{c_id}",
                    "rating": r_val,
                    "elected": el_val,
                    "implementation_status": str(rmeta.get("implementation_status") or ""),
                })
            if note_val:
                concatenated_notes.append({
                    "run_id": r_id,
                    "candidate_id": c_id,
                    "parent_id": f"{r_id}::{c_id}",
                    "note": note_val,
                    "confirmed": False,
                    "source": "prior_run_observation",
                })

        sort_key = (-n_fuzzy, residual_state, all_pids[0] if all_pids else ("", ""))
        built_sparks.append((
            sort_key,
            SparkCluster(
                spark_id="",
                n_fuzzy=n_fuzzy,
                support_class=support_class,
                residual_state=residual_state,
                council_flags=c_flags,
                representative_parent=rep_parent,
                lead_text=lead_text,
                variation_notes=variation_notes,
                hard_attributes=hard_attrs,
                schema_gaps=schema_gaps_list,
                is_schema_gap_protected=bool(schema_gaps_list),
                scoped_sizing=scoped_sizing,
                conditional_1a_risks=cond_1a,
                members=members_out,
                proposal_ids=[all_props[i].proposal_id for i in ranked_idxs],
                parent_ids=all_pids,
                fuzzy_parent_ids=fuzzy_pids,
                per_run_ratings=per_run_ratings,
                concatenated_notes=concatenated_notes,
            ),
        ))

    built_sparks.sort(key=lambda pair: pair[0])
    sparks: list[SparkCluster] = []
    for idx, (_, sp) in enumerate(built_sparks, start=1):
        sp.spark_id = f"SP-{idx:03d}"
        sparks.append(sp)

    # Boundary-pair audit diagnostics (non-vetoed Fuzzy pairs only)
    cross_pairs: list[dict[str, Any]] = []
    within_pairs: list[dict[str, Any]] = []
    for i in range(nf):
        pi = all_props[fuzzy_idxs[i]]
        ci_cl = fuzzy_local_to_cluster[i]
        for j in range(i + 1, nf):
            d = fmat[i][j]
            if d >= VETO_DISTANCE:
                continue
            pj = all_props[fuzzy_idxs[j]]
            rec = {
                "distance": round(d, 4),
                "a_parent": f"{pi.run_id}::{pi.candidate_id}",
                "b_parent": f"{pj.run_id}::{pj.candidate_id}",
                "a_mechanism": pi.mechanism[:120],
                "b_mechanism": pj.mechanism[:120],
                "veto": fveto[i][j],
            }
            if ci_cl == fuzzy_local_to_cluster[j]:
                within_pairs.append(rec)
            else:
                cross_pairs.append(rec)
    cross_pairs.sort(key=lambda r: (r["distance"], r["a_parent"], r["b_parent"]))
    within_pairs.sort(key=lambda r: (-r["distance"], r["a_parent"], r["b_parent"]))

    state_counts = {s: 0 for s in RESIDUAL_STATES}
    for sp in sparks:
        state_counts[sp.residual_state] = state_counts.get(sp.residual_state, 0) + 1

    rare_ids = [sp.spark_id for sp in sparks if 1 <= sp.n_fuzzy <= 2]
    council_only_ids = [sp.spark_id for sp in sparks if sp.n_fuzzy == 0]
    fuzzy_sparks_count = sum(1 for sp in sparks if sp.n_fuzzy > 0)
    recurring_count = sum(1 for sp in sparks if sp.n_fuzzy >= 3)

    # K_r diagnostics & JSD guard
    max_k_r = max(draw_k_by_parent.values()) if draw_k_by_parent else 1
    model_k_totals: dict[str, list[int]] = {}
    for pid, k_val in draw_k_by_parent.items():
        mid = draw_model_by_parent.get(pid, "unknown")
        model_k_totals.setdefault(mid, []).append(k_val)
    mean_k_by_model = {
        mid: round(sum(vals) / len(vals), 3)
        for mid, vals in sorted(model_k_totals.items())
    }

    jsd_reasons: list[str] = []
    if eff_mode == "exploratory_pooled":
        jsd_reasons.append("exploratory_pooled multi-run mode disables between-model JSD")
    if max_k_r > 1:
        jsd_reasons.append(f"multi-proposal extraction (max K_r={max_k_r} > 1) disables categorical-axis JSD")
    jsd_disabled_reason = "; ".join(jsd_reasons)

    total_input = len(items)
    stats = {
        "total_input_draws": total_input,
        "unique_exact_texts": len(deduped),
        "total_proposals": len(all_props),
        "total_sparks": len(sparks),
        "fuzzy_sparks": fuzzy_sparks_count,
        "council_only_sparks": len(council_only_ids),
        "rare_fuzzy_sparks": len(rare_ids),
        "recurring_fuzzy_sparks": recurring_count,
        "reading_reduction_ratio": round(1.0 - (len(sparks) / max(1, total_input)), 4),
        "mean_k_by_model": mean_k_by_model,
        "max_k_r": max_k_r,
        "rare_pool_share": round(len(rare_ids) / max(1, fuzzy_sparks_count), 4),
    }

    return SparkClusteringReport(
        mode=eff_mode,
        tau=tau_f,
        w_emb=w_emb_f,
        sparks=sparks,
        rare_fuzzy_spark_ids=rare_ids,
        council_only_spark_ids=council_only_ids,
        params_1a_u=params_1a_u,
        params_1a_c=params_1a_c,
        state_counts=state_counts,
        boundary_pairs={
            "nearest_cross_cluster": cross_pairs[:20],
            "farthest_within_cluster": within_pairs[:20],
        },
        tie_breaker_log=tie_breaker_log,
        exact_dedup_groups=exact_dedup_groups,
        pooling_warnings=pooling_warnings,
        jsd_disabled_reason=jsd_disabled_reason,
        stats=stats,
    )

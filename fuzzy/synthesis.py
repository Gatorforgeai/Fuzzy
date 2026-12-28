import math
from dataclasses import dataclass, field
from typing import Any


DEFAULT_MERIT_WEIGHTS: dict[str, float] = {
    "requirement_satisfaction": 0.35,
    "robustness": 0.25,
    "simplicity": 0.15,
    "functional_quality": 0.15,
    "practicality": 0.10,
}


@dataclass
class CandidateSummary:
    candidate_id: str
    role: str
    cluster_id: str
    support_count: int
    total_count: int
    weighted_support: float
    prevalence: float
    prevalence_ci_low: float
    prevalence_ci_high: float
    consensus_count: int
    model_count: int
    verifier_tier: str
    model_id: str
    stratum: str
    score: float | None
    hard_values: dict[str, str]


@dataclass
class SynthesisBrief:
    body: CandidateSummary | None
    tail: list[CandidateSummary]
    unverified_tail: list[CandidateSummary]
    default_markers: dict[str, str]
    sensitivity_tie: bool
    tier_yield: dict[str, dict[str, float]]
    consensus_core: list[str]
    unresolved_levers: list[str]
    model_prior_splits: list[str]
    reporting_asymmetries: list[str]
    total_candidates: int
    valid_candidates: int
    unmapped_discoveries: list[CandidateSummary] = field(default_factory=list)
    agreement_joint_feasible: bool | None = None
    agreement_exemplar_ids: list[str] = field(default_factory=list)
    agreement_joint_warning: str = ""


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return f


def _normalize_tier(cand: dict[str, Any]) -> str:
    raw = cand.get("verifier_tier") or cand.get("tier")
    if raw is not None and str(raw).strip() != "":
        low = str(raw).strip().lower()
        if low in ("v0", "executable", "deterministic"):
            return "V0"
        if low in ("v1", "calculation"):
            return "V1"
        if low in ("v2", "critic", "llm"):
            return "V2"
        return str(raw).strip()
    if bool(cand.get("valid", True)) and bool(cand.get("verified", False)):
        return "V1"
    return "unverified"


def _coerce_hard_values(cl: dict[str, Any], med_cand: dict[str, Any]) -> dict[str, str]:
    hv = cl.get("hard_values")
    if not isinstance(hv, dict):
        hv = med_cand.get("hard_values")
    if isinstance(hv, dict):
        return {str(k): str(v) for k, v in hv.items()}
    return {}


def wilson_interval(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    k_clamped = max(0, min(int(k), int(n)))
    p = k_clamped / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)) / denom
    return (max(0.0, min(1.0, center - half)), max(0.0, min(1.0, center + half)))


def check_merit_sensitivity(
    candidates: list[dict],
    weights: dict[str, float] | None = None,
    delta: float = 0.10,
) -> tuple[bool, str | None, dict[str, float]]:
    w = weights or DEFAULT_MERIT_WEIGHTS
    feasible: list[tuple[str, dict[str, Any]]] = []
    base_scores: dict[str, float] = {}
    for c in candidates:
        if isinstance(c, dict) and bool(c.get("valid", True)):
            cid = c.get("candidate_id")
            mc = c.get("merit_components")
            if cid and isinstance(mc, dict):
                cid_s = str(cid)
                feasible.append((cid_s, mc))
                base_scores[cid_s] = sum(w[k] * (_safe_float(mc.get(k, 0.0)) or 0.0) for k in w)

    if not base_scores:
        return (False, None, {})

    base_win = min(base_scores, key=lambda cid: (-base_scores[cid], cid))
    if len(base_scores) < 2:
        return (False, base_win, base_scores)

    for k in w:
        other_keys = [j for j in w if j != k]
        if not other_keys:
            continue
        for sign in (-1.0, 1.0):
            w_k_new = min(1.0, max(0.0, w[k] + sign * delta))
            rem = 1.0 - w_k_new
            other_sum = sum(w[j] for j in other_keys)
            pw = {k: w_k_new}
            for j in other_keys:
                pw[j] = (w[j] * rem / other_sum) if other_sum > 0 else (rem / len(other_keys))
            pert_scores = {
                cid_s: sum(pw[mk] * (_safe_float(mc.get(mk, 0.0)) or 0.0) for mk in pw)
                for cid_s, mc in feasible
            }
            pert_win = min(pert_scores, key=lambda cid: (-pert_scores[cid], cid))
            if pert_win != base_win and pert_scores[pert_win] - pert_scores[base_win] > 1e-9:
                return (True, base_win, base_scores)

    return (False, base_win, base_scores)


def compute_tier_yield(candidates: list[dict], clusters: list[dict]) -> dict[str, dict[str, float]]:
    valid_dicts = [c for c in candidates if isinstance(c, dict)]
    cand_by_id = {c["candidate_id"]: c for c in valid_dicts if c.get("candidate_id")}
    has_v = any(c.get("verifier_tier") or c.get("tier") for c in valid_dicts)
    strata = sorted(
        {c.get("stratum") for c in valid_dicts if isinstance(c.get("stratum"), str) and c.get("stratum")}
    )

    verified_strata_sets: list[set] = []
    for cl in clusters:
        if not isinstance(cl, dict):
            continue
        member_ids = cl.get("member_ids") or []
        valid_members = [
            cand_by_id[mid]
            for mid in member_ids
            if mid in cand_by_id and bool(cand_by_id[mid].get("valid", True))
        ]
        if not valid_members:
            continue
        if has_v:
            if any(_normalize_tier(m) in ("V0", "V1") for m in valid_members):
                verified_strata_sets.append({m.get("stratum") for m in valid_members})
        else:
            verified_strata_sets.append({m.get("stratum") for m in valid_members})

    result: dict[str, dict[str, float]] = {}
    for t in strata:
        cf = sum(1 for ms in verified_strata_sets if t in ms)
        uf = sum(1 for ms in verified_strata_sets if ms == {t})
        tokens = 0.0
        for c in valid_dicts:
            if c.get("stratum") == t:
                ct = c.get("completion_tokens")
                if isinstance(ct, (int, float)) and not isinstance(ct, bool) and ct >= 0:
                    tokens += float(ct)
                else:
                    tokens += float(max(1, len(str(c.get("raw_text") or "")) // 4))
        cov_y = (cf / (tokens / 1000.0)) if tokens > 0 else 0.0
        uni_y = (uf / (tokens / 1000.0)) if tokens > 0 else 0.0
        result[t] = {
            "coverage_families": float(cf),
            "unique_families": float(uf),
            "tokens": float(tokens),
            "coverage_yield": cov_y,
            "unique_yield": uni_y,
        }
    return result


def _extract_drift_lists(drift_map: dict[str, Any] | None) -> tuple[list[str], list[str], list[str], list[str]]:
    consensus_core: list[str] = []
    unresolved_levers: list[str] = []
    model_prior_splits: list[str] = []
    reporting_asymmetries: list[str] = []

    if not isinstance(drift_map, dict) or not drift_map:
        return (consensus_core, unresolved_levers, model_prior_splits, reporting_asymmetries)

    for axis, info in drift_map.items():
        if info is None:
            continue

        if isinstance(info, dict):
            diagnosis = info.get("diagnosis")
            raw_counts = info.get("raw_counts")
        else:
            diagnosis = getattr(info, "diagnosis", None)
            raw_counts = getattr(info, "raw_counts", None)

        if not isinstance(diagnosis, str) or not diagnosis:
            continue

        if isinstance(raw_counts, dict) and raw_counts:
            count_str = ", ".join(f"{k}={v}" for k, v in sorted(raw_counts.items()))
        else:
            count_str = ""

        entry = f"{axis}: {count_str}" if count_str else str(axis)
        if diagnosis == "convention":
            consensus_core.append(entry)
        elif diagnosis in ("underspecified", "ill_posed"):
            unresolved_levers.append(entry)
        elif diagnosis == "model_prior":
            model_prior_splits.append(entry)
        elif diagnosis == "reporting_asymmetry":
            reporting_asymmetries.append(entry)

    return (consensus_core, unresolved_levers, model_prior_splits, reporting_asymmetries)


def _make_summary(entry: dict[str, Any], role: str, model_count: int, med_cand: dict[str, Any]) -> CandidateSummary:
    return CandidateSummary(
        candidate_id=entry["medoid_id"],
        role=role,
        cluster_id=entry["cluster_id"],
        support_count=entry["support_count"],
        total_count=entry["total_count"],
        weighted_support=entry["prevalence"],
        prevalence=entry["prevalence"],
        prevalence_ci_low=entry["ci_low"],
        prevalence_ci_high=entry["ci_high"],
        consensus_count=entry["C_c"],
        model_count=model_count,
        verifier_tier=entry["tier"],
        model_id=str(med_cand.get("model_id") or ""),
        stratum=str(med_cand.get("stratum") or ""),
        score=entry["m_score"],
        hard_values=entry["hard_values"],
    )


def select_body_and_tail(
    candidates: list[dict],
    clusters: list[dict],
    drift_map: dict[str, Any] | None = None,
    consensus_weights: dict[str, float] | None = None,
    max_tail: int = 4,
    merit_weights: dict[str, float] | None = None,
    sensitivity_delta: float = 0.10,
    agreement_views: dict[str, Any] | None = None,
    max_unmapped: int = 4,
) -> SynthesisBrief:
    del consensus_weights  # accepted for v1.1 API backward compatibility; prevalence is unweighted across mid+high
    if max_tail < 0:
        raise ValueError("max_tail must be >= 0")
    if max_unmapped < 0:
        raise ValueError("max_unmapped must be >= 0")

    consensus_core, unresolved_levers, model_prior_splits, reporting_asymmetries = _extract_drift_lists(drift_map)

    # Extract joint-feasibility metadata safely
    if isinstance(agreement_views, dict) and isinstance(agreement_views.get("agreement_joint_feasibility"), dict):
        jf = agreement_views["agreement_joint_feasibility"]
        agreement_joint_feasible = jf.get("joint_feasible")
        agreement_exemplar_ids = [str(x) for x in (jf.get("joint_exemplar_ids") or []) if x]
        agreement_joint_warning = str(jf.get("warning") or "")
    else:
        agreement_joint_feasible = None
        agreement_exemplar_ids = []
        agreement_joint_warning = ""

    total_candidates = len(candidates) if candidates else 0
    valid_dicts = [c for c in (candidates or []) if isinstance(c, dict)]
    valid_count = sum(1 for c in valid_dicts if bool(c.get("valid", True)))

    if not candidates or not clusters:
        return SynthesisBrief(
            body=None,
            tail=[],
            unverified_tail=[],
            default_markers={},
            sensitivity_tie=False,
            tier_yield={},
            consensus_core=consensus_core,
            unresolved_levers=unresolved_levers,
            model_prior_splits=model_prior_splits,
            reporting_asymmetries=reporting_asymmetries,
            total_candidates=total_candidates,
            valid_candidates=valid_count,
            unmapped_discoveries=[],
            agreement_joint_feasible=agreement_joint_feasible,
            agreement_exemplar_ids=agreement_exemplar_ids,
            agreement_joint_warning=agreement_joint_warning,
        )

    sens_tie, _, _ = check_merit_sensitivity(valid_dicts, merit_weights, sensitivity_delta)
    cand_by_id = {c["candidate_id"]: c for c in valid_dicts if c.get("candidate_id")}
    model_count = len({str(c.get("model_id")) for c in valid_dicts if c.get("model_id")})

    # Default Marker D_m: per model pick modal cluster among low-stratum members
    model_modal: dict[str, dict[str, int]] = {}
    for cl in clusters:
        if not isinstance(cl, dict):
            continue
        cid = str(cl.get("cluster_id") or "")
        if not cid:
            continue
        for mid in (cl.get("member_ids") or []):
            cand = cand_by_id.get(mid)
            if cand and cand.get("stratum") == "low" and cand.get("model_id"):
                m_key = str(cand["model_id"])
                counts = model_modal.setdefault(m_key, {})
                counts[cid] = counts.get(cid, 0) + 1

    default_markers: dict[str, str] = {
        m_key: min(counts, key=lambda cid: (-counts[cid], cid))
        for m_key, counts in model_modal.items()
    }

    # Mid+High Prevalence & CI denominators
    mh_draws = [c for c in valid_dicts if c.get("stratum") in ("mid", "high")]
    mh_models: dict[str, int] = {}
    for c in mh_draws:
        mk = str(c.get("model_id") or "")
        mh_models[mk] = mh_models.get(mk, 0) + 1
    n_models = len(mh_models)

    tier_yield = compute_tier_yield(valid_dicts, clusters)

    cluster_entries: list[dict[str, Any]] = []
    for cl in clusters:
        if not isinstance(cl, dict):
            continue
        cid = str(cl.get("cluster_id") or "")
        if not cid:
            continue

        member_ids = cl.get("member_ids") or []
        valid_members = [
            cand_by_id[mid]
            for mid in member_ids
            if mid in cand_by_id and bool(cand_by_id[mid].get("valid", True))
        ]
        total_count = len(member_ids)
        support_count = len(valid_members)

        # Prevalence + 95% Wilson CI
        if mh_draws and n_models > 0:
            prevalence_parts: list[float] = []
            sum_k = 0
            sum_n = 0
            for m_key, n_m in mh_models.items():
                k_mc = sum(
                    1
                    for vm in valid_members
                    if str(vm.get("model_id") or "") == m_key and vm.get("stratum") in ("mid", "high")
                )
                prevalence_parts.append(k_mc / n_m if n_m > 0 else 0.0)
                sum_k += k_mc
                sum_n += n_m
            prevalence = sum(prevalence_parts) / len(prevalence_parts)
            ci_low, ci_high = wilson_interval(sum_k, sum_n)
        else:
            prevalence = support_count / max(1, valid_count)
            ci_low, ci_high = wilson_interval(support_count, valid_count)

        # Consensus Count C_c (distinct non-empty models with >= 2 valid mid/high sightings)
        m_counts: dict[str, int] = {}
        for vm in valid_members:
            if vm.get("stratum") in ("mid", "high") and vm.get("model_id"):
                mk = str(vm["model_id"])
                m_counts[mk] = m_counts.get(mk, 0) + 1
        c_count = sum(1 for cnt in m_counts.values() if cnt >= 2)

        # Resolve active intact medoid
        raw_mid = cl.get("medoid_id")
        medoid_id: str | None = None
        if raw_mid and raw_mid in cand_by_id and bool(cand_by_id[raw_mid].get("valid", True)):
            medoid_id = str(raw_mid)
        elif valid_members:
            best = max(
                valid_members,
                key=lambda c: (
                    _safe_float(c.get("score")) is not None,
                    _safe_float(c.get("score")) if _safe_float(c.get("score")) is not None else 0.0,
                    str(c.get("candidate_id") or ""),
                ),
            )
            medoid_id = str(best["candidate_id"]) if best.get("candidate_id") else None

        if medoid_id is None or medoid_id not in cand_by_id:
            continue

        med_cand = cand_by_id[medoid_id]
        m_score = _safe_float(med_cand.get("score"))

        cluster_entries.append({
            "cluster_id": cid,
            "medoid_id": medoid_id,
            "total_count": total_count,
            "support_count": support_count,
            "prevalence": prevalence,
            "ci_low": ci_low,
            "ci_high": ci_high,
            "C_c": c_count,
            "m_score": m_score,
            "tier": _normalize_tier(med_cand),
            "hard_values": _coerce_hard_values(cl, med_cand),
            "_member_ids": member_ids,
        })

    non_singletons = [e for e in cluster_entries if e["total_count"] > 1]
    singletons = [e for e in cluster_entries if e["total_count"] <= 1]

    non_singletons.sort(
        key=lambda e: (
            e["m_score"] if e["m_score"] is not None else -1e9,
            e["C_c"],
            e["prevalence"],
        ),
        reverse=True,
    )
    singletons.sort(
        key=lambda e: (
            e["m_score"] is not None,
            e["m_score"] if e["m_score"] is not None else 0.0,
        ),
        reverse=True,
    )

    used: set[str] = set()
    body: CandidateSummary | None = None

    if non_singletons:
        e = non_singletons[0]
        body = _make_summary(e, "body", model_count, cand_by_id[e["medoid_id"]])
        used.add(e["medoid_id"])
    elif singletons:
        e = singletons[0]
        body = _make_summary(e, "body", model_count, cand_by_id[e["medoid_id"]])
        used.add(e["medoid_id"])

    tail: list[CandidateSummary] = []
    unverified_tail: list[CandidateSummary] = []

    has_v01_spark = any(
        e["medoid_id"] not in used and e["tier"] in ("V0", "V1")
        for e in singletons
    )
    alt_budget = max(0, max_tail - 1) if (max_tail > 0 and has_v01_spark) else max_tail

    for e in non_singletons:
        if len(tail) >= alt_budget:
            break
        if e["medoid_id"] in used:
            continue
        tail.append(_make_summary(e, "alt_path", model_count, cand_by_id[e["medoid_id"]]))
        used.add(e["medoid_id"])

    for e in singletons:
        if len(tail) >= max_tail:
            break
        if e["medoid_id"] in used:
            continue
        if e["tier"] not in ("V0", "V1"):
            continue
        tail.append(_make_summary(e, "tail_spark", model_count, cand_by_id[e["medoid_id"]]))
        used.add(e["medoid_id"])

    for e in singletons:
        if e["medoid_id"] in used:
            continue
        if e["tier"] in ("V0", "V1"):
            continue
        unverified_tail.append(_make_summary(e, "unverified_tail", model_count, cand_by_id[e["medoid_id"]]))

    # Open Discovery Track (Paper v2.1 / Ratified D11)
    member_to_entry: dict[str, dict[str, Any]] = {}
    for ce in cluster_entries:
        for mid in ce.get("_member_ids") or []:
            if mid not in member_to_entry:
                member_to_entry[mid] = ce

    seen_unmapped: set[str] = set()
    unmapped_candidates: list[tuple[str, dict[str, Any], list[str]]] = []
    for c in valid_dicts:
        cid = str(c.get("candidate_id") or "")
        if not cid or cid in used or cid in seen_unmapped:
            continue
        if not bool(c.get("valid", True)):
            continue
        if _normalize_tier(c) not in ("V0", "V1"):
            continue
        raw_gaps = c.get("schema_gaps")
        if not isinstance(raw_gaps, (list, tuple)):
            continue
        clean_gaps = [str(g).strip() for g in raw_gaps if str(g).strip()]
        if not clean_gaps:
            continue
        seen_unmapped.add(cid)
        unmapped_candidates.append((cid, c, clean_gaps))

    unmapped_candidates.sort(
        key=lambda item: (
            _safe_float(item[1].get("score")) is not None,
            _safe_float(item[1].get("score")) or 0.0,
            len(item[2]),
            item[0],
        ),
        reverse=True,
    )

    unmapped_discoveries: list[CandidateSummary] = []
    for cid, c, clean_gaps in unmapped_candidates:
        if len(unmapped_discoveries) >= max_unmapped:
            break
        ce = member_to_entry.get(cid)
        base_hard_values = _coerce_hard_values(ce if isinstance(ce, dict) else {}, c)
        gaps_str = "; ".join(clean_gaps)
        cand_tier = _normalize_tier(c)
        cand_score = _safe_float(c.get("score"))
        if ce is not None:
            entry_copy = {
                "cluster_id": ce["cluster_id"],
                "medoid_id": cid,
                "total_count": ce["total_count"],
                "support_count": ce["support_count"],
                "prevalence": ce["prevalence"],
                "ci_low": ce["ci_low"],
                "ci_high": ce["ci_high"],
                "C_c": ce["C_c"],
                "m_score": cand_score,
                "tier": cand_tier,
                "hard_values": {**base_hard_values, "schema_gaps": gaps_str},
            }
        else:
            default_n = max(1, valid_count)
            ci_low, ci_high = wilson_interval(1, default_n)
            entry_copy = {
                "cluster_id": "unmapped",
                "medoid_id": cid,
                "total_count": 1,
                "support_count": 1,
                "prevalence": 1.0 / default_n if default_n > 0 else 0.0,
                "ci_low": ci_low,
                "ci_high": ci_high,
                "C_c": 0,
                "m_score": cand_score,
                "tier": cand_tier,
                "hard_values": {**base_hard_values, "schema_gaps": gaps_str},
            }
        unmapped_discoveries.append(_make_summary(entry_copy, "unmapped_discovery", model_count, c))
        used.add(cid)

    return SynthesisBrief(
        body=body,
        tail=tail,
        unverified_tail=unverified_tail,
        default_markers=default_markers,
        sensitivity_tie=sens_tie,
        tier_yield=tier_yield,
        consensus_core=consensus_core,
        unresolved_levers=unresolved_levers,
        model_prior_splits=model_prior_splits,
        reporting_asymmetries=reporting_asymmetries,
        total_candidates=total_candidates,
        valid_candidates=valid_count,
        unmapped_discoveries=unmapped_discoveries,
        agreement_joint_feasible=agreement_joint_feasible,
        agreement_exemplar_ids=agreement_exemplar_ids,
        agreement_joint_warning=agreement_joint_warning,
    )


def render_brief_markdown(
    brief: SynthesisBrief,
    candidates_by_id: dict[str, dict],
    task_title: str = "Fuzzy Design Brief",
) -> str:
    del candidates_by_id  # preserved in signature for callers passing candidate lookup map
    lines: list[str] = [
        f"# {task_title}",
        "",
        f"**Total Candidates:** {brief.total_candidates}  ",
        f"**Valid Candidates:** {brief.valid_candidates}",
        "",
    ]
    if brief.sensitivity_tie:
        lines.append(
            "> **WARNING: Sensitivity Tie detected.** The winning candidate changes under "
            "merit-weight perturbation. Treat body selection with caution."
        )
        lines.append("")

    # 1. Agreement Map first
    lines.append("## Agreement Map (Consensus Core)")
    if brief.consensus_core:
        for item in brief.consensus_core:
            lines.append(f"- {item}")
    else:
        lines.append("*No consensus patterns detected.*")
    if brief.agreement_joint_feasible is True:
        exemplars = ", ".join(f"`{x}`" for x in brief.agreement_exemplar_ids)
        lines.append(f"- **Joint Feasibility:** VERIFIED (intact exemplar(s): {exemplars})")
    elif brief.agreement_joint_feasible is False:
        warning = brief.agreement_joint_warning or "No single intact verified candidate satisfies all Consensus Core axes simultaneously."
        lines.append(f"> **WARNING: Agreement Core Joint-Infeasibility (Condorcet).** {warning}")
    lines.append("")

    # 2. Body (Primary Intact Candidate) + Default Markers inside Body section
    lines.append("## Body (Primary Intact Candidate)")
    if brief.body:
        b = brief.body
        lines.append(f"- **Candidate ID:** `{b.candidate_id}`")
        lines.append(f"- **Model:** {b.model_id}")
        lines.append(f"- **Stratum:** {b.stratum}")
        lines.append(f"- **Verifier Tier:** {b.verifier_tier}")
        lines.append(f"- **Consensus (C_c/M):** {b.consensus_count}/{b.model_count}")
        lines.append(
            f"- **Prevalence:** {b.prevalence:.2%} "
            f"(95% Wilson CI: [{b.prevalence_ci_low:.4f}, {b.prevalence_ci_high:.4f}])"
        )
        lines.append(f"- **Cluster Support:** {b.support_count}/{b.total_count}")
        if b.hard_values:
            lines.append(f"- **Hard Values:** {b.hard_values}")
    else:
        lines.append("(none)")
    lines.append("")
    lines.append("**Default Markers (D_m):**")
    if brief.default_markers:
        for m_key, cl_id in sorted(brief.default_markers.items()):
            lines.append(f"- Model `{m_key}` -> cluster `{cl_id}`")
    else:
        lines.append("*none*")
    lines.append("")

    # 3. Surviving Tail & Competing Alternatives
    lines.append("## Surviving Tail & Competing Alternatives")
    if brief.tail:
        for i, t_item in enumerate(brief.tail, 1):
            lines.append(f"### Tail {i}: `{t_item.candidate_id}`")
            lines.append(f"- **Role:** {t_item.role}")
            lines.append(f"- **Model:** {t_item.model_id}")
            lines.append(f"- **Stratum:** {t_item.stratum}")
            lines.append(f"- **Verifier Tier:** {t_item.verifier_tier}")
            lines.append(f"- **Prevalence:** {t_item.prevalence:.2%}")
            lines.append("")
    else:
        lines.append("*No alternative paths selected.*")
        lines.append("")

    # 4. Open Discovery Track (omit completely when empty)
    if brief.unmapped_discoveries:
        lines.append("## Open Discovery Track (Unmapped V0/V1 Schema Gaps)")
        for u_item in brief.unmapped_discoveries:
            lines.append(f"- `{u_item.candidate_id}`")
            lines.append(f"  - **Model:** {u_item.model_id}")
            lines.append(f"  - **Stratum:** {u_item.stratum}")
            lines.append(f"  - **Verifier Tier:** {u_item.verifier_tier}")
            gaps = u_item.hard_values.get("schema_gaps", "")
            lines.append(f"  - **Schema Gaps:** {gaps}")
        lines.append("")

    # 5. Unverified Tail (omit completely when empty)
    if brief.unverified_tail:
        lines.append("## Unverified Tail (`V2` Only)")
        for u_item in brief.unverified_tail:
            lines.append(
                f"- `{u_item.candidate_id}` (Model: {u_item.model_id}, "
                f"Stratum: {u_item.stratum}, Verifier Tier: {u_item.verifier_tier})"
            )
        lines.append("")

    # 6. Open Decisions & Model Splits (Optional Divergence View)
    lines.append("## Open Decisions & Model Splits (Optional Divergence View)")
    if brief.unresolved_levers:
        lines.append("**Unresolved Levers:**")
        for item in brief.unresolved_levers:
            lines.append(f"- {item}")
    else:
        lines.append("**Unresolved Levers:** *None*")
    lines.append("")
    if brief.model_prior_splits:
        lines.append("**Model Prior Splits:**")
        for item in brief.model_prior_splits:
            lines.append(f"- {item}")
    else:
        lines.append("**Model Prior Splits:** *None*")
    lines.append("")
    if brief.reporting_asymmetries:
        lines.append("**Reporting Asymmetries:**")
        for item in brief.reporting_asymmetries:
            lines.append(f"- {item}")
    else:
        lines.append("**Reporting Asymmetries:** *None*")
    lines.append("")

    # 7. Productive Yield by Tier ($Y_t$)
    lines.append("## Productive Yield by Tier ($Y_t$)")
    if brief.tier_yield:
        for t_name, t_data in sorted(brief.tier_yield.items()):
            lines.append(f"### {t_name}")
            lines.append(f"- Coverage Families: {t_data.get('coverage_families', 0):.0f}")
            lines.append(f"- Unique Families: {t_data.get('unique_families', 0):.0f}")
            lines.append(f"- Tokens: {t_data.get('tokens', 0):.0f}")
            lines.append(f"- Coverage Yield: {t_data.get('coverage_yield', 0.0):.4f}")
            lines.append(f"- Unique Yield: {t_data.get('unique_yield', 0.0):.4f}")
            lines.append("")
    else:
        lines.append("*No yield data available.*")
        lines.append("")

    return "\n".join(lines)

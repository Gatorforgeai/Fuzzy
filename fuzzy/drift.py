import math
import random
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Mapping


_MISSING = object()


@dataclass
class AxisDrift:
    axis: str
    h_pooled: float
    h_within_avg: float
    jsd_between: float
    h_within_norm: float
    h_within_mm_norm: float
    jsd_norm: float
    p_value: float
    q_value: float
    diagnosis: str
    missing_rate: float
    missing_rates_by_model: dict[str, float] = field(default_factory=dict)
    missing_p_value: float = 1.0
    jsd_full_support: float = 0.0
    reporting_asymmetry: bool = False
    modal_value: str = ""
    agreeing_models: int = 0
    model_count: int = 0
    raw_counts: dict[str, dict[str, int]] = field(default_factory=dict)


def shannon_entropy_bits(counts: Mapping[str, int]) -> float:
    """Compute base-2 Shannon entropy from a mapping of value->count."""
    total = sum(counts.values())
    if total == 0:
        return 0.0
    entropy = 0.0
    for count in counts.values():
        if count > 0:
            p = count / total
            entropy -= p * math.log2(p)
    return entropy


def shannon_entropy_probs(probs: Mapping[str, float]) -> float:
    """Compute base-2 Shannon entropy from a mapping of value->probability."""
    total = sum(probs.values())
    if total <= 0:
        return 0.0
    entropy = 0.0
    for p in probs.values():
        if p > 0:
            entropy -= p * math.log2(p)
    return entropy


def benjamini_hochberg(p_values: Mapping[str, float]) -> dict[str, float]:
    """Standard step-up Benjamini-Hochberg FDR adjusted q-values clamped to [0.0, 1.0]."""
    if not p_values:
        return {}
    items = sorted(p_values.items(), key=lambda kv: kv[1])
    n = len(items)
    result: dict[str, float] = {}
    prev = 1.0
    for i in range(n - 1, -1, -1):
        axis, p = items[i]
        rank = i + 1
        adj = p * n / rank
        adj = min(adj, prev)
        adj = max(0.0, min(1.0, adj))
        result[axis] = adj
        prev = adj
    return result


def _clamp_unit(x: float) -> float:
    return max(0.0, min(1.0, x))


def _classify_diagnosis(
    q_value: float,
    fdr_q: float,
    high_within_threshold: float,
    reporting_asymmetry: bool,
    h_within_mm_norm: float,
    jsd_norm: float,
) -> str:
    high_within = h_within_mm_norm >= high_within_threshold
    high_between = (q_value < fdr_q) and (jsd_norm >= 0.15) and (not reporting_asymmetry)
    if reporting_asymmetry and (q_value < fdr_q and jsd_norm >= 0.15):
        return "reporting_asymmetry"
    if not high_within and not high_between:
        return "convention"
    if high_within and not high_between:
        return "underspecified"
    if not high_within and high_between:
        return "model_prior"
    return "ill_posed"


def _get_axis_value(sample: dict, axis: str):
    axes = sample.get("axes")
    if isinstance(axes, dict) and axis in axes:
        return axes[axis]
    dv = sample.get("decision_vector")
    if isinstance(dv, dict) and axis in dv:
        return dv[axis]
    return None


def _is_missing(val) -> bool:
    return val is None or val == "unstated"


def _modal_value(probs: Mapping[str, float]) -> str:
    if not probs:
        return ""
    return sorted(probs.items(), key=lambda kv: (-kv[1], str(kv[0])))[0][0]


def compute_axis_drift(
    axis: str,
    samples: list[dict],
    n_permutations: int = 999,
    seed: int = 20261221,
    *,
    include_strata: tuple[str, ...] | None = ("mid", "high"),
    min_stated_per_model: int = 4,
    schema_k: int | None = None,
    high_within_threshold: float = 0.50,
    fdr_q: float = 0.10,
    reporting_asymmetry_threshold: float = 0.30,
) -> AxisDrift:
    """
    Compute the information-theoretic drift decomposition for a single axis.

    Exact equal-weight identity:
      h_pooled == h_within_avg + jsd_between (within 1e-9)

    Raises ValueError if n_permutations < 1 or min_stated_per_model < 1.
    """
    if n_permutations < 1:
        raise ValueError("n_permutations must be >= 1")
    if min_stated_per_model < 1:
        raise ValueError("min_stated_per_model must be >= 1")

    # Handle empty samples
    if not samples:
        return AxisDrift(
            axis=axis,
            h_pooled=0.0,
            h_within_avg=0.0,
            jsd_between=0.0,
            h_within_norm=0.0,
            h_within_mm_norm=0.0,
            jsd_norm=0.0,
            p_value=1.0,
            q_value=1.0,
            diagnosis="insufficient_data",
            missing_rate=1.0,
            reporting_asymmetry=1.0 > reporting_asymmetry_threshold,
        )

    # Stratum scoping
    scoped = samples
    if include_strata is not None:
        has_stratum = any(bool(s.get("stratum")) for s in samples)
        if has_stratum:
            scoped = [s for s in samples if s.get("stratum") in include_strata]

    # Build per-model data
    raw_counts: dict[str, dict[str, int]] = {}
    model_eligible_total: dict[str, int] = {}
    model_missing: dict[str, int] = {}
    model_stated_values: dict[str, list[str]] = {}
    model_stated_count: dict[str, int] = {}
    all_stated: list[str] = []

    for s in scoped:
        model_id = s.get("model_id", "unknown")
        val = _get_axis_value(s, axis)
        model_eligible_total[model_id] = model_eligible_total.get(model_id, 0) + 1
        if model_id not in raw_counts:
            raw_counts[model_id] = {}
            model_stated_values[model_id] = []
        if _is_missing(val):
            model_missing[model_id] = model_missing.get(model_id, 0) + 1
        else:
            raw_counts[model_id][val] = raw_counts[model_id].get(val, 0) + 1
            model_stated_values[model_id].append(val)
            model_stated_count[model_id] = model_stated_count.get(model_id, 0) + 1
            all_stated.append(val)

    all_models = list(model_eligible_total.keys())
    for m in all_models:
        model_missing.setdefault(m, 0)
        model_stated_values.setdefault(m, [])
        model_stated_count.setdefault(m, 0)

    total_eligible = sum(model_eligible_total.values())
    total_missing = sum(model_missing.values())
    missing_rate = total_missing / total_eligible if total_eligible > 0 else 1.0

    missing_rates_by_model: dict[str, float] = {}
    for m in all_models:
        n_m = model_eligible_total[m]
        missing_rates_by_model[m] = model_missing[m] / n_m if n_m > 0 else 1.0

    M_eligible = len(all_models)

    # jsd_full_support: equal-weight JSD over stated values + missing sentinel
    if M_eligible == 0:
        jsd_full_support = 0.0
    else:
        model_full_probs: dict[str, dict[Any, float]] = {}
        for m in all_models:
            n_m = model_eligible_total[m]
            if n_m > 0:
                cnts: Counter = Counter()
                for v in model_stated_values[m]:
                    cnts[v] += 1
                cnts[_MISSING] = model_missing[m]
                model_full_probs[m] = {c: ct / n_m for c, ct in cnts.items()}
            else:
                model_full_probs[m] = {_MISSING: 1.0}
        full_cats: set = set()
        for m in all_models:
            full_cats.update(model_full_probs[m].keys())
        p_bar_full = {c: 0.0 for c in full_cats}
        for m in all_models:
            for c, p in model_full_probs[m].items():
                p_bar_full[c] += p / M_eligible
        h_pooled_full = shannon_entropy_probs(p_bar_full)
        h_within_full = sum(
            shannon_entropy_probs(model_full_probs[m]) for m in all_models
        ) / M_eligible
        jsd_full_support = max(0.0, h_pooled_full - h_within_full)

    # missing_p_value: within-tier stratified permutation of binary stated/unstated indicator
    rng_miss = random.Random(seed + 1)

    tier_indicators: dict[str, list[int]] = {}
    tier_model_slots: dict[str, dict[str, int]] = {}
    for s in scoped:
        tier = s.get("stratum") or "_all"
        model_id = s.get("model_id", "unknown")
        val = _get_axis_value(s, axis)
        ind = 0 if _is_missing(val) else 1
        tier_indicators.setdefault(tier, []).append(ind)
        tier_model_slots.setdefault(tier, {})
        tier_model_slots[tier][model_id] = tier_model_slots[tier].get(model_id, 0) + 1

    def _missing_stat(model_indicators: dict[str, list[int]]) -> float:
        ms = len(model_indicators)
        if ms == 0:
            return 0.0
        p_m: dict[str, dict[str, float]] = {}
        for m, inds in model_indicators.items():
            n_m = len(inds)
            if n_m == 0:
                p_m[m] = {"stated": 0.0, "unstated": 1.0}
            else:
                s_ct = sum(inds)
                p_m[m] = {"stated": s_ct / n_m, "unstated": (n_m - s_ct) / n_m}
        cats: set[str] = set()
        for m in p_m:
            cats.update(p_m[m].keys())
        p_bar = {c: 0.0 for c in cats}
        for m in p_m:
            for c, p in p_m[m].items():
                p_bar[c] += p / ms
        h_p = shannon_entropy_probs(p_bar)
        h_w = sum(shannon_entropy_probs(p_m[m]) for m in p_m) / ms
        return max(0.0, h_p - h_w)

    observed_model_inds: dict[str, list[int]] = {m: [] for m in all_models}
    for s in scoped:
        model_id = s.get("model_id", "unknown")
        val = _get_axis_value(s, axis)
        observed_model_inds[model_id].append(0 if _is_missing(val) else 1)
    observed_missing_stat = _missing_stat(observed_model_inds)

    if M_eligible <= 1:
        missing_p_value = 1.0
    else:
        n_ge_missing = 0
        for _ in range(n_permutations):
            perm_inds: dict[str, list[int]] = {m: [] for m in all_models}
            for tier in tier_indicators:
                inds = list(tier_indicators[tier])
                rng_miss.shuffle(inds)
                idx = 0
                for m in tier_model_slots[tier]:
                    sz = tier_model_slots[tier][m]
                    perm_inds[m].extend(inds[idx:idx + sz])
                    idx += sz
            ps = _missing_stat(perm_inds)
            if ps >= observed_missing_stat:
                n_ge_missing += 1
        missing_p_value = (n_ge_missing + 1) / (n_permutations + 1)

    reporting_asymmetry = missing_rate > reporting_asymmetry_threshold

    # Minimum data floor
    total_stated = len(all_stated)
    insufficient = False
    if total_stated == 0:
        insufficient = True
    elif M_eligible == 0:
        insufficient = True
    else:
        for m in all_models:
            if model_stated_count[m] < min_stated_per_model:
                insufficient = True
                break
        if not insufficient and M_eligible >= 2:
            n_meeting = sum(
                1 for m in all_models if model_stated_count[m] >= min_stated_per_model
            )
            if n_meeting < 2:
                insufficient = True

    if insufficient:
        return AxisDrift(
            axis=axis,
            h_pooled=0.0,
            h_within_avg=0.0,
            jsd_between=0.0,
            h_within_norm=0.0,
            h_within_mm_norm=0.0,
            jsd_norm=0.0,
            p_value=1.0,
            q_value=1.0,
            diagnosis="insufficient_data",
            missing_rate=missing_rate,
            missing_rates_by_model=missing_rates_by_model,
            missing_p_value=missing_p_value,
            jsd_full_support=jsd_full_support,
            reporting_asymmetry=reporting_asymmetry,
            modal_value="",
            agreeing_models=0,
            model_count=M_eligible,
            raw_counts=raw_counts,
        )

    # Active models (all eligible models pass the floor here)
    active_models = list(all_models)
    M = len(active_models)

    # Equal-weight decomposition
    p_m: dict[str, dict[str, float]] = {}
    for m in active_models:
        cnts = Counter(model_stated_values[m])
        n_m = model_stated_count[m]
        if n_m > 0:
            p_m[m] = {v: c / n_m for v, c in cnts.items()}
        else:
            p_m[m] = {}

    all_cats: set[str] = set()
    for m in active_models:
        all_cats.update(p_m[m].keys())
    p_bar: dict[str, float] = {c: 0.0 for c in all_cats}
    for m in active_models:
        for c, p in p_m[m].items():
            p_bar[c] += p / M

    h_pooled = shannon_entropy_probs(p_bar)
    h_within_avg = sum(shannon_entropy_probs(p_m[m]) for m in active_models) / M
    jsd_between = max(0.0, h_pooled - h_within_avg)

    modal_value = _modal_value(p_bar)

    agreeing_models = 0
    for m in active_models:
        if not p_m[m]:
            continue
        m_modal = _modal_value(p_m[m])
        if m_modal == modal_value:
            agreeing_models += 1

    # Normalization
    k_obs = len(p_bar)
    if schema_k is not None and schema_k >= 1:
        k_denom = max(k_obs, schema_k)
    else:
        k_denom = k_obs

    if k_denom > 1:
        h_within_norm = _clamp_unit(h_within_avg / math.log2(k_denom))
    else:
        h_within_norm = 0.0

    # Miller-Madow corrected mean within-entropy
    h_mm_sum = 0.0
    for m in active_models:
        n_m = model_stated_count[m]
        k_m_obs = len(p_m[m])
        h_m = shannon_entropy_probs(p_m[m])
        if n_m > 0:
            h_mm_m = h_m + (k_m_obs - 1) / (2 * n_m * math.log(2))
        else:
            h_mm_m = h_m
        h_mm_sum += h_mm_m
    h_within_mm_avg = h_mm_sum / M
    if k_denom > 1:
        h_within_mm_norm = _clamp_unit(h_within_mm_avg / math.log2(k_denom))
    else:
        h_within_mm_norm = 0.0

    # JSD normalization
    if M > 1 and k_denom > 1:
        jsd_cap = min(math.log2(M), math.log2(k_denom))
    else:
        jsd_cap = 0.0
    if jsd_cap > 0:
        jsd_norm = _clamp_unit(jsd_between / jsd_cap)
    else:
        jsd_norm = 0.0

    # Within-tier stratified permutation test for JSD
    tier_model_values: dict[str, dict[str, list[str]]] = {}
    tier_models_order: dict[str, list[str]] = {}
    tier_flat_values: dict[str, list[str]] = {}
    for s in scoped:
        val = _get_axis_value(s, axis)
        if _is_missing(val):
            continue
        tier = s.get("stratum") or "_all"
        model_id = s.get("model_id", "unknown")
        tier_model_values.setdefault(tier, {}).setdefault(model_id, []).append(val)

    tiers = list(tier_model_values.keys())
    for tier in tiers:
        tier_models_order[tier] = list(tier_model_values[tier].keys())
        flat: list[str] = []
        for m in tier_models_order[tier]:
            flat.extend(tier_model_values[tier][m])
        tier_flat_values[tier] = flat

    rng = random.Random(seed)
    observed_jsd = jsd_between
    n_ge = 0
    for _ in range(n_permutations):
        perm_model_values: dict[str, list[str]] = {m: [] for m in active_models}
        for tier in tiers:
            vals = list(tier_flat_values[tier])
            rng.shuffle(vals)
            idx = 0
            for m in tier_models_order[tier]:
                sz = len(tier_model_values[tier][m])
                perm_model_values[m].extend(vals[idx:idx + sz])
                idx += sz
        # Compute equal-weight permuted JSD using the identical formula
        perm_p_m: dict[str, dict[str, float]] = {}
        for m in active_models:
            cnts = Counter(perm_model_values[m])
            n_m = len(perm_model_values[m])
            if n_m > 0:
                perm_p_m[m] = {v: c / n_m for v, c in cnts.items()}
            else:
                perm_p_m[m] = {}
        perm_cats: set[str] = set()
        for m in active_models:
            perm_cats.update(perm_p_m[m].keys())
        perm_p_bar: dict[str, float] = {c: 0.0 for c in perm_cats}
        for m in active_models:
            for c, p in perm_p_m[m].items():
                perm_p_bar[c] += p / M
        perm_h_pooled = shannon_entropy_probs(perm_p_bar)
        perm_h_within = sum(
            shannon_entropy_probs(perm_p_m[m]) for m in active_models
        ) / M
        perm_jsd = max(0.0, perm_h_pooled - perm_h_within)
        if perm_jsd >= observed_jsd:
            n_ge += 1

    p_value = (n_ge + 1) / (n_permutations + 1)
    q_value = p_value

    diagnosis = _classify_diagnosis(
        q_value,
        fdr_q,
        high_within_threshold,
        reporting_asymmetry,
        h_within_mm_norm,
        jsd_norm,
    )

    return AxisDrift(
        axis=axis,
        h_pooled=h_pooled,
        h_within_avg=h_within_avg,
        jsd_between=jsd_between,
        h_within_norm=h_within_norm,
        h_within_mm_norm=h_within_mm_norm,
        jsd_norm=jsd_norm,
        p_value=p_value,
        q_value=q_value,
        diagnosis=diagnosis,
        missing_rate=missing_rate,
        missing_rates_by_model=missing_rates_by_model,
        missing_p_value=missing_p_value,
        jsd_full_support=jsd_full_support,
        reporting_asymmetry=reporting_asymmetry,
        modal_value=modal_value,
        agreeing_models=agreeing_models,
        model_count=M,
        raw_counts=raw_counts,
    )


def _extract_schema_k_map(schema: Any) -> dict[str, int]:
    """Derive schema_k = len(allowed_values) + 1 (for 'other') per axis from a schema."""
    schema_k_map: dict[str, int] = {}
    if schema is None:
        return schema_k_map

    schema_axes = None
    if isinstance(schema, dict):
        schema_axes = schema.get("axes")
    else:
        schema_axes = getattr(schema, "axes", None)

    if isinstance(schema_axes, dict):
        for ax, spec in schema_axes.items():
            allowed = None
            if isinstance(spec, dict):
                allowed = spec.get("allowed_values")
            else:
                allowed = getattr(spec, "allowed_values", None)
            if allowed:
                schema_k_map[ax] = len(allowed) + 1
    elif isinstance(schema_axes, list):
        for spec in schema_axes:
            ax = None
            allowed = None
            if isinstance(spec, dict):
                ax = spec.get("name")
                allowed = spec.get("allowed_values")
            else:
                ax = getattr(spec, "name", None)
                allowed = getattr(spec, "allowed_values", None)
            if ax and allowed:
                schema_k_map[ax] = len(allowed) + 1

    return schema_k_map


def _extract_schema_axis_names(schema: Any) -> set[str]:
    """Collect all axis names from a schema, regardless of allowed_values."""
    names: set[str] = set()
    if schema is None:
        return names

    schema_axes = None
    if isinstance(schema, dict):
        schema_axes = schema.get("axes")
    else:
        schema_axes = getattr(schema, "axes", None)

    if isinstance(schema_axes, dict):
        for ax in schema_axes.keys():
            names.add(ax)
    elif isinstance(schema_axes, list):
        for spec in schema_axes:
            ax = None
            if isinstance(spec, dict):
                ax = spec.get("name")
            else:
                ax = getattr(spec, "name", None)
            if ax:
                names.add(ax)

    return names


def compute_drift_map(
    samples: list[dict],
    n_permutations: int = 999,
    seed: int = 20261221,
    *,
    schema: Any | None = None,
    include_strata: tuple[str, ...] | None = ("mid", "high"),
    min_stated_per_model: int = 4,
    high_within_threshold: float = 0.50,
    fdr_q: float = 0.10,
    reporting_asymmetry_threshold: float = 0.30,
) -> dict[str, AxisDrift]:
    """
    Compute drift decomposition for all axes present in schema and/or samples.

    Returns a dict mapping axis_name -> AxisDrift.
    Returns empty dict if samples is empty.

    Raises ValueError if n_permutations < 1 or min_stated_per_model < 1.
    """
    if n_permutations < 1:
        raise ValueError("n_permutations must be >= 1")
    if min_stated_per_model < 1:
        raise ValueError("min_stated_per_model must be >= 1")

    if not samples:
        return {}

    schema_k_map = _extract_schema_k_map(schema)
    schema_axis_names = _extract_schema_axis_names(schema)

    # Collect all axes from schema + samples
    all_axes: set[str] = set()
    all_axes.update(schema_axis_names)
    all_axes.update(schema_k_map.keys())
    for s in samples:
        axes = s.get("axes")
        if isinstance(axes, dict):
            all_axes.update(axes.keys())
        dv = s.get("decision_vector")
        if isinstance(dv, dict):
            all_axes.update(dv.keys())

    result: dict[str, AxisDrift] = {}
    for axis_name in sorted(all_axes):
        sk = schema_k_map.get(axis_name)
        result[axis_name] = compute_axis_drift(
            axis=axis_name,
            samples=samples,
            n_permutations=n_permutations,
            seed=seed,
            include_strata=include_strata,
            min_stated_per_model=min_stated_per_model,
            schema_k=sk,
            high_within_threshold=high_within_threshold,
            fdr_q=fdr_q,
            reporting_asymmetry_threshold=reporting_asymmetry_threshold,
        )

    # Benjamini-Hochberg FDR across all tested non-insufficient axes
    tested = {
        a: d.p_value for a, d in result.items() if d.diagnosis != "insufficient_data"
    }
    q_map = benjamini_hochberg(tested)
    for a, q in q_map.items():
        d = result[a]
        d.q_value = q
        d.diagnosis = _classify_diagnosis(
            q,
            fdr_q,
            high_within_threshold,
            d.reporting_asymmetry,
            d.h_within_mm_norm,
            d.jsd_norm,
        )

    return result


def check_agreement_joint_feasibility(
    agreement_map: list[dict],
    candidates: list[dict] | None,
) -> dict[str, Any]:
    """
    Paper v2.1 Sec 6.1 / Ratified D11 Condorcet joint-feasibility check on the
    Consensus Core.
    """
    core_targets = {
        str(e["axis"]): str(e["modal_value"])
        for e in agreement_map
        if isinstance(e, dict) and e.get("axis") and e.get("modal_value") not in (None, "")
    }
    checked_axes = sorted(core_targets.keys())

    if not core_targets or candidates is None:
        return {
            "joint_feasible": None,
            "joint_verified_count": 0,
            "joint_exemplar_ids": [],
            "checked_axes": checked_axes,
            "warning": "",
        }

    exemplars: set[str] = set()
    match_count = 0
    for c in candidates:
        if not isinstance(c, dict):
            continue
        if not bool(c.get("valid", True)):
            continue
        all_match = True
        for ax, target in core_targets.items():
            val = _get_axis_value(c, ax)
            if _is_missing(val) or str(val) != target:
                all_match = False
                break
        if all_match:
            match_count += 1
            cid = str(c.get("candidate_id") or "")
            if cid:
                exemplars.add(cid)

    joint_feasible = match_count > 0
    if joint_feasible:
        warning = ""
    else:
        warning = (
            "Agreement Core Joint-Infeasibility Warning (Condorcet): "
            "no single intact verified candidate simultaneously satisfies all "
            "Consensus Core axes. Do not treat the Agreement Core checklist "
            "as a verified design without independent verification."
        )

    return {
        "joint_feasible": joint_feasible,
        "joint_verified_count": match_count,
        "joint_exemplar_ids": sorted(exemplars)[:10],
        "checked_axes": checked_axes,
        "warning": warning,
    }


def build_agreement_and_divergence_views(
    drift_map: Mapping[str, Any],
    candidates: list[dict] | None = None,
) -> dict[str, Any]:
    """
    Build the Ratified D10 + D11 dual view from a drift_map (AxisDrift objects or dicts).

    Returns:
      {"agreement_map": [...], "open_decisions": [...], "agreement_joint_feasibility": {...}}
    """

    def _get(d: Any, key: str, default: Any = None) -> Any:
        if isinstance(d, dict):
            return d.get(key, default)
        return getattr(d, key, default)

    agreement: list[dict] = []
    open_decisions: list[dict] = []
    priority = {
        "model_prior": 0,
        "underspecified": 1,
        "ill_posed": 2,
        "reporting_asymmetry": 3,
    }

    for axis, d in drift_map.items():
        diag = _get(d, "diagnosis", "")
        if diag == "convention":
            agreement.append(
                {
                    "axis": axis,
                    "modal_value": _get(d, "modal_value", ""),
                    "agreeing_models": _get(d, "agreeing_models", 0),
                    "model_count": _get(d, "model_count", 0),
                    "h_within_mm_norm": _get(d, "h_within_mm_norm", 0.0),
                    "missing_rate": _get(d, "missing_rate", 0.0),
                    "raw_counts": _get(d, "raw_counts", {}),
                }
            )
        elif diag in ("underspecified", "model_prior", "ill_posed", "reporting_asymmetry"):
            open_decisions.append(
                {
                    "axis": axis,
                    "diagnosis": diag,
                    "h_within_mm_norm": _get(d, "h_within_mm_norm", 0.0),
                    "jsd_norm": _get(d, "jsd_norm", 0.0),
                    "q_value": _get(d, "q_value", 1.0),
                    "missing_rate": _get(d, "missing_rate", 0.0),
                    "missing_p_value": _get(d, "missing_p_value", 1.0),
                    "jsd_full_support": _get(d, "jsd_full_support", 0.0),
                    "reporting_asymmetry": _get(d, "reporting_asymmetry", False),
                    "raw_counts": _get(d, "raw_counts", {}),
                }
            )

    agreement.sort(
        key=lambda e: (-e["agreeing_models"], e["h_within_mm_norm"], e["axis"])
    )
    open_decisions.sort(
        key=lambda e: (priority.get(e["diagnosis"], 99), -e["jsd_norm"], e["axis"])
    )

    joint_feasibility = check_agreement_joint_feasibility(agreement, candidates)

    return {
        "agreement_map": agreement,
        "open_decisions": open_decisions,
        "agreement_joint_feasibility": joint_feasibility,
    }

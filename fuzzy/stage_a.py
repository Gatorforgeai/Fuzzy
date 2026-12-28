"""Stage A Screening Pilot benchmark harness & Paper v2.2.2 statistical evaluator.

Pure Python 3.12 stdlib-only implementation covering:
  - Pre-registered 15-task Stage A task bank validation & deterministic prompt hashing
  - Within-task stratified permutation test for H_tail (strictly N_F in {1, 2} vs N_F >= 3,
    excluding N_F == 0 Council-Only from Fuzzy discovery credit, inverse-probability weights,
    bootstrap 95% CI, Pool Share paired with Discovery Share, Value per Minute)
  - 7-State Residual Matrix (S1..S7) aggregator & within-task Council-Residual Enrichment test
  - Balanced-Accuracy & exact ROC-AUC stylometry leak probe (Attack 6 fix)
  - Top-10 stratified 1A-U constraint recall evaluator (Attack 4 fix)
  - 3-Zone Go/Kill/Expand decision gate with Stage B sequential thresholds (56/90, 62/100),
    0-vs-0 Frankenstein inconclusive guard, and amended D0 Arm H_24 trigger
  - Equal-format blinded H_tail grading pack builder (random verified member selection)
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
from pathlib import Path
from typing import Any

VALID_DOMAINS = frozenset({"software", "mechanical", "culinary", "recipe", "general"})
VALID_RESIDUAL_STATES = ("S1", "S2", "S3", "S4", "S5", "S6", "S7")

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "into", "is", "it", "of", "on", "or", "per", "that", "the", "their",
    "this", "to", "under", "up", "via", "with", "without", "must", "not",
})


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tokenize(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9]+", str(text or "").lower())
    return {t for t in toks if len(t) >= 2 and t not in _STOPWORDS}


def _strip_markdown_blind(text: str, max_chars: int = 850) -> str:
    raw = str(text or "")
    raw = re.sub(r"```[\s\S]*?```", " ", raw)
    raw = re.sub(r"^#{1,6}\s+", "", raw, flags=re.MULTILINE)
    raw = re.sub(r"[*_`>]+", "", raw)
    clean = re.sub(r"\s+", " ", raw).strip()
    if len(clean) <= max_chars:
        return clean
    cut = clean[: max_chars - 3].rsplit(" ", 1)[0].strip()
    return (cut or clean[: max_chars - 3]) + "..."


def load_stage_a_tasks(path: str | Path, *, expected_count: int | None = 15) -> list[dict[str, Any]]:
    """Load and validate a pre-registered Stage A benchmark task bank JSON file."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Stage A task bank not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("Stage A task bank must be a non-empty JSON list")
    if expected_count is not None and len(data) != expected_count:
        raise ValueError(f"Stage A task bank must contain exactly {expected_count} tasks, got {len(data)}")

    seen_ids: set[str] = set()
    validated: list[dict[str, Any]] = []
    for idx, row in enumerate(data):
        if not isinstance(row, dict):
            raise ValueError(f"Task at index {idx} must be an object")
        tid = str(row.get("task_id") or "").strip()
        if not tid or not re.fullmatch(r"[A-Za-z0-9_-]+", tid):
            raise ValueError(f"Invalid task_id at index {idx}: {tid!r}")
        if tid in seen_ids:
            raise ValueError(f"Duplicate task_id: {tid!r}")
        seen_ids.add(tid)

        domain = str(row.get("domain") or "").strip().lower()
        if domain not in VALID_DOMAINS:
            raise ValueError(f"Task {tid}: invalid domain {domain!r}")
        title = str(row.get("title") or "").strip()
        prompt = str(row.get("prompt") or "").strip()
        if not title or not prompt:
            raise ValueError(f"Task {tid}: title and prompt must be non-empty")

        hc = row.get("hard_constraints")
        gold = row.get("gold_1a_u_constraints")
        if not isinstance(hc, list) or not all(isinstance(x, str) and x.strip() for x in hc):
            raise ValueError(f"Task {tid}: hard_constraints must be a list of non-empty strings")
        if not isinstance(gold, list) or not gold or not all(isinstance(x, str) and x.strip() for x in gold):
            raise ValueError(f"Task {tid}: gold_1a_u_constraints must be a non-empty list of strings")

        full_prompt = prompt + "\n\nHard Constraints:\n" + "\n".join(f"- {c}" for c in hc)
        entry = dict(row)
        entry["task_id"] = tid
        entry["domain"] = domain
        entry["prompt_sha256"] = _sha256_text(full_prompt)
        validated.append(entry)
    return validated


def _weighted_rate(items: list[tuple[bool, float]]) -> float | None:
    tot_w = sum(w for _, w in items)
    if tot_w <= 0.0:
        return None
    hit_w = sum(w for hit, w in items if hit)
    return hit_w / tot_w


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * pct
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def evaluate_h_tail(
    task_records: list[dict[str, Any]],
    *,
    n_permutations: int = 1000,
    seed: int = 20261221,
    high_rating_threshold: float = 4.0,
) -> dict[str, Any]:
    """Paper v2.2.2 Section 8.2 exploratory H_tail evaluation.

    Strictly separates:
      - N_F == 0 -> council_only (excluded from Fuzzy discovery credit)
      - N_F in {1, 2} -> rare Fuzzy Spark
      - N_F >= 3 -> recurring Fuzzy Spark
    Permutes rare/recurring labels strictly within (task_id, verified) strata.
    """
    if not isinstance(task_records, list):
        raise ValueError("task_records must be a list")
    if n_permutations < 1:
        raise ValueError("n_permutations must be >= 1")

    fuzzy_rows: list[dict[str, Any]] = []
    council_only_count = 0
    council_only_hits = 0
    total_review_min = 0.0
    has_review_min = False

    for idx, rec in enumerate(task_records):
        if not isinstance(rec, dict):
            raise ValueError(f"task_records[{idx}] must be a dict")
        raw_nf = rec.get("n_fuzzy")
        if isinstance(raw_nf, bool) or not isinstance(raw_nf, int) or raw_nf < 0:
            raise ValueError(f"Invalid n_fuzzy value at index {idx}: {raw_nf!r}")
        rating = rec.get("rating")
        if isinstance(rating, bool) or not isinstance(rating, (int, float)) or not math.isfinite(float(rating)):
            raise ValueError(f"Invalid or missing rating at index {idx}: {rating!r}")
        hit = float(rating) >= float(high_rating_threshold)
        raw_w = rec.get("weight", 1.0)
        if isinstance(raw_w, bool) or not isinstance(raw_w, (int, float)) or not math.isfinite(float(raw_w)) or float(raw_w) <= 0.0:
            raise ValueError(f"Invalid weight at index {idx}: {raw_w!r}")
        w = float(raw_w)
        if "review_minutes" in rec and rec["review_minutes"] is not None:
            rm = rec["review_minutes"]
            if isinstance(rm, bool) or not isinstance(rm, (int, float)) or not math.isfinite(float(rm)) or float(rm) < 0.0:
                raise ValueError(f"Invalid review_minutes at index {idx}: {rm!r}")
            total_review_min += float(rm)
            has_review_min = True

        if raw_nf == 0:
            council_only_count += 1
            if hit:
                council_only_hits += 1
            continue

        fuzzy_rows.append({
            "task_id": str(rec.get("task_id") or "default"),
            "verified": bool(rec.get("verified", True)),
            "is_rare": raw_nf in (1, 2),
            "hit": hit,
            "weight": w,
        })

    rare_items = [(r["hit"], r["weight"]) for r in fuzzy_rows if r["is_rare"]]
    rec_items = [(r["hit"], r["weight"]) for r in fuzzy_rows if not r["is_rare"]]

    rare_rate = _weighted_rate(rare_items)
    recurring_rate = _weighted_rate(rec_items)
    obs_diff = (rare_rate - recurring_rate) if (rare_rate is not None and recurring_rate is not None) else None

    rare_w_total = sum(w for _, w in rare_items)
    rec_w_total = sum(w for _, w in rec_items)
    fuzzy_w_total = rare_w_total + rec_w_total
    rare_w_hits = sum(w for h, w in rare_items if h)
    rec_w_hits = sum(w for h, w in rec_items if h)
    fuzzy_w_hits = rare_w_hits + rec_w_hits

    rare_pool_share = (rare_w_total / fuzzy_w_total) if fuzzy_w_total > 0.0 else None
    rare_discovery_share = (rare_w_hits / fuzzy_w_hits) if fuzzy_w_hits > 0.0 else None
    enrichment_ratio = (
        (rare_discovery_share / rare_pool_share)
        if (rare_discovery_share is not None and rare_pool_share is not None and rare_pool_share > 0.0)
        else None
    )

    # Within-(task_id, verified) stratified permutation test
    rng = random.Random(seed)
    strata: dict[tuple[str, bool], list[dict[str, Any]]] = {}
    by_task: dict[str, list[dict[str, Any]]] = {}
    for r in fuzzy_rows:
        strata.setdefault((r["task_id"], r["verified"]), []).append(r)
        by_task.setdefault(r["task_id"], []).append(r)

    p_value: float | None = None
    if obs_diff is not None:
        extreme = 0
        for _ in range(n_permutations):
            r_hit_w = 0.0
            r_tot_w = 0.0
            c_hit_w = 0.0
            c_tot_w = 0.0
            for rows in strata.values():
                flags = [x["is_rare"] for x in rows]
                rng.shuffle(flags)
                for x, fl in zip(rows, flags):
                    w = x["weight"]
                    if fl:
                        r_tot_w += w
                        if x["hit"]:
                            r_hit_w += w
                    else:
                        c_tot_w += w
                        if x["hit"]:
                            c_hit_w += w
            if r_tot_w > 0.0 and c_tot_w > 0.0:
                pdiff = (r_hit_w / r_tot_w) - (c_hit_w / c_tot_w)
                if abs(pdiff) >= abs(obs_diff) - 1e-12:
                    extreme += 1
        p_value = (extreme + 1) / (n_permutations + 1)

    # Task-cluster bootstrap 95% CI
    ci_95: list[float] | None = None
    task_ids = sorted(by_task.keys())
    if obs_diff is not None and len(task_ids) >= 2:
        boot_diffs: list[float] = []
        n_tasks = len(task_ids)
        for _ in range(min(n_permutations, 1000)):
            r_hw = r_tw = c_hw = c_tw = 0.0
            for _t in range(n_tasks):
                tid = task_ids[rng.randrange(n_tasks)]
                for x in by_task[tid]:
                    w = x["weight"]
                    if x["is_rare"]:
                        r_tw += w
                        if x["hit"]:
                            r_hw += w
                    else:
                        c_tw += w
                        if x["hit"]:
                            c_hw += w
            if r_tw > 0.0 and c_tw > 0.0:
                boot_diffs.append((r_hw / r_tw) - (c_hw / c_tw))
        if boot_diffs:
            boot_diffs.sort()
            ci_95 = [
                round(_percentile(boot_diffs, 0.025), 4),
                round(_percentile(boot_diffs, 0.975), 4),
            ]

    raw_fuzzy_hits = sum(1 for r in fuzzy_rows if r["hit"])
    val_per_min = (
        round(raw_fuzzy_hits / total_review_min, 4)
        if (has_review_min and total_review_min > 0.0)
        else None
    )

    return {
        "n_tasks": len(task_ids),
        "rare_count": len(rare_items),
        "recurring_count": len(rec_items),
        "council_only_excluded_count": council_only_count,
        "council_only_hits": council_only_hits,
        "rare_hit_rate": round(rare_rate, 4) if rare_rate is not None else None,
        "recurring_hit_rate": round(recurring_rate, 4) if recurring_rate is not None else None,
        "diff_rare_minus_recurring": round(obs_diff, 4) if obs_diff is not None else None,
        "permutation_p_value": round(p_value, 4) if p_value is not None else None,
        "bootstrap_ci_95": ci_95,
        "rare_pool_share": round(rare_pool_share, 4) if rare_pool_share is not None else None,
        "rare_discovery_share": round(rare_discovery_share, 4) if rare_discovery_share is not None else None,
        "discovery_enrichment_ratio": round(enrichment_ratio, 4) if enrichment_ratio is not None else None,
        "incremental_value_per_min": val_per_min,
        "default_sort_recommendation": (
            "rare_first"
            if (obs_diff is not None and obs_diff > 0.0 and p_value is not None and p_value < 0.05)
            else "nf_desc"
        ),
    }


def evaluate_council_residual(
    task_records: list[dict[str, Any]],
    *,
    n_permutations: int = 1000,
    seed: int = 20261221,
    high_rating_threshold: float = 4.0,
) -> dict[str, Any]:
    """Aggregate the 7-State Residual Matrix (S1..S7) and test within-task Council-Residual Enrichment."""
    if not isinstance(task_records, list):
        raise ValueError("task_records must be a list")
    if n_permutations < 1:
        raise ValueError("n_permutations must be >= 1")

    state_counts = {s: 0 for s in VALID_RESIDUAL_STATES}
    verified_fuzzy_by_task: dict[str, list[tuple[bool, bool]]] = {}

    for idx, rec in enumerate(task_records):
        if not isinstance(rec, dict):
            raise ValueError(f"task_records[{idx}] must be a dict")
        st = str(rec.get("residual_state") or "").strip().upper()
        if st not in state_counts:
            raise ValueError(f"Invalid residual_state at index {idx}: {st!r} (expected one of {VALID_RESIDUAL_STATES})")
        raw_nf = rec.get("n_fuzzy")
        if isinstance(raw_nf, bool) or not isinstance(raw_nf, int) or raw_nf < 0:
            raise ValueError(f"Invalid n_fuzzy at index {idx}: {raw_nf!r}")
        rating = rec.get("rating")
        if isinstance(rating, bool) or not isinstance(rating, (int, float)) or not math.isfinite(float(rating)):
            raise ValueError(f"Invalid or missing rating at index {idx}: {rating!r}")
        state_counts[st] += 1

        verified = bool(rec.get("verified", True))
        if raw_nf >= 1 and verified:
            tid = str(rec.get("task_id") or "default")
            is_residual = st == "S3"
            is_high = float(rating) >= float(high_rating_threshold)
            verified_fuzzy_by_task.setdefault(tid, []).append((is_residual, is_high))

    all_rows = [item for rows in verified_fuzzy_by_task.values() for item in rows]
    high_rows = [item for item in all_rows if item[1]]

    residual_share_all = (sum(1 for res, _ in all_rows if res) / len(all_rows)) if all_rows else None
    residual_share_high = (sum(1 for res, _ in high_rows if res) / len(high_rows)) if high_rows else None
    enrichment_diff = (
        (residual_share_high - residual_share_all)
        if (residual_share_high is not None and residual_share_all is not None)
        else None
    )

    p_value: float | None = None
    if enrichment_diff is not None:
        rng = random.Random(seed)
        extreme = 0
        for _ in range(n_permutations):
            hi_tot = 0
            hi_res = 0
            for rows in verified_fuzzy_by_task.values():
                hi_flags = [x[1] for x in rows]
                rng.shuffle(hi_flags)
                for (is_res, _), hflag in zip(rows, hi_flags):
                    if hflag:
                        hi_tot += 1
                        if is_res:
                            hi_res += 1
            if hi_tot > 0:
                pdiff = (hi_res / hi_tot) - residual_share_all
                if abs(pdiff) >= abs(enrichment_diff) - 1e-12:
                    extreme += 1
        p_value = (extreme + 1) / (n_permutations + 1)

    return {
        "state_counts": state_counts,
        "verified_fuzzy_rated_count": len(all_rows),
        "high_rated_verified_fuzzy_count": len(high_rows),
        "residual_share_all": round(residual_share_all, 4) if residual_share_all is not None else None,
        "residual_share_high": round(residual_share_high, 4) if residual_share_high is not None else None,
        "enrichment_diff": round(enrichment_diff, 4) if enrichment_diff is not None else None,
        "enrichment_p_value": round(p_value, 4) if p_value is not None else None,
    }


def evaluate_stylometry_probe(
    items: list[dict[str, Any]],
    *,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Attack 6 fix: Balanced Accuracy and exact ROC-AUC on stylometry blind-probe sets."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list of {score, is_fuzzy} dicts")

    pos_scores: list[float] = []
    neg_scores: list[float] = []
    tp = tn = fp = fn = 0

    for item in items:
        if not isinstance(item, dict):
            raise ValueError("each item must be a dict")
        raw_s = item.get("score")
        if isinstance(raw_s, bool) or not isinstance(raw_s, (int, float)) or not math.isfinite(float(raw_s)):
            raise ValueError(f"invalid score: {raw_s!r}")
        score = float(raw_s)
        label = bool(item.get("is_fuzzy"))
        pred = score >= threshold
        if label:
            pos_scores.append(score)
            if pred:
                tp += 1
            else:
                fn += 1
        else:
            neg_scores.append(score)
            if not pred:
                tn += 1
            else:
                fp += 1

    total = len(pos_scores) + len(neg_scores)
    raw_acc = (tp + tn) / total
    tpr = (tp / len(pos_scores)) if pos_scores else None
    tnr = (tn / len(neg_scores)) if neg_scores else None
    bal_acc = (0.5 * (tpr + tnr)) if (tpr is not None and tnr is not None) else None

    roc_auc: float | None = None
    if pos_scores and neg_scores:
        wins = 0.0
        for ps in pos_scores:
            for ns in neg_scores:
                if ps > ns:
                    wins += 1.0
                elif ps == ns:
                    wins += 0.5
        roc_auc = wins / (len(pos_scores) * len(neg_scores))

    min_share = min(len(pos_scores), len(neg_scores)) / total
    leak_detected = bool(
        (bal_acc is not None and bal_acc > 0.65)
        or (roc_auc is not None and roc_auc > 0.65)
    )

    return {
        "n_total": total,
        "n_fuzzy": len(pos_scores),
        "n_comparator": len(neg_scores),
        "raw_accuracy": round(raw_acc, 4),
        "balanced_accuracy": round(bal_acc, 4) if bal_acc is not None else None,
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "class_balance_warning": min_share < 0.35,
        "leak_detected": leak_detected,
    }


def evaluate_1a_u_recall(
    gold_constraints: list[str],
    arm_ranked_constraints: list[str],
    *,
    top_k: int = 10,
    min_token_overlap: float = 0.45,
) -> dict[str, Any]:
    """Attack 4 fix: score every arm on at most its top-K ranked 1A-U constraints."""
    if not isinstance(gold_constraints, list) or not gold_constraints:
        raise ValueError("gold_constraints must be a non-empty list")
    if not isinstance(arm_ranked_constraints, list):
        raise ValueError("arm_ranked_constraints must be a list")
    if top_k < 1:
        raise ValueError("top_k must be >= 1")

    capped = [str(x).strip() for x in arm_ranked_constraints[:top_k] if str(x).strip()]
    gold_toks = [(g, _tokenize(g)) for g in gold_constraints]
    arm_toks = [(idx, a, _tokenize(a)) for idx, a in enumerate(capped)]

    used_arm: set[int] = set()
    matched: list[dict[str, Any]] = []
    missed: list[str] = []

    for g_text, g_set in gold_toks:
        best_idx: int | None = None
        best_score = 0.0
        best_arm_text = ""
        for idx, a_text, a_set in arm_toks:
            if idx in used_arm or not g_set or not a_set:
                continue
            inter = len(g_set & a_set)
            if inter == 0:
                continue
            # Recall-weighted overlap against smaller token set to allow concise arm summaries
            denom = min(len(g_set), len(a_set))
            score = inter / denom
            if score >= min_token_overlap and score > best_score:
                best_score = score
                best_idx = idx
                best_arm_text = a_text
        if best_idx is not None:
            used_arm.add(best_idx)
            matched.append({
                "gold": g_text,
                "arm_item": best_arm_text,
                "overlap": round(best_score, 3),
            })
        else:
            missed.append(g_text)

    recall = len(matched) / len(gold_constraints)
    precision = (len(matched) / len(capped)) if capped else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0.0 else 0.0

    return {
        "top_k_cap": top_k,
        "gold_count": len(gold_constraints),
        "arm_evaluated_count": len(capped),
        "arm_truncated_count": max(0, len(arm_ranked_constraints) - top_k),
        "recall_at_k": round(recall, 4),
        "precision_at_k": round(precision, 4),
        "f1_at_k": round(f1, 4),
        "matched": matched,
        "missed": missed,
    }


def evaluate_stage_a_gate(
    wins: int,
    losses: int,
    *,
    ties: int = 0,
    body_floor_met: bool = True,
    fuzzy_frankenstein_merges: int = 0,
    baseline_frankenstein_merges: int = 0,
    fuzzy_cost_usd: float = 0.0,
    h24_cost_usd: float = 2.22,
    h24_win_rate: float | None = None,
    stage_b_total_tasks: int | None = None,
    stage_b_wins: int | None = None,
) -> dict[str, Any]:
    """Evaluate Paper v2.2.2 3-Zone Go/Kill/Expand Gate, Frankenstein check, and D0 H_24 trigger."""
    if wins < 0 or losses < 0 or ties < 0:
        raise ValueError("wins, losses, and ties must be non-negative")
    decided = wins + losses
    win_rate = (wins / decided) if decided > 0 else None

    if win_rate is None:
        zone = "INCONCLUSIVE"
    elif win_rate < 0.55:
        zone = "KILL"
    elif win_rate >= 0.67:
        zone = "ADVANCE" if body_floor_met else "HOLD_BODY_FLOOR"
    else:
        zone = "EXPAND"

    # R2-Followup fix: 0 vs 0 incompatible merges is INCONCLUSIVE, never automatic FAIL
    if fuzzy_frankenstein_merges == 0 and baseline_frankenstein_merges == 0:
        frankenstein_status = "inconclusive_zero_zero"
    elif fuzzy_frankenstein_merges > baseline_frankenstein_merges:
        frankenstein_status = "fail"
    else:
        frankenstein_status = "pass"

    # R3 Stage B EXPAND sequential thresholds (controlling Type I error <= 0.025)
    stage_b_expand_pass: bool | None = None
    stage_b_required_wins: int | None = None
    if stage_b_total_tasks is not None and stage_b_wins is not None:
        if stage_b_total_tasks <= 0 or stage_b_wins < 0 or stage_b_wins > stage_b_total_tasks:
            raise ValueError("invalid stage_b_total_tasks / stage_b_wins")
        if stage_b_total_tasks == 90:
            stage_b_required_wins = 56
        elif stage_b_total_tasks == 100:
            stage_b_required_wins = 62
        else:
            # Conservative z=2.24 (~0.0125 one-sided per look for 2-look O'Brien-Fleming/Pocock guard)
            stage_b_required_wins = int(math.ceil(0.5 * stage_b_total_tasks + 2.24 * 0.5 * math.sqrt(stage_b_total_tasks)))
        stage_b_expand_pass = stage_b_wins >= stage_b_required_wins

    # Amended D0 economic trigger against Arm H_24
    d0_revisit_triggered = bool(h24_win_rate is not None and h24_win_rate < 0.50)
    cost_ratio = (round(fuzzy_cost_usd / h24_cost_usd, 4) if h24_cost_usd > 0.0 else None)

    return {
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "decided": decided,
        "win_rate": round(win_rate, 4) if win_rate is not None else None,
        "body_floor_met": bool(body_floor_met),
        "zone": zone,
        "frankenstein_status": frankenstein_status,
        "fuzzy_cost_usd": round(float(fuzzy_cost_usd), 4),
        "h24_cost_usd": round(float(h24_cost_usd), 4),
        "fuzzy_to_h24_cost_ratio": cost_ratio,
        "h24_win_rate": round(float(h24_win_rate), 4) if h24_win_rate is not None else None,
        "d0_revisit_triggered": d0_revisit_triggered,
        "stage_b_required_wins": stage_b_required_wins,
        "stage_b_expand_pass": stage_b_expand_pass,
    }


def build_blind_grading_pack(
    sparks_by_task: dict[str, list[dict[str, Any]]],
    *,
    seed: int = 20261221,
    max_chars: int = 850,
) -> dict[str, Any]:
    """Build equal-format double-blind H_tail grading cards hiding provenance and N_F.

    Uses deterministic random selection among verified members (R3 unbiased representative fix)
    so N >= 2 Sparks do not gain a best-member presentation advantage over N = 1 singletons.
    """
    if not isinstance(sparks_by_task, dict):
        raise ValueError("sparks_by_task must be a dict mapping task_id -> list of sparks")

    rng = random.Random(seed)
    cards: list[dict[str, Any]] = []
    answer_key: dict[str, dict[str, Any]] = {}

    for task_id in sorted(sparks_by_task.keys()):
        raw_sparks = list(sparks_by_task[task_id] or [])
        indices = list(range(len(raw_sparks)))
        rng.shuffle(indices)

        for pos, idx in enumerate(indices, start=1):
            sp = raw_sparks[idx]
            if not isinstance(sp, dict):
                continue
            members = [m for m in (sp.get("members") or []) if isinstance(m, dict)]
            verified = [m for m in members if m.get("verified")]
            pool = verified if verified else members

            chosen_parent = ""
            chosen_text = str(sp.get("lead_text") or "")
            if pool:
                picked = pool[rng.randrange(len(pool))]
                chosen_parent = str(picked.get("parent_id") or "")
                chosen_text = str(picked.get("raw_text") or picked.get("excerpt") or chosen_text)

            blind_id = f"{task_id}-BLIND-{pos:03d}"
            cards.append({
                "blind_id": blind_id,
                "task_id": task_id,
                "excerpt": _strip_markdown_blind(chosen_text, max_chars=max_chars),
                "rating": None,
                "notes": "",
            })
            answer_key[blind_id] = {
                "task_id": task_id,
                "spark_id": str(sp.get("spark_id") or ""),
                "n_fuzzy": int(sp.get("n_fuzzy") or 0),
                "residual_state": str(sp.get("residual_state") or ""),
                "verified": bool(verified) if members else bool(sp.get("verified", True)),
                "chosen_parent_id": chosen_parent,
            }

    return {
        "seed": seed,
        "blind_cards": cards,
        "answer_key": answer_key,
    }

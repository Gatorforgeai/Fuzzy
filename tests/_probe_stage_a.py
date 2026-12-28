"""Deterministic acceptance probe for fuzzy/stage_a.py & benchmarks/stage_a_tasks.json."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.stage_a import (
    build_blind_grading_pack,
    evaluate_1a_u_recall,
    evaluate_council_residual,
    evaluate_h_tail,
    evaluate_stage_a_gate,
    evaluate_stylometry_probe,
    load_stage_a_tasks,
)


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(msg)


def main() -> int:
    # 1. Pre-registered 15-task Stage A bank loads and balances 5 software / 5 mechanical / 5 culinary
    tasks = load_stage_a_tasks(ROOT / "benchmarks" / "stage_a_tasks.json")
    _check(len(tasks) == 15, f"expected 15 tasks, got {len(tasks)}")
    by_dom: dict[str, int] = {}
    for t in tasks:
        by_dom[t["domain"]] = by_dom.get(t["domain"], 0) + 1
        _check(len(t["prompt_sha256"]) == 64, "missing prompt_sha256")
        _check(len(t["gold_1a_u_constraints"]) >= 5, f"expected >=5 gold 1A-U for {t['task_id']}")
    _check(by_dom == {"software": 5, "mechanical": 5, "culinary": 5}, f"unbalanced domains: {by_dom}")

    # 1b. Non-15-task bank MUST raise ValueError by default
    import json, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        short_bank = Path(tmp) / "short.json"
        short_bank.write_text(json.dumps(tasks[:14]), encoding="utf-8")
        try:
            load_stage_a_tasks(short_bank)
            raise RuntimeError("load_stage_a_tasks must reject 14-task bank by default")
        except ValueError:
            pass

    # 2. H_tail strictly excludes N_F=0 Council-Only from Fuzzy discovery credit and pairs Pool/Discovery Share
    records = []
    for tid in ("T1", "T2", "T3", "T4", "T5"):
        # 4 rare (3 hits = 75%), 2 recurring (1 hit = 50%), 2 council-only N_F=0 (2 hits -> MUST be excluded!)
        records.extend([
            {"task_id": tid, "n_fuzzy": 1, "verified": True, "rating": 5, "residual_state": "S3", "review_minutes": 1.0},
            {"task_id": tid, "n_fuzzy": 1, "verified": True, "rating": 4, "residual_state": "S3", "review_minutes": 1.0},
            {"task_id": tid, "n_fuzzy": 2, "verified": True, "rating": 4, "residual_state": "S2", "review_minutes": 1.0},
            {"task_id": tid, "n_fuzzy": 2, "verified": True, "rating": 2, "residual_state": "S5", "review_minutes": 1.0},
            {"task_id": tid, "n_fuzzy": 5, "verified": True, "rating": 5, "residual_state": "S1", "review_minutes": 1.0},
            {"task_id": tid, "n_fuzzy": 6, "verified": True, "rating": 2, "residual_state": "S1", "review_minutes": 1.0},
            {"task_id": tid, "n_fuzzy": 0, "verified": True, "rating": 5, "residual_state": "S4", "review_minutes": 1.0},
            {"task_id": tid, "n_fuzzy": 0, "verified": True, "rating": 5, "residual_state": "S6", "review_minutes": 1.0},
        ])
    ht = evaluate_h_tail(records, n_permutations=200, seed=42)
    _check(ht["council_only_excluded_count"] == 10, f"expected 10 excluded N_F=0, got {ht}")
    _check(ht["rare_count"] == 20 and ht["recurring_count"] == 10, f"bad fuzzy counts: {ht}")
    _check(abs(ht["rare_hit_rate"] - 0.75) < 1e-6, f"bad rare_hit_rate: {ht}")
    _check(abs(ht["recurring_hit_rate"] - 0.50) < 1e-6, f"bad recurring_hit_rate: {ht}")
    _check(abs(ht["rare_pool_share"] - (20 / 30)) < 1e-3, f"bad pool share: {ht}")
    _check(abs(ht["rare_discovery_share"] - (15 / 20)) < 1e-3, f"bad discovery share: {ht}")
    _check(ht["bootstrap_ci_95"] is not None and len(ht["bootstrap_ci_95"]) == 2, f"missing CI: {ht}")
    _check(ht["incremental_value_per_min"] is not None and ht["incremental_value_per_min"] > 0, f"missing val/min: {ht}")

    # 3. 7-State Residual Matrix & within-task Council-Residual Enrichment
    cr = evaluate_council_residual(records, n_permutations=200, seed=42)
    _check(sum(cr["state_counts"].values()) == len(records), f"state sum mismatch: {cr}")
    _check(cr["state_counts"]["S3"] == 10 and cr["state_counts"]["S4"] == 5 and cr["state_counts"]["S6"] == 5, f"bad matrix: {cr}")
    _check(cr["enrichment_diff"] is not None and cr["enrichment_diff"] > 0, f"expected positive S3 enrichment: {cr}")

    # 3b. Malformed ratings / n_fuzzy MUST raise ValueError (never silently skipped!)
    for bad_rec in (
        [{"task_id": "T1", "n_fuzzy": 1, "rating": None, "residual_state": "S3"}],
        [{"task_id": "T1", "n_fuzzy": 1, "rating": "bad", "residual_state": "S3"}],
        [{"task_id": "T1", "n_fuzzy": -1, "rating": 4, "residual_state": "S3"}],
    ):
        for fn in (evaluate_h_tail, evaluate_council_residual):
            try:
                fn(bad_rec, n_permutations=10)
                raise RuntimeError(f"{fn.__name__} silently accepted malformed record {bad_rec}")
            except ValueError:
                pass

    # 4. Attack 6 Stylometry probe: imbalanced always-guess-Fuzzy gets 50% balanced accuracy (not 95%!)
    imbalanced = [{"score": 0.9, "is_fuzzy": True} for _ in range(19)] + [{"score": 0.9, "is_fuzzy": False}]
    st_imb = evaluate_stylometry_probe(imbalanced)
    _check(st_imb["raw_accuracy"] == 0.95 and st_imb["balanced_accuracy"] == 0.5, f"bad balanced acc: {st_imb}")
    _check(st_imb["class_balance_warning"] is True and st_imb["leak_detected"] is False, f"bad imbalance check: {st_imb}")

    leaky = [{"score": 0.9, "is_fuzzy": True} for _ in range(10)] + [{"score": 0.1, "is_fuzzy": False} for _ in range(10)]
    st_leak = evaluate_stylometry_probe(leaky)
    _check(st_leak["balanced_accuracy"] == 1.0 and st_leak["roc_auc"] == 1.0 and st_leak["leak_detected"] is True, f"missed leak: {st_leak}")

    # 5. Attack 4 Top-10 1A-U recall cap prevents volume gaming
    gold = ["crash-safe WAL durability", "idempotent chunked photo upload", "immutable safety conflict log"]
    padded = [f"noise item {i}" for i in range(10)] + ["crash-safe WAL durability", "idempotent chunked photo upload"]
    r_capped = evaluate_1a_u_recall(gold, padded, top_k=10)
    _check(r_capped["recall_at_k"] == 0.0 and r_capped["arm_truncated_count"] == 2, f"top-10 cap bypassed: {r_capped}")
    r_good = evaluate_1a_u_recall(gold, ["crash-safe WAL durability across battery loss", "immutable safety conflict log"], top_k=10)
    _check(abs(r_good["recall_at_k"] - (2 / 3)) < 1e-3, f"expected 2/3 recall: {r_good}")

    # 6. 3-Zone Gate, 0-vs-0 Frankenstein inconclusive, Stage B sequential 56/90 & 62/100, and D0 H_24 trigger
    g_adv = evaluate_stage_a_gate(12, 3, body_floor_met=True, fuzzy_frankenstein_merges=0, baseline_frankenstein_merges=0, fuzzy_cost_usd=0.24, h24_cost_usd=2.22, h24_win_rate=0.60)
    _check(g_adv["zone"] == "ADVANCE" and g_adv["frankenstein_status"] == "inconclusive_zero_zero" and g_adv["d0_revisit_triggered"] is False, f"bad advance gate: {g_adv}")

    g_exp = evaluate_stage_a_gate(9, 6, body_floor_met=True, h24_win_rate=0.45, stage_b_total_tasks=90, stage_b_wins=56)
    _check(g_exp["zone"] == "EXPAND" and g_exp["d0_revisit_triggered"] is True and g_exp["stage_b_expand_pass"] is True, f"bad expand gate: {g_exp}")

    g_exp_fail = evaluate_stage_a_gate(9, 6, stage_b_total_tasks=100, stage_b_wins=61)
    _check(g_exp_fail["stage_b_required_wins"] == 62 and g_exp_fail["stage_b_expand_pass"] is False, f"bad 100-task threshold: {g_exp_fail}")

    # 7. Blind grading pack strips markdown/provenance and hides N_F in blind_cards while keeping answer_key
    pack = build_blind_grading_pack({
        "SA-SW-01": [
            {
                "spark_id": "SP-001",
                "n_fuzzy": 1,
                "residual_state": "S3",
                "members": [{"parent_id": "r1::F-001", "verified": True, "raw_text": "# Heading\nUse **SQLite WAL** atomic commits."}],
            },
            {
                "spark_id": "SP-002",
                "n_fuzzy": 5,
                "residual_state": "S1",
                "members": [
                    {"parent_id": "r1::F-002", "verified": True, "raw_text": "Chunked content-addressed upload."},
                    {"parent_id": "r1::F-003", "verified": False, "raw_text": "Unverified draft must not be picked."},
                ],
            },
        ]
    }, seed=99)
    _check(len(pack["blind_cards"]) == 2 and len(pack["answer_key"]) == 2, f"bad pack size: {pack}")
    for card in pack["blind_cards"]:
        _check("n_fuzzy" not in card and "spark_id" not in card and "#" not in card["excerpt"], f"leak in blind card: {card}")
    sp2_key = [v for v in pack["answer_key"].values() if v["spark_id"] == "SP-002"][0]
    _check(sp2_key["chosen_parent_id"] == "r1::F-002", f"picked unverified member: {sp2_key}")

    print("PROBE stage_a.py: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

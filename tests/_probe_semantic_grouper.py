"""Deterministic offline probe for fuzzy/semantic_grouper.py.

Verifies without network calls:
1. Partition repair guarantees 100% coverage of indices 0..N-1 with zero drops/duplicates.
2. SQLite caching in `semantic_groupings` hits on second call without invoking LLM.
3. Strict Fuzzy-only N_F accounting (Local/Frontier Council items never inflate N_F).
4. S1..S7 residual states classified accurately across Fuzzy + Local + Frontier pools.
5. 100% lossless carryover of historical ratings, elections, AND `spark_triage` markups
   (including note concatenation across merged previously-triaged Sparks).
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.semantic_grouper import (
    apply_semantic_groups_to_deck,
    build_semantic_spark_deck_payload,
    compute_items_fingerprint,
    group_items_with_llm,
)


def main() -> int:
    items = [
        {
            "run_id": "run-1",
            "candidate_id": "F-001",
            "source_kind": "fuzzy",
            "model_id": "qwen",
            "stratum": "mid",
            "temperature": 0.7,
            "raw_text": "Chapter-Aware Sleep Timer with 15s auto-fade and smart shake-to-extend.",
            "verified": True,
            "verifier_tier": "V1",
            "score": 0.9,
        },
        {
            "run_id": "run-2",
            "candidate_id": "F-002",
            "source_kind": "fuzzy",
            "model_id": "mistral",
            "stratum": "high",
            "temperature": 1.0,
            "raw_text": "Bedtime Sleep Timer pausing at end of current chapter with gentle volume decay.",
            "verified": True,
            "verifier_tier": "V1",
            "score": 0.85,
        },
        {
            "run_id": "run-1",
            "candidate_id": "LC-D1",
            "source_kind": "local_council_draft",
            "model_id": "qwen",
            "stratum": "council",
            "temperature": 0.0,
            "raw_text": "Sleep timer that stops at chapter boundary.",
            "verified": True,
            "verifier_tier": "V0",
            "score": 1.0,
        },
        {
            "run_id": "run-1",
            "candidate_id": "FC-SYN",
            "source_kind": "frontier_council_synthesis",
            "model_id": "luna",
            "stratum": "council",
            "temperature": 0.0,
            "raw_text": "Cloud sync across devices.",
            "verified": True,
            "verifier_tier": "V0",
            "score": 1.0,
        },
        {
            "run_id": "run-2",
            "candidate_id": "F-003",
            "source_kind": "fuzzy",
            "model_id": "nemotron",
            "stratum": "high",
            "temperature": 1.1,
            "raw_text": "Battery-cutoff auto-bookmark that writes SQLite position at 5% battery.",
            "verified": True,
            "verifier_tier": "V2",
            "score": 0.8,
        },
    ]

    call_count = {"n": 0}

    # Intentionally imperfect LLM JSON: duplicate index 0, invalid index 99, omitted index 4!
    def fake_chat(messages, api_key, model_id, timeout_s):
        call_count["n"] += 1
        return (
            "Here is the JSON:\n"
            + json.dumps({
                "groups": [
                    {
                        "title": "Chapter-Boundary Sleep Timer",
                        "summary": "Auto-fading bedtime pause at chapter boundaries.",
                        "members": [0, 1, 2, 0, 99, True],
                    },
                    {
                        "title": "Cloud Sync",
                        "summary": "Sync playback across devices.",
                        "members": [3],
                    },
                ]
            })
        )

    with tempfile.TemporaryDirectory() as tmp:
        data_root = Path(tmp)
        deck_id = "testdeck1234"

        groups1, backend1 = group_items_with_llm(
            items, data_root, deck_id, prompt_text="Audio UX", chat_fn=fake_chat
        )
        if call_count["n"] != 1:
            raise AssertionError(f"expected 1 LLM call, got {call_count['n']}")
        if "(cached)" in backend1:
            raise AssertionError(f"first call should not be cached: {backend1}")

        # Verify partition repair: every index 0..4 present EXACTLY once!
        flat = [i for g in groups1 for i in g["members"]]
        if sorted(flat) != [0, 1, 2, 3, 4]:
            raise AssertionError(f"broken partition: {flat}")
        if len(groups1) != 3:
            raise AssertionError(f"expected 3 groups (2 LLM + 1 repaired singleton), got {len(groups1)}")

        # Second call MUST hit SQLite cache with zero LLM invocations
        groups2, backend2 = group_items_with_llm(
            items, data_root, deck_id, prompt_text="Audio UX", chat_fn=fake_chat
        )
        if call_count["n"] != 1:
            raise AssertionError(f"cache miss on second call: calls={call_count['n']}")
        if "(cached)" not in backend2:
            raise AssertionError(f"expected cached backend label, got {backend2}")
        if groups2 != groups1:
            raise AssertionError("cached groups mismatch")

        # Verify fingerprint stability
        fp1 = compute_items_fingerprint(items)
        fp2 = compute_items_fingerprint(items)
        if fp1 != fp2:
            raise AssertionError("fingerprint not deterministic")

        # Verify strict N_F, S1..S7, and lossless carryover across merged triage + prior ratings
        ratings_by_parent = {
            ("run-1", "F-001"): {
                "run_id": "run-1",
                "candidate_id": "F-001",
                "rating": 4,
                "notes": "Old note from run-1",
                "elected": False,
                "implementation_status": "",
            },
            ("run-2", "F-003"): {
                "run_id": "run-2",
                "candidate_id": "F-003",
                "rating": 5,
                "notes": "Love battery safeguard",
                "elected": True,
                "implementation_status": "in_development",
            },
        }
        triage_by_parent = {
            ("run-1", "F-001"): {
                "spark_id": "SP-007",
                "rating": 5,
                "intent_state": "confirmed",
                "notes": "Keep shake-to-extend optional",
            },
            ("run-2", "F-002"): {
                "spark_id": "SP-019",
                "rating": 3,
                "intent_state": "reject",
                "notes": "Duplicate timer variant",
            },
        }

        payload, remapped = apply_semantic_groups_to_deck(
            items,
            groups2,
            deck_id=deck_id,
            title="Test Audio Deck",
            run_ids=["run-1", "run-2"],
            prompt_text="Audio UX",
            prompt_sha256="abcdef012345",
            hard_constraints=["Offline only"],
            hard_axes=[],
            soft_axes=[],
            domain="software",
            agreement_views={},
            drift_map={},
            ratings_by_parent=ratings_by_parent,
            triage_by_parent=triage_by_parent,
            grouper_backend=backend2,
        )

        sparks = payload["sparks"]
        if len(sparks) != 3:
            raise AssertionError(f"expected 3 sparks, got {len(sparks)}")

        # Spark 1: Sleep timer -> 2 Fuzzy draws + 1 Local Council draft => N_F MUST be 2 (not 3!), state S5
        sp_sleep = [s for s in sparks if "Sleep Timer" in s["concept_title"]][0]
        if sp_sleep["n_fuzzy"] != 2:
            raise AssertionError(f"Council inflated N_F: {sp_sleep['n_fuzzy']}")
        if sp_sleep["residual_state"] != "S5":
            raise AssertionError(f"expected S5 (Local+Fuzzy), got {sp_sleep['residual_state']}")
        if not sp_sleep["council_flags"]["in_local_council_draft"]:
            raise AssertionError("missing local council flag")

        # Carryover on merged Sleep Timer: confirmed beats reject, max rating 5, BOTH notes + old note preserved!
        cs = remapped.get(sp_sleep["spark_id"])
        if not cs:
            raise AssertionError("missing remapped triage state for merged Sleep Timer")
        if cs["intent_state"] != "confirmed":
            raise AssertionError(f"confirmed should win over reject on merge: {cs}")
        if cs["rating"] != 5:
            raise AssertionError(f"expected max rating 5, got {cs['rating']}")
        for expected_sub in ("Old note from run-1", "Keep shake-to-extend optional", "Duplicate timer variant"):
            if expected_sub not in cs["notes"]:
                raise AssertionError(f"lost note fragment {expected_sub!r} in {cs['notes']!r}")
        if cs["carried_from"] != ["SP-007", "SP-019"]:
            raise AssertionError(f"bad carried_from provenance: {cs['carried_from']}")

        # Spark 2: Battery cutoff -> N_F=1, S3 (Fuzzy-only), prior elected preserved in per_run_ratings
        sp_batt = [s for s in sparks if "Battery" in s["lead_text"]][0]
        if sp_batt["n_fuzzy"] != 1 or sp_batt["residual_state"] != "S3":
            raise AssertionError(f"bad battery spark stats: {sp_batt}")
        if not any(r.get("elected") for r in sp_batt["per_run_ratings"]):
            raise AssertionError("lost prior elected flag on singleton")

        # Spark 3: Cloud Sync -> Frontier Council only => N_F=0, S4, support_class='council_only'
        sp_cloud = [s for s in sparks if "Cloud Sync" in s["concept_title"]][0]
        if sp_cloud["n_fuzzy"] != 0 or sp_cloud["residual_state"] != "S4" or sp_cloud["support_class"] != "council_only":
            raise AssertionError(f"bad council-only spark: {sp_cloud}")

        # Direct call to apply_semantic_groups_to_deck with UNREPAIRED groups must still preserve all 5 items
        raw_broken = [{"title": "Partial", "summary": "", "members": [0, 0, 99]}]
        payload_rep, _ = apply_semantic_groups_to_deck(
            items, raw_broken, deck_id=deck_id, title="Repaired", run_ids=["run-1", "run-2"],
            prompt_text="Audio UX", prompt_sha256="abcdef012345", hard_constraints=[],
            hard_axes=[], soft_axes=[], domain="software", agreement_views={}, drift_map={},
            ratings_by_parent=ratings_by_parent, triage_by_parent=triage_by_parent, grouper_backend="test",
        )
        all_rep_pids = [m["parent_id"] for sp in payload_rep["sparks"] for m in sp["members"]]
        if len(all_rep_pids) != 5 or len(set(all_rep_pids)) != 5:
            raise AssertionError(f"apply_semantic_groups_to_deck did not repair partition: {all_rep_pids}")

        # High-level build_semantic_spark_deck_payload hits cache cleanly
        payload_hi, remapped_hi = build_semantic_spark_deck_payload(
            items, data_root, deck_id, title="High Level", prompt_text="Audio UX",
            ratings_by_parent=ratings_by_parent, triage_by_parent=triage_by_parent, chat_fn=fake_chat,
        )
        if len(payload_hi["sparks"]) != 3 or not remapped_hi:
            raise AssertionError("build_semantic_spark_deck_payload failed")

    print("PROBE semantic_grouper: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Acceptance probe for fuzzy/spark_brief.py (Wave 2: Pool Loader & D15 Concept Briefs)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.database import FuzzyDB
from fuzzy.spark_brief import (
    VALID_INTENT_STATES,
    build_spark_deck_payload,
    list_compatible_pools,
    load_run_items_for_sparks,
    render_concept_brief_markdown,
)


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> int:
    # 1. D15 safety gate: reject/observation/nominated MUST raise ValueError
    sp = {
        "spark_id": "SPK-001",
        "n_fuzzy": 2,
        "residual_state": "S3",
        "representative_parent": ["r1", "F-001"],
        "lead_text": "Add a configurable 15/30/60/120s resume rewind toggle stored in SQLite.",
        "hard_attributes": {"persistence": "sqlite_local"},
        "scoped_sizing": {"rewind_s": [{"value": "30s", "count": 2}]},
        "variation_notes": [{"parent_id": "r2::F-002", "note": "Also offers 120s preset"}],
        "concatenated_notes": [{"parent_id": "r1::F-001", "note": "Old note: check battery impact", "confirmed": False}],
        "members": [{"verifier_tier": "V0"}],
    }
    for bad_state in ("observation", "reject", "nominated", "invalid_xyz"):
        try:
            render_concept_brief_markdown(sp, intent_state=bad_state, confirmed_direction="Reject — excessive flexure")
            raise AssertionError(f"should refuse intent_state={bad_state}")
        except ValueError:
            pass

    # 2. Confirmed with human override MUST stamp NEEDS RE-VERIFICATION and isolate unconfirmed notes
    md = render_concept_brief_markdown(
        sp,
        intent_state="confirmed",
        confirmed_direction="Use 15/30/60/120s rewind presets with hardware double-tap override.",
        task_title="Audio Player Ideation",
        representative_text="Full verbatim candidate text here.",
        params_1a_u=[{"name": "eyes_free_use", "description": "Must work without looking at screen", "n_fuzzy_draws": 5}],
        params_1a_c=[{"name": "sqlite_lock", "description": "Avoid write lock on suspend", "attached_1b_attr": "sqlite_local"}],
        runner_ups=[
            {"spark_id": "SPK-009", "rating": 4, "lead_text": "Offline bookmark sync."},
            {"spark_id": "SPK-ELECTED", "rating": 5, "elected": True, "lead_text": "Already elected spark."},
            {"spark_id": "SPK-CONFIRMED", "rating": 5, "intent_state": "confirmed", "lead_text": "Already confirmed spark."},
            {"spark_id": "SPK-LOW", "rating": 2, "lead_text": "Low-rated idea that must be excluded."},
        ],
    )
    _assert("NEEDS RE-VERIFICATION" in md, "override must stamp NEEDS RE-VERIFICATION")
    _assert("## 1. Confirmed Human Direction & Overrides (Authoritative)" in md, "missing Section 1")
    _assert("hardware double-tap override" in md, "missing confirmed direction")
    sec1 = md.split("## 2.")[0]
    _assert("check battery impact" not in sec1, "unconfirmed prior-run note leaked into Section 1!")
    _assert("check battery impact" in md, "prior-run note should still appear in Section 2 context")
    _assert("## 3. Layer 1A (Design FOR)" in md and "eyes_free_use" in md, "missing Section 3 1A-U")
    _assert("## 4. High-Rated Unselected Runner-Ups" in md and "SPK-009" in md, "missing Section 4 runner-ups")
    _assert("SPK-LOW" not in md, "rating<4 runner-up leaked into Section 4!")
    _assert("SPK-ELECTED" not in md and "SPK-CONFIRMED" not in md, "elected/confirmed spark leaked into Section 4!")

    # 3. Confirmed WITHOUT human modification says Unmodified Spark
    md_unmod = render_concept_brief_markdown(sp, intent_state="confirmed", confirmed_direction="")
    _assert("Unmodified Spark" in md_unmod and "NEEDS RE-VERIFICATION" not in md_unmod, "unmodified brief flagged wrongly")

    # 4. Multi-run SQLite pool discovery + build_spark_deck_payload roundtrip
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        db = FuzzyDB(root / "fuzzy.sqlite")
        try:
            for rid, text in (
                ("run-1", "Resume rewind 15 30 60 120 seconds stored in SQLite."),
                ("run-2", "Resume rewind 15 30 60 120 seconds stored in SQLite with toast."),
            ):
                db.ingest_run_bundle({
                    "run_id": rid,
                    "task_id": "Task A",
                    "domain": "software",
                    "prompt": "Design audio features",
                    "prompt_sha256": "deadbeef12345678",
                    "candidates": [
                        {"candidate_id": "F-001", "arm": "fuzzy", "stratum": "mid", "raw_text": text, "score": 0.9},
                    ],
                })
            db.import_ui_ratings({"run_id": "run-2", "ratings": {"F-001": 5}, "notes": {"F-001": "Loved this"}}, rater="reviewer")
            db.set_election("run-2", "F-001", True, implementation_status="in_development")
        finally:
            db.close()

        pools = list_compatible_pools(root)
        _assert(len(pools) == 1 and pools[0]["total_candidates"] == 2 and pools[0]["elected_count"] == 1, f"bad pools: {pools}")

        single_payload = build_spark_deck_payload(root, ["run-1"], tau=0.70)
        _assert(single_payload["mode"] == "single_protocol", f"bad single mode: {single_payload['mode']}")
        payload = build_spark_deck_payload(root, ["run-1", "run-2"], tau=0.70)
        _assert(payload["mode"] == "exploratory_pooled", f"bad mode: {payload['mode']}")
        _assert(len(payload["sparks"]) >= 1, "expected sparks")
        # JSON roundtrip must succeed cleanly
        encoded = json.dumps(payload)
        _assert("Loved this" in encoded, "rating note lost in deck payload")

        # 5. Non-empty bundle.json missing matching run_id must raise FileNotFoundError when absent from SQLite
        bogus_dir = root / "runs" / "run-missing"
        bogus_dir.mkdir(parents=True, exist_ok=True)
        (bogus_dir / "bundle.json").write_text('{"unrelated": true}', encoding="utf-8")
        try:
            load_run_items_for_sparks(root, "run-missing")
            raise AssertionError("expected FileNotFoundError for bundle missing matching run_id")
        except FileNotFoundError:
            pass

    print("PROBE spark_brief.py: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

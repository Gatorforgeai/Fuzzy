"""Deterministic acceptance probe for fuzzy/database.py (FUZZY-F12-DATABASE)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.database import FuzzyDB  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        db_path = tmp_path / "fuzzy.sqlite"
        handoff_dir = tmp_path / "handoffs" / "run-001_F-014"

        bundle = {
            "run_id": "run-001",
            "task_id": "audiovault-features",
            "profile": "software",
            "created_at": "2026-12-25T08:00:00Z",
            "prompt": "Expand AudioVault offline audiobook features.",
            "hard_constraints": ["100% offline", "Protect listening state"],
            "config_snapshot": {
                "sampling": {
                    "policy": "ladder",
                    "default_n_per_model": 12,
                    "ladder": {
                        "low": {"temperature": 0.2, "fraction": 0.20},
                        "mid": {"temperature": 0.7, "fraction": 0.45},
                        "high": {"temperature": 0.95, "fraction": 0.20},
                        "tail": {"temperature": 1.1, "fraction": 0.15},
                    },
                },
                "models": ["qwen2.5:14b", "nemotron:12b"],
            },
            "candidates": [
                {
                    "candidate_id": "F-006",
                    "arm": "fuzzy",
                    "model_id": "qwen2.5:14b",
                    "model_family": "qwen",
                    "stratum": "low",
                    "temperature": 0.2,
                    "min_p": None,
                    "seed": 101,
                    "raw_text": "Offline Sleep Timer with 30s fade-out.",
                    "prompt_tokens": 100,
                    "completion_tokens": 200,
                    "latency_ms": 1200,
                },
                {
                    "candidate_id": "F-014",
                    "arm": "fuzzy",
                    "model_id": "nemotron:12b",
                    "model_family": "nvidia-nemotron",
                    "stratum": "tail",
                    "temperature": 1.1,
                    "min_p": None,
                    "seed": 202,
                    "raw_text": "Tactile Series Ledger with Stone-Stack gesture.",
                    "prompt_tokens": 100,
                    "completion_tokens": 250,
                    "latency_ms": 1500,
                },
                {
                    "candidate_id": "F-019",
                    "arm": "fuzzy",
                    "model_id": "qwen2.5:14b",
                    "model_family": "qwen",
                    "stratum": "high",
                    "temperature": 0.95,
                    "min_p": 0.05,
                    "seed": 303,
                    "raw_text": "Smart chapter auto-rewind based on pause duration.",
                    "prompt_tokens": 100,
                    "completion_tokens": 210,
                    "latency_ms": 1300,
                },
                {
                    "candidate_id": "F-020",
                    "arm": "fuzzy",
                    "model_id": "qwen2.5:14b",
                    "model_family": "qwen",
                    "stratum": "mid",
                    "temperature": 0.7,
                    "min_p": None,
                    "seed": 404,
                    "raw_text": "Low-rated filler idea that should be excluded.",
                    "prompt_tokens": 100,
                    "completion_tokens": 180,
                    "latency_ms": 1100,
                },
            ],
            "axes": [
                {
                    "candidate_id": "F-014",
                    "decision_vector": {"state_model": "multi_state_ledger"},
                    "quotes": {"state_model": "Tactile Series Ledger"},
                }
            ],
            "verifications": [
                {"candidate_id": "F-014", "tier": "deterministic", "passed": True, "score": 1.0, "details": {}}
            ],
            "drift_map": {
                "state_model": {
                    "h_pooled": 0.9,
                    "h_within": 0.2,
                    "jsd_between": 0.7,
                    "p_perm": 0.01,
                    "missing_rate": 0.0,
                    "classification": "model_prior_split",
                }
            },
        }

        with FuzzyDB(db_path) as db:
            rid = db.ingest_run_bundle(bundle)
            assert rid == "run-001"
            # Idempotent re-ingest
            assert db.ingest_run_bundle(bundle) == "run-001"

            # Set election
            elec = db.set_election(
                "run-001",
                "F-014",
                True,
                target_project="AudioVault",
                target_lane="Lane1_Forge",
                rationale="High-value T=1.1 tail spark",
            )
            assert elec["elected"] is True and elec["target_project"] == "AudioVault"

            # Import UI elections JSON
            cnt = db.import_ui_elections({
                "run_id": "run-001",
                "elections": [
                    {"candidate_id": "F-006", "elected": True, "target_project": "AudioVault", "target_lane": "Lane1_Forge", "rationale": "Solid Body"}
                ],
            })
            assert cnt == 1

            elected_rows = db.list_elections(elected_only=True, target_project="AudioVault")
            assert len(elected_rows) == 2

            # Export handoff packet
            pkt = db.export_handoff_packet("run-001", "F-014", output_dir=handoff_dir)
            assert pkt["schema_version"] == "1.0"
            assert pkt["verbatim_candidate_text"] == "Tactile Series Ledger with Stone-Stack gesture."
            assert (handoff_dir / "handoff_packet.json").is_file()
            assert (handoff_dir / "handoff_brief.md").is_file()
            loaded = json.loads((handoff_dir / "handoff_packet.json").read_text(encoding="utf-8"))
            assert loaded["provenance"]["candidate_id"] == "F-014"

            # Benchmark summary
            summ = db.get_benchmark_summary(domain="software")
            assert summ["total_runs"] == 1
            assert summ["total_candidates"] == 4
            assert summ["elected_count"] == 2
            assert summ["elected_by_stratum"].get("tail") == 1

            # Import UI ratings (F-019 rated 5 unselected -> MUST appear on brief; F-020 rated 3 -> MUST NOT appear)
            rcnt = db.import_ui_ratings({
                "run_id": "run-001",
                "ratings": {"F-019": 5, "F-020": 3, "F-014": 5},
                "notes": {"F-019": "Nice secondary polish for later sprint"},
            })
            assert rcnt == 3, f"expected 3 imported ratings, got {rcnt}"

            # v2.2 Idea -> Development (.md brief) -> Implementation + Direct-Bypass Feedback Loop
            dev_md_path = tmp_path / "dev_briefs" / "run-001_F-014_dev.md"
            md_text, written_p = db.export_development_brief(
                "run-001", "F-014", output_path=dev_md_path, target_project="AudioVault", rationale="Discuss stone-stack gesture"
            )
            assert written_p == dev_md_path and dev_md_path.is_file()
            assert "Tactile Series Ledger with Stone-Stack gesture." in md_text
            assert "## 4. Discussion & Refinement Notes" in md_text
            assert "High-Rated Unselected Candidates (Rating >= 4)" in md_text
            assert "F-019" in md_text and "Smart chapter auto-rewind based on pause duration." in md_text
            assert "Nice secondary polish for later sprint" in md_text
            assert "F-020" not in md_text, "Rating < 4 candidate must NOT appear in High-Rated Unselected section"
            # Promote F-014 from development -> implementation (developed_before_impl=True, bypassed=False)
            e_dev = db.set_election("run-001", "F-014", True, target_project="AudioVault", target_lane="Lane1_Forge", implementation_status="in_forge")
            assert e_dev["developed_before_impl"] is True and e_dev["bypassed_development"] is False
            # Promote F-006 DIRECTLY to implementation WITHOUT development (bypassed_development=True!)
            e_byp = db.set_election("run-001", "F-006", True, target_project="AudioVault", target_lane="Lane1_Forge", implementation_status="in_forge")
            assert e_byp["developed_before_impl"] is False and e_byp["bypassed_development"] is True

            byp_list = db.list_elections(bypassed_only=True)
            assert len(byp_list) == 1 and byp_list[0]["candidate_id"] == "F-006"

            fb = db.get_development_feedback_summary(domain="software")
            assert fb["implemented_via_development_count"] == 1
            assert fb["implemented_bypassing_development_count"] == 1
            assert len(fb["bypassed_items"]) == 1 and fb["bypassed_items"][0]["candidate_id"] == "F-006"

    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

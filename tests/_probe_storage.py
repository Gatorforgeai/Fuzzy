"""Deterministic acceptance probe for fuzzy/storage.py (FUZZY-F02-STORAGE)."""
from __future__ import annotations

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.storage import RunStore  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with RunStore(tmp, "smoke-001") as store:
            store.save_run_meta(
                task_id="t1",
                profile="mechanical",
                prompt="test prompt for reproducibility",
                config_snapshot={"n": 12},
                hard_constraints=["width <= 6.7 in"],
            )
            cid = store.append_candidate(
                candidate_id="M1-L-001",
                arm="fuzzy",
                model_id="gemma3:12b",
                model_family="gemma",
                stratum="low",
                temperature=0.2,
                min_p=None,
                seed=1,
                raw_text="hello candidate",
                prompt_tokens=10,
                completion_tokens=5,
                latency_ms=100,
            )
            rows = store.list_candidates(arm="fuzzy")
            assert len(rows) == 1 and rows[0]["candidate_id"] == cid

            # Immutability check: duplicate candidate_id must raise ValueError
            try:
                store.append_candidate(
                    candidate_id="M1-L-001",
                    arm="fuzzy",
                    model_id="gemma3:12b",
                    model_family="gemma",
                    stratum="low",
                    temperature=0.2,
                    min_p=None,
                    seed=2,
                    raw_text="duplicate",
                )
                raise AssertionError("duplicate candidate_id should raise ValueError")
            except ValueError:
                pass

            run_dir = pathlib.Path(tmp) / "runs" / "smoke-001"
            assert (run_dir / "candidates.jsonl").exists()
            assert (run_dir / "prompt.md").exists()
            assert (run_dir / "config_snapshot.json").exists()
            bundle = store.export_run_bundle()
            assert len(bundle["candidates"]) == 1

        # Path traversal guard
        try:
            RunStore(tmp, "../escape")
            raise AssertionError("unsafe run_id should raise ValueError")
        except ValueError:
            pass

    print("VERDICT: PASS 1")


if __name__ == "__main__":
    main()

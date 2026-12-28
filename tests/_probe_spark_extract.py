"""Deterministic acceptance probe for fuzzy/spark_extract.py (Wave 1B-Extract)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.spark_core import SparkCluster
from fuzzy.spark_extract import (
    build_atomic_extraction_messages,
    check_multi_run_compatibility,
    extract_proposals_heuristic,
    parse_atomic_extraction,
    select_blind_h_tail_member,
)


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> int:
    # 1. Single-proposal heuristic + 1A-U / 1A-C + sizing
    raw = (
        "## Quick Resume Rewind\n\n"
        "Add a configurable resume rewind toggle offering 15s, 30s, 60s, and 120s presets.\n"
        "Persist state in local SQLite settings.\n\n"
        "### Risks & Constraints\n"
        "- Must never corrupt playback position across sudden OS kills.\n"
        "- SQLite write contention can lock the UI thread if not offloaded.\n"
    )
    item = {
        "run_id": "r1",
        "candidate_id": "F-025",
        "parent_ids": [("r1", "F-025"), ("r1", "F-099")],
        "raw_text": raw,
        "axes": {"storage": "sqlite", "ui_density": "compact"},
        "schema_gaps": ["rewind_granularity"],
        "verified": True,
        "verifier_tier": "V1",
        "score": 0.9,
    }
    props, params = extract_proposals_heuristic(item, hard_axes=["storage"], soft_axes=["ui_density"], max_k=5)
    _assert(len(props) == 1, f"expected 1 proposal, got {len(props)}")
    _assert(props[0].hard_values == {"storage": "sqlite"}, f"hard_values={props[0].hard_values}")
    _assert(props[0].soft_values == {"ui_density": "compact"}, f"soft_values={props[0].soft_values}")
    _assert(len(props[0].parent_ids) == 2, "parent_ids not preserved")
    _assert(bool(props[0].sizing), f"expected sizing extracted, got {props[0].sizing}")
    _assert(len(params) >= 2, f"expected >=2 1A params, got {params}")
    _assert(any(p["kind"] == "1A-C" for p in params), f"expected 1A-C for sqlite risk: {params}")
    _assert(any(p["kind"] == "1A-U" for p in params), f"expected 1A-U for general constraint: {params}")

    # 2. Multi-proposal split capped at max_k + preamble preserved
    multi_text = (
        "Shared context: all options work completely offline.\n\n"
        "### Feature 1: Rewind Presets\nProvide 15s and 30s rewind buttons.\n\n"
        "### Feature 2: Chapter Bookmark\nTap once to bookmark the current chapter.\n\n"
        "### Feature 3: Sleep Timer Fade\nFade volume over 10s before pausing.\n"
    )
    props_m, _ = extract_proposals_heuristic({"run_id": "r1", "candidate_id": "F-002", "raw_text": multi_text}, max_k=2)
    _assert(len(props_m) == 2, f"expected max_k=2 cap, got {len(props_m)}")
    _assert("Shared context" in props_m[0].raw_span, f"preamble dropped from first span: {props_m[0].raw_span!r}")

    # 3. Blind D9a messages strip Chairman header
    msgs = build_atomic_extraction_messages(
        "Build rewind UX",
        "Chairman Synthesis: Add 30s rewind button.",
        ["storage"],
        ["ui_density"],
        max_k=3,
    )
    _assert(len(msgs) == 2 and "chairman synthesis" not in msgs[1]["content"].lower(), f"leaked header: {msgs}")

    # 4. parse_atomic_extraction valid JSON + fallback on garbage
    valid_json = "Here is the result:\n" + json.dumps({
        "design_for_parameters": [
            {"kind": "1A-U", "name": "Offline durability", "description": "Survive process kill", "attached_1b_attr": "", "quote": "offline"}
        ],
        "proposals": [
            {"mechanism": "Configurable rewind toggle", "raw_span": "15s/30s rewind", "hard_values": {"storage": "sqlite"}, "soft_values": {}, "schema_gaps": [], "depends_on": [], "applicability": "universal", "sizing": {"rewind_s": 30}}
        ],
    })
    parsed_p, parsed_1a = parse_atomic_extraction(valid_json, item, ["storage"], ["ui_density"], max_k=5)
    _assert(len(parsed_p) == 1 and parsed_p[0].mechanism == "Configurable rewind toggle", f"bad parse: {parsed_p}")
    _assert(len(parsed_1a) == 1 and parsed_1a[0]["kind"] == "1A-U", f"bad 1a: {parsed_1a}")

    fb_p, _ = parse_atomic_extraction("NOT VALID JSON {{{", item, ["storage"], ["ui_density"], max_k=5)
    _assert(len(fb_p) == 1 and fb_p[0].candidate_id == "F-025", "fallback failed")

    # 5. Multi-run compatibility
    _assert(check_multi_run_compatibility([{"run_id": "r1", "prompt_sha256": "aaa", "hard_constraints": ["C1"]}]) == [], "single run ok")
    _assert(check_multi_run_compatibility([
        {"run_id": "r1", "prompt_sha256": "aaa", "hard_constraints": ["C1"]},
        {"run_id": "r2", "prompt_sha256": "aaa", "hard_constraints": ["C1"]},
    ]) == [], "identical runs ok")
    try:
        check_multi_run_compatibility([
            {"run_id": "r1", "prompt_sha256": "aaa", "hard_constraints": ["C1"]},
            {"run_id": "r2", "prompt_sha256": "bbb", "hard_constraints": ["C1"]},
        ], allow_mismatch=False)
        raise AssertionError("expected ValueError on sha mismatch")
    except ValueError:
        pass
    warns = check_multi_run_compatibility([
        {"run_id": "r1", "prompt_sha256": "aaa", "hard_constraints": ["C1"]},
        {"run_id": "r2", "prompt_sha256": "bbb", "hard_constraints": ["C2"]},
    ], allow_mismatch=True)
    _assert(len(warns) >= 2, f"expected >=2 warnings, got {warns}")

    # 6. select_blind_h_tail_member verified preference + determinism + empty guard
    sp = SparkCluster(
        spark_id="SP-001", n_fuzzy=2, support_class="rare_fuzzy", residual_state="S3",
        council_flags={}, representative_parent=("r1", "F-001"), lead_text="lead",
        members=[
            {"parent_id": "r1::F-001", "verified": False},
            {"parent_id": "r1::F-002", "verified": True},
            {"parent_id": "r1::F-003", "verified": True},
        ],
    )
    m1 = select_blind_h_tail_member(sp, seed=99)
    m2 = select_blind_h_tail_member(sp, seed=99)
    _assert(m1 == m2 and m1["verified"] is True, f"bad h_tail member: {m1}")

    sp_empty = SparkCluster(
        spark_id="SP-EMPTY", n_fuzzy=0, support_class="council_only", residual_state="S4",
        council_flags={}, representative_parent=("r1", "FC-1"), lead_text="lead", members=[],
    )
    try:
        select_blind_h_tail_member(sp_empty)
        raise AssertionError("empty members must raise ValueError")
    except ValueError:
        pass

    print("PROBE spark_extract.py: ALL 6 CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

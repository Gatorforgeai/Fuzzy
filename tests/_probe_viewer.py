"""Deterministic acceptance probe for fuzzy/viewer.py (FUZZY-V21-VIEWER)."""
from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.viewer import render_viewer_html, write_viewer  # noqa: E402


def main() -> None:
    bundle = {
        "run_id": "demo-001",
        "run": {"run_id": "demo-001", "task_id": "focuser", "profile": "mechanical", "prompt": "Design a focuser bracket"},
        "candidates": [
            {"candidate_id": "F-001", "arm": "fuzzy", "model_id": "qwen2.5:14b", "stratum": "low", "temperature": 0.2, "raw_text": "Sentence one uses a ribbed plate. Sentence two sets 25mm thickness. Sentence three checks creep. Sentence four is extra detail."},
            {"candidate_id": "F-002", "arm": "fuzzy", "model_id": "gemma3:12b", "stratum": "tail", "temperature": 1.1, "raw_text": "Triangulated truss load path. </script><script>alert(1)</script> Transfers moment directly into ring."},
        ],
        "base_T0": {"arm": "base_t0", "model_id": "qwen2.5:14b", "temperature": 0.0, "text": "Base T=0 ribbed plate solution.\n\nSecond paragraph of readable base text.", "completion_tokens": 120},
        "creative": {"arm": "creative_1shot", "model_id": "qwen2.5:14b", "temperature": 1.0, "text": "MAIN ANSWER:\nRibbed plate.\n\nALTERNATIVE 1:\nTruss cradle.", "completion_tokens": 220},
        "council": {"arm": "council_3x1", "model_id": "qwen2.5:14b", "text": "Council readable chairman synthesis.", "drafts": [{"draft_id": 1, "model_id": "qwen2.5:14b", "text": "Draft 1 body"}], "rankings": '[{"rank": 1, "draft_label": 1, "reason": "Most thorough"}]'},
        "agreement_views": {
            "agreement_map": [{"axis": "thickness", "modal_value": "<= 1 inch", "agreeing_models": 3, "model_count": 3}],
            "open_decisions": [],
            "agreement_joint_feasibility": {
                "joint_feasible": False,
                "joint_verified_count": 0,
                "joint_exemplar_ids": [],
                "warning": "Condorcet infeasibility test warning",
            },
        },
        "synthesis": {
            "body": {"candidate_id": "F-001", "role": "body", "model_id": "qwen2.5:14b", "stratum": "low", "verifier_tier": "V1", "consensus_count": 3, "model_count": 3, "prevalence": 0.65, "prevalence_ci_low": 0.45, "prevalence_ci_high": 0.81},
            "tail": [{"candidate_id": "F-002", "role": "tail_spark", "model_id": "gemma3:12b", "stratum": "tail", "verifier_tier": "V0", "consensus_count": 0, "model_count": 3, "prevalence": 0.08, "prevalence_ci_low": 0.02, "prevalence_ci_high": 0.22}],
            "unmapped_discoveries": [
                {"candidate_id": "F-099", "role": "unmapped_discovery", "model_id": "gemma3:12b", "stratum": "tail", "verifier_tier": "V1", "consensus_count": 0, "model_count": 3, "prevalence": 0.04, "prevalence_ci_low": 0.01, "prevalence_ci_high": 0.14, "hard_values": {"schema_gaps": "independent ring load path"}},
            ],
            "unverified_tail": [],
            "agreement_joint_feasible": False,
            "agreement_exemplar_ids": [],
            "agreement_joint_warning": "Condorcet infeasibility test warning",
            "consensus_core": ["thickness: <= 1 inch (3/3 models)"],
            "unresolved_levers": ["allowable_tilt: high within entropy"],
            "model_prior_splits": ["load_path: plate vs truss"],
            "reporting_asymmetries": [],
            "sensitivity_tie": False,
        },
        "drift_map": {
            "thickness": {"axis": "thickness", "diagnosis": "convention", "modal_value": "<= 1 inch", "agreeing_models": 3, "model_count": 3},
            "load_path": {"axis": "load_path", "diagnosis": "model_prior", "jsd_norm": 0.85, "q_value": 0.01},
        },
        "cad_previews": {"F-001": {"stl_path": "F-001.stl", "glb_path": "F-001.glb"}},
    }
    html_text = render_viewer_html(bundle, cards_per_page=6)
    assert len(html_text) > 2500
    assert "</script><script>alert(1)" not in html_text, "unescaped script breakout!"
    assert "innerHTML" not in html_text, "viewer must never use innerHTML"
    assert "http://cdn" not in html_text.lower() and "https://cdn" not in html_text.lower(), "viewer must be 100% offline/self-contained"
    assert "Agreement" in html_text, "Agreement Map must be present"
    assert "Council" in html_text, "Council tab must be present"
    assert "Take to Development" in html_text, "Take to Development lifecycle stage must be present"
    assert "Ready for Implementation" not in html_text, "Redundant Ready for Implementation stage should be omitted from viewer"
    assert "Show Prompt & Hard Constraints" in html_text, "Run Context Header prompt toggle must be present"
    assert "Suggestion Rating (1-5):" in html_text, "Suggestion Rating label must be present"
    assert "Review Notes:" in html_text, "Per-card Review Notes textarea must be present"
    assert "High-Rated Unselected Candidates (Rating >= 4)" in html_text, "High-rated unselected section must be in MD brief builder"
    assert "Generate Dev Briefs (.md)" in html_text, "Top-bar Generate Dev Briefs (.md) button must be present"
    assert "Transcribe to .md Brief" not in html_text, "Redundant per-card Transcribe to .md Brief button should be removed"
    assert "Select for Development (.md)" in html_text, "Tab 3 Select for Development toggle must be present"
    assert "OFFLINE STATIC FILE" in html_text, "Offline static preview warning banner must be present"
    assert "live_api" in html_text and "saved_state" in html_text, "Live SQLite server sync hooks missing"
    assert "if (!liveApi)" in html_text, "JSON export buttons must be hidden in live SQLite mode (!liveApi guard missing)"
    assert "if (filename)" in html_text, "Modal Download button must be omitted when filename is null (server-saved briefs)"
    assert "Promise.all" in html_text and ".count" in html_text, "Live brief generation must await pending saves and use server count"
    assert "Number.isInteger" in html_text or "Math.floor" in html_text, "Hydrated ratings must enforce integer 1-5"
    assert "Bypassing Development" in html_text, "Direct-impl bypass warning must be present"
    assert "Blind Mode: OFF" in html_text and "BLIND MODE ACTIVE" in html_text, "Blind Mode feedback missing"
    assert "document.body.appendChild" in html_text, "Export download must attach anchor to document.body"
    assert "extractProse" in html_text, "Readable baseline prose extraction missing"
    assert "650" in html_text or "647" in html_text, "Doubled excerpt limit (~650 chars) missing"
    # Paper v2.1 D11 UI controls
    assert "Joint-Infeasibility Warning (Condorcet)" in html_text, "Condorcet warning UI missing"
    assert "Jointly Feasible Exemplar" in html_text, "Jointly feasible exemplar badge UI missing"
    assert "Open Discovery Track" in html_text, "Open Discovery Track UI section missing"
    assert "F-099" in html_text and "Schema Gaps" in html_text
    # v2.2.3 Zero-Scroll-Jump & Modal Close restoration assertions
    assert "expandedCards" in html_text, "expandedCards state map missing"
    assert "window.scrollTo" in html_text, "scroll position restoration missing"
    assert "scrollIntoView" in html_text, "card scrollIntoView on Collapse missing"
    assert "preventScroll" in html_text, "focus preventScroll restoration missing"
    assert "Escape" in html_text, "Escape key modal close handler missing"

    # Verify inline JS parses cleanly if node is available
    scripts = re.findall(r"<script(?:\s+[^>]*)?>(.*?)</script>", html_text, re.DOTALL | re.IGNORECASE)
    js_blocks = [s for s in scripts if s.strip() and not s.lstrip().startswith("{")]
    assert len(js_blocks) >= 1, "expected inline JS script block"
    node_exe = shutil.which("node")
    if node_exe:
        for js in js_blocks:
            res = subprocess.run(
                [node_exe, "-e", "const fs=require('fs'); new Function(fs.readFileSync(0,'utf8'));"],
                input=js,
                capture_output=True,
                text=True,
            )
            assert res.returncode == 0, f"Inline JS syntax error: {res.stderr}"

    with tempfile.TemporaryDirectory() as tmp:
        out = write_viewer(bundle, pathlib.Path(tmp) / "viewer.html", cards_per_page=6)
        assert out.exists() and out.stat().st_size > 2500

    print("VERDICT: PASS", len(html_text))


if __name__ == "__main__":
    main()

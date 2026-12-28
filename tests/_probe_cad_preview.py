"""Deterministic acceptance probe for fuzzy/cad_preview.py (FUZZY-F04-CAD-PREVIEW)."""
from __future__ import annotations

import importlib.util
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.cad_preview import (  # noqa: E402
    _scrubbed_subprocess_env,
    extract_cad_block,
    render_cad_candidate,
)


def main() -> None:
    sample_md = "Here is the design:\n```python\nfrom build123d import Box\nresult = Box(40, 20, 10)\n```\n"
    code = extract_cad_block(sample_md)
    assert code is not None and "Box(40, 20, 10)" in code

    scrubbed = _scrubbed_subprocess_env({
        "PATH": "/usr/bin",
        "OPENROUTER_API_KEY": "sk-secret",
        "FUZZY_FRONTIER_API_KEY": "sk-frontier",
        "GITHUB_TOKEN": "gho_123",
        "MY_SECRET": "nope",
        "HOME": "/home/user",
    })
    assert scrubbed == {"PATH": "/usr/bin", "HOME": "/home/user"}, f"unexpected env {scrubbed}"

    if importlib.util.find_spec("build123d") is None:
        print("VERDICT: PASS (SKIP build123d render: optional .[cad] extra not installed)")
        return

    with tempfile.TemporaryDirectory() as tmp:
        res = render_cad_candidate(
            candidate_id="M1-M-001",
            cad_code=code,
            out_dir=tmp,
            material_density_g_cm3=1.27,
            max_bbox_mm=(50.0, 30.0, 20.0),
            f3d_executable="f3d",
            timeout_sec=45,
        )
        assert res.passed, f"expected passed=True, error={res.error}"
        assert res.stl_path and pathlib.Path(res.stl_path).stat().st_size > 0
        assert res.glb_path and pathlib.Path(res.glb_path).stat().st_size > 0
        assert res.bbox_mm is not None
        dims = sorted(res.bbox_mm)
        assert abs(dims[0] - 10.0) < 0.5 and abs(dims[1] - 20.0) < 0.5 and abs(dims[2] - 40.0) < 0.5, f"bad bbox {dims}"
        assert res.envelope_ok is True

        bad = render_cad_candidate(
            candidate_id="M1-BAD-001",
            cad_code="this is not valid python !!!",
            out_dir=tmp,
            timeout_sec=15,
        )
        assert bad.passed is False and bad.error

    print("VERDICT: PASS", res.bbox_mm)


if __name__ == "__main__":
    main()

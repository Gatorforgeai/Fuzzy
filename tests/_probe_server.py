"""Deterministic acceptance probe for fuzzy/server.py (FUZZY-V23-SERVER)."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy import server
from fuzzy.database import FuzzyDB


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http_json(url: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if payload is not None else "GET")
    try:
        with _OPENER.open(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(body)
        except Exception:
            return exc.code, {"raw": body}


def _http_text(url: str) -> tuple[int, str, dict]:
    with _OPENER.open(url, timeout=10) as resp:
        return resp.status, resp.read().decode("utf-8"), dict(resp.headers)


def main() -> int:
    # 1. Non-loopback host rejected
    try:
        server.create_server(".", host="0.0.0.0", port=0)
        raise AssertionError("Expected ValueError for non-loopback host 0.0.0.0")
    except ValueError:
        pass

    with tempfile.TemporaryDirectory() as tmp:
        data_root = Path(tmp) / "fuzzy_data"
        run_id = "run-20261226T120000-abc123"
        run_dir = data_root / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        bundle = {
            "run_id": run_id,
            "task_id": "Live Persistence Test",
            "profile": "software",
            "prompt": "Design a reliable sync layer.",
            "hard_constraints": ["Must survive browser refresh"],
            "candidates": [
                {"candidate_id": "C-001", "arm": "fuzzy", "model_id": "model-a", "stratum": "mid", "temperature": 0.7, "raw_text": "Primary chosen idea using SQLite WAL persistence."},
                {"candidate_id": "C-002", "arm": "fuzzy", "model_id": "model-b", "stratum": "tail", "temperature": 1.1, "raw_text": "High-rated runner-up idea using append-only event log."},
                {"candidate_id": "C-003", "arm": "fuzzy", "model_id": "model-c", "stratum": "low", "temperature": 0.2, "raw_text": "Low-rated baseline idea."},
            ],
            "synthesis": {"body": {"candidate_id": "C-001"}, "tail": [{"candidate_id": "C-002"}]},
        }
        (run_dir / "bundle.json").write_text(json.dumps(bundle, indent=2), encoding="utf-8")

        httpd = server.create_server(data_root, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        base = f"http://127.0.0.1:{port}"
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            # 2. Health and index page
            st, hdata = _http_json(f"{base}/health")
            assert st == 200 and hdata.get("ok") is True and hdata.get("runs") == 1, f"Bad health: {st} {hdata}"
            st_idx, idx_html, _ = _http_text(f"{base}/")
            assert st_idx == 200 and "Live Persistence Test" in idx_html and f"/run/{run_id}" in idx_html

            # 3. Path traversal blocked
            st_bad, _ = _http_json(f"{base}/api/run/..evil/state")
            assert st_bad in (400, 404), f"Expected 400/404 for bad run_id, got {st_bad}"

            # 4. Save rating + note + workflow to SQLite via POST
            st1, r1 = _http_json(
                f"{base}/api/run/{run_id}/state",
                {"candidate_id": "C-001", "rating": 5, "notes": "Top pick for dev brief.", "implementation_status": "in_development", "target_lane": "Development_Brief"},
            )
            assert st1 == 200 and r1.get("ok") is True and r1.get("rated_count") == 1 and r1.get("dev_count") == 1, f"Unexpected r1: {st1} {r1}"

            # 5. Save high-rated unselected runner-up (rating 4, status none)
            st2, r2 = _http_json(
                f"{base}/api/run/{run_id}/state",
                {"candidate_id": "C-002", "rating": 4, "notes": "Great event-log idea to preserve as runner-up.", "implementation_status": "none"},
            )
            assert st2 == 200 and r2.get("ok") is True and r2.get("rated_count") == 2 and r2.get("dev_count") == 1, f"Unexpected r2: {st2} {r2}"

            # 6. Verify state survives GET /api/run/<id>/state AND GET /run/<id> HTML payload hydration AND review_state.json mirror
            st_get, state = _http_json(f"{base}/api/run/{run_id}/state")
            assert st_get == 200
            assert state["ratings"]["C-001"] == 5 and state["ratings"]["C-002"] == 4
            assert "Top pick for dev brief." in state["notes"]["C-001"]
            assert state["elections"]["C-001"]["implementation_status"] == "in_development"
            assert state["elections"]["C-002"]["implementation_status"] == "none"

            mirror_path = run_dir / "review_state.json"
            assert mirror_path.is_file(), "review_state.json backup missing"
            mirror = json.loads(mirror_path.read_text(encoding="utf-8"))
            assert mirror["ratings"]["C-001"] == 5 and mirror["ratings"]["C-002"] == 4

            st_run, run_html, hdrs = _http_text(f"{base}/run/{run_id}")
            assert st_run == 200
            assert "no-store" in str(hdrs.get("Cache-Control", "")).lower(), f"Expected no-store header, got {hdrs}"
            assert f"/api/run/{run_id}" in run_html, "live_api missing from rendered viewer"
            assert "Top pick for dev brief." in run_html, "saved notes not hydrated into viewer HTML"

            # 7. Generate Dev Briefs on disk directly from SQLite and verify runner-up + reviewer notes included!
            st_gen, gen = _http_json(f"{base}/api/run/{run_id}/generate-briefs", {})
            assert st_gen == 200 and gen.get("ok") is True and gen.get("count") == 1, f"Unexpected gen: {st_gen} {gen}"
            finfo = gen["files"][0]
            bpath = Path(finfo["path"])
            assert bpath.is_file(), f"Generated brief file missing: {bpath}"
            btext = bpath.read_text(encoding="utf-8")
            assert "Primary chosen idea using SQLite WAL persistence." in btext
            assert "Top pick for dev brief." in btext
            assert "## 6. High-Rated Unselected Candidates (Rating >= 4)" in btext
            assert "C-002" in btext and "Great event-log idea to preserve as runner-up." in btext

            # 8. Clear rating removes it cleanly from SQLite
            st_clr, r_clr = _http_json(
                f"{base}/api/run/{run_id}/state",
                {"candidate_id": "C-002", "clear_rating": True},
            )
            assert st_clr == 200 and r_clr.get("rated_count") == 1
            st_get2, state2 = _http_json(f"{base}/api/run/{run_id}/state")
            assert "C-002" not in state2["ratings"] and "Great event-log" in state2["notes"].get("C-002", "")

            # 9. Verify fuzzy.sqlite directly
            with FuzzyDB(data_root / "fuzzy.sqlite") as db:
                elecs = db.list_elections(elected_only=True)
                assert len(elecs) == 1 and elecs[0]["candidate_id"] == "C-001" and elecs[0]["development_doc_path"]
        finally:
            httpd.shutdown()
            httpd.server_close()
            th.join(timeout=5)

    print("VERDICT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

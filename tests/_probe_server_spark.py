"""Deterministic acceptance probe for v0.3 Blind Spark Deck routes in fuzzy/server.py."""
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


def _http_text(url: str) -> tuple[int, str]:
    with _OPENER.open(url, timeout=10) as resp:
        return resp.status, resp.read().decode("utf-8")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        db = FuzzyDB(root / "fuzzy.sqlite")
        try:
            for rid, text in (
                ("run-pool-1", "Add 15 30 60 120s resume rewind toggle backed by SQLite."),
                ("run-pool-2", "Add 15 30 60 120s resume rewind toggle backed by SQLite with toast."),
            ):
                db.ingest_run_bundle({
                    "run_id": rid,
                    "task_id": "Audio App Pool",
                    "domain": "software",
                    "prompt": "Design offline audio UX features.",
                    "prompt_sha256": "abc1234567890000",
                    "candidates": [
                        {"candidate_id": "F-001", "arm": "fuzzy", "stratum": "mid", "raw_text": text, "score": 0.9},
                    ],
                })
            db.import_ui_ratings({"run_id": "run-pool-2", "ratings": {"F-001": 5}, "notes": {"F-001": "Old note"}}, rater="reviewer")
        finally:
            db.close()

        httpd = server.create_server(root, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        base = f"http://127.0.0.1:{port}"
        th = threading.Thread(target=httpd.serve_forever, daemon=True)
        th.start()
        try:
            # 1. Dashboard shows pool link
            st, idx = _http_text(f"{base}/")
            assert st == 200 and "/pool/abc123456789" in idx, "pool link missing on dashboard"

            # 2. Pool Spark Deck page renders with Blind Mode & saved notes
            st_p, pool_html = _http_text(f"{base}/pool/abc123456789")
            assert st_p == 200 and "id=\"spark-deck-data\"" in pool_html and "Old note" in pool_html

            # 3. Reject unconfirmed brief export (D15 safety gate)
            st_save_rej, _ = _http_json(
                f"{base}/api/spark/abc123456789/state",
                {"spark_id": "SP-001", "rating": 2, "intent_state": "reject", "notes": "Reject — too complex"},
            )
            assert st_save_rej == 200
            st_br_rej, _ = _http_json(
                f"{base}/api/spark/abc123456789/generate-briefs",
                {"spark_ids": ["SP-001"]},
            )
            assert st_br_rej == 400, f"D15 violation: unconfirmed Spark exported ({st_br_rej})"

            # 4. Confirm with override -> generates .md Concept Brief stamped NEEDS RE-VERIFICATION
            st_conf, _ = _http_json(
                f"{base}/api/spark/abc123456789/state",
                {"spark_id": "SP-001", "rating": 5, "intent_state": "confirmed", "notes": "Use 15/30/60/120s hardware rewind."},
            )
            assert st_conf == 200
            st_get, saved = _http_json(f"{base}/api/spark/abc123456789/state")
            assert st_get == 200 and saved["sparks"]["SP-001"]["intent_state"] == "confirmed"

            st_br, br = _http_json(
                f"{base}/api/spark/abc123456789/generate-briefs",
                {"spark_ids": ["SP-001"], "overrides": {"SP-001": "Use 15/30/60/120s hardware rewind."}},
            )
            assert st_br == 200 and br["count"] == 1
            md = br["files"][0]["markdown"]
            assert "NEEDS RE-VERIFICATION" in md and "15/30/60/120s hardware rewind" in md
            assert Path(br["files"][0]["path"]).is_file()
        finally:
            httpd.shutdown()
            httpd.server_close()

    print("PROBE server_spark: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

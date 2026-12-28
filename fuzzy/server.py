import datetime
import hashlib
import html
import http.server
import json
import math
import os
import re
import sqlite3
import tempfile
import threading
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, unquote, quote, parse_qs

try:
    from fuzzy.database import FuzzyDB, VALID_LANES
except ImportError:
    from database import FuzzyDB, VALID_LANES

try:
    from fuzzy.viewer import render_viewer_html
except ImportError:
    from viewer import render_viewer_html

try:
    from fuzzy.semantic_grouper import (
        DEFAULT_GROUPER_MODEL,
        apply_semantic_groups_to_deck,
        compute_items_fingerprint,
        group_items_with_llm,
        load_cached_grouping,
    )
    from fuzzy.spark_brief import (
        VALID_INTENT_STATES,
        build_spark_deck_payload,
        list_compatible_pools,
        load_run_items_for_sparks,
        render_concept_brief_markdown,
    )
    from fuzzy.viewer_spark import render_spark_deck_html
except ImportError:
    from semantic_grouper import (
        DEFAULT_GROUPER_MODEL,
        apply_semantic_groups_to_deck,
        compute_items_fingerprint,
        group_items_with_llm,
        load_cached_grouping,
    )
    from spark_brief import (
        VALID_INTENT_STATES,
        build_spark_deck_payload,
        list_compatible_pools,
        load_run_items_for_sparks,
        render_concept_brief_markdown,
    )
    from viewer_spark import render_spark_deck_html


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_RUN_ID_RE = re.compile(r"[A-Za-z0-9_-]+")
_MAX_BODY = 2_000_000
_UI_STAGES = {"none", "in_development", "in_forge"}
_DEV_STATUSES = {"in_development", "ready_for_impl"}
_EXEC_STATUSES = {"in_forge", "in_cad", "printed_tested", "shipped"}

_STATE_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _is_valid_run_id(run_id: str) -> bool:
    return isinstance(run_id, str) and _RUN_ID_RE.fullmatch(run_id) is not None


def _load_bundle(data_root: Path, run_id: str) -> dict:
    bundle_path = data_root / "runs" / run_id / "bundle.json"
    if not bundle_path.exists():
        raise FileNotFoundError("bundle.json not found for run %s" % run_id)
    with open(bundle_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _stage_from_db(elected: bool, impl: str | None) -> str:
    if not elected:
        return "none"
    if impl in _DEV_STATUSES:
        return "in_development"
    if impl in _EXEC_STATUSES:
        return "in_forge"
    return "none"


def _state_from_sqlite(data_root: Path, run_id: str) -> dict:
    state: dict[str, Any] = {
        "run_id": run_id,
        "ratings": {},
        "notes": {},
        "elections": {},
    }
    db_path = data_root / "fuzzy.sqlite"
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            for r in conn.execute(
                "SELECT candidate_id, rating, notes FROM ratings "
                "WHERE run_id=? ORDER BY created_at ASC, rowid ASC",
                (run_id,),
            ).fetchall():
                cid = r["candidate_id"]
                rating = r["rating"]
                if (
                    isinstance(rating, (int, float))
                    and not isinstance(rating, bool)
                    and 1 <= rating <= 5
                ):
                    state["ratings"][cid] = int(round(rating))
                note = r["notes"]
                if isinstance(note, str) and note.strip():
                    state["notes"][cid] = note
            for r in conn.execute(
                "SELECT candidate_id, elected, implementation_status, "
                "bypassed_development, target_lane FROM elections WHERE run_id=?",
                (run_id,),
            ).fetchall():
                cid = r["candidate_id"]
                elected = bool(r["elected"])
                stage = _stage_from_db(elected, r["implementation_status"])
                lane = r["target_lane"] or "Development_Brief"
                state["elections"][cid] = {
                    "elected": elected,
                    "implementation_status": stage,
                    "bypassed_development": bool(r["bypassed_development"]),
                    "target_lane": lane,
                    "lane": lane,
                }
        finally:
            conn.close()
    return state


def _merge_backup_into_state(data_root: Path, run_id: str, state: dict) -> dict:
    json_path = data_root / "runs" / run_id / "review_state.json"
    if not json_path.exists():
        return state
    try:
        saved = json.loads(json_path.read_text(encoding="utf-8"))
    except (TypeError, ValueError, OSError):
        return state
    if not isinstance(saved, dict):
        return state
    saved_ratings = saved.get("ratings")
    if isinstance(saved_ratings, dict):
        for cid, val in saved_ratings.items():
            if cid not in state["ratings"]:
                if (
                    isinstance(val, (int, float))
                    and not isinstance(val, bool)
                    and 1 <= val <= 5
                ):
                    state["ratings"][cid] = int(val)
    saved_notes = saved.get("notes")
    if isinstance(saved_notes, dict):
        for cid, val in saved_notes.items():
            if (
                cid not in state["notes"]
                and isinstance(val, str)
                and val.strip()
            ):
                state["notes"][cid] = val
    saved_elections = saved.get("elections")
    if isinstance(saved_elections, dict):
        for cid, val in saved_elections.items():
            if cid not in state["elections"] and isinstance(val, dict):
                stage = val.get("implementation_status", "none")
                if not isinstance(stage, str) or stage not in _UI_STAGES:
                    stage = "none"
                lane = val.get("target_lane") or val.get("lane") or "Development_Brief"
                if not isinstance(lane, str):
                    lane = "Development_Brief"
                state["elections"][cid] = {
                    "elected": bool(val.get("elected", False)),
                    "implementation_status": stage,
                    "bypassed_development": bool(val.get("bypassed_development", False)),
                    "target_lane": lane,
                    "lane": lane,
                }
    return state


def _sqlite_has_run(data_root: Path, run_id: str) -> bool:
    db_path = data_root / "fuzzy.sqlite"
    if not db_path.exists():
        return False
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(
            "SELECT 1 FROM runs WHERE run_id=?", (run_id,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def load_review_state(data_root: str | Path, run_id: str) -> dict:
    if not _is_valid_run_id(run_id):
        raise ValueError("invalid run_id: %r" % (run_id,))
    data_root = Path(data_root)
    with _STATE_LOCK:
        state = _state_from_sqlite(data_root, run_id)
        # Authoritative SQLite, No Stale-Mirror Resurrection:
        # only fall back to review_state.json when sqlite does not exist
        # or does not yet contain run_id.
        if not _sqlite_has_run(data_root, run_id):
            _merge_backup_into_state(data_root, run_id, state)
        return state


def _atomic_write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, sort_keys=True, ensure_ascii=True, indent=2).encode("utf-8")
    tmp = tempfile.NamedTemporaryFile(
        prefix=path.name + ".", suffix=".tmp", dir=str(path.parent), delete=False
    )
    tmp_name = tmp.name
    try:
        try:
            tmp.write(data)
            tmp.flush()
            try:
                os.fsync(tmp.fileno())
            except OSError:
                pass
        finally:
            tmp.close()
        os.replace(tmp_name, str(path))
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(
        prefix=path.name + ".", suffix=".tmp", dir=str(path.parent), delete=False
    )
    tmp_name = tmp.name
    try:
        try:
            tmp.write(data)
            tmp.flush()
            try:
                os.fsync(tmp.fileno())
            except OSError:
                pass
        finally:
            tmp.close()
        os.replace(tmp_name, str(path))
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def save_review_state_item(data_root: str | Path, run_id: str, payload: dict,
                           *, rater: str = "reviewer") -> dict:
    if not _is_valid_run_id(run_id):
        raise ValueError("invalid run_id: %r" % (run_id,))
    if not isinstance(payload, dict):
        raise ValueError("payload must be a dict")
    cid = payload.get("candidate_id")
    if not isinstance(cid, str) or not cid.strip() or cid != cid.strip():
        raise ValueError("candidate_id must be a non-empty string without surrounding whitespace")

    data_root = Path(data_root)
    bundle = _load_bundle(data_root, run_id)

    # Validate ALL input fields BEFORE executing any SQLite write.
    is_clear_rating = payload.get("clear_rating") is True or (
        "rating" in payload and payload["rating"] is None
    )
    if not is_clear_rating and "rating" in payload:
        val = payload["rating"]
        if isinstance(val, bool):
            raise ValueError("rating must be a number in 1..5")
        if not isinstance(val, (int, float)):
            raise ValueError("rating must be a number in 1..5")
        if val != val or val == float("inf") or val == float("-inf"):
            raise ValueError("rating must be a finite number in 1..5")
        if val < 1 or val > 5:
            raise ValueError("rating must be in 1..5")

    has_stage = "implementation_status" in payload
    if has_stage:
        stage_val = payload.get("implementation_status")
        if not isinstance(stage_val, str) or stage_val not in _UI_STAGES:
            raise ValueError("invalid implementation_status: %r" % (stage_val,))

    has_target_lane = "target_lane" in payload
    has_lane = "lane" in payload
    has_any_lane = has_target_lane or has_lane
    if has_target_lane and has_lane:
        tl = payload.get("target_lane")
        ln = payload.get("lane")
        if not isinstance(tl, str) or tl not in VALID_LANES:
            raise ValueError("invalid target_lane: %r" % (tl,))
        if not isinstance(ln, str) or ln not in VALID_LANES:
            raise ValueError("invalid target_lane: %r" % (ln,))
        if tl != ln:
            raise ValueError("target_lane and lane disagree")
    elif has_lane:
        lane_val = payload.get("lane")
        if not isinstance(lane_val, str) or lane_val not in VALID_LANES:
            raise ValueError("invalid target_lane: %r" % (lane_val,))
    elif has_target_lane:
        lane_val = payload.get("target_lane")
        if not isinstance(lane_val, str) or lane_val not in VALID_LANES:
            raise ValueError("invalid target_lane: %r" % (lane_val,))

    db_path = data_root / "fuzzy.sqlite"
    mirror_warning = None
    with _STATE_LOCK:
        db = FuzzyDB(db_path)
        try:
            conn = db._conn
            if conn.execute(
                "SELECT 1 FROM runs WHERE run_id=?", (run_id,)
            ).fetchone() is None:
                db.ingest_run_bundle(bundle)
            if conn.execute(
                "SELECT 1 FROM candidates WHERE run_id=? AND candidate_id=?",
                (run_id, cid),
            ).fetchone() is None:
                raise KeyError("candidate not found: %s" % cid)

            rrow = conn.execute(
                "SELECT rating, notes FROM ratings "
                "WHERE run_id=? AND candidate_id=? AND rater=? AND dimension='overall'",
                (run_id, cid, rater),
            ).fetchone()
            existing_rating = rrow["rating"] if rrow else None
            existing_notes = rrow["notes"] if rrow else ""

            if is_clear_rating:
                new_rating = None
            elif "rating" in payload:
                val = payload["rating"]
                new_rating = int(round(val))
            else:
                new_rating = existing_rating

            notes_in_payload = "notes" in payload
            if notes_in_payload:
                new_notes = str(payload["notes"] or "")
            else:
                new_notes = existing_notes or ""

            erow = conn.execute(
                "SELECT * FROM elections WHERE run_id=? AND candidate_id=?",
                (run_id, cid),
            ).fetchone()
            existing_election = dict(erow) if erow else None

            if has_stage:
                stage = payload.get("implementation_status")
            else:
                if existing_election is not None:
                    stage = _stage_from_db(
                        bool(existing_election.get("elected")),
                        existing_election.get("implementation_status"),
                    )
                else:
                    stage = "none"

            if has_lane:
                lane = payload.get("lane")
            elif has_target_lane:
                lane = payload.get("target_lane")
            elif existing_election is not None:
                lane = existing_election.get("target_lane") or "Development_Brief"
            else:
                lane = "Development_Brief"

            notes_changed = (
                notes_in_payload
                and existing_election is not None
                and new_notes.strip() != (existing_election.get("rationale") or "").strip()
            )

            # Execute rating + election mutations inside ONE single SQLite
            # transaction (do NOT commit between the rating update and
            # db.set_election; roll back if any write fails so partial updates
            # can never commit).
            try:
                if is_clear_rating:
                    conn.execute(
                        "UPDATE ratings SET rating=NULL WHERE run_id=? AND candidate_id=?",
                        (run_id, cid),
                    )
                    conn.execute(
                        "DELETE FROM ratings WHERE run_id=? AND candidate_id=? "
                        "AND rating IS NULL AND TRIM(COALESCE(notes, '')) = ''",
                        (run_id, cid),
                    )

                if new_rating is None and not new_notes.strip():
                    conn.execute(
                        "DELETE FROM ratings WHERE run_id=? AND candidate_id=? "
                        "AND rater=? AND dimension='overall'",
                        (run_id, cid, rater),
                    )
                else:
                    conn.execute(
                        "INSERT INTO ratings (run_id, candidate_id, rater, dimension, "
                        "rating, notes, meta_json, created_at) "
                        "VALUES (?, ?, ?, 'overall', ?, ?, NULL, ?) "
                        "ON CONFLICT(run_id, candidate_id, rater, dimension) DO UPDATE SET "
                        "rating=excluded.rating, notes=excluded.notes, "
                        "meta_json=excluded.meta_json, created_at=excluded.created_at",
                        (run_id, cid, rater, new_rating, new_notes, _now_iso()),
                    )

                if has_stage or has_any_lane or notes_changed:
                    if stage == "none":
                        db.set_election(
                            run_id, cid, False, target_lane=lane, rationale=new_notes,
                            elected_by=rater, implementation_status="elected",
                            bypassed_development=False,
                        )
                    elif stage == "in_development":
                        db.set_election(
                            run_id, cid, True, target_lane=lane, rationale=new_notes,
                            elected_by=rater, implementation_status="in_development",
                            bypassed_development=False,
                        )
                    else:
                        db.set_election(
                            run_id, cid, True, target_lane=lane, rationale=new_notes,
                            elected_by=rater, implementation_status="in_forge",
                            bypassed_development=True,
                        )
                else:
                    conn.commit()
            except Exception:
                conn.rollback()
                raise

            # Read fresh state purely from fuzzy.sqlite (NEVER merging old
            # review_state.json back in!) and overwrite review_state.json.
            state = _state_from_sqlite(data_root, run_id)
            state_path = data_root / "runs" / run_id / "review_state.json"
            try:
                _atomic_write_json(state_path, state)
            except OSError as exc:
                mirror_warning = str(exc)
        finally:
            db.close()

    dev_count = sum(
        1 for v in state["elections"].values()
        if v.get("implementation_status") == "in_development"
    )
    result = {
        "ok": True,
        "run_id": run_id,
        "candidate_id": cid,
        "saved_at": _now_iso(),
        "rated_count": len(state["ratings"]),
        "dev_count": dev_count,
    }
    if mirror_warning is not None:
        result["mirror_warning"] = mirror_warning
    return result


def generate_dev_briefs_for_run(data_root: str | Path, run_id: str,
                                candidate_ids: list[str] | None = None,
                                *, rater: str = "reviewer") -> dict:
    if not _is_valid_run_id(run_id):
        raise ValueError("invalid run_id: %r" % (run_id,))
    if candidate_ids is not None and not isinstance(candidate_ids, list):
        raise ValueError("candidate_ids must be a list")
    data_root = Path(data_root)
    bundle = _load_bundle(data_root, run_id)
    task_id = bundle.get("task_id") or bundle.get("task") or ""

    db_path = data_root / "fuzzy.sqlite"
    mirror_warning = None
    with _STATE_LOCK:
        db = FuzzyDB(db_path)
        try:
            conn = db._conn
            if conn.execute(
                "SELECT 1 FROM runs WHERE run_id=?", (run_id,)
            ).fetchone() is None:
                db.ingest_run_bundle(bundle)

            if candidate_ids is not None and len(candidate_ids) > 0:
                target_ids = []
                seen_ids = set()
                for candidate in candidate_ids:
                    if (
                        not isinstance(candidate, str)
                        or not candidate.strip()
                        or candidate != candidate.strip()
                    ):
                        raise ValueError(
                            "candidate_ids must contain non-empty strings without "
                            "surrounding whitespace"
                        )
                    if candidate not in seen_ids:
                        seen_ids.add(candidate)
                        target_ids.append(candidate)
                run_cands = {
                    r["candidate_id"] for r in conn.execute(
                        "SELECT candidate_id FROM candidates WHERE run_id=?", (run_id,)
                    ).fetchall()
                }
                for cid in target_ids:
                    if cid not in run_cands:
                        raise KeyError("candidate not in run: %s" % cid)
            else:
                target_ids = sorted(
                    r["candidate_id"] for r in conn.execute(
                        "SELECT candidate_id FROM elections WHERE run_id=? "
                        "AND elected=1 AND implementation_status='in_development'",
                        (run_id,),
                    ).fetchall()
                )

            out_dir = data_root / "runs" / run_id / "dev_briefs"
            out_dir.mkdir(parents=True, exist_ok=True)
            files = []
            for cid in target_ids:
                safe_cid = re.sub(r"[^A-Za-z0-9_.-]+", "_", cid).strip(".") or "cand"
                cid_hash = hashlib.sha256(cid.encode("utf-8")).hexdigest()[:16]
                out_p = out_dir / ("brief_" + safe_cid + "_" + cid_hash + ".md")

                nrow = conn.execute(
                    "SELECT notes FROM ratings WHERE run_id=? AND candidate_id=? "
                    "AND notes IS NOT NULL AND TRIM(notes) != '' "
                    "ORDER BY created_at DESC, rowid DESC LIMIT 1",
                    (run_id, cid),
                ).fetchone()
                note = nrow["notes"] if nrow else ""
                if not note:
                    erow = conn.execute(
                        "SELECT rationale FROM elections WHERE run_id=? AND candidate_id=?",
                        (run_id, cid),
                    ).fetchone()
                    note = erow["rationale"] if (erow and erow["rationale"]) else ""

                md_text, out_path = db.export_development_brief(
                    run_id, cid, output_path=out_p, target_project=task_id,
                    rationale=note, elected_by=rater,
                )

                note_stripped = note.strip()
                if note_stripped:
                    section_header = "## 4. Discussion & Refinement Notes"
                    section_start = md_text.find(section_header)
                    if section_start >= 0:
                        section_end = md_text.find(
                            "## 5.", section_start + len(section_header)
                        )
                        if section_end < 0:
                            section_end = len(md_text)
                        section_text = md_text[section_start:section_end]
                        if note_stripped not in section_text:
                            marker = section_header + "\n\n"
                            idx = md_text.find(marker, section_start, section_end)
                            if idx >= 0:
                                insert_at = idx + len(marker)
                                md_text = (
                                    md_text[:insert_at]
                                    + "### Reviewer Notes\n\n"
                                    + note_stripped
                                    + "\n\n"
                                    + md_text[insert_at:]
                                )
                                _atomic_write_bytes(
                                    Path(out_path), md_text.encode("utf-8")
                                )

                files.append({
                    "candidate_id": cid,
                    "path": str(out_path),
                    "markdown": md_text,
                })

            state = _state_from_sqlite(data_root, run_id)
            state_path = data_root / "runs" / run_id / "review_state.json"
            try:
                _atomic_write_json(state_path, state)
            except OSError as exc:
                mirror_warning = str(exc)
        finally:
            db.close()

    result = {
        "ok": True,
        "run_id": run_id,
        "count": len(files),
        "dev_briefs_dir": str(out_dir),
        "files": files,
    }
    if mirror_warning is not None:
        result["mirror_warning"] = mirror_warning
    return result


def _sqlite_counts(data_root: Path, run_id: str) -> tuple[int, int]:
    db_path = data_root / "fuzzy.sqlite"
    rated = 0
    dev = 0
    with _STATE_LOCK:
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            try:
                row = conn.execute(
                    "SELECT COUNT(DISTINCT candidate_id) FROM ratings "
                    "WHERE run_id=? AND rating IS NOT NULL "
                    "AND rating >= 1 AND rating <= 5",
                    (run_id,),
                ).fetchone()
                rated = row[0] if row else 0
                row = conn.execute(
                    "SELECT COUNT(*) FROM elections WHERE run_id=? "
                    "AND elected=1 AND implementation_status IN "
                    "('in_development', 'ready_for_impl')",
                    (run_id,),
                ).fetchone()
                dev = row[0] if row else 0
            finally:
                conn.close()
    return rated, dev


def _list_runs(data_root: Path) -> list[dict]:
    runs_dir = data_root / "runs"
    out = []
    if not runs_dir.exists():
        return out
    for run_dir in sorted(runs_dir.iterdir()):
        if not run_dir.is_dir():
            continue
        if not _is_valid_run_id(run_dir.name):
            continue
        bundle_path = run_dir / "bundle.json"
        if not bundle_path.exists():
            continue
        try:
            with open(bundle_path, "r", encoding="utf-8") as f:
                bundle = json.load(f)
        except (TypeError, ValueError, OSError):
            continue
        if not isinstance(bundle, dict):
            continue
        run_id = run_dir.name
        prompt = bundle.get("prompt")
        prompt_excerpt = prompt[:80] if isinstance(prompt, str) else ""
        title = (
            bundle.get("title")
            or bundle.get("task_id")
            or bundle.get("task")
            or prompt_excerpt
            or run_id
        )
        domain = bundle.get("domain") or bundle.get("profile") or "general"
        candidates = bundle.get("candidates")
        draw = len(candidates) if isinstance(candidates, list) else 0
        rated, dev = _sqlite_counts(data_root, run_id)
        out.append({
            "run_id": run_id,
            "title": title,
            "domain": domain,
            "draw_count": draw,
            "rated_count": rated,
            "dev_count": dev,
        })
    return out


def _ensure_spark_triage_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS spark_triage ("
        "deck_id TEXT NOT NULL, "
        "spark_id TEXT NOT NULL, "
        "rep_run_id TEXT, "
        "rep_candidate_id TEXT, "
        "rating INTEGER, "
        "intent_state TEXT NOT NULL DEFAULT 'observation', "
        "notes TEXT NOT NULL DEFAULT '', "
        "updated_at TEXT NOT NULL, "
        "PRIMARY KEY (deck_id, spark_id))"
    )


def load_spark_triage_state(data_root: str | Path, deck_id: str) -> dict[str, Any]:
    if not _is_valid_run_id(deck_id):
        raise ValueError("invalid deck_id: %r" % (deck_id,))
    db_path = Path(data_root) / "fuzzy.sqlite"
    sparks: dict[str, dict[str, Any]] = {}
    with _STATE_LOCK:
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            try:
                _ensure_spark_triage_table(conn)
                for row in conn.execute(
                    "SELECT spark_id, rep_run_id, rep_candidate_id, rating, intent_state, notes, updated_at "
                    "FROM spark_triage WHERE deck_id=?",
                    (deck_id,),
                ).fetchall():
                    sparks[str(row["spark_id"])] = {
                        "rating": int(row["rating"]) if row["rating"] is not None else None,
                        "intent_state": str(row["intent_state"] or "observation"),
                        "notes": str(row["notes"] or ""),
                        "rep_run_id": row["rep_run_id"] or "",
                        "rep_candidate_id": row["rep_candidate_id"] or "",
                        "updated_at": row["updated_at"] or "",
                    }
            finally:
                conn.close()
    return {"deck_id": deck_id, "sparks": sparks}


def save_spark_triage_item(
    data_root: str | Path,
    deck_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    if not _is_valid_run_id(deck_id):
        raise ValueError("invalid deck_id: %r" % (deck_id,))
    if not isinstance(payload, dict):
        raise ValueError("payload must be a dict")
    spark_id = payload.get("spark_id")
    if not isinstance(spark_id, str) or not spark_id.strip() or spark_id != spark_id.strip():
        raise ValueError("spark_id must be a non-empty string without surrounding whitespace")

    intent_state = payload.get("intent_state", "observation")
    if not isinstance(intent_state, str) or intent_state not in VALID_INTENT_STATES:
        raise ValueError("invalid intent_state: %r" % (intent_state,))

    rating = payload.get("rating")
    if rating is not None:
        if isinstance(rating, bool) or not isinstance(rating, (int, float)):
            raise ValueError("rating must be an integer in 1..5 or null")
        if rating != rating or rating < 1 or rating > 5:
            raise ValueError("rating must be in 1..5")
        rating = int(round(rating))

    notes = str(payload.get("notes") or "")
    rep_parent = payload.get("representative_parent")
    rep_run = ""
    rep_cid = ""
    if isinstance(rep_parent, (list, tuple)) and len(rep_parent) >= 2:
        rep_run = str(rep_parent[0] or "")
        rep_cid = str(rep_parent[1] or "")

    db_path = Path(data_root) / "fuzzy.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    ts = _now_iso()
    with _STATE_LOCK:
        conn = sqlite3.connect(str(db_path))
        try:
            _ensure_spark_triage_table(conn)
            conn.execute(
                "INSERT INTO spark_triage "
                "(deck_id, spark_id, rep_run_id, rep_candidate_id, rating, intent_state, notes, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(deck_id, spark_id) DO UPDATE SET "
                "rep_run_id=excluded.rep_run_id, rep_candidate_id=excluded.rep_candidate_id, "
                "rating=excluded.rating, intent_state=excluded.intent_state, "
                "notes=excluded.notes, updated_at=excluded.updated_at",
                (deck_id, spark_id, rep_run, rep_cid, rating, intent_state, notes, ts),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    return {"ok": True, "deck_id": deck_id, "spark_id": spark_id, "intent_state": intent_state, "saved_at": ts}


_SEMANTIC_SUFFIX = "__semantic"
_VALID_DECK_MODES = {"auto", "semantic", "tfidf"}


def _resolve_deck_run_ids(data_root: Path, deck_id: str) -> tuple[list[str], str, str]:
    pools = list_compatible_pools(data_root)
    for p in pools:
        if p["pool_id"] == deck_id:
            rids = list(p["run_ids"])
            title = str(p.get("title") or deck_id) + f" (Pooled {len(rids)} Runs)"
            return rids, title, str(p.get("domain") or "general")
    if (data_root / "runs" / deck_id / "bundle.json").is_file() or _sqlite_has_run(data_root, deck_id):
        return [deck_id], deck_id, "general"
    raise FileNotFoundError("deck or run not found: %s" % deck_id)


def _load_triage_by_parent(data_root: Path, base_deck_id: str) -> dict[tuple[str, str], dict[str, Any]]:
    db_path = data_root / "fuzzy.sqlite"
    out: dict[tuple[str, str], dict[str, Any]] = {}
    with _STATE_LOCK:
        if db_path.exists():
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            try:
                _ensure_spark_triage_table(conn)
                for row in conn.execute(
                    "SELECT spark_id, rep_run_id, rep_candidate_id, rating, intent_state, notes, updated_at "
                    "FROM spark_triage WHERE deck_id=?",
                    (base_deck_id,),
                ).fetchall():
                    rr = str(row["rep_run_id"] or "")
                    rc = str(row["rep_candidate_id"] or "")
                    if rr and rc:
                        out[(rr, rc)] = dict(row)
            finally:
                conn.close()
    return out


def _load_deck_and_saved_state(
    data_root: Path,
    deck_id: str,
    *,
    is_pool: bool | None = None,
    tau: float = 0.65,
    mode: str = "auto",
    force_refresh: bool = False,
) -> tuple[dict[str, Any], dict[str, Any], str, str]:
    """Load Spark Deck payload + lossless merged triage state (auto-preferring cached semantic groups)."""
    if mode not in _VALID_DECK_MODES:
        raise ValueError("mode must be one of %s" % sorted(_VALID_DECK_MODES))

    force_semantic = False
    base_deck_id = deck_id
    if deck_id.endswith(_SEMANTIC_SUFFIX):
        base_deck_id = deck_id[: -len(_SEMANTIC_SUFFIX)]
        force_semantic = True
        if mode == "auto":
            mode = "semantic"

    if is_pool is True:
        pools = [p for p in list_compatible_pools(data_root) if p["pool_id"] == base_deck_id]
        if not pools:
            raise FileNotFoundError("pool not found: %s" % base_deck_id)
        run_ids = list(pools[0]["run_ids"])
        deck_title = str(pools[0].get("title") or base_deck_id) + f" (Pooled {len(run_ids)} Runs)"
        domain = str(pools[0].get("domain") or "general")
    elif is_pool is False:
        run_ids = [base_deck_id]
        deck_title = ""
        domain = "general"
    else:
        run_ids, deck_title, domain = _resolve_deck_run_ids(data_root, base_deck_id)

    all_items: list[dict[str, Any]] = []
    all_ratings: dict[tuple[str, str], dict[str, Any]] = {}
    prompt_text = ""
    prompt_sha256 = ""
    hard_constraints: list[str] = []
    hard_axes: list[str] = []
    soft_axes: list[str] = []
    agreement_views: Any = {}
    drift_map: Any = {}
    derived_title = ""
    derived_domain = domain

    for rid in run_ids:
        its, meta, rmap = load_run_items_for_sparks(data_root, rid)
        all_items.extend(its)
        all_ratings.update(rmap)
        if meta["prompt_text"] and not prompt_text:
            prompt_text = meta["prompt_text"]
        if meta["prompt_sha256"] and not prompt_sha256:
            prompt_sha256 = meta["prompt_sha256"]
        if meta["hard_constraints"]:
            hard_constraints = list(meta["hard_constraints"])
        for ax in meta["hard_axes"]:
            if ax not in hard_axes:
                hard_axes.append(ax)
        for ax in meta["soft_axes"]:
            if ax not in soft_axes and ax not in hard_axes:
                soft_axes.append(ax)
        if meta["agreement_views"]:
            agreement_views = meta["agreement_views"]
        if meta["drift_map"]:
            drift_map = meta["drift_map"]
        derived_title = meta["task_id"] or derived_title
        if meta["domain"]:
            derived_domain = meta["domain"]

    fp = compute_items_fingerprint(all_items)
    cached_groups = None if force_refresh else load_cached_grouping(data_root, base_deck_id, fp)
    use_semantic = (mode == "semantic") or (mode == "auto" and cached_groups is not None)

    if use_semantic and all_items:
        groups, backend = group_items_with_llm(
            all_items,
            data_root,
            base_deck_id,
            prompt_text=prompt_text,
            model_id=DEFAULT_GROUPER_MODEL,
            force_refresh=force_refresh,
        )
        triage_by_parent = _load_triage_by_parent(data_root, base_deck_id)
        payload, remapped_triage = apply_semantic_groups_to_deck(
            all_items,
            groups,
            deck_id=base_deck_id,
            title=(deck_title or derived_title or base_deck_id) + " - Semantic Grouped",
            run_ids=run_ids,
            prompt_text=prompt_text,
            prompt_sha256=prompt_sha256,
            hard_constraints=hard_constraints,
            hard_axes=hard_axes,
            soft_axes=soft_axes,
            domain=derived_domain or "general",
            agreement_views=agreement_views,
            drift_map=drift_map,
            ratings_by_parent=all_ratings,
            triage_by_parent=triage_by_parent,
            grouper_backend=backend,
        )
        storage_deck_id = base_deck_id + _SEMANTIC_SUFFIX
        payload["storage_deck_id"] = storage_deck_id
        direct_saved = load_spark_triage_state(data_root, storage_deck_id).get("sparks", {})
        merged_sparks: dict[str, dict[str, Any]] = dict(remapped_triage)
        for sid, row in direct_saved.items():
            merged_row = dict(row)
            merged_row["reviewed"] = True
            if sid in remapped_triage and remapped_triage[sid].get("carried_from"):
                merged_row["carried_from"] = remapped_triage[sid]["carried_from"]
            merged_sparks[sid] = merged_row
        saved_state = {"deck_id": storage_deck_id, "sparks": merged_sparks}
        return payload, saved_state, storage_deck_id, base_deck_id

    if force_semantic and not all_items:
        raise FileNotFoundError("no items found for semantic deck: %s" % base_deck_id)

    payload = build_spark_deck_payload(
        data_root,
        run_ids,
        tau=tau,
        title=deck_title if len(run_ids) > 1 else None,
    )
    payload["storage_deck_id"] = base_deck_id
    saved_state = load_spark_triage_state(data_root, base_deck_id)
    return payload, saved_state, base_deck_id, base_deck_id


def generate_spark_concept_briefs(
    data_root: str | Path,
    deck_id: str,
    spark_ids: list[str] | None = None,
    overrides: dict[str, str] | None = None,
    *,
    tau: float = 0.65,
) -> dict[str, Any]:
    if not _is_valid_run_id(deck_id):
        raise ValueError("invalid deck_id: %r" % (deck_id,))
    root = Path(data_root)
    payload, saved_obj, _storage_id, base_deck_id = _load_deck_and_saved_state(
        root, deck_id, tau=tau, mode="auto"
    )
    saved = saved_obj.get("sparks", {})
    ovr_map = overrides if isinstance(overrides, dict) else {}

    sparks_by_id = {sp["spark_id"]: sp for sp in (payload.get("sparks") or [])}

    def _effective_state(sid: str) -> tuple[str, str]:
        if sid in saved:
            st = saved[sid]
            return str(st.get("intent_state") or "observation"), str(st.get("notes") or "")
        sp_obj = sparks_by_id.get(sid, {})
        has_elected = any(bool(r.get("elected")) for r in (sp_obj.get("per_run_ratings") or []))
        prior_notes = []
        for n in (sp_obj.get("concatenated_notes") or []):
            t = str(n.get("note") or "").strip()
            if t and t not in prior_notes:
                prior_notes.append(t)
        return ("confirmed" if has_elected else "observation"), "\n".join(prior_notes)

    if spark_ids is not None:
        if not isinstance(spark_ids, list) or not all(isinstance(s, str) and s.strip() for s in spark_ids):
            raise ValueError("spark_ids must be a list of non-empty strings")
        targets = list(dict.fromkeys(spark_ids))
    else:
        targets = [sid for sid in sorted(sparks_by_id) if _effective_state(sid)[0] == "confirmed"]

    if not targets:
        raise ValueError("No Sparks selected for Development (.md) brief generation.")

    for sid in targets:
        if sid not in sparks_by_id:
            raise KeyError("spark not found: %s" % sid)
        eff_intent, _ = _effective_state(sid)
        if eff_intent != "confirmed":
            raise ValueError("Spark %s is not selected for Development (intent_state=%r)" % (sid, eff_intent))

    selected_set = set(targets)
    runner_ups: list[dict[str, Any]] = []
    for sid, sp in sparks_by_id.items():
        if sid in selected_set:
            continue
        st = saved.get(sid, {})
        r_val = st.get("rating")
        if r_val is None:
            pr_ratings = [r.get("rating") for r in (sp.get("per_run_ratings") or []) if isinstance(r.get("rating"), (int, float))]
            r_val = max(pr_ratings) if pr_ratings else None
        if isinstance(r_val, (int, float)) and r_val >= 4:
            runner_ups.append({
                "spark_id": sid,
                "rating": int(round(r_val)),
                "lead_text": sp.get("lead_text", ""),
            })
    runner_ups.sort(key=lambda r: (-r["rating"], r["spark_id"]))

    out_dir = root / "spark_briefs" / base_deck_id
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_idx = payload.get("raw_candidates_index") or {}
    written: list[dict[str, Any]] = []
    for sid in targets:
        sp = sparks_by_id[sid]
        _, eff_notes = _effective_state(sid)
        direction = str(ovr_map.get(sid, eff_notes)).strip()
        rep = sp.get("representative_parent") or []
        rep_key = f"{rep[0]}::{rep[1]}" if isinstance(rep, list) and len(rep) >= 2 else ""
        rep_text = str((raw_idx.get(rep_key) or {}).get("raw_text") or "")
        md = render_concept_brief_markdown(
            sp,
            intent_state="confirmed",
            confirmed_direction=direction,
            task_title=str(payload.get("title") or deck_id),
            prompt_text=str(payload.get("prompt_text") or ""),
            representative_text=rep_text,
            params_1a_u=payload.get("params_1a_u") or [],
            params_1a_c=payload.get("params_1a_c") or [],
            runner_ups=runner_ups[:10],
        )
        safe_sid = re.sub(r"[^A-Za-z0-9_.-]+", "_", sid).strip(".") or "spark"
        sid_hash = hashlib.sha256(sid.encode("utf-8")).hexdigest()[:16]
        out_p = out_dir / f"concept_brief_{safe_sid}_{sid_hash}.md"
        _atomic_write_bytes(out_p, md.encode("utf-8"))
        written.append({"spark_id": sid, "path": str(out_p), "markdown": md})

    return {"ok": True, "deck_id": deck_id, "count": len(written), "briefs_dir": str(out_dir), "files": written}


def _render_index(data_root: Path) -> str:
    pools = list_compatible_pools(data_root)
    pool_rows_html = []
    for p in pools:
        pid_esc = html.escape(p["pool_id"], quote=True)
        plink = "/pool/" + quote(p["pool_id"], safe="")
        pool_rows_html.append(
            "      <tr>"
            "<td><a href=\"%s\"><strong>Open Blind Spark Deck (%s)</strong></a></td>"
            "<td>%s</td>"
            "<td>%s</td>"
            "<td>%d runs / %d draws</td>"
            "<td>%d</td>"
            "<td>%d</td>"
            "</tr>" % (
                html.escape(plink, quote=True), pid_esc,
                html.escape(str(p["title"]), quote=True),
                html.escape(str(p["domain"]), quote=True),
                len(p["run_ids"]), int(p["total_candidates"]),
                int(p["rated_count"]), int(p["elected_count"]),
            )
        )
    pools_section = ""
    if pool_rows_html:
        pools_section = (
            "<h2>v0.3 Blind Spark Deck &mdash; Multi-Run Pools</h2>\n"
            "<table>\n"
            "  <thead>\n"
            "  <tr><th>Blind Spark Pool</th><th>Task</th><th>Domain</th><th>Pooled Volume</th><th>Historical Rated</th><th>Previously Elected</th></tr>\n"
            "  </thead>\n"
            "  <tbody>\n"
            + "\n".join(pool_rows_html)
            + "\n  </tbody>\n"
            "</table>\n"
            "<h2>Individual Runs</h2>\n"
        )

    runs = _list_runs(data_root)
    rows_html = []
    for r in runs:
        run_id_esc = html.escape(r["run_id"], quote=True)
        title = html.escape(str(r["title"]), quote=True)
        domain = html.escape(str(r["domain"]), quote=True)
        link = "/run/" + quote(r["run_id"], safe="")
        slink = "/spark/" + quote(r["run_id"], safe="")
        rows_html.append(
            "      <tr>"
            "<td><a href=\"%s\"><strong>Spark Deck (v0.3)</strong></a> &middot; <a href=\"%s\">%s</a></td>"
            "<td>%s</td>"
            "<td>%s</td>"
            "<td>%s</td>"
            "<td>%s</td>"
            "<td>%s</td>"
            "</tr>" % (
                html.escape(slink, quote=True),
                html.escape(link, quote=True), run_id_esc, title, domain,
                html.escape(str(int(r["draw_count"])), quote=True),
                html.escape(str(int(r["rated_count"])), quote=True),
                html.escape(str(int(r["dev_count"])), quote=True),
            )
        )
    if not rows_html:
        rows_html.append(
            "      <tr><td colspan=\"6\">No runs found under data_root/runs/.</td></tr>"
        )
    return (
        "<!DOCTYPE html>\n"
        "<html lang=\"en\">\n"
        "<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<title>Fuzzy Run Dashboard</title>\n"
        "<style>\n"
        "body { font-family: -apple-system, Segoe UI, sans-serif; margin: 24px; background: #0f172a; color: #e2e8f0; }\n"
        "h1 { font-size: 1.5em; } h2 { font-size: 1.15em; margin-top: 22px; color: #93c5fd; }\n"
        "a { color: #38bdf8; }\n"
        "table { border-collapse: collapse; width: 100%; background: #1e293b; }\n"
        "th, td { border: 1px solid #334155; padding: 8px 10px; text-align: left; }\n"
        "th { background: #0f172a; }\n"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        "<h1>Fuzzy v0.3 Dashboard</h1>\n"
        + pools_section
        + "<table>\n"
        "  <thead>\n"
        "  <tr><th>Run</th><th>Title</th><th>Domain</th><th>Draw</th><th>Rated</th><th>Dev-Selected</th></tr>\n"
        "  </thead>\n"
        "  <tbody>\n"
        + "\n".join(rows_html)
        + "\n  </tbody>\n"
        "</table>\n"
        "</body>\n"
        "</html>\n"
    )


class _FuzzyServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True


class _FuzzyServerV6(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    address_family = http.server.socket.AF_INET6


class _Handler(http.server.BaseHTTPRequestHandler):
    server_version = "FuzzyServer/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _data_root(self) -> Path:
        return self.server.data_root  # type: ignore[attr-defined]

    def _send_json(self, status: int, obj: Any) -> None:
        body = json.dumps(obj, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_html(self, status: int, text: str) -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _read_body(self) -> tuple[dict | None, int | None]:
        te = self.headers.get("Transfer-Encoding")
        if te is not None and "chunked" in te.lower():
            self.close_connection = True
            return None, 400
        length_hdr = self.headers.get("Content-Length")
        if length_hdr is None:
            return {}, None
        try:
            length = int(length_hdr)
        except (TypeError, ValueError):
            self.close_connection = True
            return None, 400
        if length < 0:
            self.close_connection = True
            return None, 400
        if length > _MAX_BODY:
            self.close_connection = True
            return None, 413
        if length == 0:
            return {}, None
        raw = self.rfile.read(length)
        if len(raw) != length:
            self.close_connection = True
            return None, 400
        if len(raw) > _MAX_BODY:
            self.close_connection = True
            return None, 413
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (TypeError, ValueError, UnicodeDecodeError):
            return None, 400
        if not isinstance(payload, dict):
            return None, 400
        return payload, None

    def _is_known_api_path(self, path: str) -> bool:
        if re.fullmatch(r"/api/run/[^/]+/state", path):
            return True
        if re.fullmatch(r"/api/run/[^/]+/generate-briefs", path):
            return True
        if re.fullmatch(r"/api/spark/[^/]+/state", path):
            return True
        if re.fullmatch(r"/api/spark/[^/]+/generate-briefs", path):
            return True
        return False

    def _parse_tau_param(self, query: str) -> float:
        qs = parse_qs(query or "")
        raw = qs.get("tau", [None])[0]
        if raw is None:
            return 0.65
        val = float(raw)
        if math.isnan(val) or not (0.0 <= val < 1.0):
            raise ValueError("tau must be in [0.0, 1.0)")
        return val

    def _parse_mode_params(self, query: str) -> tuple[str, bool]:
        qs = parse_qs(query or "")
        mode = str(qs.get("mode", ["auto"])[0] or "auto").strip().lower()
        if mode not in _VALID_DECK_MODES:
            raise ValueError("mode must be one of %s" % sorted(_VALID_DECK_MODES))
        refresh = str(qs.get("refresh", ["0"])[0] or "0").strip().lower() in {"1", "true", "yes"}
        return mode, refresh

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            self._send_html(200, _render_index(self._data_root()))
            return

        if path == "/health":
            runs = len(_list_runs(self._data_root()))
            pools = len(list_compatible_pools(self._data_root()))
            self._send_json(200, {"ok": True, "runs": runs, "pools": pools})
            return

        m = re.fullmatch(r"/spark/([^/]+)", path)
        if m:
            run_id = unquote(m.group(1))
            if not _is_valid_run_id(run_id):
                self._send_json(400, {"error": "invalid run_id"})
                return
            self._handle_spark_page(run_id, is_pool=False, query=parsed.query)
            return

        m = re.fullmatch(r"/pool/([^/]+)", path)
        if m:
            pool_id = unquote(m.group(1))
            if not _is_valid_run_id(pool_id):
                self._send_json(400, {"error": "invalid pool_id"})
                return
            self._handle_spark_page(pool_id, is_pool=True, query=parsed.query)
            return

        m = re.fullmatch(r"/api/spark/([^/]+)/state", path)
        if m:
            deck_id = unquote(m.group(1))
            if not _is_valid_run_id(deck_id):
                self._send_json(400, {"error": "invalid deck_id"})
                return
            try:
                self._send_json(200, load_spark_triage_state(self._data_root(), deck_id))
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return

        m = re.fullmatch(r"/api/spark/([^/]+)/generate-briefs", path)
        if m:
            deck_id = unquote(m.group(1))
            if not _is_valid_run_id(deck_id):
                self._send_json(400, {"error": "invalid deck_id"})
                return
            self._send_json(405, {"error": "method not allowed"})
            return

        m = re.fullmatch(r"/run/([^/]+)", path)
        if m:
            run_id = unquote(m.group(1))
            if not _is_valid_run_id(run_id):
                self._send_json(400, {"error": "invalid run_id"})
                return
            self._handle_run_page(run_id)
            return

        m = re.fullmatch(r"/api/run/([^/]+)/state", path)
        if m:
            run_id = unquote(m.group(1))
            if not _is_valid_run_id(run_id):
                self._send_json(400, {"error": "invalid run_id"})
                return
            bundle_path = self._data_root() / "runs" / run_id / "bundle.json"
            if not bundle_path.exists():
                self._send_json(404, {"error": "run not found"})
                return
            try:
                state = load_review_state(self._data_root(), run_id)
            except ValueError:
                self._send_json(400, {"error": "invalid run_id"})
                return
            except Exception as exc:  # pragma: no cover - defensive
                self._send_json(500, {"error": str(exc)})
                return
            self._send_json(200, state)
            return

        m = re.fullmatch(r"/api/run/([^/]+)/generate-briefs", path)
        if m:
            run_id = unquote(m.group(1))
            if not _is_valid_run_id(run_id):
                self._send_json(400, {"error": "invalid run_id"})
                return
            self._send_json(405, {"error": "method not allowed"})
            return

        if self._is_known_api_path(path):
            self._send_json(405, {"error": "method not allowed"})
            return

        self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        m = re.fullmatch(r"/api/spark/([^/]+)/state", path)
        if m:
            deck_id = unquote(m.group(1))
            if not _is_valid_run_id(deck_id):
                self.close_connection = True
                self._send_json(400, {"error": "invalid deck_id"})
                return
            self._handle_post_spark_state(deck_id)
            return

        m = re.fullmatch(r"/api/spark/([^/]+)/generate-briefs", path)
        if m:
            deck_id = unquote(m.group(1))
            if not _is_valid_run_id(deck_id):
                self.close_connection = True
                self._send_json(400, {"error": "invalid deck_id"})
                return
            self._handle_post_spark_briefs(deck_id)
            return

        m = re.fullmatch(r"/api/run/([^/]+)/state", path)
        if m:
            run_id = unquote(m.group(1))
            if not _is_valid_run_id(run_id):
                self.close_connection = True
                self._send_json(400, {"error": "invalid run_id"})
                return
            self._handle_post_state(run_id)
            return

        m = re.fullmatch(r"/api/run/([^/]+)/generate-briefs", path)
        if m:
            run_id = unquote(m.group(1))
            if not _is_valid_run_id(run_id):
                self.close_connection = True
                self._send_json(400, {"error": "invalid run_id"})
                return
            self._handle_post_briefs(run_id)
            return

        self.close_connection = True
        self._send_json(405, {"error": "method not allowed"})

    def do_PUT(self) -> None:
        self.close_connection = True
        self._send_json(405, {"error": "method not allowed"})

    def do_DELETE(self) -> None:
        self.close_connection = True
        self._send_json(405, {"error": "method not allowed"})

    def do_PATCH(self) -> None:
        self.close_connection = True
        self._send_json(405, {"error": "method not allowed"})

    def do_OPTIONS(self) -> None:
        self.close_connection = True
        self._send_json(405, {"error": "method not allowed"})

    def do_HEAD(self) -> None:
        self.close_connection = True
        self._send_json(405, {"error": "method not allowed"})

    def _handle_spark_page(self, deck_id: str, *, is_pool: bool, query: str) -> None:
        data_root = self._data_root()
        try:
            tau = self._parse_tau_param(query)
            mode, force_refresh = self._parse_mode_params(query)
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        try:
            payload, saved, storage_deck_id, _base_id = _load_deck_and_saved_state(
                data_root,
                deck_id,
                is_pool=is_pool,
                tau=tau,
                mode=mode,
                force_refresh=force_refresh,
            )
            html_text = render_spark_deck_html(
                payload,
                live_api="/api/spark/" + quote(storage_deck_id, safe=""),
                saved_state=saved,
            )
        except FileNotFoundError:
            self._send_json(404, {"error": "run or pool not found"})
            return
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        except Exception as exc:
            self._send_json(500, {"error": "spark deck render failed: %s" % exc})
            return
        self._send_html(200, html_text)

    def _handle_post_spark_state(self, deck_id: str) -> None:
        payload, err = self._read_body()
        if err == 413:
            self.close_connection = True
            self._send_json(413, {"error": "payload too large"})
            return
        if err == 400 or payload is None:
            self.close_connection = True
            self._send_json(400, {"error": "invalid JSON body"})
            return
        try:
            result = save_spark_triage_item(self._data_root(), deck_id, payload)
        except ValueError as exc:
            self.close_connection = True
            self._send_json(400, {"error": str(exc)})
            return
        except Exception as exc:
            self.close_connection = True
            self._send_json(500, {"error": str(exc)})
            return
        self._send_json(200, result)

    def _handle_post_spark_briefs(self, deck_id: str) -> None:
        payload, err = self._read_body()
        if err == 413:
            self.close_connection = True
            self._send_json(413, {"error": "payload too large"})
            return
        if err == 400 or payload is None:
            self.close_connection = True
            self._send_json(400, {"error": "invalid JSON body"})
            return
        try:
            res = generate_spark_concept_briefs(
                self._data_root(),
                deck_id,
                spark_ids=payload.get("spark_ids"),
                overrides=payload.get("overrides"),
            )
        except FileNotFoundError as exc:
            self.close_connection = True
            self._send_json(404, {"error": str(exc)})
            return
        except KeyError as exc:
            self.close_connection = True
            self._send_json(404, {"error": str(exc)})
            return
        except ValueError as exc:
            self.close_connection = True
            self._send_json(400, {"error": str(exc)})
            return
        except Exception as exc:
            self.close_connection = True
            self._send_json(500, {"error": str(exc)})
            return
        self._send_json(200, res)

    def _handle_run_page(self, run_id: str) -> None:
        data_root = self._data_root()
        bundle_path = data_root / "runs" / run_id / "bundle.json"
        if not bundle_path.exists():
            self._send_json(404, {"error": "run not found"})
            return
        try:
            with open(bundle_path, "r", encoding="utf-8") as f:
                bundle = json.load(f)
        except (TypeError, ValueError, OSError):
            self._send_json(500, {"error": "could not read bundle.json"})
            return
        if not isinstance(bundle, dict):
            self._send_json(500, {"error": "invalid bundle.json format"})
            return
        try:
            bundle["saved_state"] = load_review_state(data_root, run_id)
            bundle["live_api"] = "/api/run/" + run_id
            html_text = render_viewer_html(bundle)
        except Exception as exc:  # pragma: no cover - defensive
            self._send_json(500, {"error": "viewer render failed: %s" % exc})
            return
        self._send_html(200, html_text)

    def _handle_post_state(self, run_id: str) -> None:
        payload, err = self._read_body()
        if err == 413:
            self.close_connection = True
            self._send_json(413, {"error": "payload too large"})
            return
        if err == 400 or payload is None:
            self.close_connection = True
            self._send_json(400, {"error": "invalid JSON body"})
            return
        try:
            result = save_review_state_item(self._data_root(), run_id, payload)
        except KeyError as exc:
            self.close_connection = True
            self._send_json(404, {"error": str(exc)})
            return
        except FileNotFoundError:
            self.close_connection = True
            self._send_json(404, {"error": "run not found"})
            return
        except ValueError as exc:
            self.close_connection = True
            self._send_json(400, {"error": str(exc)})
            return
        except Exception as exc:  # pragma: no cover - defensive
            self.close_connection = True
            self._send_json(500, {"error": str(exc)})
            return
        self._send_json(200, result)

    def _handle_post_briefs(self, run_id: str) -> None:
        payload, err = self._read_body()
        if err == 413:
            self.close_connection = True
            self._send_json(413, {"error": "payload too large"})
            return
        if err == 400 or payload is None:
            self.close_connection = True
            self._send_json(400, {"error": "invalid JSON body"})
            return
        cids = None
        if isinstance(payload, dict):
            c = payload.get("candidate_ids")
            if c is not None:
                if not isinstance(c, list):
                    self.close_connection = True
                    self._send_json(400, {"error": "candidate_ids must be a list"})
                    return
                cids = c
        try:
            result = generate_dev_briefs_for_run(
                self._data_root(), run_id, cids, rater="reviewer"
            )
        except FileNotFoundError:
            self.close_connection = True
            self._send_json(404, {"error": "run not found"})
            return
        except KeyError as exc:
            self.close_connection = True
            self._send_json(404, {"error": str(exc)})
            return
        except ValueError as exc:
            self.close_connection = True
            self._send_json(400, {"error": str(exc)})
            return
        except Exception as exc:  # pragma: no cover - defensive
            self.close_connection = True
            self._send_json(500, {"error": str(exc)})
            return
        self._send_json(200, result)


def create_server(data_root: str | Path, host: str = "127.0.0.1",
                  port: int = 8765) -> http.server.ThreadingHTTPServer:
    if not isinstance(host, str) or host not in LOOPBACK_HOSTS:
        raise ValueError("host must be loopback (one of %s)" % sorted(LOOPBACK_HOSTS))
    if isinstance(port, bool) or not isinstance(port, int):
        raise ValueError("port must be an int in 0..65535")
    if port < 0 or port > 65535:
        raise ValueError("port must be in 0..65535")
    data_root_path = Path(data_root)
    server_cls = _FuzzyServerV6 if ":" in host else _FuzzyServer
    server = server_cls((host, port), _Handler)
    server.data_root = data_root_path  # type: ignore[attr-defined]
    return server


def serve_runs(data_root: str | Path, host: str = "127.0.0.1", port: int = 8765,
               run_id: str | None = None, open_browser: bool = False) -> int:
    if run_id is not None and not _is_valid_run_id(run_id):
        raise ValueError("invalid run_id: %r" % (run_id,))
    server = create_server(data_root, host, port)
    actual_port = server.server_address[1]
    host_part = "[%s]" % host if ":" in host else host
    base = "http://%s:%d/" % (host_part, actual_port)
    print(base)
    if run_id is not None:
        print(base + "run/" + quote(run_id, safe=""))
    if open_browser:
        target = base + (
            "run/" + quote(run_id, safe="") if run_id is not None else ""
        )
        try:
            webbrowser.open(target)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
    return 0

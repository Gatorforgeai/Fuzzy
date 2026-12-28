import hashlib
import json
import logging
import re
import sqlite3
from pathlib import Path
from typing import Any

_LOG = logging.getLogger(__name__)

_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}

_ID_RE = re.compile(r"[A-Za-z0-9_-]+")


def _dumps(obj: Any, **kwargs: Any) -> str:
    try:
        return json.dumps(obj, sort_keys=True, **kwargs)
    except Exception:
        _LOG.warning("JSON serialization failed")
        raise


def _loads(raw: str) -> Any:
    try:
        return json.loads(raw)
    except Exception:
        _LOG.warning("JSON parse failed")
        raise


def _validate_run_id(run_id: object) -> None:
    if not isinstance(run_id, str):
        raise ValueError("run_id must be a string")
    if not _ID_RE.fullmatch(run_id):
        raise ValueError(f"run_id {run_id!r} contains invalid characters")
    if run_id.upper() in _RESERVED:
        raise ValueError(f"run_id {run_id!r} is a Windows reserved name")


def _init_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS runs "
            "(run_id TEXT PRIMARY KEY NOT NULL, "
            "task_id, profile, created_at, hard_constraints)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS candidates "
            "(candidate_id TEXT PRIMARY KEY NOT NULL, "
            "arm, model_id, model_family, stratum, temperature, min_p, seed, "
            "raw_text TEXT NOT NULL, prompt_tokens, completion_tokens, "
            "latency_ms, parent_ids, metadata, created_at)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS axes "
            "(candidate_id TEXT PRIMARY KEY NOT NULL, "
            "decision_vector, quotes)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS clusters "
            "(cluster_id TEXT PRIMARY KEY NOT NULL, "
            "partition_key, member_ids, medoid_id, summary)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS verifications "
            "(candidate_id, tier, passed, score, details, "
            "PRIMARY KEY (candidate_id, tier))"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS ratings "
            "(id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "rater, body_winner, tail_spark, notes, blind_map)"
        )
        conn.commit()
    except Exception:
        _LOG.warning("SQLite initialization failed for %s", db_path)
        try:
            conn.close()
        except Exception:
            _LOG.warning("Error closing partially initialized connection")
        raise
    return conn


class RunStore:
    def __init__(self, data_root: str | Path, run_id: str) -> None:
        _validate_run_id(run_id)
        self._data_root = Path(data_root).resolve()
        self._run_id = run_id
        self._run_dir = self._data_root / "runs" / run_id
        try:
            if not self._run_dir.resolve().is_relative_to(self._data_root):
                raise ValueError(
                    "run_dir resolves outside data_root"
                )
        except Exception:
            _LOG.warning(
                "run_dir resolution failed for run %s", run_id
            )
            raise
        self._artifacts_dir = self._run_dir / "artifacts"
        self._db_path = self._run_dir / "run.sqlite"
        self._conn: sqlite3.Connection | None = None

    @property
    def run_dir(self) -> Path:
        return self._run_dir

    @property
    def artifacts_dir(self) -> Path:
        return self._artifacts_dir

    @property
    def db_path(self) -> Path:
        return self._db_path

    def _conn_or_raise(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("RunStore is closed")
        return self._conn

    def __enter__(self) -> "RunStore":
        try:
            self._run_dir.mkdir(parents=True, exist_ok=True)
            self._artifacts_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            _LOG.warning("Failed to create directories for run %s", self._run_id)
            raise
        self._conn = _init_db(self._db_path)
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                _LOG.warning("Error closing SQLite connection")
            self._conn = None

    def save_run_meta(
        self,
        task_id: str,
        profile: str,
        prompt: str,
        config_snapshot: dict,
        hard_constraints: list[str] | None = None,
    ) -> None:
        conn = self._conn_or_raise()
        prompt_path = self._run_dir / "prompt.md"
        config_path = self._run_dir / "config_snapshot.json"
        hc_path = self._run_dir / "hard_constraints.json"

        try:
            prompt_bytes = prompt.encode("utf-8")
            config_bytes = _dumps(config_snapshot, indent=2).encode("utf-8")
            hc_bytes = _dumps(hard_constraints or [], indent=2).encode("utf-8")

            for fpath, expected in [
                (prompt_path, prompt_bytes),
                (config_path, config_bytes),
                (hc_path, hc_bytes),
            ]:
                if fpath.exists():
                    actual = fpath.read_bytes()
                    if actual != expected:
                        raise ValueError(
                            f"Existing file {fpath.name} does not match provided data"
                        )

            for fpath, data in [
                (prompt_path, prompt_bytes),
                (config_path, config_bytes),
                (hc_path, hc_bytes),
            ]:
                if not fpath.exists():
                    fpath.write_bytes(data)
        except Exception:
            _LOG.warning("Error in save_run_meta for run %s", self._run_id)
            raise

        try:
            from datetime import datetime, timezone
            created_at = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "INSERT OR IGNORE INTO runs "
                "(run_id, task_id, profile, created_at, hard_constraints) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    self._run_id,
                    task_id,
                    profile,
                    created_at,
                    _dumps(hard_constraints or []),
                ),
            )
            conn.commit()
        except Exception:
            _LOG.warning("SQLite error in save_run_meta")
            conn.rollback()
            raise

    def append_candidate(
        self,
        candidate_id: str,
        arm: str,
        model_id: str,
        model_family: str,
        stratum: str,
        temperature: float,
        min_p: float | None,
        seed: int | None,
        raw_text: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        latency_ms: int = 0,
        parent_ids: list[str] | None = None,
        metadata: dict | None = None,
    ) -> str:
        if not isinstance(candidate_id, str) or not candidate_id:
            raise ValueError("candidate_id must be a non-empty string")
        conn = self._conn_or_raise()

        try:
            from datetime import datetime, timezone
            created_at = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO candidates "
                "(candidate_id, arm, model_id, model_family, stratum, "
                "temperature, min_p, seed, raw_text, prompt_tokens, "
                "completion_tokens, latency_ms, parent_ids, metadata, "
                "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    candidate_id,
                    arm,
                    model_id,
                    model_family,
                    stratum,
                    temperature,
                    min_p,
                    seed,
                    raw_text,
                    prompt_tokens,
                    completion_tokens,
                    latency_ms,
                    _dumps(parent_ids or []),
                    _dumps(metadata or {}),
                    created_at,
                ),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            _LOG.warning("IntegrityError for candidate_id %s", candidate_id)
            conn.rollback()
            raise ValueError(f"Duplicate candidate_id: {candidate_id}")
        except Exception:
            _LOG.warning("Error in append_candidate for %s", candidate_id)
            conn.rollback()
            raise

        rec = {
            "candidate_id": candidate_id,
            "arm": arm,
            "model_id": model_id,
            "model_family": model_family,
            "stratum": stratum,
            "temperature": temperature,
            "min_p": min_p,
            "seed": seed,
            "raw_text": raw_text,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "latency_ms": latency_ms,
            "parent_ids": parent_ids or [],
            "metadata": metadata or {},
            "created_at": created_at,
        }
        try:
            jsonl_path = self._run_dir / "candidates.jsonl"
            with open(jsonl_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(_dumps(rec) + "\n")
        except Exception:
            _LOG.warning("Error writing JSONL for candidate %s", candidate_id)
            raise

        return candidate_id

    def list_candidates(
        self,
        arm: str | None = None,
        model_id: str | None = None,
    ) -> list[dict]:
        conn = self._conn_or_raise()
        try:
            query = "SELECT * FROM candidates"
            params: list[Any] = []
            conditions: list[str] = []
            if arm is not None:
                conditions.append("arm = ?")
                params.append(arm)
            if model_id is not None:
                conditions.append("model_id = ?")
                params.append(model_id)
            if conditions:
                query += " WHERE " + " AND ".join(conditions)
            query += " ORDER BY created_at, rowid"
            cursor = conn.execute(query, params)
            cols = [d[0] for d in cursor.description]
            results = []
            for row in cursor.fetchall():
                rec = dict(zip(cols, row))
                rec["parent_ids"] = _loads(rec["parent_ids"])
                rec["metadata"] = _loads(rec["metadata"])
                results.append(rec)
            return results
        except sqlite3.Error:
            _LOG.warning("SQLite error in list_candidates")
            raise

    def get_candidate(self, candidate_id: str) -> dict | None:
        conn = self._conn_or_raise()
        try:
            cursor = conn.execute(
                "SELECT * FROM candidates WHERE candidate_id = ?",
                (candidate_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            cols = [d[0] for d in cursor.description]
            rec = dict(zip(cols, row))
            rec["parent_ids"] = _loads(rec["parent_ids"])
            rec["metadata"] = _loads(rec["metadata"])
            return rec
        except sqlite3.Error:
            _LOG.warning("SQLite error in get_candidate")
            raise

    def save_axes(
        self,
        candidate_id: str,
        decision_vector: dict,
        quotes: dict,
    ) -> None:
        conn = self._conn_or_raise()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO axes "
                "(candidate_id, decision_vector, quotes) VALUES (?, ?, ?)",
                (
                    candidate_id,
                    _dumps(decision_vector),
                    _dumps(quotes),
                ),
            )
            conn.commit()
        except Exception:
            _LOG.warning("Error in save_axes for %s", candidate_id)
            conn.rollback()
            raise

    def save_verification(
        self,
        candidate_id: str,
        tier: str,
        passed: bool,
        score: float | None,
        details: dict,
    ) -> None:
        conn = self._conn_or_raise()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO verifications "
                "(candidate_id, tier, passed, score, details) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    candidate_id,
                    tier,
                    passed,
                    score,
                    _dumps(details),
                ),
            )
            conn.commit()
        except Exception:
            _LOG.warning("Error in save_verification for %s/%s", candidate_id, tier)
            conn.rollback()
            raise

    def save_cluster(
        self,
        cluster_id: str,
        partition_key: str,
        member_ids: list[str],
        medoid_id: str,
        summary: dict,
    ) -> None:
        conn = self._conn_or_raise()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO clusters "
                "(cluster_id, partition_key, member_ids, medoid_id, summary) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    cluster_id,
                    partition_key,
                    _dumps(member_ids),
                    medoid_id,
                    _dumps(summary),
                ),
            )
            conn.commit()
        except Exception:
            _LOG.warning("Error in save_cluster for %s", cluster_id)
            conn.rollback()
            raise

    def save_rating(
        self,
        rater: str,
        body_winner: str,
        tail_spark: bool,
        notes: str,
        blind_map: dict | None = None,
    ) -> None:
        conn = self._conn_or_raise()
        try:
            conn.execute(
                "INSERT INTO ratings "
                "(rater, body_winner, tail_spark, notes, blind_map) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    rater,
                    body_winner,
                    tail_spark,
                    notes,
                    _dumps(blind_map or {}),
                ),
            )
            conn.commit()
        except Exception:
            _LOG.warning("Error in save_rating for rater %s", rater)
            conn.rollback()
            raise

    def export_run_bundle(self) -> dict:
        conn = self._conn_or_raise()
        try:
            prompt_path = self._run_dir / "prompt.md"
            prompt_bytes = prompt_path.read_bytes()
            prompt = prompt_bytes.decode("utf-8")

            prompt_sha = hashlib.sha256(prompt_bytes).hexdigest()

            run_cursor = conn.execute(
                "SELECT * FROM runs WHERE run_id = ?", (self._run_id,)
            )
            run_row = run_cursor.fetchone()
            run_cols = [d[0] for d in run_cursor.description]
            run_rec = dict(zip(run_cols, run_row)) if run_row else {}

            config_path = self._run_dir / "config_snapshot.json"
            config_snapshot = _loads(config_path.read_bytes().decode("utf-8"))

            hc_path = self._run_dir / "hard_constraints.json"
            hard_constraints = _loads(hc_path.read_bytes().decode("utf-8"))

            candidates = self.list_candidates()

            axes_cursor = conn.execute("SELECT * FROM axes")
            axes_cols = [d[0] for d in axes_cursor.description]
            axes = []
            for row in axes_cursor.fetchall():
                rec = dict(zip(axes_cols, row))
                rec["decision_vector"] = _loads(rec["decision_vector"])
                rec["quotes"] = _loads(rec["quotes"])
                axes.append(rec)

            clusters_cursor = conn.execute("SELECT * FROM clusters")
            clusters_cols = [d[0] for d in clusters_cursor.description]
            clusters = []
            for row in clusters_cursor.fetchall():
                rec = dict(zip(clusters_cols, row))
                rec["member_ids"] = _loads(rec["member_ids"])
                rec["summary"] = _loads(rec["summary"])
                clusters.append(rec)

            ver_cursor = conn.execute("SELECT * FROM verifications")
            ver_cols = [d[0] for d in ver_cursor.description]
            verifications = []
            for row in ver_cursor.fetchall():
                rec = dict(zip(ver_cols, row))
                rec["passed"] = bool(rec["passed"])
                rec["details"] = _loads(rec["details"])
                verifications.append(rec)

            rat_cursor = conn.execute("SELECT * FROM ratings")
            rat_cols = [d[0] for d in rat_cursor.description]
            ratings = []
            for row in rat_cursor.fetchall():
                rec = dict(zip(rat_cols, row))
                rec["tail_spark"] = bool(rec["tail_spark"])
                rec["blind_map"] = _loads(rec["blind_map"])
                ratings.append(rec)

            return {
                "run_id": self._run_id,
                "task_id": run_rec.get("task_id", ""),
                "profile": run_rec.get("profile", ""),
                "created_at": run_rec.get("created_at", ""),
                "prompt": prompt,
                "prompt_sha256": prompt_sha,
                "config_snapshot": config_snapshot,
                "hard_constraints": hard_constraints,
                "candidates": candidates,
                "axes": axes,
                "clusters": clusters,
                "verifications": verifications,
                "ratings": ratings,
            }
        except Exception:
            _LOG.warning("Error in export_run_bundle for %s", self._run_id)
            raise

import sqlite3
import json
import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALID_DOMAINS = {"software", "mechanical", "culinary", "general"}
VALID_ARMS = {"base_t0", "creative_1shot", "council_3x1", "same_pool_chair", "best_of_n", "fuzzy"}
VALID_STRATA = {"low", "mid", "high", "tail", "baseline"}
VALID_LANES = {"Development_Brief", "Lane1_Forge", "Design_CAD", "Research_Backlog"}
VALID_IMPL_STATUSES = {
    "elected", "in_development", "ready_for_impl",
    "in_forge", "in_cad", "printed_tested", "shipped", "rejected", "dropped",
}
_IMPL_EXECUTION_STATUSES = {"in_forge", "in_cad", "printed_tested", "shipped"}
_DEV_STATUSES = {"in_development", "ready_for_impl"}

_log = logging.getLogger("fuzzy.database")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _jd(v: Any) -> Any:
    if v is None:
        return None
    return json.dumps(v, sort_keys=True, ensure_ascii=True)


def _jl(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return v


def _norm(v: Any, valid: set, default: str) -> str:
    if v is None:
        return default
    s = str(v).strip().lower()
    return s if s in valid else default


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _yaml_scalar(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if "\n" in s or "\r" in s:
        escaped = s.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
        return '"%s"' % escaped.replace('"', '\\"')
    if s == "" or s.startswith(("{", "[", "&", "*", "!", "|", ">", "'", '"', "#", "%", "@", "`")) or \
       (s.startswith("-") or s.startswith("?") or s.startswith(":")) or \
       ": " in s or " #" in s or s.endswith(":") or s.strip() != s:
        return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')
    return s


class FuzzyDB:
    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._closed = False
        self._create_tables()
        self._migrate_elections()

    def _conn_or_raise(self):
        if self._closed:
            raise RuntimeError("FuzzyDB is closed")
        return self._conn

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def close(self) -> None:
        if not self._closed:
            try:
                self._conn.close()
            finally:
                self._closed = True

    def _create_tables(self) -> None:
        c = self._conn
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                domain TEXT NOT NULL,
                prompt_sha256 TEXT NOT NULL,
                prompt_text TEXT,
                profile TEXT,
                meta_json TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                domain TEXT NOT NULL,
                arm_config_json TEXT,
                meta_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (task_id) REFERENCES tasks(task_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS candidates (
                run_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL,
                arm TEXT NOT NULL,
                stratum TEXT NOT NULL,
                raw_text TEXT,
                title TEXT,
                score REAL,
                rank INTEGER,
                meta_json TEXT,
                created_at TEXT NOT NULL,
                PRIMARY KEY (run_id, candidate_id),
                FOREIGN KEY (run_id) REFERENCES runs(run_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS axis_schemas (
                run_id TEXT NOT NULL,
                axis_name TEXT NOT NULL,
                description TEXT,
                units TEXT,
                weight REAL,
                meta_json TEXT,
                PRIMARY KEY (run_id, axis_name),
                FOREIGN KEY (run_id) REFERENCES runs(run_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS candidate_axes (
                run_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL,
                axis_name TEXT NOT NULL,
                value TEXT,
                score REAL,
                meta_json TEXT,
                PRIMARY KEY (run_id, candidate_id, axis_name),
                FOREIGN KEY (run_id, candidate_id) REFERENCES candidates(run_id, candidate_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS clusters (
                run_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL,
                cluster_id TEXT NOT NULL,
                label TEXT,
                meta_json TEXT,
                PRIMARY KEY (run_id, candidate_id, cluster_id),
                FOREIGN KEY (run_id, candidate_id) REFERENCES candidates(run_id, candidate_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS drift_metrics (
                run_id TEXT NOT NULL,
                axis_name TEXT NOT NULL,
                metric TEXT,
                value REAL,
                meta_json TEXT,
                created_at TEXT NOT NULL,
                PRIMARY KEY (run_id, axis_name),
                FOREIGN KEY (run_id) REFERENCES runs(run_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS verifications (
                run_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL,
                verified INTEGER,
                verifier TEXT,
                method TEXT,
                score REAL,
                notes TEXT,
                meta_json TEXT,
                created_at TEXT NOT NULL,
                PRIMARY KEY (run_id, candidate_id),
                FOREIGN KEY (run_id, candidate_id) REFERENCES candidates(run_id, candidate_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS cad_artifacts (
                run_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL,
                artifact_id TEXT NOT NULL,
                artifact_type TEXT,
                path TEXT,
                content TEXT,
                meta_json TEXT,
                created_at TEXT NOT NULL,
                PRIMARY KEY (run_id, candidate_id, artifact_id),
                FOREIGN KEY (run_id, candidate_id) REFERENCES candidates(run_id, candidate_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS ratings (
                run_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL,
                rater TEXT NOT NULL,
                dimension TEXT NOT NULL,
                rating REAL,
                notes TEXT,
                meta_json TEXT,
                created_at TEXT NOT NULL,
                PRIMARY KEY (run_id, candidate_id, rater, dimension),
                FOREIGN KEY (run_id, candidate_id) REFERENCES candidates(run_id, candidate_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS elections (
                run_id TEXT NOT NULL,
                candidate_id TEXT NOT NULL,
                elected INTEGER NOT NULL DEFAULT 0,
                target_project TEXT NOT NULL DEFAULT '',
                target_lane TEXT NOT NULL DEFAULT 'Development_Brief',
                rationale TEXT NOT NULL DEFAULT '',
                elected_by TEXT NOT NULL DEFAULT 'user',
                implementation_status TEXT NOT NULL DEFAULT 'elected',
                handoff_packet_path TEXT NOT NULL DEFAULT '',
                development_doc_path TEXT NOT NULL DEFAULT '',
                developed_before_impl INTEGER NOT NULL DEFAULT 0,
                bypassed_development INTEGER NOT NULL DEFAULT 0,
                outcome_notes TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                PRIMARY KEY (run_id, candidate_id),
                FOREIGN KEY (run_id, candidate_id) REFERENCES candidates(run_id, candidate_id) ON UPDATE CASCADE ON DELETE CASCADE
            );
            """
        )
        c.commit()

    def _migrate_elections(self) -> None:
        c = self._conn
        cols = {row[1] for row in c.execute("PRAGMA table_info(elections)").fetchall()}
        additions = [
            ("development_doc_path", "TEXT NOT NULL DEFAULT ''"),
            ("developed_before_impl", "INTEGER NOT NULL DEFAULT 0"),
            ("bypassed_development", "INTEGER NOT NULL DEFAULT 0"),
            ("outcome_notes", "TEXT NOT NULL DEFAULT ''"),
        ]
        for name, decl in additions:
            if name not in cols:
                c.execute("ALTER TABLE elections ADD COLUMN %s %s" % (name, decl))
        c.commit()

    def _first(self, d: dict, *keys):
        for k in keys:
            v = d.get(k)
            if v is not None:
                return v
        return None

    def ingest_run_bundle(self, bundle: dict) -> str:
        c = self._conn_or_raise()
        if not isinstance(bundle, dict):
            raise ValueError("bundle must be a dict")
        try:
            domain = _norm(bundle.get("domain") or bundle.get("profile"), VALID_DOMAINS, "general")
            prompt_text = bundle.get("prompt") or bundle.get("prompt_text") or ""
            prompt_sha256 = bundle.get("prompt_sha256")
            if not prompt_sha256:
                prompt_sha256 = _sha(prompt_text or "")
            task_id = str(bundle.get("task_id") or bundle.get("task") or ("task_" + prompt_sha256[:16]))
            c.execute(
                "INSERT INTO tasks (task_id, domain, prompt_sha256, prompt_text, profile, meta_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(task_id) DO UPDATE SET "
                "domain=COALESCE(NULLIF(excluded.domain, 'general'), tasks.domain), "
                "prompt_sha256=excluded.prompt_sha256, "
                "prompt_text=COALESCE(NULLIF(excluded.prompt_text, ''), tasks.prompt_text), "
                "profile=COALESCE(excluded.profile, tasks.profile), "
                "meta_json=COALESCE(excluded.meta_json, tasks.meta_json)",
                (task_id, domain, prompt_sha256, prompt_text, bundle.get("profile"), _jd(bundle.get("meta")), _now())
            )
            run_id = bundle.get("run_id") or bundle.get("id")
            if not run_id:
                run_id = "run_" + _sha(prompt_sha256)[:16]
            run_id = str(run_id)
            arm_config = bundle.get("arm_config") or bundle.get("arms")
            c.execute(
                "INSERT INTO runs (run_id, task_id, domain, arm_config_json, meta_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(run_id) DO UPDATE SET task_id=excluded.task_id, "
                "domain=COALESCE(NULLIF(excluded.domain, 'general'), runs.domain), "
                "arm_config_json=COALESCE(excluded.arm_config_json, runs.arm_config_json), "
                "meta_json=COALESCE(excluded.meta_json, runs.meta_json)",
                (run_id, task_id, domain, _jd(arm_config), _jd(bundle.get("meta")), _now())
            )
            for cand in (bundle.get("candidates") or []):
                if not isinstance(cand, dict):
                    continue
                cid = self._first(cand, "candidate_id", "id", "cid")
                if not cid:
                    cid = "cand_" + _sha(json.dumps(cand, sort_keys=True, ensure_ascii=True))[:16]
                arm = _norm(self._first(cand, "arm", "model"), VALID_ARMS, "fuzzy")
                stratum = _norm(self._first(cand, "stratum", "tier"), VALID_STRATA, "mid")
                raw_text = self._first(cand, "raw_text", "text", "content", "body")
                if raw_text is None:
                    raw_text = ""
                c.execute(
                    "INSERT INTO candidates (run_id, candidate_id, arm, stratum, raw_text, title, score, rank, meta_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(run_id, candidate_id) DO UPDATE SET "
                    "arm=COALESCE(NULLIF(excluded.arm, 'fuzzy'), candidates.arm), "
                    "stratum=COALESCE(NULLIF(excluded.stratum, 'mid'), candidates.stratum), "
                    "raw_text=COALESCE(NULLIF(excluded.raw_text, ''), candidates.raw_text), "
                    "title=COALESCE(excluded.title, candidates.title), "
                    "score=COALESCE(excluded.score, candidates.score), rank=COALESCE(excluded.rank, candidates.rank), "
                    "meta_json=COALESCE(excluded.meta_json, candidates.meta_json)",
                    (run_id, str(cid), arm, stratum, str(raw_text), cand.get("title"),
                     cand.get("score"), cand.get("rank"), _jd(cand.get("meta")), _now())
                )
            ax_schemas = bundle.get("axis_schemas") or bundle.get("axes")
            if isinstance(ax_schemas, dict):
                items = []
                for name, sch in ax_schemas.items():
                    d = dict(sch) if isinstance(sch, dict) else {"description": str(sch)}
                    d.setdefault("axis_name", name)
                    items.append(d)
            elif isinstance(ax_schemas, list):
                items = ax_schemas
            else:
                items = []
            for sch in items:
                if not isinstance(sch, dict):
                    continue
                axis_name = self._first(sch, "axis_name", "name", "id")
                if not axis_name:
                    continue
                c.execute(
                    "INSERT INTO axis_schemas (run_id, axis_name, description, units, weight, meta_json) "
                    "VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(run_id, axis_name) DO UPDATE SET description=excluded.description, "
                    "units=excluded.units, weight=excluded.weight, meta_json=excluded.meta_json",
                    (run_id, str(axis_name), sch.get("description"), sch.get("units"),
                     sch.get("weight"), _jd(sch.get("meta")))
                )
            cax = bundle.get("candidate_axes")
            if isinstance(cax, list):
                for ax in cax:
                    if not isinstance(ax, dict):
                        continue
                    cid = self._first(ax, "candidate_id", "candidate", "id")
                    axis_name = self._first(ax, "axis_name", "axis", "name")
                    if not cid or not axis_name:
                        continue
                    c.execute(
                        "INSERT INTO candidate_axes (run_id, candidate_id, axis_name, value, score, meta_json) "
                        "VALUES (?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(run_id, candidate_id, axis_name) DO UPDATE SET value=excluded.value, "
                        "score=excluded.score, meta_json=excluded.meta_json",
                        (run_id, str(cid), str(axis_name), ax.get("value"), ax.get("score"), _jd(ax.get("meta")))
                    )
            for cl in (bundle.get("clusters") or []):
                if not isinstance(cl, dict):
                    continue
                cid = self._first(cl, "candidate_id", "candidate")
                cluster_id = self._first(cl, "cluster_id", "cluster", "id")
                if not cid or not cluster_id:
                    continue
                c.execute(
                    "INSERT INTO clusters (run_id, candidate_id, cluster_id, label, meta_json) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(run_id, candidate_id, cluster_id) DO UPDATE SET label=excluded.label, meta_json=excluded.meta_json",
                    (run_id, str(cid), str(cluster_id), cl.get("label"), _jd(cl.get("meta")))
                )
            for dm in (bundle.get("drift_metrics") or []):
                if isinstance(dm, dict):
                    axis_name = self._first(dm, "axis_name", "axis", "name")
                    if not axis_name:
                        continue
                    value = self._first(dm, "value", "drift", "drift_score", "score")
                    metric = dm.get("metric") or dm.get("type") or "drift"
                    c.execute(
                        "INSERT INTO drift_metrics (run_id, axis_name, metric, value, meta_json, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(run_id, axis_name) DO UPDATE SET metric=excluded.metric, value=excluded.value, "
                        "meta_json=excluded.meta_json, created_at=excluded.created_at",
                        (run_id, str(axis_name), metric, value, _jd(dm.get("meta")), _now())
                    )
                elif isinstance(dm, (tuple, list)) and len(dm) >= 2:
                    c.execute(
                        "INSERT INTO drift_metrics (run_id, axis_name, metric, value, meta_json, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(run_id, axis_name) DO UPDATE SET metric=excluded.metric, value=excluded.value, "
                        "meta_json=excluded.meta_json, created_at=excluded.created_at",
                        (run_id, str(dm[0]), "drift", dm[1], None, _now())
                    )
            for ver in (bundle.get("verifications") or []):
                if not isinstance(ver, dict):
                    continue
                cid = self._first(ver, "candidate_id", "candidate")
                if not cid:
                    continue
                verified = ver.get("verified")
                if isinstance(verified, bool):
                    verified = 1 if verified else 0
                c.execute(
                    "INSERT INTO verifications (run_id, candidate_id, verified, verifier, method, score, notes, meta_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(run_id, candidate_id) DO UPDATE SET verified=excluded.verified, verifier=excluded.verifier, "
                    "method=excluded.method, score=excluded.score, notes=excluded.notes, "
                    "meta_json=excluded.meta_json, created_at=excluded.created_at",
                    (run_id, str(cid), verified, ver.get("verifier"), ver.get("method"),
                     ver.get("score"), ver.get("notes"), _jd(ver.get("meta")), _now())
                )
            for art in (bundle.get("cad_artifacts") or []):
                if not isinstance(art, dict):
                    continue
                cid = self._first(art, "candidate_id", "candidate")
                artifact_id = self._first(art, "artifact_id", "id", "name")
                if not cid or not artifact_id:
                    continue
                c.execute(
                    "INSERT INTO cad_artifacts (run_id, candidate_id, artifact_id, artifact_type, path, content, meta_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(run_id, candidate_id, artifact_id) DO UPDATE SET artifact_type=excluded.artifact_type, "
                    "path=excluded.path, content=excluded.content, meta_json=excluded.meta_json, created_at=excluded.created_at",
                    (run_id, str(cid), str(artifact_id),
                     art.get("artifact_type") or art.get("type"), art.get("path"),
                     art.get("content"), _jd(art.get("meta")), _now())
                )
            for rt in (bundle.get("ratings") or []):
                if not isinstance(rt, dict):
                    continue
                cid = self._first(rt, "candidate_id", "candidate")
                if not cid:
                    continue
                rater = self._first(rt, "rater", "by") or "unknown"
                dimension = self._first(rt, "dimension", "axis") or "default"
                rating = self._first(rt, "rating", "score", "value")
                c.execute(
                    "INSERT INTO ratings (run_id, candidate_id, rater, dimension, rating, notes, meta_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(run_id, candidate_id, rater, dimension) DO UPDATE SET rating=excluded.rating, "
                    "notes=excluded.notes, meta_json=excluded.meta_json, created_at=excluded.created_at",
                    (run_id, str(cid), str(rater), str(dimension), rating, rt.get("notes"),
                     _jd(rt.get("meta")), _now())
                )
            c.commit()
        except Exception:
            c.rollback()
            raise
        return str(run_id)

    def _election_row(self, run_id: str, candidate_id: str) -> dict:
        r = self._conn.execute(
            "SELECT * FROM elections WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchone()
        if r is None:
            return {}
        d = dict(r)
        d["elected"] = bool(d["elected"])
        d["developed_before_impl"] = bool(d["developed_before_impl"])
        d["bypassed_development"] = bool(d["bypassed_development"])
        return d

    def set_election(self, run_id: str, candidate_id: str, elected: bool, *,
                     target_project: str = "", target_lane: str = "Development_Brief",
                     rationale: str = "", elected_by: str = "user",
                     implementation_status: str = "elected",
                     handoff_packet_path: str = "",
                     development_doc_path: str = "",
                     bypassed_development: bool | None = None,
                     outcome_notes: str = "") -> dict:
        c = self._conn_or_raise()
        if target_lane not in VALID_LANES:
            raise ValueError("invalid target_lane: %s" % target_lane)
        if implementation_status not in VALID_IMPL_STATUSES:
            raise ValueError("invalid implementation_status: %s" % implementation_status)
        row = c.execute(
            "SELECT 1 FROM candidates WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchone()
        if row is None:
            raise ValueError("candidate not found: (%s, %s)" % (run_id, candidate_id))
        existing_row = c.execute(
            "SELECT * FROM elections WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchone()
        existing = dict(existing_row) if existing_row else {}
        eff_dev_doc = development_doc_path or (existing.get("development_doc_path") or "")
        prior_dev = bool(existing.get("developed_before_impl")) or \
            (existing.get("implementation_status") in _DEV_STATUSES) or \
            bool(existing.get("development_doc_path"))
        if implementation_status in _DEV_STATUSES or bool(development_doc_path):
            dev_before = 1
            bypassed = 0
        elif implementation_status in _IMPL_EXECUTION_STATUSES:
            if bypassed_development is True:
                dev_before = 0
                bypassed = 1
            elif prior_dev:
                dev_before = 1
                bypassed = 0
            else:
                dev_before = 0
                bypassed = 1
        else:
            dev_before = 1 if prior_dev else 0
            bypassed = 1 if (bypassed_development is True or bool(existing.get("bypassed_development"))) else 0
        eff_handoff = handoff_packet_path or (existing.get("handoff_packet_path") or "")
        eff_outcome = outcome_notes or (existing.get("outcome_notes") or "")
        e = 1 if elected else 0
        now = _now()
        c.execute(
            "INSERT INTO elections (run_id, candidate_id, elected, target_project, target_lane, rationale, "
            "elected_by, implementation_status, handoff_packet_path, development_doc_path, "
            "developed_before_impl, bypassed_development, outcome_notes, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(run_id, candidate_id) DO UPDATE SET elected=excluded.elected, "
            "target_project=excluded.target_project, target_lane=excluded.target_lane, "
            "rationale=excluded.rationale, elected_by=excluded.elected_by, "
            "implementation_status=excluded.implementation_status, "
            "handoff_packet_path=COALESCE(NULLIF(excluded.handoff_packet_path, ''), elections.handoff_packet_path), "
            "development_doc_path=COALESCE(NULLIF(excluded.development_doc_path, ''), elections.development_doc_path), "
            "developed_before_impl=excluded.developed_before_impl, "
            "bypassed_development=excluded.bypassed_development, "
            "outcome_notes=COALESCE(NULLIF(excluded.outcome_notes, ''), elections.outcome_notes), "
            "updated_at=excluded.updated_at",
            (run_id, candidate_id, e, target_project, target_lane, rationale,
             elected_by, implementation_status, eff_handoff, eff_dev_doc,
             dev_before, bypassed, eff_outcome, now)
        )
        c.commit()
        return self._election_row(run_id, candidate_id)

    def list_elections(self, elected_only: bool = True, target_project: str | None = None,
                       implementation_status: str | None = None,
                       bypassed_only: bool = False) -> list[dict]:
        c = self._conn_or_raise()
        q = "SELECT * FROM elections WHERE 1=1"
        params = []
        if elected_only:
            q += " AND elected=1"
        if target_project is not None:
            q += " AND target_project=?"
            params.append(target_project)
        if implementation_status is not None:
            q += " AND implementation_status=?"
            params.append(implementation_status)
        if bypassed_only:
            q += " AND bypassed_development=1"
        rows = c.execute(q, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["elected"] = bool(d["elected"])
            d["developed_before_impl"] = bool(d["developed_before_impl"])
            d["bypassed_development"] = bool(d["bypassed_development"])
            out.append(d)
        return out

    def import_ui_elections(self, payload: dict | list[dict]) -> int:
        c = self._conn_or_raise()
        if isinstance(payload, dict):
            base_run_id = payload.get("run_id")
            entries = payload.get("elections") or []
        elif isinstance(payload, list):
            base_run_id = None
            entries = payload
        else:
            raise ValueError("payload must be dict or list")
        count = 0
        for e in entries:
            if not isinstance(e, dict):
                continue
            run_id = e.get("run_id") or base_run_id
            candidate_id = self._first(e, "candidate_id", "id")
            if not run_id or not candidate_id:
                continue
            elected = e.get("elected")
            if elected is None:
                continue
            if isinstance(elected, str):
                elected = elected.strip().lower() in ("1", "true", "yes", "y")
            lane = e.get("target_lane") or "Development_Brief"
            bypassed = e.get("bypassed_development")
            if bypassed is None:
                bypassed = None
            else:
                if isinstance(bypassed, str):
                    bypassed = bypassed.strip().lower() in ("1", "true", "yes", "y")
            try:
                self.set_election(
                    str(run_id), str(candidate_id), bool(elected),
                    target_project=e.get("target_project") or "",
                    target_lane=lane,
                    rationale=e.get("rationale") or "",
                    elected_by=e.get("elected_by") or "user",
                    implementation_status=e.get("implementation_status") or "elected",
                    handoff_packet_path=e.get("handoff_packet_path") or "",
                    development_doc_path=e.get("development_doc_path") or "",
                    bypassed_development=bypassed,
                    outcome_notes=e.get("outcome_notes") or ""
                )
                count += 1
            except ValueError:
                continue
        return count

    def import_ui_ratings(self, payload: dict, *, rater: str = "user",
                          dimension: str = "overall") -> int:
        c = self._conn_or_raise()
        if not isinstance(payload, dict):
            raise ValueError("payload must be dict")
        run_id = payload.get("run_id")
        if not run_id:
            raise ValueError("run_id required")
        run_id = str(run_id)
        ratings = payload.get("ratings") or {}
        notes = payload.get("notes") or {}
        count = 0
        try:
            for cid, raw_score in ratings.items():
                if isinstance(raw_score, bool):
                    continue
                if not isinstance(raw_score, (int, float)):
                    continue
                cid = str(cid)
                row = c.execute(
                    "SELECT 1 FROM candidates WHERE run_id=? AND candidate_id=?",
                    (run_id, cid)
                ).fetchone()
                if row is None:
                    continue
                note = notes.get(cid, "") or ""
                c.execute(
                    "INSERT INTO ratings (run_id, candidate_id, rater, dimension, rating, notes, meta_json, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(run_id, candidate_id, rater, dimension) DO UPDATE SET "
                    "rating=excluded.rating, notes=excluded.notes, "
                    "meta_json=excluded.meta_json, created_at=excluded.created_at",
                    (run_id, cid, rater, dimension, raw_score, note, None, _now())
                )
                count += 1
            c.commit()
        except Exception:
            c.rollback()
            raise
        return count

    def _build_brief(self, packet: dict) -> str:
        lines = []
        lines.append("# Fuzzy Handoff Brief")
        lines.append("")
        p = packet["provenance"]
        lines.append("- Run: %s" % p.get("run_id"))
        lines.append("- Candidate: %s" % p.get("candidate_id"))
        lines.append("- Task: %s" % p.get("task_id"))
        lines.append("- Domain: %s" % p.get("domain"))
        lines.append("")
        dv = packet["decision_vector"]
        lines.append("## Decision Vector")
        lines.append("- Arm: %s" % dv.get("arm"))
        lines.append("- Stratum: %s" % dv.get("stratum"))
        lines.append("- Score: %s" % dv.get("score"))
        lines.append("- Rank: %s" % dv.get("rank"))
        lines.append("")
        lines.append("## Verbatim Candidate Text")
        lines.append("")
        lines.append(packet.get("verbatim_candidate_text") or "")
        lines.append("")
        dw = packet.get("drift_warnings") or {}
        if dw:
            lines.append("## Drift Warnings")
            for k, v in sorted(dw.items()):
                lines.append("- %s: %s" % (k, v))
            lines.append("")
        v = packet.get("verification")
        if v:
            lines.append("## Verification")
            lines.append("- Verified: %s" % v.get("verified"))
            lines.append("- Verifier: %s" % v.get("verifier"))
            lines.append("- Method: %s" % v.get("method"))
            lines.append("- Score: %s" % v.get("score"))
            lines.append("")
        cad = packet.get("cad_artifacts") or []
        if cad:
            lines.append("## CAD Artifacts")
            for a in cad:
                lines.append("- %s (%s) -> %s" % (
                    a.get("artifact_id"), a.get("artifact_type"), a.get("path")))
            lines.append("")
        sibs = packet.get("unmerged_sibling_sparks") or []
        if sibs:
            lines.append("## Unmerged Sibling Sparks")
            for s in sibs:
                lines.append("- %s [%s/%s]" % (
                    s.get("candidate_id"), s.get("arm"), s.get("stratum")))
            lines.append("")
        return "\n".join(lines)

    def export_handoff_packet(self, run_id: str, candidate_id: str,
                              output_dir: str | Path | None = None) -> dict:
        c = self._conn_or_raise()
        cand = c.execute(
            "SELECT * FROM candidates WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchone()
        if cand is None:
            raise ValueError("candidate not found: (%s, %s)" % (run_id, candidate_id))
        cand = dict(cand)
        run = c.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        run = dict(run) if run else {}
        task = {}
        if run.get("task_id"):
            tr = c.execute("SELECT * FROM tasks WHERE task_id=?", (run["task_id"],)).fetchone()
            if tr:
                task = dict(tr)
        ax_rows = c.execute(
            "SELECT * FROM candidate_axes WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchall()
        decision_vector = {
            "arm": cand["arm"],
            "stratum": cand["stratum"],
            "score": cand["score"],
            "rank": cand["rank"],
            "title": cand["title"],
            "axes": {
                r["axis_name"]: {"value": r["value"], "score": r["score"]}
                for r in ax_rows
            }
        }
        drift_rows = c.execute(
            "SELECT * FROM drift_metrics WHERE run_id=?", (run_id,)
        ).fetchall()
        drift_warnings = {
            r["axis_name"]: {"metric": r["metric"], "value": r["value"]}
            for r in drift_rows
        }
        vrow = c.execute(
            "SELECT * FROM verifications WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchone()
        verification = None
        if vrow is not None:
            verification = dict(vrow)
            if verification.get("verified") is not None:
                verification["verified"] = bool(verification["verified"])
            verification["meta"] = _jl(verification.pop("meta_json", None))
        cad_rows = c.execute(
            "SELECT * FROM cad_artifacts WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchall()
        cad_artifacts = []
        for r in cad_rows:
            a = dict(r)
            a["meta"] = _jl(a.pop("meta_json", None))
            cad_artifacts.append(a)
        sibs = c.execute(
            "SELECT candidate_id, arm, stratum, raw_text, title, score, rank "
            "FROM candidates WHERE run_id=? AND candidate_id!=?",
            (run_id, candidate_id)
        ).fetchall()
        unmerged = [dict(r) for r in sibs]
        ax_schema_rows = c.execute(
            "SELECT * FROM axis_schemas WHERE run_id=?", (run_id,)
        ).fetchall()
        hard_constraints = {
            r["axis_name"]: {
                "description": r["description"],
                "units": r["units"],
                "weight": r["weight"]
            }
            for r in ax_schema_rows
        }
        packet = {
            "schema_version": "1.0",
            "provenance": {
                "run_id": run_id,
                "candidate_id": candidate_id,
                "task_id": run.get("task_id"),
                "domain": run.get("domain") or task.get("domain") or "general",
                "generated_at": _now()
            },
            "hard_constraints": hard_constraints,
            "decision_vector": decision_vector,
            "drift_warnings": drift_warnings,
            "verification": verification,
            "cad_artifacts": cad_artifacts,
            "verbatim_candidate_text": cand["raw_text"],
            "unmerged_sibling_sparks": unmerged
        }
        if output_dir is not None:
            odir = Path(output_dir)
            odir.mkdir(parents=True, exist_ok=True)
            packet_path = odir / "handoff_packet.json"
            brief_path = odir / "handoff_brief.md"
            packet_path.write_bytes(
                json.dumps(packet, sort_keys=True, ensure_ascii=True, indent=2).encode("utf-8")
            )
            brief_path.write_bytes(self._build_brief(packet).encode("utf-8"))
            erow = c.execute(
                "SELECT 1 FROM elections WHERE run_id=? AND candidate_id=?",
                (run_id, candidate_id)
            ).fetchone()
            if erow is not None:
                c.execute(
                    "UPDATE elections SET handoff_packet_path=? WHERE run_id=? AND candidate_id=?",
                    (str(packet_path), run_id, candidate_id)
                )
                c.commit()
        return packet

    def export_development_brief(self, run_id: str, candidate_id: str,
                                 output_path: str | Path | None = None, *,
                                 target_project: str = "", rationale: str = "",
                                 elected_by: str = "user") -> tuple[str, Path | None]:
        c = self._conn_or_raise()
        cand_row = c.execute(
            "SELECT * FROM candidates WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchone()
        if cand_row is None:
            raise ValueError("candidate not found: (%s, %s)" % (run_id, candidate_id))
        cand = dict(cand_row)
        run_row = c.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        run = dict(run_row) if run_row else {}
        task = {}
        if run.get("task_id"):
            tr = c.execute("SELECT * FROM tasks WHERE task_id=?", (run["task_id"],)).fetchone()
            if tr:
                task = dict(tr)
        domain = run.get("domain") or task.get("domain") or "general"
        ax_rows = c.execute(
            "SELECT * FROM candidate_axes WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchall()
        axes = {
            r["axis_name"]: {"value": r["value"], "score": r["score"]}
            for r in ax_rows
        }
        ax_schema_rows = c.execute(
            "SELECT * FROM axis_schemas WHERE run_id=?", (run_id,)
        ).fetchall()
        drift_rows = c.execute(
            "SELECT * FROM drift_metrics WHERE run_id=?", (run_id,)
        ).fetchall()
        vrow = c.execute(
            "SELECT * FROM verifications WHERE run_id=? AND candidate_id=?",
            (run_id, candidate_id)
        ).fetchone()
        verification = None
        if vrow is not None:
            verification = dict(vrow)
            if verification.get("verified") is not None:
                verification["verified"] = bool(verification["verified"])
        raw_text = cand["raw_text"] or ""
        score = cand["score"] if cand["score"] is not None else ""
        rank = cand["rank"] if cand["rank"] is not None else ""
        created_at = _now()
        front = []
        front.append("---")
        front.append("type: idea-development")
        front.append("run_id: %s" % _yaml_scalar(run_id))
        front.append("candidate_id: %s" % _yaml_scalar(candidate_id))
        front.append("target_project: %s" % _yaml_scalar(target_project))
        front.append("status: in_development")
        front.append("created_at: %s" % _yaml_scalar(created_at))
        front.append("---")
        lines = []
        lines.extend(front)
        lines.append("")
        lines.append("# Idea Development Brief: %s" % candidate_id)
        lines.append("")
        lines.append("- Run: %s" % run_id)
        lines.append("- Task: %s" % (run.get("task_id") or ""))
        lines.append("- Domain: %s" % domain)
        lines.append("- Arm: %s" % cand.get("arm"))
        lines.append("- Stratum: %s" % cand.get("stratum"))
        lines.append("- Score: %s" % score)
        lines.append("")
        lines.append("## 1. Intact Candidate Proposal (Verbatim)")
        lines.append("")
        lines.append(raw_text)
        lines.append("")
        lines.append("## 2. Extracted Decision Vector & Verification")
        lines.append("")
        lines.append("- Arm: %s" % cand.get("arm"))
        lines.append("- Stratum: %s" % cand.get("stratum"))
        lines.append("- Score: %s" % score)
        lines.append("- Rank: %s" % rank)
        lines.append("- Title: %s" % (cand.get("title") or ""))
        if axes:
            lines.append("- Axes:")
            for name in sorted(axes.keys()):
                a = axes[name]
                lines.append("  - %s: value=%s, score=%s" % (name, a.get("value"), a.get("score")))
        if verification:
            lines.append("- Verification:")
            lines.append("  - Verified: %s" % verification.get("verified"))
            lines.append("  - Verifier: %s" % verification.get("verifier"))
            lines.append("  - Method: %s" % verification.get("method"))
            lines.append("  - Score: %s" % verification.get("score"))
        lines.append("")
        lines.append("## 3. Open Decisions & Drift Warnings")
        lines.append("")
        if ax_schema_rows:
            lines.append("Hard constraints (axis schemas):")
            for r in ax_schema_rows:
                lines.append("- %s (units=%s, weight=%s): %s" % (
                    r["axis_name"], r["units"], r["weight"], r["description"]))
            lines.append("")
        if drift_rows:
            lines.append("Drift warnings:")
            for r in drift_rows:
                lines.append("- %s: metric=%s, value=%s" % (
                    r["axis_name"], r["metric"], r["value"]))
            lines.append("")
        else:
            lines.append("No drift metrics recorded.")
            lines.append("")
        lines.append("## 4. Discussion & Refinement Notes")
        lines.append("")
        lines.append("- What scope/ambiguities need clarification before implementation?")
        lines.append("- Which constraints are hard vs negotiable?")
        lines.append("- What risks or failure modes must be addressed?")
        lines.append("- What is the minimal viable implementation path?")
        lines.append("- Are there sibling sparks worth merging?")
        lines.append("")
        lines.append("## 5. Implementation Readiness Gate")
        lines.append("")
        lines.append("- [ ] Constraints validated against axis schemas")
        lines.append("- [ ] Drift risks discussed and mitigated")
        lines.append("- [ ] Spec/intent agreed by stakeholders")
        lines.append("- [ ] Ready for Forge/CAD implementation")
        lines.append("")
        lines.append("## 6. High-Rated Unselected Candidates (Rating >= 4)")
        lines.append("")
        hr_rows = c.execute(
            "SELECT c.candidate_id, c.stratum, c.arm, c.raw_text, MAX(r.rating) AS max_rating "
            "FROM candidates c "
            "JOIN ratings r ON c.run_id=r.run_id AND c.candidate_id=r.candidate_id "
            "LEFT JOIN elections e ON c.run_id=e.run_id AND c.candidate_id=e.candidate_id "
            "WHERE c.run_id=? AND c.candidate_id!=? "
            "AND r.rating >= 4 "
            "AND COALESCE(e.implementation_status, '') NOT IN ('in_development', 'ready_for_impl') "
            "GROUP BY c.candidate_id, c.stratum, c.arm, c.raw_text "
            "ORDER BY max_rating DESC, c.candidate_id ASC",
            (run_id, candidate_id)
        ).fetchall()
        if hr_rows:
            lines.append("> _Preserved intact as high-rated runner-up context -- NOT blended into the primary proposal._")
            lines.append("")
            for hr in hr_rows:
                lines.append("### %s (Rating: %s/5 | Stratum: %s | Arm: %s)" % (
                    hr["candidate_id"], hr["max_rating"], hr["stratum"], hr["arm"]))
                note_rows = c.execute(
                    "SELECT notes FROM ratings WHERE run_id=? AND candidate_id=? "
                    "AND notes IS NOT NULL AND notes != ''",
                    (run_id, hr["candidate_id"])
                ).fetchall()
                for nr in note_rows:
                    if nr["notes"]:
                        lines.append("- Notes: %s" % nr["notes"])
                raw = hr["raw_text"] or ""
                if len(raw) > 650:
                    raw = raw[:650] + "..."
                lines.append("")
                lines.append(raw)
                lines.append("")
        else:
            lines.append("(none rated >= 4 outside development)")
            lines.append("")
        md_text = "\n".join(lines)
        out_p = None
        if output_path is not None:
            out_p = Path(output_path)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_bytes(md_text.encode("utf-8"))
            self.set_election(
                run_id, candidate_id, True,
                target_project=target_project,
                target_lane="Development_Brief",
                rationale=rationale,
                elected_by=elected_by,
                implementation_status="in_development",
                development_doc_path=str(out_p)
            )
        return (md_text, out_p)

    def get_development_feedback_summary(self, domain: str | None = None) -> dict:
        c = self._conn_or_raise()
        base = (
            "SELECT e.run_id, e.candidate_id, e.target_project, e.implementation_status, "
            "e.developed_before_impl, e.bypassed_development, e.rationale, e.outcome_notes, "
            "c.stratum "
            "FROM elections e JOIN candidates c "
            "ON e.run_id=c.run_id AND e.candidate_id=c.candidate_id "
            "JOIN runs r ON e.run_id=r.run_id "
        )
        params = []
        if domain is not None:
            base += "WHERE r.domain=? "
            params.append(domain)
        rows = c.execute(base, params).fetchall()
        in_dev = 0
        impl_via_dev = 0
        impl_bypass = 0
        shipped_via_dev = 0
        shipped_bypass = 0
        rej_drop_via_dev = 0
        rej_drop_bypass = 0
        bypassed_items = []
        for r in rows:
            dev_before = bool(r["developed_before_impl"])
            bypassed = bool(r["bypassed_development"])
            impl_status = r["implementation_status"]
            if impl_status in _DEV_STATUSES:
                in_dev += 1
            if impl_status in _IMPL_EXECUTION_STATUSES:
                if dev_before:
                    impl_via_dev += 1
                elif bypassed:
                    impl_bypass += 1
            if impl_status == "shipped":
                if dev_before:
                    shipped_via_dev += 1
                elif bypassed:
                    shipped_bypass += 1
            if impl_status in ("rejected", "dropped"):
                if dev_before:
                    rej_drop_via_dev += 1
                elif bypassed:
                    rej_drop_bypass += 1
            if bypassed:
                bypassed_items.append({
                    "run_id": r["run_id"],
                    "candidate_id": r["candidate_id"],
                    "target_project": r["target_project"],
                    "implementation_status": impl_status,
                    "stratum": r["stratum"],
                    "rationale": r["rationale"],
                    "outcome_notes": r["outcome_notes"],
                })
        return {
            "total_tracked": len(rows),
            "in_development_count": in_dev,
            "implemented_via_development_count": impl_via_dev,
            "implemented_bypassing_development_count": impl_bypass,
            "shipped_via_dev": shipped_via_dev,
            "shipped_bypass": shipped_bypass,
            "rejected_or_dropped_via_dev": rej_drop_via_dev,
            "rejected_or_dropped_bypass": rej_drop_bypass,
            "bypassed_items": bypassed_items,
        }

    def get_benchmark_summary(self, domain: str | None = None) -> dict:
        c = self._conn_or_raise()
        if domain is not None:
            total_runs = c.execute(
                "SELECT COUNT(*) FROM runs WHERE domain=?", [domain]
            ).fetchone()[0]
            total_candidates = c.execute(
                "SELECT COUNT(*) FROM candidates WHERE run_id IN "
                "(SELECT run_id FROM runs WHERE domain=?)", [domain]
            ).fetchone()[0]
            rows = c.execute(
                "SELECT c.arm, c.stratum, COUNT(*) FROM candidates c "
                "JOIN runs r ON c.run_id=r.run_id WHERE r.domain=? "
                "GROUP BY c.arm, c.stratum", [domain]
            ).fetchall()
            elected_count = c.execute(
                "SELECT COUNT(*) FROM elections WHERE elected=1 AND run_id IN "
                "(SELECT run_id FROM runs WHERE domain=?)", [domain]
            ).fetchone()[0]
            erows = c.execute(
                "SELECT c.stratum, COUNT(*) FROM elections e "
                "JOIN candidates c ON e.run_id=c.run_id AND e.candidate_id=c.candidate_id "
                "WHERE e.elected=1 AND c.run_id IN (SELECT run_id FROM runs WHERE domain=?) "
                "GROUP BY c.stratum", [domain]
            ).fetchall()
        else:
            total_runs = c.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
            total_candidates = c.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]
            rows = c.execute(
                "SELECT arm, stratum, COUNT(*) FROM candidates GROUP BY arm, stratum"
            ).fetchall()
            elected_count = c.execute(
                "SELECT COUNT(*) FROM elections WHERE elected=1"
            ).fetchone()[0]
            erows = c.execute(
                "SELECT c.stratum, COUNT(*) FROM elections e "
                "JOIN candidates c ON e.run_id=c.run_id AND e.candidate_id=c.candidate_id "
                "WHERE e.elected=1 GROUP BY c.stratum"
            ).fetchall()
        by_arm = {}
        by_stratum = {}
        for r in rows:
            a, s, cnt = r[0], r[1], r[2]
            by_arm[a] = by_arm.get(a, 0) + cnt
            by_stratum[s] = by_stratum.get(s, 0) + cnt
        elected_by_stratum = {r[0]: r[1] for r in erows}
        return {
            "total_runs": total_runs,
            "total_candidates": total_candidates,
            "by_arm": by_arm,
            "by_stratum": by_stratum,
            "elected_count": elected_count,
            "elected_by_stratum": elected_by_stratum,
            "development_feedback": self.get_development_feedback_summary(domain=domain),
        }

"""SQLite-cached OpenRouter semantic embedding provider for Fuzzy v0.3.

Uses OpenRouter `/api/v1/embeddings` (default `openai/text-embedding-3-small`)
with permanent SQLite caching in `<data_root>/fuzzy.sqlite` (`text_embeddings`)
and automatic fallback to pure-Python `embed_texts_local` when offline or when
no OpenRouter API key is available.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import os
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

try:
    from fuzzy.spark_core import embed_texts_local
except ImportError:  # pragma: no cover
    from spark_core import embed_texts_local

DEFAULT_EMBED_MODEL: str = "openai/text-embedding-3-small"
OPENROUTER_EMBED_URL: str = "https://openrouter.ai/api/v1/embeddings"

__all__ = [
    "DEFAULT_EMBED_MODEL",
    "OPENROUTER_EMBED_URL",
    "load_openrouter_api_key",
    "get_cached_embeddings",
    "embed_texts_openrouter_cached",
    "make_cached_embed_fn",
]


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _text_sha256(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 0.0 or not math.isfinite(norm):
        return [0.0] * len(vec)
    return [v / norm for v in vec]


def load_openrouter_api_key(
    explicit_key: str | None = None,
    key_env_file: str | Path | None = None,
) -> str:
    """Resolve OPENROUTER_API_KEY from argument, environment, FUZZY_KEYS_ENV, or ~/.fuzzy_keys.env."""
    if isinstance(explicit_key, str) and explicit_key.strip():
        return explicit_key.strip()
    env_val = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if env_val:
        return env_val
    candidates: list[Path] = []
    if key_env_file:
        candidates.append(Path(key_env_file).expanduser())
    env_path = os.environ.get("FUZZY_KEYS_ENV", "").strip()
    if env_path:
        candidates.append(Path(env_path).expanduser())
    candidates.append(Path.home() / ".fuzzy_keys.env")
    for key_file in candidates:
        if key_file.is_file():
            try:
                for line in key_file.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
                    s = line.strip()
                    if not s or s.startswith("#") or "=" not in s:
                        continue
                    k, v = s.split("=", 1)
                    if k.strip() == "OPENROUTER_API_KEY":
                        cleaned = v.strip().strip('"').strip("'")
                        if cleaned:
                            return cleaned
            except OSError:
                pass
    return ""


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS text_embeddings ("
        "text_sha256 TEXT NOT NULL, "
        "model_id TEXT NOT NULL, "
        "dims INTEGER NOT NULL, "
        "vector_json TEXT NOT NULL, "
        "created_at TEXT NOT NULL, "
        "PRIMARY KEY (text_sha256, model_id))"
    )


def get_cached_embeddings(
    data_root: str | Path,
    hashes: list[str],
    model_id: str = DEFAULT_EMBED_MODEL,
) -> dict[str, list[float]]:
    """Load already-cached dense vectors from fuzzy.sqlite."""
    db_path = Path(data_root) / "fuzzy.sqlite"
    if not hashes or not db_path.is_file():
        return {}
    uniq = list(dict.fromkeys(hashes))
    found: dict[str, list[float]] = {}
    conn = sqlite3.connect(str(db_path))
    try:
        _ensure_table(conn)
        for i in range(0, len(uniq), 400):
            chunk = uniq[i : i + 400]
            ph = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"SELECT text_sha256, vector_json FROM text_embeddings "
                f"WHERE model_id = ? AND text_sha256 IN ({ph})",
                [model_id] + chunk,
            ).fetchall()
            for sha, vjson in rows:
                try:
                    vec = json.loads(vjson)
                    if isinstance(vec, list) and vec:
                        found[str(sha)] = [float(x) for x in vec]
                except (TypeError, ValueError):
                    continue
    finally:
        conn.close()
    return found


def _store_cached_embeddings(
    data_root: str | Path,
    vectors_by_sha: dict[str, list[float]],
    model_id: str,
) -> None:
    if not vectors_by_sha:
        return
    db_path = Path(data_root) / "fuzzy.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    ts = _now_iso()
    conn = sqlite3.connect(str(db_path))
    try:
        _ensure_table(conn)
        rows = [
            (sha, model_id, len(vec), json.dumps(vec, separators=(",", ":")), ts)
            for sha, vec in vectors_by_sha.items()
        ]
        conn.executemany(
            "INSERT OR REPLACE INTO text_embeddings "
            "(text_sha256, model_id, dims, vector_json, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _call_openrouter_embeddings(
    texts: list[str],
    api_key: str,
    model_id: str,
    timeout_s: float = 45.0,
) -> list[list[float]]:
    payload = json.dumps({
        "model": model_id,
        "input": [t if t.strip() else " " for t in texts],
    }).encode("utf-8")
    req = urllib.request.Request(
        OPENROUTER_EMBED_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/Gatorforgeai/Fuzzy",
            "X-Title": "Fuzzy Semantic Spark Clustering",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_snippet = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"OpenRouter embeddings HTTP {exc.code}: {err_snippet}") from None
    except Exception as exc:
        raise RuntimeError(f"OpenRouter embeddings request failed: {type(exc).__name__}") from None

    data = body.get("data")
    if not isinstance(data, list) or len(data) != len(texts):
        raise RuntimeError("OpenRouter embeddings returned unexpected data shape")
    data_sorted = sorted(data, key=lambda item: int(item.get("index", 0)))
    out: list[list[float]] = []
    for item in data_sorted:
        emb = item.get("embedding")
        if not isinstance(emb, list) or not emb:
            raise RuntimeError("OpenRouter embeddings item missing vector")
        out.append(_l2_normalize([float(x) for x in emb]))
    return out


def embed_texts_openrouter_cached(
    texts: list[str],
    data_root: str | Path,
    *,
    model_id: str = DEFAULT_EMBED_MODEL,
    api_key: str | None = None,
    batch_size: int = 64,
    timeout_s: float = 45.0,
    allow_fallback: bool = True,
    fetch_fn: Callable[[list[str], str, str, float], list[list[float]]] | None = None,
    allow_network: bool = True,
) -> tuple[list[Any], str]:
    """Return `(embeddings, backend_name)` using SQLite cache + OpenRouter API.

    If every text is already cached in `fuzzy.sqlite`, zero network calls occur.
    """
    if not texts:
        return [], f"openrouter:{model_id}"

    full_texts = [str(t or "") for t in texts]
    hashes = [_text_sha256(t) for t in full_texts]
    try:
        cached = get_cached_embeddings(data_root, hashes, model_id=model_id)
    except (OSError, sqlite3.Error):
        cached = {}

    missing_order: list[tuple[str, str]] = []
    seen_missing: set[str] = set()
    for sha, txt in zip(hashes, full_texts):
        if sha not in cached and sha not in seen_missing:
            seen_missing.add(sha)
            missing_order.append((sha, txt))

    if missing_order:
        key = load_openrouter_api_key(api_key)
        caller = fetch_fn or _call_openrouter_embeddings
        if (not allow_network and fetch_fn is None) or (not key and fetch_fn is None):
            if allow_fallback:
                return embed_texts_local(full_texts), "local_tfidf"
            raise RuntimeError("OPENROUTER_API_KEY unavailable for semantic embeddings")
        try:
            newly_fetched: dict[str, list[float]] = {}
            bs = max(1, int(batch_size))
            for i in range(0, len(missing_order), bs):
                batch = missing_order[i : i + bs]
                vecs = caller([t for _, t in batch], key, model_id, timeout_s)
                if len(vecs) != len(batch):
                    raise RuntimeError("Embedding batch length mismatch")
                for (sha, _), vec in zip(batch, vecs):
                    norm_v = _l2_normalize([float(x) for x in vec])
                    newly_fetched[sha] = norm_v
                    cached[sha] = norm_v
            _store_cached_embeddings(data_root, newly_fetched, model_id=model_id)
        except Exception:
            if allow_fallback:
                return embed_texts_local(full_texts), "local_tfidf"
            raise

    return [cached[sha] for sha in hashes], f"openrouter:{model_id}"


def make_cached_embed_fn(
    data_root: str | Path,
    *,
    model_id: str = DEFAULT_EMBED_MODEL,
    api_key: str | None = None,
    allow_fallback: bool = True,
    allow_network: bool = True,
    meta_out: dict[str, str] | None = None,
) -> Callable[[list[str]], list[Any]]:
    """Build an `embed_fn(texts)` callable compatible with `build_two_step_spark_report`."""
    def _embed(texts: list[str]) -> list[Any]:
        vecs, backend = embed_texts_openrouter_cached(
            texts,
            data_root,
            model_id=model_id,
            api_key=api_key,
            allow_fallback=allow_fallback,
            allow_network=allow_network,
        )
        if meta_out is not None:
            meta_out["embedding_backend"] = backend
        return vecs

    return _embed

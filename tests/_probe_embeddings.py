"""Deterministic offline probe for fuzzy/embeddings.py."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fuzzy.embeddings import (
    DEFAULT_EMBED_MODEL,
    embed_texts_openrouter_cached,
    load_openrouter_api_key,
    make_cached_embed_fn,
)


def main() -> int:
    calls = {"n": 0}

    def fake_fetch(texts: list[str], key: str, model_id: str, timeout_s: float) -> list[list[float]]:
        calls["n"] += 1
        return [[float(len(t) + 1), 1.0, 0.5] for t in texts]

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # 1. First call fetches and caches
        vecs1, b1 = embed_texts_openrouter_cached(
            ["Sleep timer fade", "Offline rewind 30s"],
            root,
            api_key="test-key",
            fetch_fn=fake_fetch,
        )
        assert len(vecs1) == 2 and b1 == f"openrouter:{DEFAULT_EMBED_MODEL}" and calls["n"] == 1

        # 2. Second identical call hits SQLite cache with ZERO fetch calls
        vecs2, b2 = embed_texts_openrouter_cached(
            ["Sleep timer fade", "Offline rewind 30s"],
            root,
            api_key="",
            allow_network=False,
            fetch_fn=fake_fetch,
        )
        assert calls["n"] == 1 and vecs1 == vecs2 and b2 == f"openrouter:{DEFAULT_EMBED_MODEL}"

        # 3. Offline uncached falls back cleanly to local_tfidf
        meta: dict[str, str] = {}
        fn = make_cached_embed_fn(root, api_key="", allow_network=False, allow_fallback=True, meta_out=meta)
        vecs3 = fn(["Brand new uncached idea"])
        assert len(vecs3) == 1 and meta.get("embedding_backend") == "local_tfidf"

    print("PROBE embeddings.py: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

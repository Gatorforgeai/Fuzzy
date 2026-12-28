"""Deterministic acceptance probe for fuzzy/baselines.py (FUZZY-F05-BASELINES)."""
from __future__ import annotations

import asyncio
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.baselines import (  # noqa: E402
    run_base_t0,
    run_creative_1shot,
    run_frontier_council,
    run_karpathy_council,
    run_same_pool_chair,
)


class MockClient:
    def __init__(self, degenerate_at_t0: set[str] | None = None) -> None:
        self.calls: list[dict] = []
        self.degenerate_at_t0 = degenerate_at_t0 or set()

    async def complete(
        self,
        model_id: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        seed: int | None = None,
        min_p: float | None = None,
    ) -> dict:
        self.calls.append({"model_id": model_id, "temperature": temperature})
        if model_id in self.degenerate_at_t0 and temperature == 0.0:
            txt = "   "
        else:
            txt = f"substantive response from {model_id} at T={temperature} with full architecture detail"
        return {
            "text": txt,
            "prompt_tokens": 10,
            "completion_tokens": 20,
            "latency_ms": 50,
            "model": model_id,
            "raw_finish_reason": "stop",
        }


async def run_checks() -> None:
    c = MockClient()
    b0 = await run_base_t0(c, "Design a focuser board", "M1")
    assert b0["arm"] == "base_t0" and b0["temperature"] == 0.0

    cr = await run_creative_1shot(c, "Design a focuser board", "M1")
    assert cr["arm"] == "creative_1shot" and cr["text"]

    # D12 Local Council: T=0.0 drafts by default, 3 drafts + 1 rank + 1 synth = 5 calls
    co = await run_karpathy_council(c, "Design a focuser board", ["M1", "M2", "M3"])
    assert co["arm"] == "council_3x1" and co["council_kind"] == "local"
    assert len(co.get("drafts", [])) == 3
    assert all(d["temperature"] == 0.0 and d["fallback_used"] is False for d in co["drafts"])

    # D12 T=0.0 -> T=0.1 degenerate fallback check (verifying BOTH attempts' tokens are summed!)
    c_fb = MockClient(degenerate_at_t0={"M2"})
    co_fb = await run_karpathy_council(c_fb, "Design a focuser board", ["M1", "M2", "M3"])
    m2_draft = [d for d in co_fb["drafts"] if d["model_id"] == "M2"][0]
    assert m2_draft["temperature"] == 0.1 and m2_draft["fallback_used"] is True
    assert "T=0.1" in m2_draft["text"]
    assert m2_draft["prompt_tokens"] == 20 and m2_draft["completion_tokens"] == 40
    # 6 total calls (3 drafts + 1 fallback + 1 rank + 1 synth) x 10pt / 20ct
    assert co_fb["prompt_tokens"] == 60 and co_fb["completion_tokens"] == 120

    # Invalid non-iterable model_ids in run_frontier_council MUST raise ValueError (not TypeError)
    for bad_ids in (None, 7, []):
        try:
            await run_frontier_council(c_fb, "Design a focuser board", bad_ids)  # type: ignore[arg-type]
            raise AssertionError(f"expected ValueError for model_ids={bad_ids!r}")
        except ValueError:
            pass

    # D12 Opt-in Frontier Council: 3 drafts + 3 independent peer rankers + 1 chairman = 7 calls
    c_fr = MockClient()
    fr = await run_frontier_council(c_fr, "Design a focuser board", ["F1", "F2", "F3"])
    assert fr["arm"] == "frontier_council" and fr["council_kind"] == "frontier"
    assert len(fr["drafts"]) == 3 and len(fr["peer_rankings"]) == 3
    assert len(c_fr.calls) == 7, f"expected 7 calls for 3-model Frontier Council, got {len(c_fr.calls)}"

    sp = await run_same_pool_chair(c, "Design a focuser board", ["Cand 1", "Cand 2"], "M1")
    assert sp["arm"] == "same_pool_chair" and sp["text"]

    print("VERDICT: PASS", len(c.calls))


if __name__ == "__main__":
    asyncio.run(run_checks())

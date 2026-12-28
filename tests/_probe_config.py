"""Deterministic acceptance probe for fuzzy/config.py (FUZZY-V20-CONFIG)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.config import (  # noqa: E402
    build_sampling_plan,
    load_config,
    resolve_auth_token,
    resolve_judge_token,
    select_model_roster,
    should_fallback_to_balanced,
)


def _tier_counts(draws):
    return {s: sum(1 for d in draws if d.stratum == s) for s in ("low", "mid", "high", "tail")}


def main() -> None:
    cfg = load_config(ROOT / "config.example.yaml")
    assert len(cfg.models) == 3, f"expected 3 models, got {len(cfg.models)}"
    assert cfg.frontier_judge is not None and cfg.frontier_judge.enabled is True

    # Ratified D8: Discovery nested slices 1/1/2/2 -> 1/2/4/5 -> 2/3/6/7 -> 2/4/8/10
    expected_discovery = {
        6: {"low": 1, "mid": 1, "high": 2, "tail": 2},
        12: {"low": 1, "mid": 2, "high": 4, "tail": 5},
        18: {"low": 2, "mid": 3, "high": 6, "tail": 7},
        24: {"low": 2, "mid": 4, "high": 8, "tail": 10},
    }
    p24 = build_sampling_plan(cfg, n_per_model=24, policy="ladder", base_seed=42)
    assert len(p24) == 72
    assert all(p.model_id == cfg.models[0].id for p in p24[:24])
    assert all(p.model_id == cfg.models[1].id for p in p24[24:48])
    assert all(p.model_id == cfg.models[2].id for p in p24[48:72])
    assert len({(p.model_id, p.seed) for p in p24}) == 72

    m0_24 = p24[:24]
    for n, exp in expected_discovery.items():
        pn = build_sampling_plan(cfg, n_per_model=n, policy="ladder", base_seed=42)
        m0_n = pn[:n]
        got = _tier_counts(m0_n)
        assert got == exp, f"Discovery N={n}: expected {exp}, got {got}"
        # Strict prefix nesting check (strata & seeds match prefix of N=24)
        assert [(d.stratum, d.seed, d.temperature) for d in m0_n] == [
            (d.stratum, d.seed, d.temperature) for d in m0_24[:n]
        ], f"Discovery N={n} is not a strict prefix of N=24"

    tail_draws = [p for p in p24 if p.stratum == "tail"]
    assert all(p.min_p is None and abs(p.temperature - 1.1) < 1e-6 for p in tail_draws)

    # Lower-temperature fallback allocation: Balanced 4/8/8/4
    pb24 = build_sampling_plan(cfg, n_per_model=24, policy="ladder", allocation="balanced", base_seed=42)
    assert _tier_counts(pb24[:24]) == {"low": 4, "mid": 8, "high": 8, "tail": 4}

    # Automatic fallback decision helper
    assert should_fallback_to_balanced(tail_defect_rate=0.45, y_tail=1.2, y_native=1.0) is True
    assert should_fallback_to_balanced(tail_defect_rate=0.15, y_tail=0.8, y_native=1.0) is True
    assert should_fallback_to_balanced(tail_defect_rate=0.15, y_tail=1.2, y_native=1.0) is False

    # Uniform policy check
    u_plan = build_sampling_plan(cfg, n_per_model=6, policy="uniform", base_seed=42)
    assert len(u_plan) == 18
    assert any(abs(p.temperature - 1.0) < 1e-6 for p in u_plan)

    # Token resolution (local + frontier judge)
    tok = resolve_auth_token(cfg, environ={"FUZZY_LOCAL_API_KEY": "local-secret"})
    assert tok == "local-secret"
    jtok = resolve_judge_token(cfg, environ={"FUZZY_FRONTIER_API_KEY": "judge-secret"})
    assert jtok == "judge-secret"

    # v2.2: Selectable model rosters (fast vs strong / frosty)
    cfg_fast = select_model_roster(cfg, "fast")
    cfg_strong = select_model_roster(cfg, "strong")
    cfg_frosty = select_model_roster(cfg, "frosty")
    assert [m.id for m in cfg_strong.models] == [m.id for m in cfg_frosty.models]
    assert [m.id for m in cfg_fast.models] != [m.id for m in cfg_strong.models]
    assert select_model_roster(cfg, None).models == cfg.models

    # v2.2.2 Forge-parity per-model options (queue_endpoint, num_ctx, max_tokens, think, system_prefix)
    from fuzzy.config import ModelSpec

    ms_openai = ModelSpec(
        id="fast-runner:48k",
        family="family-a",
        queue_endpoint="/v1/chat/completions",
        num_ctx=49152,
        max_tokens=24576,
        think=None,
        system_prefix="  Reasoning strength: 8.  ",
    )
    if ms_openai.queue_endpoint != "/v1/chat/completions":
        raise RuntimeError("queue_endpoint mismatch")
    if ms_openai.num_ctx != 49152 or ms_openai.max_tokens != 24576:
        raise RuntimeError("num_ctx/max_tokens mismatch")
    if ms_openai.think is not None:
        raise RuntimeError("think=None must stay None")
    if ms_openai.system_prefix != "Reasoning strength: 8.":
        raise RuntimeError("system_prefix not stripped cleanly")

    ms_default = ModelSpec(id="plain-model:latest", family="family-b")
    if ms_default.think is not False or ms_default.queue_endpoint is not None or ms_default.num_ctx is not None:
        raise RuntimeError("ModelSpec defaults broken")

    cfg_override = cfg.model_copy(deep=True)
    cfg_override.models = [ms_openai, ms_default]
    plan_ov = build_sampling_plan(cfg_override, n_per_model=6, policy="ladder", base_seed=7)
    if not all(d.max_tokens == 24576 for d in plan_ov[:6]):
        raise RuntimeError("per-model max_tokens override failed")
    if not all(d.max_tokens == cfg_override.sampling["concept_max_tokens"] for d in plan_ov[6:]):
        raise RuntimeError("fallback concept_max_tokens failed")

    # Invalid inputs fail closed
    for bad in (
        lambda: build_sampling_plan(cfg, n_per_model=0, policy="ladder"),
        lambda: build_sampling_plan(cfg, n_per_model=6, policy="ladder", allocation="invalid_mode"),
        lambda: select_model_roster(cfg, "nonexistent_roster"),
        lambda: ModelSpec(id="x", family="f", queue_endpoint="/bad/endpoint"),
        lambda: ModelSpec(id="x", family="f", num_ctx=True),
        lambda: ModelSpec(id="x", family="f", num_ctx=128),
        lambda: ModelSpec(id="x", family="f", max_tokens=False),
        lambda: ModelSpec(id="x", family="f", max_tokens=0),
        lambda: ModelSpec(id="x", family="f", think="false"),
    ):
        try:
            bad()
            raise RuntimeError("Expected ValueError")
        except ValueError:
            pass

    print("VERDICT: PASS", len(p24))


if __name__ == "__main__":
    main()

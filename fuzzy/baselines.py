import asyncio
import time
from typing import Any


def _validate_result(result: Any) -> None:
    if not isinstance(result, dict):
        raise ValueError(
            "client.complete() must return a dict, got " + type(result).__name__
        )
    if not isinstance(result.get("text"), str):
        raise ValueError(
            "client.complete() result must contain a 'text' key with a str value"
        )


def _extract_usage(result: dict) -> tuple[int, int, int]:
    pt = result.get("prompt_tokens", 0)
    ct = result.get("completion_tokens", 0)
    lat = result.get("latency_ms", 0)
    return (
        int(pt) if isinstance(pt, (int, float)) else 0,
        int(ct) if isinstance(ct, (int, float)) else 0,
        float(lat) if isinstance(lat, (int, float)) else 0.0,
    )


def _safe_model_id(model_id: str) -> str:
    if not isinstance(model_id, str) or not model_id.strip():
        raise ValueError("model_id must be a non-empty string")
    return model_id


def build_creative_1shot_messages(prompt: str) -> list[dict[str, str]]:
    system_msg = (
        "You are a creative brainstorming assistant. "
        "You will be given a task. Produce one main answer that is thorough "
        "and correct, followed by exactly 4 distinct unconventional alternatives "
        "that explore wildly different angles. "
        "Format your response as follows:\n\n"
        "MAIN ANSWER:\n(your primary response here)\n\n"
        "ALTERNATIVE 1:\n(unconventional take)\n\n"
        "ALTERNATIVE 2:\n(another unconventional take)\n\n"
        "ALTERNATIVE 3:\n(yet another unconventional take)\n\n"
        "ALTERNATIVE 4:\n(one more unconventional take)\n\n"
        "Be creative. Surprise yourself. Think outside conventional frameworks."
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": prompt},
    ]


def _build_base_t0_messages(prompt: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": "You are a helpful assistant. Answer the user's task directly and completely."},
        {"role": "user", "content": prompt},
    ]


def _build_ranking_messages(
    prompt: str,
    drafts: list[dict],
) -> list[dict[str, str]]:
    draft_block_parts = []
    for i, d in enumerate(drafts, start=1):
        draft_block_parts.append(
            "Draft {n}:\n{t}".format(n=i, t=d["text"])
        )
    draft_block = "\n\n".join(draft_block_parts)
    num_drafts = len(drafts)
    system_msg = (
        "You are a strict, anonymous quality-ranking judge. "
        "You will see the original task and {n} anonymized drafts. "
        "Your job is to rank the drafts from best to worst based on: "
        "(1) correctness and completeness, (2) clarity and usefulness, "
        "(3) creativity and insight. "
        "Output ONLY a JSON array of objects, sorted best-to-worst, "
        "each with keys 'rank' (1-based), 'draft_label' (integer matching "
        "the Draft N number), and 'reason' (one short sentence). "
        "Example: [{{\"rank\": 1, \"draft_label\": 3, \"reason\": \"Most thorough and clear.\"}}]".format(
            n=num_drafts
        )
    )
    user_msg = (
        "Original task:\n{p}\n\n---\n\n"
        "Anonymized drafts:\n{d}\n\n"
        "Rank all {n} drafts from best to worst. "
        "Output only the JSON array, no other text.".format(
            p=prompt, d=draft_block, n=num_drafts
        )
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


def _build_chairman_synthesis_messages(
    prompt: str,
    drafts: list[dict],
    rankings_text: str,
) -> list[dict[str, str]]:
    draft_block_parts = []
    for i, d in enumerate(drafts, start=1):
        draft_block_parts.append(
            "Draft {n}:\n{t}".format(n=i, t=d["text"])
        )
    draft_block = "\n\n".join(draft_block_parts)
    num_drafts = len(drafts)
    system_msg = (
        "You are the Chairman. You have the original task, "
        "{n} anonymized drafts from different models, and "
        "peer rankings from an anonymous judge. "
        "Your job is to synthesize the best possible final answer. "
        "Read all drafts carefully, consider the rankings, and produce "
        "a single cohesive, high-quality response that incorporates the "
        "strongest ideas from each draft. Be thorough and correct.".format(
            n=num_drafts
        )
    )
    user_msg = (
        "Original task:\n{p}\n\n---\n\n"
        "Drafts:\n{d}\n\n---\n\n"
        "Peer rankings:\n{r}\n\n"
        "Produce the final synthesized answer now.".format(
            p=prompt, d=draft_block, r=rankings_text
        )
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


def _build_synthesis_messages(
    prompt: str,
    candidate_texts: list[str],
) -> list[dict[str, str]]:
    candidate_block_parts = []
    for i, text in enumerate(candidate_texts, start=1):
        candidate_block_parts.append(
            "Candidate {n}:\n{t}".format(n=i, t=text)
        )
    candidate_block = "\n\n".join(candidate_block_parts)
    num_candidates = len(candidate_texts)
    system_msg = (
        "You are the Chairman. You will receive the original task and "
        "{n} candidate responses from different models. "
        "Your job is to synthesize the single best final answer by "
        "incorporating the strongest ideas from all candidates. "
        "Be thorough, correct, and clear.".format(n=num_candidates)
    )
    user_msg = (
        "Original task:\n{p}\n\n---\n\n"
        "Candidates:\n{c}\n\n"
        "Produce the final synthesized answer now.".format(
            p=prompt, c=candidate_block
        )
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]


async def run_base_t0(
    client: Any,
    prompt: str,
    model_id: str,
    max_tokens: int = 1500,
    seed: int = 20261221,
) -> dict:
    _safe_model_id(model_id)
    messages = _build_base_t0_messages(prompt)
    t0 = time.perf_counter()
    result = await client.complete(
        model_id=model_id,
        messages=messages,
        temperature=0.0,
        max_tokens=max_tokens,
        seed=seed,
        min_p=None,
    )
    latency_ms = (time.perf_counter() - t0) * 1000.0
    _validate_result(result)
    pt, ct, client_lat = _extract_usage(result)
    # Use client-reported latency if available, otherwise fall back to wall-clock.
    reported = client_lat > 0.0
    return {
        "arm": "base_t0",
        "candidate_id": "base_t0_0",
        "model_id": model_id,
        "temperature": 0.0,
        "text": result["text"],
        "prompt_tokens": pt,
        "completion_tokens": ct,
        "latency_ms": client_lat if reported else latency_ms,
    }


async def run_creative_1shot(
    client: Any,
    prompt: str,
    model_id: str,
    max_tokens: int = 1800,
    seed: int = 20261221,
) -> dict:
    _safe_model_id(model_id)
    messages = build_creative_1shot_messages(prompt)
    t0 = time.perf_counter()
    result = await client.complete(
        model_id=model_id,
        messages=messages,
        temperature=1.0,
        max_tokens=max_tokens,
        seed=seed,
        min_p=None,
    )
    latency_ms = (time.perf_counter() - t0) * 1000.0
    _validate_result(result)
    pt, ct, client_lat = _extract_usage(result)
    reported = client_lat > 0.0
    return {
        "arm": "creative_1shot",
        "candidate_id": "creative_1shot_0",
        "model_id": model_id,
        "temperature": 1.0,
        "text": result["text"],
        "prompt_tokens": pt,
        "completion_tokens": ct,
        "latency_ms": client_lat if reported else latency_ms,
    }


async def _complete_council_draft(
    client: Any,
    model_id: str,
    draft_msgs: list[dict[str, str]],
    max_tokens: int,
    seed: int,
    draft_temperature: float,
    fallback_temperature: float | None,
    min_draft_chars: int,
) -> tuple[dict, float, bool, int, int, float]:
    """Generate one Council draft at draft_temperature (default T=0.0 per D12),
    retrying once at fallback_temperature (default T=0.1) if the response is
    empty or degenerate (< min_draft_chars stripped characters). Returns
    (chosen_result, used_temp, fallback_used, sum_pt, sum_ct, sum_lat)."""
    t0 = time.perf_counter()
    result = await client.complete(
        model_id=model_id,
        messages=draft_msgs,
        temperature=draft_temperature,
        max_tokens=max_tokens,
        seed=seed,
        min_p=None,
    )
    wall_lat0 = (time.perf_counter() - t0) * 1000.0
    _validate_result(result)
    pt0, ct0, client_lat0 = _extract_usage(result)
    sum_pt = pt0
    sum_ct = ct0
    sum_lat = client_lat0 if client_lat0 > 0.0 else wall_lat0
    used_temp = draft_temperature
    fallback_used = False

    if (
        len(result["text"].strip()) < min_draft_chars
        and fallback_temperature is not None
        and fallback_temperature != draft_temperature
    ):
        t1 = time.perf_counter()
        retry_res = await client.complete(
            model_id=model_id,
            messages=draft_msgs,
            temperature=fallback_temperature,
            max_tokens=max_tokens,
            seed=seed,
            min_p=None,
        )
        wall_lat1 = (time.perf_counter() - t1) * 1000.0
        _validate_result(retry_res)
        pt1, ct1, client_lat1 = _extract_usage(retry_res)
        sum_pt += pt1
        sum_ct += ct1
        sum_lat += client_lat1 if client_lat1 > 0.0 else wall_lat1
        if len(retry_res["text"].strip()) >= len(result["text"].strip()):
            result = retry_res
            used_temp = fallback_temperature
            fallback_used = True
    return result, used_temp, fallback_used, sum_pt, sum_ct, sum_lat


async def run_karpathy_council(
    client: Any,
    prompt: str,
    model_ids: list[str],
    chairman_model_id: str | None = None,
    max_tokens: int = 1500,
    seed: int = 20261221,
    *,
    draft_temperature: float = 0.0,
    fallback_temperature: float | None = 0.1,
    min_draft_chars: int = 20,
    peer_rankers: list[str] | None = None,
    council_kind: str = "local",
) -> dict:
    if not model_ids or not isinstance(model_ids, list):
        raise ValueError("model_ids must be a non-empty list")
    for mid in model_ids:
        _safe_model_id(mid)
    if chairman_model_id is None:
        chairman_model_id = model_ids[0]
    _safe_model_id(chairman_model_id)
    if council_kind not in ("local", "frontier"):
        raise ValueError("council_kind must be 'local' or 'frontier'")
    if peer_rankers is not None:
        if not isinstance(peer_rankers, list) or not peer_rankers:
            raise ValueError("peer_rankers must be a non-empty list when provided")
        for rmid in peer_rankers:
            _safe_model_id(rmid)

    # Phase 1: Generate one draft per model (D12: T=0.0 with T=0.1 degenerate fallback)
    draft_msgs = _build_base_t0_messages(prompt)
    drafts: list[dict] = []
    total_pt = 0
    total_ct = 0
    total_lat = 0.0

    for i, mid in enumerate(model_ids):
        result, used_temp, fb_used, pt, ct, effective_lat = await _complete_council_draft(
            client,
            mid,
            draft_msgs,
            max_tokens,
            seed,
            draft_temperature,
            fallback_temperature,
            max(0, int(min_draft_chars)),
        )
        total_pt += pt
        total_ct += ct
        total_lat += effective_lat
        drafts.append({
            "draft_id": i + 1,
            "model_id": mid,
            "temperature": used_temp,
            "fallback_used": fb_used,
            "text": result["text"],
            "prompt_tokens": pt,
            "completion_tokens": ct,
            "latency_ms": effective_lat,
        })

    # Phase 2: Peer-ranking with anonymous labels (1 chairman ranker by default, or N independent peer_rankers for 7-call D12)
    ranking_msgs = _build_ranking_messages(prompt, drafts)
    ranker_ids = list(peer_rankers) if peer_rankers is not None else [chairman_model_id]
    peer_rankings_list: list[dict] = []
    for rmid in ranker_ids:
        t0 = time.perf_counter()
        rank_result = await client.complete(
            model_id=rmid,
            messages=ranking_msgs,
            temperature=0.0,
            max_tokens=max_tokens,
            seed=seed,
            min_p=None,
        )
        rank_lat = (time.perf_counter() - t0) * 1000.0
        _validate_result(rank_result)
        rpt, rct, r_client_lat = _extract_usage(rank_result)
        r_reported = r_client_lat > 0.0
        r_effective = r_client_lat if r_reported else rank_lat
        total_pt += rpt
        total_ct += rct
        total_lat += r_effective
        peer_rankings_list.append({
            "ranker_model_id": rmid,
            "text": rank_result["text"],
            "prompt_tokens": rpt,
            "completion_tokens": rct,
            "latency_ms": r_effective,
        })

    if len(peer_rankings_list) == 1:
        rankings_text = peer_rankings_list[0]["text"]
    else:
        rankings_text = "\n\n".join(
            f"Ranker {idx}:\n{item['text']}"
            for idx, item in enumerate(peer_rankings_list, start=1)
        )

    # Phase 3: Chairman synthesis
    synthesis_msgs = _build_chairman_synthesis_messages(
        prompt, drafts, rankings_text
    )
    t0 = time.perf_counter()
    synth_result = await client.complete(
        model_id=chairman_model_id,
        messages=synthesis_msgs,
        temperature=0.0,
        max_tokens=max_tokens,
        seed=seed,
        min_p=None,
    )
    synth_lat = (time.perf_counter() - t0) * 1000.0
    _validate_result(synth_result)
    spt, sct, s_client_lat = _extract_usage(synth_result)
    s_reported = s_client_lat > 0.0
    s_effective = s_client_lat if s_reported else synth_lat
    total_pt += spt
    total_ct += sct
    total_lat += s_effective

    return {
        "arm": "frontier_council" if council_kind == "frontier" else "council_3x1",
        "council_kind": council_kind,
        "candidate_id": "frontier_council_0" if council_kind == "frontier" else "council_0",
        "model_id": chairman_model_id,
        "temperature": 0.0,
        "draft_temperature": draft_temperature,
        "text": synth_result["text"],
        "prompt_tokens": total_pt,
        "completion_tokens": total_ct,
        "latency_ms": total_lat,
        "drafts": drafts,
        "rankings": rankings_text,
        "peer_rankings": peer_rankings_list,
    }


async def run_frontier_council(
    client: Any,
    prompt: str,
    model_ids: list[str],
    chairman_model_id: str | None = None,
    max_tokens: int = 1500,
    seed: int = 20261221,
    *,
    draft_temperature: float = 0.0,
    fallback_temperature: float | None = 0.1,
    min_draft_chars: int = 20,
    peer_rankers: list[str] | None = None,
) -> dict:
    """Strictly opt-in Frontier Council baseline (Paper v2.2.2 D12)."""
    if not isinstance(model_ids, list) or not model_ids:
        raise ValueError("model_ids must be a non-empty list")
    return await run_karpathy_council(
        client,
        prompt,
        model_ids,
        chairman_model_id=chairman_model_id,
        max_tokens=max_tokens,
        seed=seed,
        draft_temperature=draft_temperature,
        fallback_temperature=fallback_temperature,
        min_draft_chars=min_draft_chars,
        peer_rankers=peer_rankers if peer_rankers is not None else list(model_ids),
        council_kind="frontier",
    )


async def run_same_pool_chair(
    client: Any,
    prompt: str,
    candidate_texts: list[str],
    chairman_model_id: str,
    max_tokens: int = 1500,
    seed: int = 20261221,
) -> dict:
    if not candidate_texts or not isinstance(candidate_texts, list):
        raise ValueError("candidate_texts must be a non-empty list")
    _safe_model_id(chairman_model_id)
    for i, ct in enumerate(candidate_texts):
        if not isinstance(ct, str):
            raise ValueError(
                "candidate_texts[{i}] must be a string".format(i=i)
            )

    synthesis_msgs = _build_synthesis_messages(prompt, candidate_texts)
    t0 = time.perf_counter()
    result = await client.complete(
        model_id=chairman_model_id,
        messages=synthesis_msgs,
        temperature=0.0,
        max_tokens=max_tokens,
        seed=seed,
        min_p=None,
    )
    latency_ms = (time.perf_counter() - t0) * 1000.0
    _validate_result(result)
    pt, ct_count, client_lat = _extract_usage(result)
    reported = client_lat > 0.0

    return {
        "arm": "same_pool_chair",
        "candidate_id": "same_pool_chair_0",
        "model_id": chairman_model_id,
        "temperature": 0.0,
        "text": result["text"],
        "prompt_tokens": pt,
        "completion_tokens": ct_count,
        "latency_ms": client_lat if reported else latency_ms,
    }

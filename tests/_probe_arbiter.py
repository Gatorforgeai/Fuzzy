"""Deterministic acceptance probe for fuzzy/arbiter.py (FUZZY-V21-ARBITER)."""
from __future__ import annotations

import asyncio
import pathlib
import sys

import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fuzzy.arbiter import ArbiterClient, ArbiterError, FrontierJudgeClient, build_judge_client  # noqa: E402
from fuzzy.config import load_config  # noqa: E402


async def run_checks() -> None:
    cfg = load_config(ROOT / "config.example.yaml")

    # 1. Verify zero hardcoded private ports in arbiter.py source
    src = (ROOT / "fuzzy" / "arbiter.py").read_text(encoding="utf-8")
    p_queue, p_lanes = "189" + "51", "189" + "50"
    assert p_queue not in src and p_lanes not in src, "private ports must not be hardcoded in arbiter.py"

    # 2. Standard OpenAI /models health check when queue URLs are empty
    def ok_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "qwen2.5:14b"}]})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2},
            },
        )

    client = ArbiterClient(cfg, auth_token="secret-xyz-999", transport=httpx.MockTransport(ok_handler))
    health = await client.check_health()
    assert health.lanes_ok and health.queue_ok and health.available_slots == cfg.endpoint.parallel_slots

    # 2b. Malformed local /models JSON or non-dict must fail health cleanly
    bad_json_client = ArbiterClient(
        cfg,
        auth_token="tok",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text="<html>not json</html>")),
    )
    bad_h1 = await bad_json_client.check_health()
    if bad_h1.lanes_ok or bad_h1.queue_ok or bad_h1.available_slots != 0:
        raise RuntimeError(f"malformed /models JSON should fail health: {bad_h1}")

    bad_list_client = ArbiterClient(
        cfg,
        auth_token="tok",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=["not", "a", "dict"])),
    )
    bad_h2 = await bad_list_client.check_health()
    if bad_h2.lanes_ok or bad_h2.queue_ok or bad_h2.available_slots != 0:
        raise RuntimeError(f"non-dict /models JSON should fail health: {bad_h2}")

    res = await client.complete(
        model_id="qwen2.5:14b",
        messages=[{"role": "user", "content": "hi"}],
        temperature=0.2,
        max_tokens=32,
        seed=1,
    )
    assert res["text"] == "ok" and res["completion_tokens"] == 2

    # 3. Queue-adapter auto-detection + live arbiter JSON schema (scheduler.arbiter_lanes.forge_capacity)
    def queue_health_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/api/lanes"):
            return httpx.Response(200, json={"state_code": "free", "forge_capacity": 6, "faulted": False})
        if req.url.path.endswith("/api/queue/status"):
            return httpx.Response(
                200,
                json={
                    "counts": {"pending": 0, "running": 0},
                    "scheduler": {
                        "alive": True,
                        "scheduler_fault": None,
                        "arbiter_lanes": {"forge_capacity": 6, "state_code": "free"},
                    },
                },
            )
        return ok_handler(req)

    q_cfg = cfg.model_copy(deep=True)
    q_cfg.endpoint.api_mode = "auto"
    q_cfg.endpoint.arbiter_lanes_url = "http://127.0.0.1:9998/api/lanes"
    q_cfg.endpoint.queue_status_url = "http://127.0.0.1:9999/api/queue/status"
    q_client = ArbiterClient(q_cfg, auth_token="tok", transport=httpx.MockTransport(queue_health_handler))
    assert q_client._use_queue_mode() is True
    q_health = await q_client.check_health()
    assert q_health.lanes_ok and q_health.queue_ok and q_health.available_slots == 6 and q_health.scheduler_alive, f"bad queue health: {q_health}"

    # 4. 401 raises ArbiterError and redacts secret
    def err_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized secret-xyz-999"})

    err_client = ArbiterClient(cfg, auth_token="secret-xyz-999", transport=httpx.MockTransport(err_handler))
    try:
        await err_client.complete("qwen2.5:14b", [{"role": "user", "content": "hi"}], 0.2, 32)
        raise AssertionError("HTTP 401 must raise ArbiterError")
    except ArbiterError as exc:
        assert exc.status_code == 401
        assert "secret-xyz-999" not in str(exc)

    # 5. FrontierJudgeClient (Ratified D9) with cumulative token accounting & secret redaction
    judge = build_judge_client(cfg, auth_token="frontier-secret-abc", transport=httpx.MockTransport(ok_handler))
    assert isinstance(judge, FrontierJudgeClient)
    assert "frontier-secret-abc" not in repr(judge)
    jres = await judge.complete([{"role": "user", "content": "extract"}], temperature=0.1, max_tokens=256)
    assert jres["text"] == "ok"
    assert judge.usage["calls"] == 1 and judge.usage["prompt_tokens"] == 5 and judge.usage["completion_tokens"] == 2

    # 6. FUZZY-DEF-01: FrontierJudgeClient HTTP 429 polite retry/backoff + Retry-After parsing (numeric + HTTP-date)
    import datetime
    import email.utils

    delay_probe = FrontierJudgeClient("https://example.invalid/v1", "test-judge", retry_backoff_base=2.0)
    assert abs(delay_probe._compute_retry_delay(0, "7.5") - 7.5) < 1e-9
    assert abs(delay_probe._compute_retry_delay(0, "999") - 60.0) < 1e-9
    assert abs(delay_probe._compute_retry_delay(2, None) - 8.0) < 1e-9
    future_hdr = email.utils.format_datetime(
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=25),
        usegmt=True,
    )
    future_delay = delay_probe._compute_retry_delay(0, future_hdr)
    if not (15.0 <= future_delay <= 30.0):
        raise RuntimeError(f"HTTP-date Retry-After future mismatch: {future_delay}")
    far_future_hdr = email.utils.format_datetime(
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=300),
        usegmt=True,
    )
    if abs(delay_probe._compute_retry_delay(0, far_future_hdr) - 60.0) > 1e-9:
        raise RuntimeError("HTTP-date Retry-After did not clamp to 60.0")
    past_hdr = email.utils.format_datetime(
        datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=30),
        usegmt=True,
    )
    if delay_probe._compute_retry_delay(0, past_hdr) != 0.0:
        raise RuntimeError("Past HTTP-date Retry-After must clamp to 0.0")

    attempts = {"count": 0}

    def retry_429_handler(req: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] <= 2:
            return httpx.Response(429, headers={"Retry-After": "1"}, json={"error": "rate_limited"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "recovered"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7},
            },
        )

    j_retry = FrontierJudgeClient(
        "https://example.invalid/v1",
        "test-judge",
        auth_token="secret-429-tok",
        transport=httpx.MockTransport(retry_429_handler),
        max_retries=3,
        retry_backoff_base=0.0,
    )
    r_ok = await j_retry.complete([{"role": "user", "content": "go"}])
    assert r_ok["text"] == "recovered" and attempts["count"] == 3
    assert j_retry.usage["calls"] == 1 and j_retry.usage["prompt_tokens"] == 11 and j_retry.usage["completion_tokens"] == 7

    def always_429(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "still rate limited secret-429-tok"})

    j_exhaust = FrontierJudgeClient(
        "https://example.invalid/v1",
        "test-judge",
        auth_token="secret-429-tok",
        transport=httpx.MockTransport(always_429),
        max_retries=2,
        retry_backoff_base=0.0,
    )
    try:
        await j_exhaust.complete([{"role": "user", "content": "go"}])
        raise AssertionError("Exhausted 429 must raise ArbiterError")
    except ArbiterError as exc:
        assert exc.status_code == 429 and exc.retryable is True
        assert "secret-429-tok" not in str(exc)

    # 7. Paper v2.1 §3.6: Ollama /api/ps 100% GPU residency check (full GPU, partial offload, non-Ollama 404)
    def ps_full_gpu(req: httpx.Request) -> httpx.Response:
        assert req.url.path.endswith("/api/ps")
        return httpx.Response(200, json={"models": [{"name": "qwen:14b", "size": 1000, "size_vram": 1000}]})

    c_full = ArbiterClient(cfg, auth_token="tok", transport=httpx.MockTransport(ps_full_gpu))
    res_full = await c_full.check_gpu_residency()
    assert res_full["checked"] is True and res_full["all_gpu"] is True and len(res_full["models"]) == 1

    def ps_offload(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "big:32b", "size": 2000, "size_vram": 1400}]})

    c_off = ArbiterClient(cfg, auth_token="tok", transport=httpx.MockTransport(ps_offload))
    res_off = await c_off.check_gpu_residency()
    assert res_off["checked"] is True and res_off["all_gpu"] is False and res_off["models"][0]["gpu_pct"] == 70.0

    def ps_404(req: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="not ollama")

    c_404 = ArbiterClient(cfg, auth_token="tok", transport=httpx.MockTransport(ps_404))
    res_404 = await c_404.check_gpu_residency()
    assert res_404["checked"] is False and res_404["all_gpu"] is False

    # 8. Forge-parity queue routing: num_ctx (32K/48K), think omission, system_prefix, /v1/chat/completions
    import json
    from fuzzy.config import ModelSpec

    captured: list[dict] = []

    def parity_queue_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/api/queue/submit"):
            body = json.loads(req.content.decode("utf-8"))
            job = body["jobs"][0]
            captured.append(job)
            return httpx.Response(202, json={"jobs": [{"id": f"job-{len(captured)}"}]})
        if "/api/queue/jobs/" in req.url.path and req.url.path.endswith("/wait"):
            last = captured[-1]
            if last["endpoint"] == "/v1/chat/completions":
                return httpx.Response(
                    200,
                    json={
                        "status": "done",
                        "result": {
                            "model": last["model"],
                            "choices": [{"message": {"content": "openai-queue-ok"}, "finish_reason": "stop"}],
                            "usage": {"prompt_tokens": 17, "completion_tokens": 9},
                        },
                    },
                )
            return httpx.Response(
                200,
                json={
                    "status": "done",
                    "result": {
                        "model": last["model"],
                        "message": {"content": "ollama-queue-ok"},
                        "prompt_eval_count": 13,
                        "eval_count": 6,
                        "done_reason": "stop",
                    },
                },
            )
        return httpx.Response(404)

    p_cfg = cfg.model_copy(deep=True)
    p_cfg.endpoint.api_mode = "queue"
    p_cfg.endpoint.base_url = "http://127.0.0.1:9999/v1"
    p_cfg.models = [
        ModelSpec(
            id="fast-openai-local",
            family="fam-a",
            queue_endpoint="/v1/chat/completions",
            num_ctx=49152,
            max_tokens=24576,
        ),
        ModelSpec(
            id="reasoner-48k:latest",
            family="fam-b",
            num_ctx=49152,
            think=None,
            system_prefix="Reasoning strength: 8.",
        ),
        ModelSpec(
            id="standard-32k:latest",
            family="fam-c",
        ),
    ]
    p_client = ArbiterClient(p_cfg, auth_token="tok", transport=httpx.MockTransport(parity_queue_handler))

    # 8a. /v1/chat/completions queue route
    r_oai = await p_client.complete(
        "fast-openai-local",
        [{"role": "user", "content": "design it"}],
        temperature=0.7,
        max_tokens=24576,
        seed=123,
    )
    if r_oai["text"] != "openai-queue-ok" or r_oai["prompt_tokens"] != 17 or r_oai["completion_tokens"] != 9:
        raise RuntimeError(f"bad openai queue result: {r_oai}")
    if captured[-1]["endpoint"] != "/v1/chat/completions" or captured[-1]["payload"]["stream"] is not False:
        raise RuntimeError(f"bad openai queue job: {captured[-1]}")

    # 8b. Ollama 48K model with think=None omitted and non-mutating idempotent system_prefix
    orig_msgs = [{"role": "system", "content": "You are a designer."}, {"role": "user", "content": "go"}]
    r_48k = await p_client.complete("reasoner-48k:latest", orig_msgs, temperature=0.7, max_tokens=16384)
    if orig_msgs[0]["content"] != "You are a designer.":
        raise RuntimeError("caller messages were mutated")
    if r_48k["text"] != "ollama-queue-ok" or r_48k["completion_tokens"] != 6:
        raise RuntimeError(f"bad ollama 48k result: {r_48k}")
    j48 = captured[-1]
    if "think" in j48["payload"]:
        raise RuntimeError("think key must be omitted when ModelSpec.think is None")
    if j48["payload"]["options"]["num_ctx"] != 49152:
        raise RuntimeError(f"expected num_ctx=49152, got {j48['payload']['options']}")
    if not j48["payload"]["messages"][0]["content"].startswith("Reasoning strength: 8.\n\n"):
        raise RuntimeError(f"system_prefix not prepended: {j48['payload']['messages'][0]}")

    # Idempotency check (prefix already present)
    pre_msgs = [{"role": "system", "content": "Reasoning strength: 8.\n\nStay crisp."}]
    await p_client.complete("reasoner-48k:latest", pre_msgs, temperature=0.2, max_tokens=1024)
    if captured[-1]["payload"]["messages"][0]["content"].count("Reasoning strength: 8.") != 1:
        raise RuntimeError("system_prefix duplicated")

    # 8c. Default 32K num_ctx + think=False on standard model; auto 48K on unlisted -48k model
    await p_client.complete("standard-32k:latest", [{"role": "user", "content": "hi"}], temperature=0.2, max_tokens=2048)
    j32 = captured[-1]
    if j32["payload"]["options"]["num_ctx"] != 32768 or j32["payload"].get("think") is not False:
        raise RuntimeError(f"bad 32k defaults: {j32['payload']}")
    await p_client.complete("unlisted-48k:latest", [{"role": "user", "content": "hi"}], temperature=0.2, max_tokens=2048)
    if captured[-1]["payload"]["options"]["num_ctx"] != 49152:
        raise RuntimeError("unlisted -48k model must default to 49152 num_ctx")

    print("VERDICT: PASS ok")


if __name__ == "__main__":
    asyncio.run(run_checks())

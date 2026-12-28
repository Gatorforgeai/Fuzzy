"""Arbiter preflight checker and bounded-concurrency client."""
from __future__ import annotations

import asyncio
import datetime
import email.utils
import math
import re
import time
import urllib.parse
from dataclasses import dataclass
from typing import NoReturn

import httpx

try:
    from fuzzy.config import FuzzyConfig, resolve_auth_token, resolve_judge_token
except ImportError:
    from config import FuzzyConfig, resolve_auth_token, resolve_judge_token


class ArbiterError(RuntimeError):
    """Raised on any fatal arbiter condition."""

    def __init__(self, status_code: int | None, retryable: bool, msg: str = "") -> None:
        super().__init__(msg)
        self.status_code = status_code
        self.retryable = retryable


@dataclass
class ArbiterHealth:
    lanes_ok: bool
    queue_ok: bool
    available_slots: int
    scheduler_alive: bool
    scheduler_fault: str | None
    detail: str


DEFAULT_LOCAL_CONTEXT = 32768
DEFAULT_LOCAL_48K_CONTEXT = 49152


def _safe_int(value: object) -> int:
    """Coerce arbitrary JSON values to int, defaulting to 0 on any failure."""
    if value is None or isinstance(value, bool):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return 0


def _apply_system_prefix(
    messages: list[dict[str, str]],
    prefix: str | None,
) -> list[dict[str, str]]:
    """Return a non-mutated copy of messages with optional system_prefix applied."""
    copied = [dict(m) for m in messages]
    if not isinstance(prefix, str):
        return copied
    clean = prefix.strip()
    if not clean:
        return copied
    clean_lower = clean.lower()
    first_sys_idx: int | None = None
    for idx, msg in enumerate(copied):
        if str(msg.get("role") or "").strip().lower() == "system":
            content = str(msg.get("content") or "")
            if clean_lower in content.lower():
                return copied
            if first_sys_idx is None:
                first_sys_idx = idx
    if first_sys_idx is not None:
        existing = str(copied[first_sys_idx].get("content") or "")
        copied[first_sys_idx]["content"] = f"{clean}\n\n{existing}" if existing else clean
    else:
        copied.insert(0, {"role": "system", "content": clean})
    return copied


def _resolve_num_ctx(model_id: str, spec: object | None) -> int:
    """Resolve Ollama context window matching local Forge defaults (48K for -48k models, else 32K)."""
    raw = getattr(spec, "num_ctx", None) if spec is not None else None
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 256:
        return raw
    if "-48k" in model_id.strip().lower():
        return DEFAULT_LOCAL_48K_CONTEXT
    return DEFAULT_LOCAL_CONTEXT


class ArbiterClient:
    """Read-only health probe + chat-completion POSTer."""

    def __init__(self, cfg: FuzzyConfig, auth_token: str | None = None, transport: object | None = None):
        self._cfg = cfg
        self._auth_token = auth_token if auth_token is not None else resolve_auth_token(cfg)
        self._transport = transport

    def __repr__(self) -> str:
        tok = "<masked>" if self._auth_token else "none"
        return self._redact(f"ArbiterClient(base={self._cfg.endpoint.base_url!r}, auth={tok})")

    def _headers(self) -> dict[str, str]:
        h: dict[str, str] = {}
        if self._auth_token:
            h["Authorization"] = f"Bearer {self._auth_token}"
        return h

    def _redact(self, msg: str) -> str:
        msg = re.sub(r"(?i)bearer\s+\S+", "Bearer <redacted>", msg)
        if self._auth_token and self._auth_token in msg:
            msg = msg.replace(self._auth_token, "<redacted>")
        return msg

    def _raise_transport(self, exc: Exception) -> NoReturn:
        raise ArbiterError(None, True, self._redact(str(exc))) from None

    def _use_queue_mode(self) -> bool:
        mode = str(getattr(self._cfg.endpoint, "api_mode", "auto") or "auto").strip().lower()
        if mode == "queue":
            return True
        if mode == "openai":
            return False
        # auto
        return "/api/queue" in (self._cfg.endpoint.queue_status_url or "")

    def _model_spec(self, model_id: str) -> object | None:
        target = model_id.strip()
        for m in getattr(self._cfg, "models", None) or ():
            if getattr(m, "id", None) == target:
                return m
        rosters = getattr(self._cfg, "model_rosters", None)
        if isinstance(rosters, dict):
            for roster_models in rosters.values():
                for m in roster_models or ():
                    if getattr(m, "id", None) == target:
                        return m
        return None

    async def check_health(self) -> ArbiterHealth:
        ep = self._cfg.endpoint

        # Standard local Ollama/vLLM/llama.cpp: no external arbiter URLs configured.
        if not ep.arbiter_lanes_url and not ep.queue_status_url:
            async with httpx.AsyncClient(timeout=ep.request_timeout_sec, transport=self._transport) as client:
                try:
                    r = await client.get(f"{ep.base_url.rstrip('/')}/models", headers=self._headers())
                except (httpx.HTTPError, OSError) as exc:
                    self._raise_transport(exc)

                if r.status_code == 401:
                    raise ArbiterError(401, False, self._redact("Models: 401 Unauthorized")) from None
                if r.status_code == 409:
                    raise ArbiterError(409, True, self._redact("Models: 409 Conflict")) from None
                if r.status_code == 503:
                    raise ArbiterError(503, False, self._redact("Models: 503 Service Unavailable")) from None

                if r.status_code == 200:
                    try:
                        data = r.json()
                    except ValueError:
                        return ArbiterHealth(
                            lanes_ok=False,
                            queue_ok=False,
                            available_slots=0,
                            scheduler_alive=True,
                            scheduler_fault=None,
                            detail=self._redact("models: invalid JSON"),
                        )
                    if not isinstance(data, dict):
                        return ArbiterHealth(
                            lanes_ok=False,
                            queue_ok=False,
                            available_slots=0,
                            scheduler_alive=True,
                            scheduler_fault=None,
                            detail=self._redact("models: response not a dict"),
                        )
                    return ArbiterHealth(
                        lanes_ok=True,
                        queue_ok=True,
                        available_slots=ep.parallel_slots,
                        scheduler_alive=True,
                        scheduler_fault=None,
                        detail="ok",
                    )

                return ArbiterHealth(
                    lanes_ok=False,
                    queue_ok=False,
                    available_slots=0,
                    scheduler_alive=True,
                    scheduler_fault=None,
                    detail=self._redact(f"models HTTP {r.status_code}"),
                )

        lanes_ok = queue_ok = False
        available_slots = 0
        scheduler_alive = True
        scheduler_fault: str | None = None
        lane_err: str | None = None
        queue_err: str | None = None
        lanes_data: dict | None = None
        queue_data: dict | None = None

        async with httpx.AsyncClient(timeout=ep.request_timeout_sec, transport=self._transport) as client:
            # --- lanes endpoint (always GET) ---
            if ep.arbiter_lanes_url:
                try:
                    r = await client.get(ep.arbiter_lanes_url, headers=self._headers())
                    if r.status_code == 401:
                        raise ArbiterError(401, False, self._redact("Lanes: 401 Unauthorized")) from None
                    if r.status_code == 409:
                        raise ArbiterError(409, True, self._redact("Lanes: 409 Conflict")) from None
                    if r.status_code == 503:
                        raise ArbiterError(503, False, self._redact("Lanes: 503 Service Unavailable")) from None
                    if r.status_code != 200:
                        lane_err = f"lanes HTTP {r.status_code}"
                    else:
                        try:
                            data = r.json()
                        except ValueError:
                            lane_err = "lanes: invalid JSON"
                        else:
                            if not isinstance(data, dict):
                                lane_err = "lanes: response not a dict"
                            else:
                                lanes_ok = True
                                lanes_data = data
                except ArbiterError:
                    raise
                except (httpx.HTTPError, OSError) as exc:
                    self._raise_transport(exc)
            else:
                lane_err = "lanes:not-configured"

            # --- queue endpoint (always GET, even after lanes ok) ---
            if ep.queue_status_url:
                try:
                    r = await client.get(ep.queue_status_url, headers=self._headers())
                    if r.status_code == 401:
                        raise ArbiterError(401, False, self._redact("Queue: 401 Unauthorized")) from None
                    if r.status_code == 409:
                        raise ArbiterError(409, True, self._redact("Queue: 409 Conflict")) from None
                    if r.status_code == 503:
                        raise ArbiterError(503, False, self._redact("Queue: 503 Service Unavailable")) from None
                    if r.status_code != 200:
                        queue_err = f"queue HTTP {r.status_code}"
                    else:
                        try:
                            data = r.json()
                        except ValueError:
                            queue_err = "queue: invalid JSON"
                        else:
                            if not isinstance(data, dict):
                                queue_err = "queue: response not a dict"
                            else:
                                queue_ok = True
                                queue_data = data
                except ArbiterError:
                    raise
                except (httpx.HTTPError, OSError) as exc:
                    self._raise_transport(exc)
            else:
                queue_err = "queue:not-configured"

        # Check scheduler_fault and alive across both payloads and their nested schedulers
        for payload in (queue_data, lanes_data):
            if not isinstance(payload, dict):
                continue
            for obj in (payload, payload.get("scheduler")):
                if not isinstance(obj, dict):
                    continue
                fault = obj.get("scheduler_fault")
                if fault and scheduler_fault is None:
                    scheduler_fault = str(fault)
                    scheduler_alive = False
                alive = obj.get("alive")
                if alive is False or alive == 0:
                    scheduler_alive = False

        # Extract available_slots in strict first-present-non-None order
        available_slots = 0
        queue_sched = queue_data.get("queue_sched") if isinstance(queue_data, dict) else None
        queue_sched_lanes = queue_sched.get("arbiter_lanes") if isinstance(queue_sched, dict) else None
        queue_sched_top = queue_data.get("scheduler") if isinstance(queue_data, dict) else None
        queue_sched_top_lanes = queue_sched_top.get("arbiter_lanes") if isinstance(queue_sched_top, dict) else None

        for candidate in (
            queue_data.get("available_slots") if isinstance(queue_data, dict) else None,
            (
                queue_sched_top_lanes.get("forge_capacity")
                if isinstance(queue_sched_top_lanes, dict)
                else None
            ),
            (
                queue_sched_lanes.get("forge_capacity")
                if isinstance(queue_sched_lanes, dict)
                else None
            ),
            lanes_data.get("forge_capacity") if isinstance(lanes_data, dict) else None,
            lanes_data.get("available_slots") if isinstance(lanes_data, dict) else None,
        ):
            if candidate is None or isinstance(candidate, bool):
                continue
            try:
                available_slots = max(0, int(candidate))
            except (TypeError, ValueError, OverflowError):
                available_slots = 0
            break

        # After both GETs: check scheduler_fault (raw truthy check, no strip)
        if scheduler_fault:
            raise ArbiterError(503, False, self._redact(f"Scheduler fault: {scheduler_fault}")) from None

        parts: list[str] = []
        if lanes_ok:
            parts.append("lanes:ok")
        elif lane_err:
            parts.append(lane_err)
        if queue_ok:
            parts.append("queue:ok")
        elif queue_err:
            parts.append(queue_err)
        if lanes_ok and queue_ok:
            detail = "ok"
        else:
            detail = self._redact("; ".join(parts)) if parts else "ok"

        return ArbiterHealth(
            lanes_ok=lanes_ok,
            queue_ok=queue_ok,
            available_slots=available_slots,
            scheduler_alive=scheduler_alive,
            scheduler_fault=scheduler_fault,
            detail=detail,
        )

    async def check_gpu_residency(self, ollama_base_url: str | None = None) -> dict:
        """Paper v2.1 section 3.6 GPU residency check via Ollama /api/ps."""
        if ollama_base_url and ollama_base_url.strip():
            origin = ollama_base_url.rstrip("/")
        else:
            base = self._cfg.endpoint.base_url.rstrip("/")
            origin = base[:-3] if base.endswith("/v1") else base

        url = f"{origin}/api/ps"
        timeout = min(15.0, float(self._cfg.endpoint.request_timeout_sec))

        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                r = await client.get(url, headers=self._headers())
        except (httpx.HTTPError, OSError) as exc:
            return {
                "checked": False,
                "all_gpu": False,
                "models": [],
                "detail": self._redact(str(exc)),
            }

        if r.status_code != 200:
            return {
                "checked": False,
                "all_gpu": False,
                "models": [],
                "detail": self._redact(f"gpu residency HTTP {r.status_code}"),
            }

        try:
            body = r.json()
        except ValueError:
            return {
                "checked": False,
                "all_gpu": False,
                "models": [],
                "detail": self._redact("gpu residency: invalid JSON"),
            }

        if not isinstance(body, dict):
            return {
                "checked": False,
                "all_gpu": False,
                "models": [],
                "detail": self._redact("gpu residency: response not a dict"),
            }

        raw_models = body.get("models")
        if not isinstance(raw_models, list):
            raw_models = []

        parsed: list[dict] = []
        for m in raw_models:
            if not isinstance(m, dict):
                continue
            name = str(m.get("name") or m.get("model") or "")
            size = max(0, _safe_int(m.get("size")))
            size_vram = max(0, _safe_int(m.get("size_vram")))
            full_gpu = (size <= 0) or (size_vram >= size)
            gpu_pct = round(100.0 * min(size_vram, size) / size, 1) if size > 0 else 100.0
            parsed.append(
                {
                    "name": name,
                    "size": size,
                    "size_vram": size_vram,
                    "full_gpu": full_gpu,
                    "gpu_pct": gpu_pct,
                }
            )

        all_gpu = all(x["full_gpu"] for x in parsed)
        return {"checked": True, "all_gpu": all_gpu, "models": parsed, "detail": "ok"}

    async def complete(
        self,
        model_id: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        seed: int | None = None,
        min_p: float | None = None,
    ) -> dict:
        timeout = self._cfg.endpoint.request_timeout_sec
        t0 = time.monotonic()

        if self._use_queue_mode():
            return await self._complete_queue(
                model_id, messages, temperature, max_tokens, seed, min_p, timeout, t0
            )

        return await self._complete_openai(
            model_id, messages, temperature, max_tokens, seed, min_p, timeout, t0
        )

    async def _complete_queue(
        self,
        model_id: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        seed: int | None,
        min_p: float | None,
        timeout: float,
        t0: float,
    ) -> dict:
        base = self._cfg.endpoint.base_url.rstrip("/")
        origin = base[:-3] if base.endswith("/v1") else base

        spec = self._model_spec(model_id)
        out_msgs = _apply_system_prefix(
            messages,
            getattr(spec, "system_prefix", None) if spec is not None else None,
        )
        raw_ep = getattr(spec, "queue_endpoint", None) if spec is not None else None
        queue_endpoint = raw_ep if isinstance(raw_ep, str) and raw_ep.strip() else "/api/chat"

        if queue_endpoint == "/v1/chat/completions":
            job_payload: dict[str, object] = {
                "model": model_id,
                "messages": out_msgs,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            }
            if seed is not None:
                job_payload["seed"] = seed
            if min_p is not None:
                job_payload["min_p"] = min_p
        else:
            num_ctx = _resolve_num_ctx(model_id, spec)
            opts: dict[str, object] = {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": num_ctx,
            }
            if seed is not None:
                opts["seed"] = seed
            if min_p is not None:
                opts["min_p"] = min_p

            job_payload = {
                "model": model_id,
                "messages": out_msgs,
                "stream": True,
                "options": opts,
            }
            think_val = getattr(spec, "think", False) if spec is not None else False
            if think_val is not None:
                job_payload["think"] = bool(think_val)

        payload: dict[str, object] = {
            "jobs": [
                {
                    "model": model_id,
                    "endpoint": queue_endpoint,
                    "payload": job_payload,
                    "priority": 10,
                    "timeout": float(timeout),
                    "max_retries": 1,
                    "ttl": float(timeout),
                    "meta": {"source": "fuzzy"},
                }
            ]
        }

        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            submit_url = f"{origin}/api/queue/submit"
            try:
                r = await client.post(submit_url, json=payload, headers=self._headers())
            except (httpx.HTTPError, OSError) as exc:
                self._raise_transport(exc)

            if r.status_code == 401:
                raise ArbiterError(401, False, self._redact("Complete: 401 Unauthorized")) from None
            if r.status_code == 409:
                raise ArbiterError(409, True, self._redact("Complete: 409 Conflict")) from None
            if r.status_code == 503:
                raise ArbiterError(503, False, self._redact("Complete: 503 Service Unavailable")) from None
            if r.status_code not in (200, 202):
                raise ArbiterError(
                    r.status_code,
                    r.status_code >= 500,
                    self._redact(f"Complete: submit HTTP {r.status_code}"),
                ) from None

            try:
                sub = r.json()
            except ValueError:
                raise ArbiterError(200, True, self._redact("Complete: invalid JSON response")) from None
            if not isinstance(sub, dict):
                raise ArbiterError(200, True, self._redact("Complete: submit response not a dict")) from None
            jobs = sub.get("jobs")
            if not isinstance(jobs, list) or not jobs:
                raise ArbiterError(200, True, self._redact("Complete: jobs missing or empty")) from None
            if not isinstance(jobs[0], dict):
                raise ArbiterError(200, True, self._redact("Complete: job[0] not a dict")) from None
            job_id = jobs[0].get("id")
            if not isinstance(job_id, str) or not job_id:
                raise ArbiterError(200, True, self._redact("Complete: job_id not a valid string")) from None

            wait_url = (
                f"{origin}/api/queue/jobs/{urllib.parse.quote(job_id, safe='')}"
                f"/wait?timeout={timeout}&cancel_on_timeout=1"
            )
            try:
                r = await client.get(
                    wait_url, headers=self._headers(), timeout=timeout + 15.0
                )
            except (httpx.HTTPError, OSError) as exc:
                self._raise_transport(exc)

            if r.status_code == 401:
                raise ArbiterError(401, False, self._redact("Complete: 401 Unauthorized")) from None
            if r.status_code == 409:
                raise ArbiterError(409, True, self._redact("Complete: 409 Conflict")) from None
            if r.status_code == 503:
                raise ArbiterError(503, False, self._redact("Complete: 503 Service Unavailable")) from None
            if r.status_code != 200:
                raise ArbiterError(
                    r.status_code,
                    r.status_code >= 500,
                    self._redact(f"Complete: wait HTTP {r.status_code}"),
                ) from None

            try:
                done = r.json()
            except ValueError:
                raise ArbiterError(200, True, self._redact("Complete: invalid JSON response")) from None
            if not isinstance(done, dict):
                raise ArbiterError(200, True, self._redact("Complete: wait response not a dict")) from None
            if done.get("status") != "done":
                raise ArbiterError(
                    200,
                    True,
                    self._redact(f"Complete: job status not done ({done.get('status')})"),
                ) from None
            result = done.get("result")
            if not isinstance(result, dict):
                raise ArbiterError(200, True, self._redact("Complete: result not a dict")) from None
            if result.get("error"):
                raise ArbiterError(
                    200,
                    True,
                    self._redact(f"Complete: result error: {result.get('error')}"),
                ) from None

            latency_ms = int((time.monotonic() - t0) * 1000)
            model_out = str(result.get("model") or model_id)

            if queue_endpoint == "/v1/chat/completions" or isinstance(result.get("choices"), list):
                choices = result.get("choices")
                if not isinstance(choices, list) or not choices:
                    raise ArbiterError(200, True, self._redact("Complete: choices missing or empty")) from None
                if not isinstance(choices[0], dict):
                    raise ArbiterError(200, True, self._redact("Complete: choice[0] not a dict")) from None
                message = choices[0].get("message")
                if not isinstance(message, dict):
                    raise ArbiterError(200, True, self._redact("Complete: message not a dict")) from None
                content = message.get("content")
                if not isinstance(content, str):
                    raise ArbiterError(200, True, self._redact("Complete: content not a string")) from None
                usage = result.get("usage")
                prompt_tokens = 0
                completion_tokens = 0
                if isinstance(usage, dict):
                    prompt_tokens = max(0, _safe_int(usage.get("prompt_tokens")))
                    completion_tokens = max(0, _safe_int(usage.get("completion_tokens")))
                raw_finish = choices[0].get("finish_reason")
                if raw_finish is not None:
                    raw_finish = str(raw_finish)
            else:
                message = result.get("message")
                if not isinstance(message, dict):
                    raise ArbiterError(200, True, self._redact("Complete: message not a dict")) from None
                content = message.get("content")
                if not isinstance(content, str):
                    raise ArbiterError(200, True, self._redact("Complete: content not a string")) from None
                prompt_tokens = max(0, _safe_int(result.get("prompt_eval_count")))
                completion_tokens = max(0, _safe_int(result.get("eval_count")))
                raw_finish = result.get("done_reason")
                if raw_finish is not None:
                    raw_finish = str(raw_finish)

            return {
                "text": content,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "latency_ms": latency_ms,
                "model": model_out,
                "raw_finish_reason": raw_finish,
            }

    async def _complete_openai(
        self,
        model_id: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        seed: int | None,
        min_p: float | None,
        timeout: float,
        t0: float,
    ) -> dict:
        url = f"{self._cfg.endpoint.base_url.rstrip('/')}/chat/completions"
        spec = self._model_spec(model_id)
        out_msgs = _apply_system_prefix(
            messages,
            getattr(spec, "system_prefix", None) if spec is not None else None,
        )
        payload: dict[str, object] = {
            "model": model_id,
            "messages": out_msgs,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if seed is not None:
            payload["seed"] = seed
        if min_p is not None:
            payload["min_p"] = min_p

        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            try:
                r = await client.post(url, json=payload, headers=self._headers())
            except (httpx.HTTPError, OSError) as exc:
                self._raise_transport(exc)

            if r.status_code == 401:
                raise ArbiterError(401, False, self._redact("Complete: 401 Unauthorized")) from None
            if r.status_code == 409:
                raise ArbiterError(409, True, self._redact("Complete: 409 Conflict")) from None
            if r.status_code == 503:
                raise ArbiterError(503, False, self._redact("Complete: 503 Service Unavailable")) from None
            if r.status_code != 200:
                raise ArbiterError(
                    r.status_code,
                    r.status_code >= 500,
                    self._redact(f"Complete: HTTP {r.status_code}"),
                ) from None

            try:
                body = r.json()
            except ValueError:
                raise ArbiterError(200, True, self._redact("Complete: invalid JSON response")) from None

            if not isinstance(body, dict):
                raise ArbiterError(200, True, self._redact("Complete: response not a dict")) from None
            choices = body.get("choices")
            if not isinstance(choices, list) or not choices:
                raise ArbiterError(200, True, self._redact("Complete: choices missing or empty")) from None
            if not isinstance(choices[0], dict):
                raise ArbiterError(200, True, self._redact("Complete: choice[0] not a dict")) from None
            message = choices[0].get("message")
            if not isinstance(message, dict):
                raise ArbiterError(200, True, self._redact("Complete: message not a dict")) from None
            content = message.get("content")
            if not isinstance(content, str):
                raise ArbiterError(200, True, self._redact("Complete: content not a string")) from None

            latency_ms = int((time.monotonic() - t0) * 1000)
            usage = body.get("usage")
            prompt_tokens = 0
            completion_tokens = 0
            if isinstance(usage, dict):
                pt_raw = usage.get("prompt_tokens", 0)
                ct_raw = usage.get("completion_tokens", 0)
                try:
                    prompt_tokens = max(0, int(pt_raw)) if pt_raw is not None else 0
                except (TypeError, ValueError, OverflowError):
                    prompt_tokens = 0
                try:
                    completion_tokens = max(0, int(ct_raw)) if ct_raw is not None else 0
                except (TypeError, ValueError, OverflowError):
                    completion_tokens = 0

            model_out = str(body.get("model") or model_id)
            raw_finish = choices[0].get("finish_reason")
            if raw_finish is not None:
                raw_finish = str(raw_finish)

            return {
                "text": content,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "latency_ms": latency_ms,
                "model": model_out,
                "raw_finish_reason": raw_finish,
            }

    async def run_batch(
        self,
        draws: list,
        prompt_builder,
        max_concurrency: int | None = None,
    ) -> list[dict]:
        if not draws:
            return []

        limit = max(1, int(max_concurrency if max_concurrency is not None else self._cfg.endpoint.parallel_slots))
        sem = asyncio.Semaphore(limit)
        results: list[dict | None] = [None] * len(draws)

        async def _task(idx: int, draw) -> None:
            async with sem:
                try:
                    msgs = prompt_builder(draw)
                    mid = draw.get("model_id") if isinstance(draw, dict) else getattr(draw, "model_id", None)
                    if not mid:
                        mid = ""
                    temp = draw.get("temperature", 0.7) if isinstance(draw, dict) else getattr(draw, "temperature", 0.7)
                    mt = draw.get("max_tokens", 256) if isinstance(draw, dict) else getattr(draw, "max_tokens", 256)
                    sd = draw.get("seed") if isinstance(draw, dict) else getattr(draw, "seed", None)
                    mp = draw.get("min_p") if isinstance(draw, dict) else getattr(draw, "min_p", None)
                    results[idx] = await self.complete(mid, msgs, temp, mt, sd, mp)
                except ArbiterError as exc:
                    if exc.status_code in (401, 409, 503):
                        raise ArbiterError(exc.status_code, exc.retryable, self._redact(str(exc))) from None
                    results[idx] = {"error": self._redact(str(exc))}
                except Exception as exc:
                    results[idx] = {"error": self._redact(str(exc))}

        tasks = [asyncio.create_task(_task(i, d)) for i, d in enumerate(draws)]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)

        fatal_exc: ArbiterError | None = None
        for t in done:
            if not t.cancelled():
                exc = t.exception()
                if exc is not None and isinstance(exc, ArbiterError) and fatal_exc is None:
                    fatal_exc = exc

        if fatal_exc is not None:
            for t in pending:
                t.cancel()
            if pending:
                await asyncio.wait(pending)
            raise fatal_exc from None

        return results  # type: ignore[return-value]


class FrontierJudgeClient:
    """Lightweight single-fixed-model OpenAI-compatible judge client (Ratified D9)."""

    def __init__(
        self,
        base_url: str,
        model_id: str,
        auth_token: str | None = None,
        request_timeout_sec: int = 120,
        transport: object | None = None,
        max_retries: int = 4,
        retry_backoff_base: float = 2.0,
    ) -> None:
        self._base_url = base_url
        self._model_id = model_id
        self._auth_token = auth_token
        self._request_timeout_sec = request_timeout_sec
        self._transport = transport
        self._max_retries = max(0, int(max_retries))
        self._retry_backoff_base = max(0.0, float(retry_backoff_base))
        self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0}

    def __repr__(self) -> str:
        tok = "<masked>" if self._auth_token else "none"
        return self._redact(
            f"FrontierJudgeClient(base={self._base_url!r}, model={self._model_id!r}, auth={tok})"
        )

    @property
    def model_id(self) -> str:
        return self._model_id

    def _headers(self) -> dict[str, str]:
        h: dict[str, str] = {}
        if self._auth_token:
            h["Authorization"] = f"Bearer {self._auth_token}"
        return h

    def _redact(self, msg: str) -> str:
        msg = re.sub(r"(?i)bearer\s+\S+", "Bearer <redacted>", msg)
        if self._auth_token and self._auth_token in msg:
            msg = msg.replace(self._auth_token, "<redacted>")
        return msg

    def _raise_transport(self, exc: Exception) -> NoReturn:
        raise ArbiterError(None, True, self._redact(str(exc))) from None

    def _compute_retry_delay(self, attempt: int, retry_after: str | None = None) -> float:
        """Compute polite wait seconds for HTTP 429 retry (capped at 60.0).

        Honors both numeric-seconds and RFC 7231 HTTP-date Retry-After headers.
        """
        if self._retry_backoff_base <= 0.0:
            return 0.0
        if retry_after is not None and retry_after.strip():
            raw = retry_after.strip()
            try:
                val = float(raw)
            except (TypeError, ValueError):
                val = None
            if val is not None and math.isfinite(val) and val >= 0.0:
                return min(60.0, val)
            try:
                dt = email.utils.parsedate_to_datetime(raw)
            except (TypeError, ValueError, IndexError, OverflowError):
                dt = None
            if dt is not None:
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=datetime.timezone.utc)
                now_utc = datetime.datetime.now(datetime.timezone.utc)
                delta = (dt - now_utc).total_seconds()
                if math.isfinite(delta):
                    return max(0.0, min(60.0, delta))
        exponent = min(20, max(0, int(attempt)))
        return min(60.0, self._retry_backoff_base * (2.0 ** exponent))

    async def complete(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 2048,
        model_id: str | None = None,
    ) -> dict:
        t0 = time.monotonic()
        timeout = self._request_timeout_sec
        model = model_id or self._model_id
        url = f"{self._base_url.rstrip('/')}/chat/completions"
        payload: dict[str, object] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    r = await client.post(url, json=payload, headers=self._headers())
                except (httpx.HTTPError, OSError) as exc:
                    self._raise_transport(exc)

                if r.status_code == 429:
                    if attempt < self._max_retries:
                        delay = self._compute_retry_delay(
                            attempt, r.headers.get("Retry-After")
                        )
                        if delay > 0.0:
                            await asyncio.sleep(delay)
                        continue
                    raise ArbiterError(
                        429, True, self._redact("Judge: 429 Too Many Requests")
                    ) from None

                if r.status_code == 401:
                    raise ArbiterError(401, False, self._redact("Judge: 401 Unauthorized")) from None
                if r.status_code == 409:
                    raise ArbiterError(409, True, self._redact("Judge: 409 Conflict")) from None
                if r.status_code == 503:
                    raise ArbiterError(503, False, self._redact("Judge: 503 Service Unavailable")) from None
                if r.status_code != 200:
                    raise ArbiterError(
                        r.status_code,
                        r.status_code >= 500,
                        self._redact(f"Judge: HTTP {r.status_code}"),
                    ) from None

                try:
                    body = r.json()
                except ValueError:
                    raise ArbiterError(200, True, self._redact("Judge: invalid JSON response")) from None

                if not isinstance(body, dict):
                    raise ArbiterError(200, True, self._redact("Judge: response not a dict")) from None
                choices = body.get("choices")
                if not isinstance(choices, list) or not choices:
                    raise ArbiterError(200, True, self._redact("Judge: choices missing or empty")) from None
                if not isinstance(choices[0], dict):
                    raise ArbiterError(200, True, self._redact("Judge: choice[0] not a dict")) from None
                message = choices[0].get("message")
                if not isinstance(message, dict):
                    raise ArbiterError(200, True, self._redact("Judge: message not a dict")) from None
                content = message.get("content")
                if not isinstance(content, str):
                    raise ArbiterError(200, True, self._redact("Judge: content not a string")) from None

                latency_ms = int((time.monotonic() - t0) * 1000)
                usage = body.get("usage")
                prompt_tokens = 0
                completion_tokens = 0
                if isinstance(usage, dict):
                    pt_raw = usage.get("prompt_tokens", 0)
                    ct_raw = usage.get("completion_tokens", 0)
                    try:
                        prompt_tokens = max(0, int(pt_raw)) if pt_raw is not None else 0
                    except (TypeError, ValueError, OverflowError):
                        prompt_tokens = 0
                    try:
                        completion_tokens = max(0, int(ct_raw)) if ct_raw is not None else 0
                    except (TypeError, ValueError, OverflowError):
                        completion_tokens = 0

                self.usage["prompt_tokens"] += prompt_tokens
                self.usage["completion_tokens"] += completion_tokens
                self.usage["calls"] += 1

                model_out = str(body.get("model") or model)
                raw_finish = choices[0].get("finish_reason")
                if raw_finish is not None:
                    raw_finish = str(raw_finish)

                return {
                    "text": content,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "latency_ms": latency_ms,
                    "model": model_out,
                    "raw_finish_reason": raw_finish,
                }

        # Unreachable: loop either returns or raises on every path.
        raise ArbiterError(429, True, self._redact("Judge: 429 Too Many Requests")) from None


def build_judge_client(
    cfg: FuzzyConfig,
    auth_token: str | None = None,
    transport: object | None = None,
) -> FrontierJudgeClient | None:
    if cfg.frontier_judge is None:
        return None
    if not cfg.frontier_judge.enabled:
        return None
    if not cfg.frontier_judge.model_id.strip():
        return None

    tok = auth_token
    if tok is None:
        tok = resolve_judge_token(cfg)

    return FrontierJudgeClient(
        cfg.frontier_judge.base_url,
        cfg.frontier_judge.model_id,
        auth_token=tok,
        request_timeout_sec=cfg.frontier_judge.request_timeout_sec,
        transport=transport,
    )

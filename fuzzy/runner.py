import dataclasses
import logging
import math
import re
from collections.abc import Mapping
from typing import Any

try:
    from fuzzy.arbiter import ArbiterClient, ArbiterError, build_judge_client
except ImportError:
    from arbiter import ArbiterClient, ArbiterError, build_judge_client

try:
    from fuzzy.preflight import build_scout_messages, aggregate_scout_results
except ImportError:
    from preflight import build_scout_messages, aggregate_scout_results

try:
    from fuzzy.baselines import run_base_t0, run_creative_1shot, run_karpathy_council
except ImportError:
    from baselines import run_base_t0, run_creative_1shot, run_karpathy_council

try:
    from fuzzy.verifier import verify_deterministic
except ImportError:
    from verifier import verify_deterministic

try:
    from fuzzy.cad_preview import extract_cad_block, render_cad_candidate
except ImportError:
    from cad_preview import extract_cad_block, render_cad_candidate

try:
    from fuzzy.axes import (
        select_stratified_schema_samples,
        build_schema_induction_messages,
        parse_axis_schema,
        build_extraction_messages,
        parse_and_ground_extraction,
    )
except ImportError:
    from axes import (
        select_stratified_schema_samples,
        build_schema_induction_messages,
        parse_axis_schema,
        build_extraction_messages,
        parse_and_ground_extraction,
    )

try:
    from fuzzy.clustering import partition_and_cluster
except ImportError:
    from clustering import partition_and_cluster

try:
    from fuzzy.drift import compute_drift_map, build_agreement_and_divergence_views
except ImportError:
    from drift import compute_drift_map, build_agreement_and_divergence_views

try:
    from fuzzy.synthesis import select_body_and_tail, render_brief_markdown
except ImportError:
    from synthesis import select_body_and_tail, render_brief_markdown

log = logging.getLogger("fuzzy.runner")


def _to_plain(obj: Any) -> Any:
    """Recursively convert dataclasses, mappings, lists, tuples, and sets to plain JSON-safe types."""
    if obj is None:
        return None
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: _to_plain(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, Mapping):
        return {k: _to_plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_to_plain(x) for x in obj]
    return obj


def _safe_int(v: Any) -> int:
    if isinstance(v, bool):
        return 0
    try:
        return int(v)
    except (TypeError, ValueError, OverflowError):
        return 0


def _copy_dv(dv: Any) -> Any:
    if isinstance(dv, dict):
        return dict(dv)
    if isinstance(dv, list):
        return list(dv)
    return {}


def redact_error(msg: str, token: str | None = None, extra_tokens: list[str] | None = None) -> str:
    out = msg
    if token:
        out = out.replace(token, "***")
    if extra_tokens:
        for et in extra_tokens:
            if et:
                out = out.replace(et, "***")
    out = re.sub(r"(?i)Bearer\s+\S+", "Bearer ***", out)
    return out


def _extract_text(resp: Any) -> str:
    val = resp.get("text") if isinstance(resp, dict) else getattr(resp, "text", None)
    if val is None:
        return ""
    if isinstance(val, str):
        return val
    return str(val)


def _raw_resp_text(resp: Any) -> Any:
    """Return the raw 'text' value from a response without coercion."""
    if isinstance(resp, dict):
        return resp.get("text")
    return getattr(resp, "text", None)


class _JudgeAdapter:
    """Adapter exposing client.complete(model_id, messages, ...) over FrontierJudgeClient."""

    def __init__(self, judge_client: Any):
        self._jc = judge_client

    async def complete(
        self,
        model_id: str,
        messages: Any,
        temperature: float = 0.1,
        max_tokens: int = 2048,
        **kwargs: Any,
    ) -> dict:
        del model_id, kwargs
        return await self._jc.complete(messages, temperature=temperature, max_tokens=max_tokens)


def _build_prompt_builder(prompt_text: str, profile: str, hard_constraints: list[str]):
    def prompt_builder(draw: Any) -> list[dict[str, str]]:
        sys_parts = [f"You are a candidate generator for a {profile} task."]
        if hard_constraints:
            sys_parts.append("Hard constraints:\n" + "\n".join(f"- {hc}" for hc in hard_constraints))
        persp = getattr(draw, "perspective", None)
        if persp is not None:
            sys_parts.append(f"Perspective: {persp}")
        stratum = getattr(draw, "stratum", None)
        if stratum is not None:
            sys_parts.append(f"Stratum: {stratum}")
        system_msg = {"role": "system", "content": "\n\n".join(sys_parts)}
        user_msg = {"role": "user", "content": prompt_text}
        return [system_msg, user_msg]

    return prompt_builder


def count_seed_collisions(draws: list, responses: list[dict]) -> dict[str, int]:
    seen: dict[str, dict[str, set]] = {}
    collisions: dict[str, int] = {}
    for draw, resp in zip(draws, responses):
        stratum = getattr(draw, "stratum", None)
        key = stratum if isinstance(stratum, str) and stratum else "unknown"
        text = _raw_resp_text(resp)
        if not isinstance(text, str) or len(text) < 16:
            continue
        seed = getattr(draw, "seed", None)
        if seed is None:
            continue
        if key not in seen:
            seen[key] = {}
        if text in seen[key]:
            if any(s != seed for s in seen[key][text]):
                collisions[key] = collisions.get(key, 0) + 1
        else:
            seen[key][text] = set()
        seen[key][text].add(seed)
    return collisions


def check_duplicate_seed_fault(draws: list, responses: list[dict]) -> str | None:
    seeds_by_text: dict[str, set] = {}
    for draw, resp in zip(draws, responses):
        raw_temp = getattr(draw, "temperature", 0)
        try:
            temp = float(raw_temp)
        except (TypeError, ValueError, OverflowError):
            temp = 0.0
        if not (temp >= 0.95):
            continue
        text = _raw_resp_text(resp)
        if not isinstance(text, str) or len(text) < 16:
            continue
        seed = getattr(draw, "seed", None)
        if seed is None:
            continue
        if text not in seeds_by_text:
            seeds_by_text[text] = set()
        seeds_by_text[text].add(seed)
    for text, seeds in seeds_by_text.items():
        if len(seeds) >= 3:
            return (
                f"Seed integrity fault: {len(seeds)} byte-identical long outputs "
                f"across {len(seeds)} distinct seeds at T>=0.95."
            )
    return None


def _cfg_get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _is_retryable_extraction_error(exc: Any) -> bool:
    """Return True for a retryable ArbiterError that is not a fatal auth/busy/503 error."""
    if not isinstance(exc, ArbiterError):
        return False
    if getattr(exc, "retryable", False) is not True:
        return False
    if getattr(exc, "status_code", None) in (401, 403, 409, 503):
        return False
    return True


async def _extract_candidate_axes(
    rec: dict[str, Any],
    ext_msgs: list[dict[str, str]],
    judge_client: Any | None,
    client: Any,
    first_mid: str,
    redact_fn: Any,
) -> Any:
    """Call the judge/arbiter for a single candidate extraction with one retry on
    transient retryable ArbiterError. Raises ArbiterError on fatal/non-retryable
    errors; returns the raw response on success."""
    del redact_fn  # kept for interface stability; redaction handled by caller

    async def _call() -> Any:
        if judge_client is not None:
            return await judge_client.complete(ext_msgs, temperature=0.1, max_tokens=2048)
        return await client.complete(first_mid, ext_msgs, 0.1, 2048)

    try:
        return await _call()
    except ArbiterError as exc:
        if not _is_retryable_extraction_error(exc):
            raise
        # Retry once for transient retryable errors (e.g. Azure content: null)
        try:
            return await _call()
        except ArbiterError as exc2:
            if not _is_retryable_extraction_error(exc2):
                raise
            raise exc2


async def run_live_pipeline(
    cfg: Any,
    store: Any,
    prompt_text: str,
    profile: str,
    hard_constraints: list[str],
    plan: list,
    task_title: str,
    *,
    no_scout: bool = False,
    skip_baselines: bool = False,
    render_cad: bool = False,
    client: Any | None = None,
    judge_client: Any | None = None,
    strict_seed_check: bool | None = None,
) -> tuple[dict, str]:
    if client is None:
        client = ArbiterClient(cfg)

    if judge_client is None:
        judge_client = build_judge_client(cfg)

    local_token = getattr(client, "_auth_token", None) or getattr(client, "_token", None)
    judge_token = getattr(judge_client, "_auth_token", None) if judge_client is not None else None
    extra_tokens = [t for t in (judge_token,) if t and t != local_token]

    def _red(msg: str) -> str:
        return redact_error(msg, local_token, extra_tokens)

    raw_models = _cfg_get(cfg, "models", None) or []
    all_mids = [
        _cfg_get(m, "id") or _cfg_get(m, "model_id") or str(m)
        for m in raw_models
    ]
    first_mid = all_mids[0] if all_mids else ""

    samp = _cfg_get(cfg, "sampling", None)
    if strict_seed_check is not None:
        do_seed_check = bool(strict_seed_check)
    else:
        do_seed_check = bool(_cfg_get(samp, "strict_seed_check", True))

    # Configurable baseline & scout max_tokens (FUZZY-DEF-02 / FUZZY-DEF-04)
    raw_bmt = _cfg_get(samp, "expansion_max_tokens", None)
    baseline_max_tokens = _safe_int(raw_bmt) if _safe_int(raw_bmt) > 0 else 16384
    scout_cfg = _cfg_get(samp, "scout", None)
    raw_smt = _cfg_get(scout_cfg, "max_tokens", None)
    scout_max_tokens = _safe_int(raw_smt) if _safe_int(raw_smt) > 0 else 4096
    raw_st = _cfg_get(scout_cfg, "temperature", None)
    scout_temp = (
        float(raw_st)
        if isinstance(raw_st, (int, float)) and not isinstance(raw_st, bool) and math.isfinite(raw_st) and raw_st >= 0.0
        else 0.7
    )

    def _is_fatal_arbiter(exc: ArbiterError) -> bool:
        return getattr(exc, "status_code", None) in (401, 403, 409, 503)

    # Health gate
    h = await client.check_health()
    if not (h.lanes_ok and h.queue_ok and h.scheduler_alive and not h.scheduler_fault):
        detail = h.detail or "Arbiter unhealthy"
        raise ArbiterError(503, False, _red(detail))

    # Scout phase (FUZZY-DEF-04: configurable max_tokens + warn-and-continue on non-fatal ArbiterError)
    scout_summary: dict = {}
    if not no_scout:
        scout_outputs: list[dict] = []
        for mid in all_mids:
            try:
                msgs = build_scout_messages(prompt_text)
                resp = await client.complete(mid, msgs, scout_temp, scout_max_tokens)
                scout_outputs.append({"model": mid, "text": _extract_text(resp)})
            except ArbiterError as e:
                if _is_fatal_arbiter(e):
                    raise
                log.warning("Scout non-fatal error for %s: %s", mid, _red(str(e)))
                continue
            except Exception as e:
                log.warning("Scout failed for %s: %s", mid, _red(str(e)))
                continue
        try:
            summary = aggregate_scout_results(scout_outputs, min_models=2)
            scout_summary = _to_plain(summary) if summary else {}
        except ArbiterError as e:
            if _is_fatal_arbiter(e):
                raise
            log.warning("Scout aggregation non-fatal error: %s", _red(str(e)))
            scout_summary = {}
        except Exception as e:
            log.warning("Scout aggregation failed: %s", _red(str(e)))
            scout_summary = {}

    # Baselines phase (FUZZY-DEF-04: warn-and-continue on non-fatal ArbiterError such as length truncation)
    base_T0: dict = {}
    creative: dict = {}
    council: dict = {}
    frontier_base: dict = {}
    frontier_creative: dict = {}

    if not skip_baselines:
        if first_mid:
            try:
                base_T0 = _to_plain(await run_base_t0(client, prompt_text, first_mid, max_tokens=baseline_max_tokens))
            except ArbiterError as e:
                if _is_fatal_arbiter(e):
                    raise
                log.warning("Base T0 non-fatal error: %s", _red(str(e)))
            except Exception as e:
                log.warning("Base T0 failed: %s", _red(str(e)))

            try:
                creative = _to_plain(await run_creative_1shot(client, prompt_text, first_mid, max_tokens=baseline_max_tokens))
            except ArbiterError as e:
                if _is_fatal_arbiter(e):
                    raise
                log.warning("Creative 1shot non-fatal error: %s", _red(str(e)))
            except Exception as e:
                log.warning("Creative 1shot failed: %s", _red(str(e)))

        if all_mids:
            try:
                council = _to_plain(await run_karpathy_council(client, prompt_text, all_mids, max_tokens=baseline_max_tokens))
            except ArbiterError as e:
                if _is_fatal_arbiter(e):
                    raise
                log.warning("Council non-fatal error: %s", _red(str(e)))
            except Exception as e:
                log.warning("Council failed: %s", _red(str(e)))

        # Optional frontier baselines via judge adapter
        if judge_client is not None:
            adapter = _JudgeAdapter(judge_client)
            try:
                frontier_base = _to_plain(await run_base_t0(adapter, prompt_text, "frontier", max_tokens=baseline_max_tokens))
            except ArbiterError as e:
                if _is_fatal_arbiter(e):
                    raise
                log.warning("Frontier base non-fatal error: %s", _red(str(e)))
            except Exception as e:
                log.warning("Frontier base failed: %s", _red(str(e)))

            try:
                frontier_creative = _to_plain(
                    await run_creative_1shot(adapter, prompt_text, "frontier", max_tokens=baseline_max_tokens)
                )
            except ArbiterError as e:
                if _is_fatal_arbiter(e):
                    raise
                log.warning("Frontier creative non-fatal error: %s", _red(str(e)))
            except Exception as e:
                log.warning("Frontier creative failed: %s", _red(str(e)))

    # Group plan draws by model_id (first-seen order)
    model_groups: dict[str, list[Any]] = {}
    model_order: list[str] = []
    for draw in plan:
        mid = getattr(draw, "model_id", "") or ""
        if not mid:
            continue
        if mid not in model_groups:
            model_groups[mid] = []
            model_order.append(mid)
        model_groups[mid].append(draw)

    prompt_builder = _build_prompt_builder(prompt_text, profile, hard_constraints)

    paths_cfg = _cfg_get(cfg, "paths", None)
    raw_f3d = _cfg_get(paths_cfg, "f3d_executable", None)
    f3d_exe = raw_f3d.strip() if isinstance(raw_f3d, str) and raw_f3d.strip() else "f3d"

    cand_recs: list[dict] = []
    cad_previews: dict[str, dict] = {}
    seed_diagnostics: dict[str, dict[str, int]] = {}
    batch_errors: list[str] = []

    for mid in model_order:
        draws_for_model = model_groups[mid]
        batch_results = await client.run_batch(draws_for_model, prompt_builder)

        coll = count_seed_collisions(draws_for_model, batch_results)
        if coll:
            seed_diagnostics[mid] = coll
            log.warning("Seed collisions for %s: %s", mid, coll)

        if do_seed_check:
            fault = check_duplicate_seed_fault(draws_for_model, batch_results)
            if fault:
                raise ArbiterError(500, False, _red(fault))

        for draw, resp in zip(draws_for_model, batch_results):
            cid = f"F-{_safe_int(getattr(draw, 'draw_index', 0)):03d}"
            raw_text = _extract_text(resp)
            if not raw_text.strip():
                err = resp.get("error") if isinstance(resp, dict) else getattr(resp, "error", None)
                if err:
                    red_err = _red(str(err))
                    batch_errors.append(f"{cid} ({mid}): {red_err}")
                    log.warning("Batch draw %s failed for %s: %s", cid, mid, red_err)
                continue
            if isinstance(resp, dict):
                prompt_tokens = _safe_int(resp.get("prompt_tokens", 0))
                completion_tokens = _safe_int(resp.get("completion_tokens", 0))
                latency_ms = _safe_int(resp.get("latency_ms", 0))
            else:
                prompt_tokens = _safe_int(getattr(resp, "prompt_tokens", 0))
                completion_tokens = _safe_int(getattr(resp, "completion_tokens", 0))
                latency_ms = _safe_int(getattr(resp, "latency_ms", 0))

            store.append_candidate(
                cid,
                "fuzzy",
                draw.model_id,
                draw.model_family,
                draw.stratum,
                draw.temperature,
                draw.min_p,
                draw.seed,
                raw_text,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                latency_ms=latency_ms,
            )

            v = verify_deterministic(profile, raw_text, hard_constraints)
            store.save_verification(cid, v.tier, v.passed, v.score, v.details)

            enriched: dict[str, Any] = {
                "candidate_id": cid,
                "model_id": draw.model_id,
                "stratum": draw.stratum,
                "raw_text": raw_text,
                "verified": bool(v.passed),
                "passed": bool(v.passed),
                "valid": bool(v.passed),
                "score": v.score,
                "verifier_tier": v.tier,
                "completion_tokens": completion_tokens,
                "decision_vector": {},
                "axes": {},
                "schema_gaps": [],
            }
            cand_recs.append(enriched)

            if profile == "mechanical" and render_cad:
                try:
                    code = extract_cad_block(raw_text)
                    if code:
                        cad_res = render_cad_candidate(
                            cid, code, store.artifacts_dir, f3d_executable=f3d_exe
                        )
                        if cad_res is not None:
                            cad_dict = _to_plain(cad_res)
                            if cad_dict:
                                cad_previews[cid] = cad_dict
                except ArbiterError:
                    raise
                except Exception as e:
                    log.warning("CAD preview failed for %s: %s", cid, _red(str(e)))

    if model_order and not cand_recs:
        detail = f" (first error: {batch_errors[0]})" if batch_errors else ""
        raise ArbiterError(
            503,
            True,
            _red(f"All discovery draws failed; 0 candidates collected{detail}"),
        )

    # Schema freeze & extraction (Ratified D9)
    schema: Any = None
    hard_axes: list[str] = []
    soft_axes: list[str] = []
    schema_gaps: list[str] = []

    if cand_recs and (judge_client is not None or first_mid):
        try:
            sample_recs = select_stratified_schema_samples(cand_recs, max_samples=9)
            sample_texts = [r["raw_text"] for r in sample_recs]

            schema_msgs = build_schema_induction_messages(sample_texts, max_axes=12)
            if judge_client is not None:
                schema_resp = await judge_client.complete(schema_msgs, temperature=0.2, max_tokens=2048)
            else:
                schema_resp = await client.complete(first_mid, schema_msgs, 0.2, 2048)

            schema = parse_axis_schema(_extract_text(schema_resp))
            hard_axes = [a.name for a in schema.axes if a.kind == "hard"]
            soft_axes = [a.name for a in schema.axes if a.kind == "soft"]

            for rec in cand_recs:
                try:
                    ext_msgs = build_extraction_messages(schema, rec["raw_text"])
                    try:
                        ext_resp = await _extract_candidate_axes(
                            rec, ext_msgs, judge_client, client, first_mid, _red
                        )
                    except ArbiterError as exc:
                        if _is_retryable_extraction_error(exc):
                            log.warning(
                                "Extraction retry failed for %s: %s",
                                rec["candidate_id"],
                                _red(str(exc)),
                            )
                            continue
                        raise

                    ext = parse_and_ground_extraction(_extract_text(ext_resp), schema, rec["raw_text"])
                    dv_dict = dict(ext.decision_vector) if isinstance(ext.decision_vector, dict) else {}
                    rec["decision_vector"] = dict(dv_dict)
                    rec["axes"] = dict(dv_dict)

                    cand_gaps = [str(g).strip() for g in (ext.schema_gaps or []) if str(g).strip()]
                    rec["schema_gaps"] = cand_gaps

                    store.save_axes(rec["candidate_id"], ext.decision_vector, ext.quotes)
                    schema_gaps.extend(cand_gaps)
                except ArbiterError:
                    raise
                except Exception as e:
                    log.warning("Extraction failed for %s: %s", rec["candidate_id"], _red(str(e)))
        except ArbiterError:
            raise
        except Exception as e:
            log.warning("Schema induction failed: %s", _red(str(e)))

    # Clustering, drift, agreement views, synthesis
    clusters_dicts: list[dict] = []
    raw_drift: Any = {}
    drift_map: dict[str, Any] = {}
    agreement_views: dict[str, Any] = {}
    brief = None
    brief_md = ""

    try:
        clust = partition_and_cluster(cand_recs, hard_axes, soft_axes)
        clusters_dicts = _to_plain(clust.clusters) if clust.clusters else []
    except ArbiterError:
        raise
    except Exception as e:
        log.warning("Clustering failed: %s", _red(str(e)))

    synth_cfg = _cfg_get(cfg, "synthesis", None)
    drift_cfg = _cfg_get(synth_cfg, "drift", None)
    drift_kwargs: dict[str, Any] = {}
    if isinstance(drift_cfg, Mapping):
        for k in ("n_permutations", "seed", "min_stated_per_model", "fdr_q", "asymmetry_threshold", "strata"):
            if k in drift_cfg:
                drift_kwargs[k] = drift_cfg[k]

    try:
        raw_drift = compute_drift_map(cand_recs, schema=schema, **drift_kwargs)
        drift_map = _to_plain(raw_drift)
    except ArbiterError:
        raise
    except Exception as e:
        log.warning("Drift map failed: %s", _red(str(e)))

    try:
        agreement_views = _to_plain(build_agreement_and_divergence_views(raw_drift, candidates=cand_recs))
    except ArbiterError:
        raise
    except Exception as e:
        log.warning("Agreement views failed: %s", _red(str(e)))

    try:
        brief = select_body_and_tail(cand_recs, clusters_dicts, drift_map, agreement_views=agreement_views)
    except ArbiterError:
        raise
    except Exception as e:
        log.warning("Synthesis failed: %s", _red(str(e)))

    candidates_by_id = {r["candidate_id"]: r for r in cand_recs}
    if brief is not None:
        try:
            brief_md = render_brief_markdown(brief, candidates_by_id, task_title=task_title)
        except ArbiterError:
            raise
        except Exception as e:
            log.warning("Brief render failed: %s", _red(str(e)))
            brief_md = ""
    if not brief_md.strip():
        brief_md = (
            f"# {task_title or 'Fuzzy Design Brief'}\n\n"
            f"_Brief synthesis degraded; {len(cand_recs)} candidate(s) saved in bundle.json._\n"
        )

    bundle = _to_plain(store.export_run_bundle())
    bundle["base_T0"] = base_T0
    bundle["creative"] = creative
    bundle["council"] = council
    bundle["frontier_base"] = frontier_base
    bundle["frontier_creative"] = frontier_creative
    bundle["scout"] = scout_summary
    bundle["cad_previews"] = cad_previews
    bundle["drift_map"] = drift_map
    bundle["agreement_views"] = agreement_views
    bundle["synthesis"] = _to_plain(brief) if brief is not None else {}
    bundle["hard_axes"] = _to_plain(hard_axes)
    bundle["soft_axes"] = _to_plain(soft_axes)
    bundle["schema_gaps"] = _to_plain(schema_gaps)
    bundle["seed_diagnostics"] = seed_diagnostics

    raw_u = getattr(judge_client, "usage", None) if judge_client is not None else None
    bundle["judge_usage"] = dict(raw_u) if isinstance(raw_u, dict) else {}

    return (bundle, brief_md)


def build_report_from_store(store: Any, task_title: str | None = None) -> tuple[dict, str]:
    bundle = _to_plain(store.export_run_bundle())

    candidates_raw = bundle.get("candidates", [])
    axes_raw = bundle.get("axes", [])
    verifications_raw = bundle.get("verifications", [])

    axes_by_cid: dict[str, dict] = {}
    for ax in axes_raw:
        cid = ax.get("candidate_id", "")
        axes_by_cid[cid] = ax

    verif_by_cid: dict[str, dict] = {}
    for v in verifications_raw:
        cid = v.get("candidate_id", "")
        verif_by_cid[cid] = v

    enriched: list[dict] = []
    for cand in candidates_raw:
        cid = cand.get("candidate_id", "")
        v = verif_by_cid.get(cid, {})
        ax = axes_by_cid.get(cid, {})

        dv = ax.get("decision_vector")
        rec: dict[str, Any] = {
            "candidate_id": cid,
            "model_id": cand.get("model_id", ""),
            "stratum": cand.get("stratum", ""),
            "raw_text": cand.get("raw_text", ""),
            "verified": bool(v.get("passed", False)),
            "passed": bool(v.get("passed", False)),
            "valid": bool(v.get("passed", False)),
            "score": v.get("score"),
            "verifier_tier": v.get("tier"),
            "completion_tokens": _safe_int(cand.get("completion_tokens", 0)),
            "decision_vector": _copy_dv(dv),
            "axes": _copy_dv(dv),
            "schema_gaps": list(ax.get("schema_gaps") or cand.get("schema_gaps") or []),
        }
        enriched.append(rec)

    all_hard_keys: set[str] = set()
    for rec in enriched:
        dv = rec.get("decision_vector", {})
        if isinstance(dv, dict):
            all_hard_keys.update(dv.keys())
        elif isinstance(dv, list):
            for item in dv:
                if isinstance(item, dict):
                    all_hard_keys.update(item.keys())

    hard_axes = sorted(all_hard_keys)
    soft_axes: list[str] = []

    clusters_dicts: list[dict] = []
    raw_drift: Any = {}
    drift_map: dict[str, Any] = {}
    agreement_views: dict[str, Any] = {}
    brief = None
    brief_md = ""

    try:
        clust = partition_and_cluster(enriched, hard_axes, soft_axes)
        clusters_dicts = _to_plain(clust.clusters) if clust.clusters else []
    except ArbiterError:
        raise
    except Exception as e:
        log.warning("Recompute clustering failed: %s", redact_error(str(e)))

    try:
        raw_drift = compute_drift_map(enriched)
        drift_map = _to_plain(raw_drift)
    except ArbiterError:
        raise
    except Exception as e:
        log.warning("Recompute drift failed: %s", redact_error(str(e)))

    try:
        agreement_views = _to_plain(build_agreement_and_divergence_views(raw_drift, candidates=enriched))
    except ArbiterError:
        raise
    except Exception as e:
        log.warning("Recompute agreement views failed: %s", redact_error(str(e)))

    try:
        brief = select_body_and_tail(enriched, clusters_dicts, drift_map, agreement_views=agreement_views)
    except ArbiterError:
        raise
    except Exception as e:
        log.warning("Recompute synthesis failed: %s", redact_error(str(e)))

    candidates_by_id = {r["candidate_id"]: r for r in enriched}
    if brief is not None:
        try:
            brief_md = render_brief_markdown(brief, candidates_by_id, task_title=task_title or "Fuzzy Design Brief")
        except ArbiterError:
            raise
        except Exception as e:
            log.warning("Recompute brief render failed: %s", redact_error(str(e)))
            brief_md = ""
    if not brief_md.strip():
        brief_md = (
            f"# {task_title or 'Fuzzy Design Brief'}\n\n"
            f"_Brief synthesis degraded; {len(enriched)} candidate(s) saved in bundle.json._\n"
        )

    bundle["drift_map"] = _to_plain(drift_map)
    bundle["agreement_views"] = _to_plain(agreement_views)
    bundle["synthesis"] = _to_plain(brief) if brief is not None else {}
    bundle["hard_axes"] = _to_plain(hard_axes)
    bundle["soft_axes"] = _to_plain(soft_axes)

    return (bundle, brief_md)

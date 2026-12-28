"""OpenRouter LLM Semantic Concept Grouper for Fuzzy v0.3.

Groups candidate proposals by true underlying concept (not word-overlap) using
a source-blind structured OpenRouter LLM pass (default `openai/gpt-6-luna`),
caches the verified partition permanently in `fuzzy.sqlite`, preserves strict
Fuzzy-only `N_F` accounting and `S1..S7` residual states, and carries over
100% of historical ratings, elections, and `spark_triage` markups losslessly
by `(run_id, candidate_id)`.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

try:
    from fuzzy.embeddings import load_openrouter_api_key
    from fuzzy.spark_core import (
        RESIDUAL_STATES,
        classify_residual_state,
        exact_text_deduplicate,
        extract_deterministic_lead,
        normalize_blind_text,
    )
    from fuzzy.spark_extract import extract_proposals_heuristic
except ImportError:  # pragma: no cover
    from embeddings import load_openrouter_api_key
    from spark_core import (
        RESIDUAL_STATES,
        classify_residual_state,
        exact_text_deduplicate,
        extract_deterministic_lead,
        normalize_blind_text,
    )
    from spark_extract import extract_proposals_heuristic

DEFAULT_GROUPER_MODEL: str = "openai/gpt-6-luna"
OPENROUTER_CHAT_URL: str = "https://openrouter.ai/api/v1/chat/completions"

__all__ = [
    "DEFAULT_GROUPER_MODEL",
    "compute_items_fingerprint",
    "load_cached_grouping",
    "save_cached_grouping",
    "group_items_with_llm",
    "apply_semantic_groups_to_deck",
    "build_semantic_spark_deck_payload",
]


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS semantic_groupings ("
        "deck_id TEXT NOT NULL, "
        "items_sha256 TEXT NOT NULL, "
        "model_id TEXT NOT NULL, "
        "groups_json TEXT NOT NULL, "
        "created_at TEXT NOT NULL, "
        "PRIMARY KEY (deck_id, items_sha256, model_id))"
    )


def compute_items_fingerprint(items: list[dict[str, Any]]) -> str:
    parts = [
        f"{it.get('run_id','')}::{it.get('candidate_id','')}::{it.get('source_kind','fuzzy')}::"
        + hashlib.sha256(str(it.get("raw_text") or "").encode("utf-8")).hexdigest()[:16]
        for it in items
    ]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def load_cached_grouping(
    data_root: str | Path,
    deck_id: str,
    items_sha256: str,
    model_id: str = DEFAULT_GROUPER_MODEL,
) -> list[dict[str, Any]] | None:
    db_path = Path(data_root) / "fuzzy.sqlite"
    if not db_path.is_file():
        return None
    conn = sqlite3.connect(str(db_path))
    try:
        _ensure_table(conn)
        row = conn.execute(
            "SELECT groups_json FROM semantic_groupings "
            "WHERE deck_id = ? AND items_sha256 = ? AND model_id = ?",
            (deck_id, items_sha256, model_id),
        ).fetchone()
        if row is None:
            return None
        parsed = json.loads(row[0])
        return parsed if isinstance(parsed, list) else None
    except (OSError, ValueError, sqlite3.Error):
        return None
    finally:
        conn.close()


def save_cached_grouping(
    data_root: str | Path,
    deck_id: str,
    items_sha256: str,
    groups: list[dict[str, Any]],
    model_id: str = DEFAULT_GROUPER_MODEL,
) -> None:
    db_path = Path(data_root) / "fuzzy.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        _ensure_table(conn)
        conn.execute(
            "INSERT OR REPLACE INTO semantic_groupings "
            "(deck_id, items_sha256, model_id, groups_json, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (deck_id, items_sha256, model_id, json.dumps(groups, ensure_ascii=True), _now_iso()),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _blind_summary_for_item(item: dict[str, Any], prompt_text: str) -> str:
    raw = str(item.get("raw_text") or "")
    cleaned = normalize_blind_text(raw)
    lead = extract_deterministic_lead(raw, prompt_text=prompt_text, max_sentences=3, max_chars=260)
    first_line = ""
    for ln in cleaned.splitlines():
        s = ln.strip()
        if s and len(s) > 4:
            first_line = s[:110]
            break
    if first_line and first_line.lower() not in lead.lower():
        return f"{first_line} — {lead}"[:320]
    return (lead or first_line or cleaned[:240])[:320]


def _extract_json_object(raw: str) -> dict[str, Any]:
    dec = json.JSONDecoder()
    idx = 0
    while idx < len(raw):
        pos = raw.find("{", idx)
        if pos < 0:
            break
        try:
            obj, _ = dec.raw_decode(raw, pos)
            if isinstance(obj, dict) and isinstance(obj.get("groups"), list):
                return obj
        except ValueError:
            pass
        idx = pos + 1
    raise ValueError("LLM semantic grouper did not return a valid JSON object with 'groups'")


def _repair_partition(raw_groups: list[Any], n_items: int, summaries: list[str]) -> list[dict[str, Any]]:
    """Ensure every index 0..n_items-1 appears in EXACTLY ONE group."""
    seen: set[int] = set()
    cleaned: list[dict[str, Any]] = []
    for g in raw_groups:
        if not isinstance(g, dict):
            continue
        title = str(g.get("title") or g.get("concept_title") or "").strip()[:120]
        summary = str(g.get("summary") or "").strip()[:320]
        members_raw = g.get("members") or g.get("indices") or []
        if not isinstance(members_raw, list):
            continue
        valid_idxs: list[int] = []
        for m in members_raw:
            if isinstance(m, bool):
                continue
            try:
                mi = int(m)
            except (TypeError, ValueError):
                continue
            if 0 <= mi < n_items and mi not in seen:
                seen.add(mi)
                valid_idxs.append(mi)
        if valid_idxs:
            if not title:
                title = summaries[valid_idxs[0]][:80]
            cleaned.append({
                "title": title,
                "summary": summary,
                "members": sorted(valid_idxs),
            })

    # Any omitted item becomes its own distinct singleton (never dropped!)
    for idx in range(n_items):
        if idx not in seen:
            cleaned.append({
                "title": summaries[idx][:80] or f"Distinct Concept #{idx + 1}",
                "summary": "",
                "members": [idx],
            })
    return cleaned


def _call_openrouter_chat(
    messages: list[dict[str, str]],
    api_key: str,
    model_id: str,
    timeout_s: float = 120.0,
) -> str:
    payload = json.dumps({
        "model": model_id,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 16000,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")
    req = urllib.request.Request(
        OPENROUTER_CHAT_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/Gatorforgeai/Fuzzy",
            "X-Title": "Fuzzy Semantic Concept Grouper",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_snip = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"OpenRouter semantic grouper HTTP {exc.code}: {err_snip}") from None
    except Exception as exc:
        raise RuntimeError(f"OpenRouter semantic grouper failed: {type(exc).__name__}") from None

    choices = body.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise RuntimeError("OpenRouter semantic grouper returned no choices")
    content = (choices[0].get("message") or {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("OpenRouter semantic grouper returned empty content")
    return content


def group_items_with_llm(
    items: list[dict[str, Any]],
    data_root: str | Path,
    deck_id: str,
    *,
    prompt_text: str = "",
    model_id: str = DEFAULT_GROUPER_MODEL,
    api_key: str | None = None,
    force_refresh: bool = False,
    chat_fn: Callable[[list[dict[str, str]], str, str, float], str] | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Partition `items` into semantic concept groups via cached OpenRouter LLM call."""
    if not items:
        return [], f"llm:{model_id}"
    fp = compute_items_fingerprint(items)
    if not force_refresh:
        cached = load_cached_grouping(data_root, deck_id, fp, model_id=model_id)
        if cached is not None:
            summaries = [_blind_summary_for_item(it, prompt_text) for it in items]
            return _repair_partition(cached, len(items), summaries), f"llm:{model_id} (cached)"

    key = load_openrouter_api_key(api_key)
    caller = chat_fn or _call_openrouter_chat
    if not key and chat_fn is None:
        raise RuntimeError("OPENROUTER_API_KEY unavailable for LLM semantic grouper")

    summaries = [_blind_summary_for_item(it, prompt_text) for it in items]
    catalog_lines = [f"[{i}] {summaries[i]}" for i in range(len(items))]

    sys_msg = (
        "You are an expert product and engineering concept analyst. "
        "Your job is to group anonymous design/feature proposals by their TRUE UNDERLYING USER CONCEPT OR MECHANISM, "
        "ignoring poetic codenames, branding metaphors, or wording differences.\n\n"
        "STRICT RULES:\n"
        "1. MERGE conceptual duplicates aggressively when they solve the same core problem in essentially the same way "
        "(for example: 'Sleep Timer with Auto-Fade', 'Chapter-Boundary Sleep Timer', and 'Smart Bedtime Pause' belong in ONE group; "
        "'Riverbed Bookmark', 'Stone Path Resume Map', and 'Auto-Bookmark on Pause' belong in ONE group unless one introduces a fundamentally different mechanism).\n"
        "2. PRESERVE GENUINE OUTLIERS AND DISTINCT MECHANISMS: Never force unrelated ideas into a grab-bag 'Misc' group! "
        "If an idea is genuinely unique (e.g. battery-cutoff bookmarking, voice margin notes, per-narrator speed, hardware button double-tap rewind), give it its own clean group — singletons (1 member) are valuable and encouraged when truly distinct.\n"
        "3. EVERY SINGLE INDEX from 0 to N-1 MUST appear in EXACTLY ONE group. Omit nothing, duplicate nothing.\n"
        "4. Give every group a crisp, plain-English `title` (3-8 words, NO poetic jargon like 'Riverbed Stone') and a 1-sentence plain-English `summary` describing what distinguishes this concept.\n"
        "5. Return ONLY strict JSON: {\"groups\": [{\"title\": \"...\", \"summary\": \"...\", \"members\": [0, 4, ...]}]}."
    )
    user_msg = (
        f"Task context: {prompt_text[:500] if prompt_text else 'Conceptual design/feature exploration'}\n\n"
        f"Total anonymous proposals: N = {len(items)} (indices 0 to {len(items) - 1}).\n\n"
        "Proposals:\n"
        + "\n".join(catalog_lines)
        + "\n\nPartition ALL indices 0.."
        + str(len(items) - 1)
        + " into clean conceptual groups now. Output JSON only."
    )

    raw_resp = caller(
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
        key,
        model_id,
        150.0,
    )
    parsed = _extract_json_object(raw_resp)
    repaired = _repair_partition(parsed["groups"], len(items), summaries)
    save_cached_grouping(data_root, deck_id, fp, repaired, model_id=model_id)
    return repaired, f"llm:{model_id}"


def apply_semantic_groups_to_deck(
    items: list[dict[str, Any]],
    groups: list[dict[str, Any]],
    *,
    deck_id: str,
    title: str,
    run_ids: list[str],
    prompt_text: str,
    prompt_sha256: str,
    hard_constraints: list[str],
    hard_axes: list[str],
    soft_axes: list[str],
    domain: str,
    agreement_views: Any,
    drift_map: Any,
    ratings_by_parent: dict[tuple[str, str], dict[str, Any]],
    triage_by_parent: dict[tuple[str, str], dict[str, Any]],
    grouper_backend: str,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Assemble a full v0.3 Spark Deck payload + lossless remapped triage state from LLM groups."""
    deduped, exact_dedup_groups = exact_text_deduplicate(list(items))
    # Guarantee every index 0..n-1 lands in exactly one group even if caller passed unrepaired groups
    n = len(items)
    summaries = [_blind_summary_for_item(it, prompt_text) for it in items]
    repaired_groups = _repair_partition(groups, n, summaries)
    tier_rank = {"V0": 0, "V1": 1, "V2": 2}

    built: list[tuple[tuple[Any, ...], dict[str, Any], dict[str, Any] | None]] = []
    for g in repaired_groups:
        idxs = [i for i in g.get("members", []) if 0 <= i < n]
        if not idxs:
            continue
        cl_items = [items[i] for i in idxs]
        fuzzy_items = [it for it in cl_items if str(it.get("source_kind") or "fuzzy") == "fuzzy"]
        fuzzy_pids = sorted({(str(it["run_id"]), str(it["candidate_id"])) for it in fuzzy_items})
        all_pids = sorted({(str(it["run_id"]), str(it["candidate_id"])) for it in cl_items})
        n_fuzzy = len(fuzzy_pids)

        if n_fuzzy == 0:
            support_class = "council_only"
        elif n_fuzzy <= 2:
            support_class = "rare_fuzzy"
        else:
            support_class = "recurring_fuzzy"

        c_flags = {
            "in_local_council_draft": any(it.get("source_kind") == "local_council_draft" for it in cl_items),
            "in_local_council_synthesis": any(it.get("source_kind") == "local_council_synthesis" for it in cl_items),
            "in_frontier_council_draft": any(it.get("source_kind") == "frontier_council_draft" for it in cl_items),
            "in_frontier_council_synthesis": any(it.get("source_kind") == "frontier_council_synthesis" for it in cl_items),
        }
        in_local = c_flags["in_local_council_draft"] or c_flags["in_local_council_synthesis"]
        in_frontier = c_flags["in_frontier_council_draft"] or c_flags["in_frontier_council_synthesis"]
        residual_state = classify_residual_state(in_local, in_frontier, n_fuzzy > 0)

        # Rank members: prefer Fuzzy over Council as rep if Fuzzy exists, verified first, higher rating/score first
        ranked = sorted(
            cl_items,
            key=lambda it: (
                0 if str(it.get("source_kind") or "fuzzy") == "fuzzy" else 1,
                not bool(it.get("verified", True)),
                tier_rank.get(str(it.get("verifier_tier") or "V2"), 3),
                -float((ratings_by_parent.get((str(it["run_id"]), str(it["candidate_id"]))) or {}).get("rating") or 0),
                -float(it.get("score") or 0.0),
                str(it["run_id"]),
                str(it["candidate_id"]),
            ),
        )
        rep = ranked[0]
        rep_parent = [str(rep["run_id"]), str(rep["candidate_id"])]
        lead_text = extract_deterministic_lead(str(rep.get("raw_text") or ""), prompt_text=prompt_text, max_sentences=8, max_chars=1050)

        # Build concise variation notes from other members (distinct angles)
        variation_notes: list[dict[str, str]] = []
        rep_short = extract_deterministic_lead(str(rep.get("raw_text") or ""), prompt_text=prompt_text, max_sentences=1, max_chars=180)
        for other in ranked[1:7]:
            o_lead = extract_deterministic_lead(str(other.get("raw_text") or ""), prompt_text=prompt_text, max_sentences=1, max_chars=220)
            if o_lead and o_lead != rep_short:
                variation_notes.append({
                    "parent_id": f"{other['run_id']}::{other['candidate_id']}",
                    "note": o_lead,
                })

        # Roll up ALL prior ratings, elections, AND live spark_triage markups across EVERY member losslessly!
        per_run_ratings: list[dict[str, Any]] = []
        concatenated_notes: list[dict[str, Any]] = []
        triage_hits: list[dict[str, Any]] = []

        for r_id, c_id in all_pids:
            rmeta = ratings_by_parent.get((r_id, c_id))
            if rmeta:
                r_val = rmeta.get("rating")
                el_val = bool(rmeta.get("elected", False))
                if r_val is not None or el_val:
                    per_run_ratings.append({
                        "run_id": r_id,
                        "candidate_id": c_id,
                        "parent_id": f"{r_id}::{c_id}",
                        "rating": r_val,
                        "elected": el_val,
                        "implementation_status": str(rmeta.get("implementation_status") or ""),
                    })
                n_txt = str(rmeta.get("notes") or "").strip()
                if n_txt:
                    concatenated_notes.append({
                        "run_id": r_id,
                        "candidate_id": c_id,
                        "parent_id": f"{r_id}::{c_id}",
                        "note": n_txt,
                        "confirmed": False,
                        "source": "prior_run_observation",
                    })
            th = triage_by_parent.get((r_id, c_id))
            if th:
                triage_hits.append(th)
                tn_txt = str(th.get("notes") or "").strip()
                if tn_txt:
                    concatenated_notes.append({
                        "run_id": r_id,
                        "candidate_id": c_id,
                        "parent_id": f"{r_id}::{c_id}",
                        "note": tn_txt,
                        "confirmed": th.get("intent_state") == "confirmed",
                        "source": "spark_triage",
                    })

        # Compute lossless carried-over spark state when ANY member was previously triaged in spark_triage
        carried_state: dict[str, Any] | None = None
        if triage_hits:
            all_ratings_vals = [
                int(h["rating"]) for h in triage_hits
                if isinstance(h.get("rating"), (int, float)) and not isinstance(h.get("rating"), bool)
            ] + [
                int(r["rating"]) for r in per_run_ratings
                if isinstance(r.get("rating"), (int, float)) and not isinstance(r.get("rating"), bool)
            ]
            best_rating = max(all_ratings_vals) if all_ratings_vals else None
            has_confirmed = any(h.get("intent_state") == "confirmed" for h in triage_hits)
            has_nominated = any(h.get("intent_state") == "nominated" for h in triage_hits)
            has_pre_elected = any(r.get("elected") for r in per_run_ratings)
            all_rejected = all(h.get("intent_state") == "reject" for h in triage_hits) and not has_pre_elected

            if has_confirmed or (has_nominated and any(str(h.get("notes") or "").strip() for h in triage_hits)) or has_pre_elected:
                eff_intent = "confirmed"
            elif all_rejected:
                eff_intent = "reject"
            else:
                eff_intent = "observation"

            unique_display_notes: list[str] = []
            for cn in concatenated_notes:
                nt = str(cn.get("note") or "")
                if nt and nt not in unique_display_notes:
                    unique_display_notes.append(nt)
            merged_notes = "\n".join(unique_display_notes)
            carried_state = {
                "rating": best_rating,
                "intent_state": eff_intent,
                "notes": merged_notes,
                "carried_from": sorted({str(h.get("spark_id") or "") for h in triage_hits if h.get("spark_id")}),
                "reviewed": True,
            }

        members_out: list[dict[str, Any]] = []
        for it in ranked:
            r_id, c_id = str(it["run_id"]), str(it["candidate_id"])
            rmeta = ratings_by_parent.get((r_id, c_id), {})
            members_out.append({
                "proposal_id": f"{r_id}::{c_id}::p1",
                "parent_id": f"{r_id}::{c_id}",
                "run_id": r_id,
                "candidate_id": c_id,
                "source_kind": str(it.get("source_kind") or "fuzzy"),
                "model_id": str(it.get("model_id") or ""),
                "stratum": str(it.get("stratum") or "mid"),
                "temperature": it.get("temperature", 0.7),
                "verified": bool(it.get("verified", True)),
                "verifier_tier": str(it.get("verifier_tier") or "V2"),
                "score": float(it.get("score") or 0.0),
                "support_distance": 0.0,
                "mechanism": str(g.get("title") or ""),
                "excerpt": str(it.get("raw_text") or "")[:800],
                "rating": rmeta.get("rating"),
                "notes": str(rmeta.get("notes") or ""),
                "elected": bool(rmeta.get("elected", False)),
            })

        spark_obj = {
            "spark_id": "",
            "concept_title": str(g.get("title") or "").strip(),
            "concept_summary": str(g.get("summary") or "").strip(),
            "n_fuzzy": n_fuzzy,
            "support_class": support_class,
            "residual_state": residual_state,
            "council_flags": c_flags,
            "representative_parent": rep_parent,
            "lead_text": lead_text,
            "variation_notes": variation_notes,
            "hard_attributes": {},
            "schema_gaps": [],
            "is_schema_gap_protected": False,
            "scoped_sizing": {},
            "conditional_1a_risks": [],
            "members": members_out,
            "proposal_ids": [m["proposal_id"] for m in members_out],
            "parent_ids": [[p[0], p[1]] for p in all_pids],
            "fuzzy_parent_ids": [[p[0], p[1]] for p in fuzzy_pids],
            "per_run_ratings": per_run_ratings,
            "concatenated_notes": concatenated_notes,
        }
        sort_key = (-n_fuzzy, residual_state, all_pids[0] if all_pids else ("", ""))
        built.append((sort_key, spark_obj, carried_state))

    built.sort(key=lambda t: t[0])
    sparks_out: list[dict[str, Any]] = []
    remapped_triage: dict[str, dict[str, Any]] = {}
    for idx, (_, sp, cstate) in enumerate(built, start=1):
        sid = f"SP-{idx:03d}"
        sp["spark_id"] = sid
        sparks_out.append(sp)
        if cstate is not None:
            remapped_triage[sid] = cstate

    state_counts = {s: 0 for s in RESIDUAL_STATES}
    for sp in sparks_out:
        state_counts[sp["residual_state"]] = state_counts.get(sp["residual_state"], 0) + 1

    rare_ids = [sp["spark_id"] for sp in sparks_out if 1 <= sp["n_fuzzy"] <= 2]
    council_only_ids = [sp["spark_id"] for sp in sparks_out if sp["n_fuzzy"] == 0]
    fuzzy_sparks_cnt = sum(1 for sp in sparks_out if sp["n_fuzzy"] > 0)
    recurring_cnt = sum(1 for sp in sparks_out if sp["n_fuzzy"] >= 3)

    council_archive: list[dict[str, Any]] = []
    raw_candidates_index: dict[str, dict[str, Any]] = {}
    for it in items:
        pid = f"{it['run_id']}::{it['candidate_id']}"
        rmeta = ratings_by_parent.get((str(it["run_id"]), str(it["candidate_id"])), {})
        rec = {
            "parent_id": pid,
            "run_id": str(it["run_id"]),
            "candidate_id": str(it["candidate_id"]),
            "source_kind": str(it.get("source_kind") or "fuzzy"),
            "model_id": str(it.get("model_id") or ""),
            "stratum": str(it.get("stratum") or "mid"),
            "temperature": it.get("temperature", 0.7),
            "verified": bool(it.get("verified", True)),
            "verifier_tier": str(it.get("verifier_tier") or "V2"),
            "score": float(it.get("score") or 0.0),
            "rating": rmeta.get("rating"),
            "notes": str(rmeta.get("notes") or ""),
            "elected": bool(rmeta.get("elected", False)),
            "raw_text": str(it.get("raw_text") or ""),
        }
        raw_candidates_index[pid] = rec
        if rec["source_kind"] != "fuzzy":
            council_archive.append(rec)

    stats = {
        "total_input_draws": n,
        "unique_exact_texts": len(deduped),
        "total_proposals": n,
        "total_sparks": len(sparks_out),
        "fuzzy_sparks": fuzzy_sparks_cnt,
        "council_only_sparks": len(council_only_ids),
        "rare_fuzzy_sparks": len(rare_ids),
        "recurring_fuzzy_sparks": recurring_cnt,
        "reading_reduction_ratio": round(1.0 - (len(sparks_out) / max(1, n)), 4),
        "mean_k_by_model": {},
        "max_k_r": 1,
        "rare_pool_share": round(len(rare_ids) / max(1, fuzzy_sparks_cnt), 4),
        "clustering_backend": grouper_backend,
    }

    payload = {
        "deck_id": deck_id,
        "title": title,
        "domain": domain,
        "mode": "exploratory_pooled" if len(run_ids) > 1 else "single_protocol",
        "tau": 0.0,
        "w_emb": 1.0,
        "clustering_backend": grouper_backend,
        "run_ids": list(run_ids),
        "prompt_text": prompt_text,
        "prompt_sha256": prompt_sha256,
        "hard_constraints": hard_constraints,
        "hard_axes": hard_axes,
        "soft_axes": soft_axes,
        "sparks": sparks_out,
        "rare_fuzzy_spark_ids": rare_ids,
        "council_only_spark_ids": council_only_ids,
        "params_1a_u": [],
        "params_1a_c": [],
        "state_counts": state_counts,
        "boundary_pairs": {"nearest_cross_cluster": [], "farthest_within_cluster": []},
        "tie_breaker_log": [],
        "exact_dedup_groups": exact_dedup_groups,
        "pooling_warnings": [],
        "jsd_disabled_reason": (
            "exploratory_pooled multi-run mode disables between-model JSD"
            if len(run_ids) > 1 else ""
        ),
        "stats": stats,
        "agreement_views": agreement_views,
        "drift_map": drift_map,
        "council_archive": council_archive,
        "raw_candidates_index": raw_candidates_index,
    }
    return payload, remapped_triage


def build_semantic_spark_deck_payload(
    items: list[dict[str, Any]],
    data_root: str | Path,
    deck_id: str,
    *,
    title: str = "",
    run_ids: list[str] | None = None,
    prompt_text: str = "",
    prompt_sha256: str = "",
    hard_constraints: list[str] | None = None,
    hard_axes: list[str] | None = None,
    soft_axes: list[str] | None = None,
    domain: str = "general",
    agreement_views: Any = None,
    drift_map: Any = None,
    ratings_by_parent: dict[tuple[str, str], dict[str, Any]] | None = None,
    triage_by_parent: dict[tuple[str, str], dict[str, Any]] | None = None,
    model_id: str = DEFAULT_GROUPER_MODEL,
    api_key: str | None = None,
    force_refresh: bool = False,
    chat_fn: Callable[[list[dict[str, str]], str, str, float], str] | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Run (or load cached) LLM semantic grouping and build the full v0.3 Spark Deck payload."""
    groups, backend = group_items_with_llm(
        items,
        data_root,
        deck_id,
        prompt_text=prompt_text,
        model_id=model_id,
        api_key=api_key,
        force_refresh=force_refresh,
        chat_fn=chat_fn,
    )
    inferred_runs = (
        list(run_ids)
        if run_ids is not None
        else sorted({str(it.get("run_id") or "") for it in items if it.get("run_id")})
    )
    return apply_semantic_groups_to_deck(
        items,
        groups,
        deck_id=deck_id,
        title=title or deck_id,
        run_ids=inferred_runs,
        prompt_text=prompt_text,
        prompt_sha256=prompt_sha256,
        hard_constraints=list(hard_constraints or []),
        hard_axes=list(hard_axes or []),
        soft_axes=list(soft_axes or []),
        domain=domain,
        agreement_views=agreement_views if agreement_views is not None else {},
        drift_map=drift_map if drift_map is not None else {},
        ratings_by_parent=ratings_by_parent or {},
        triage_by_parent=triage_by_parent or {},
        grouper_backend=backend,
    )

"""Fuzzy v0.3 Multi-Run Spark Deck Loader & D15 Portable Concept Brief Renderer.

Loads any single run or compatible multi-run pool from data_root (fuzzy.sqlite
+ runs/<run_id>/bundle.json), preserving all historical candidates, Council
drafts/syntheses, per-run ratings, elected marks, and review notes losslessly.
Renders portable, workflow-agnostic Concept Briefs (.md) strictly gating on
intent_state == "confirmed" and stamping NEEDS RE-VERIFICATION when human
overrides are applied.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

try:
    from fuzzy.sparks import build_two_step_spark_report
except ImportError:  # pragma: no cover
    from sparks import build_two_step_spark_report

VALID_INTENT_STATES: set[str] = {"observation", "reject", "nominated", "confirmed"}


def _to_json_safe(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: _to_json_safe(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, dict):
        return {str(k): _to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_to_json_safe(x) for x in obj]
    return str(obj)


def _safe_float_val(val: Any, default: float) -> float:
    if val is None or isinstance(val, bool):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _extract_council_items(
    bundle: dict[str, Any],
    run_id: str,
    key: str,
    draft_kind: str,
    syn_kind: str,
    prefix: str,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    block = bundle.get(key)
    if not isinstance(block, dict):
        return out
    for idx, d in enumerate(block.get("drafts") or [], start=1):
        txt = (d.get("text") if isinstance(d, dict) else str(d)) or ""
        if txt.strip():
            out.append({
                "run_id": run_id,
                "candidate_id": f"{prefix}-D{idx}",
                "source_kind": draft_kind,
                "model_id": str(d.get("model_id") or "") if isinstance(d, dict) else "",
                "stratum": "council",
                "temperature": _safe_float_val(d.get("temperature") if isinstance(d, dict) else None, 0.0),
                "raw_text": txt,
                "axes": {},
                "schema_gaps": [],
                "verified": True,
                "verifier_tier": "V0",
                "score": 1.0,
            })
    syn_txt = str(block.get("text") or "")
    if syn_txt.strip():
        out.append({
            "run_id": run_id,
            "candidate_id": f"{prefix}-SYN",
            "source_kind": syn_kind,
            "model_id": str(block.get("model_id") or ""),
            "stratum": "council",
            "temperature": _safe_float_val(block.get("temperature"), 0.0),
            "raw_text": syn_txt,
            "axes": {},
            "schema_gaps": [],
            "verified": True,
            "verifier_tier": "V0",
            "score": 1.0,
        })
    return out


def load_run_items_for_sparks(
    data_root: str | Path,
    run_id: str,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[tuple[str, str], dict[str, Any]]]:
    """Load candidates, Council items, run metadata, and lossless ratings/notes."""
    root = Path(data_root)
    db_path = root / "fuzzy.sqlite"
    bundle_path = root / "runs" / run_id / "bundle.json"

    bundle: dict[str, Any] = {}
    if bundle_path.is_file():
        loaded = json.loads(bundle_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            b_rid = loaded.get("run_id")
            if b_rid is not None and str(b_rid).strip() and str(b_rid) != run_id:
                raise ValueError(f"bundle.json run_id mismatch: expected {run_id!r}, got {b_rid!r}")
            bundle = loaded

    db_has_run = False
    items: list[dict[str, Any]] = []
    ratings_by_parent: dict[tuple[str, str], dict[str, Any]] = {}
    run_meta: dict[str, Any] = {
        "run_id": run_id,
        "task_id": str(bundle.get("task_id") or bundle.get("title") or run_id),
        "domain": str(bundle.get("domain") or bundle.get("profile") or "general"),
        "prompt_sha256": str(bundle.get("prompt_sha256") or ""),
        "prompt_text": str(bundle.get("prompt") or ""),
        "hard_constraints": list(bundle.get("hard_constraints") or []),
        "hard_axes": list(bundle.get("hard_axes") or []),
        "soft_axes": list(bundle.get("soft_axes") or []),
        "agreement_views": bundle.get("agreement_views") or {},
        "drift_map": bundle.get("drift_map") or {},
    }

    jsonl_meta: dict[str, dict[str, Any]] = {}
    jsonl_path = root / "runs" / run_id / "candidates.jsonl"
    if jsonl_path.is_file():
        for raw_line in jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not raw_line.strip():
                continue
            try:
                jobj = json.loads(raw_line)
            except ValueError:
                continue
            if isinstance(jobj, dict) and jobj.get("candidate_id"):
                jsonl_meta[str(jobj["candidate_id"])] = jobj

    b_cands = {
        str(c.get("candidate_id")): c
        for c in (bundle.get("candidates") or [])
        if isinstance(c, dict) and c.get("candidate_id")
    }
    b_axes: dict[str, dict[str, Any]] = {}
    for ax in bundle.get("axes") or []:
        if isinstance(ax, dict) and ax.get("candidate_id") and isinstance(ax.get("decision_vector"), dict):
            b_axes[str(ax["candidate_id"])] = dict(ax["decision_vector"])
    b_ver: dict[str, dict[str, Any]] = {}
    for vr in bundle.get("verifications") or []:
        if isinstance(vr, dict) and vr.get("candidate_id"):
            b_ver[str(vr["candidate_id"])] = {
                "verified": bool(vr.get("passed", vr.get("verified", True))),
                "verifier_tier": str(vr.get("tier") or vr.get("verifier") or "V2"),
                "score": float(vr.get("score") or 0.0),
            }

    if db_path.is_file():
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            rrow = conn.execute(
                "SELECT r.run_id, r.task_id, r.domain, t.prompt_sha256, t.prompt_text "
                "FROM runs r LEFT JOIN tasks t ON r.task_id = t.task_id WHERE r.run_id = ?",
                (run_id,),
            ).fetchone()
            if rrow is not None:
                db_has_run = True
                run_meta["task_id"] = str(rrow["task_id"] or run_meta["task_id"])
                run_meta["domain"] = str(rrow["domain"] or run_meta["domain"])
                if rrow["prompt_sha256"]:
                    run_meta["prompt_sha256"] = str(rrow["prompt_sha256"])
                if rrow["prompt_text"] and not run_meta["prompt_text"]:
                    run_meta["prompt_text"] = str(rrow["prompt_text"])

                axes_by_cid: dict[str, dict[str, Any]] = dict(b_axes)
                for ar in conn.execute(
                    "SELECT candidate_id, axis_name, value FROM candidate_axes WHERE run_id = ?",
                    (run_id,),
                ):
                    axes_by_cid.setdefault(str(ar["candidate_id"]), {})[str(ar["axis_name"])] = ar["value"]

                ver_by_cid: dict[str, dict[str, Any]] = dict(b_ver)
                for vr in conn.execute(
                    "SELECT candidate_id, verified, verifier, score FROM verifications WHERE run_id = ?",
                    (run_id,),
                ):
                    ver_by_cid[str(vr["candidate_id"])] = {
                        "verified": bool(vr["verified"]),
                        "verifier_tier": str(vr["verifier"] or "V0"),
                        "score": float(vr["score"] or 0.0),
                    }

                note_blocks: dict[tuple[str, str], list[str]] = {}
                for rt in conn.execute(
                    "SELECT candidate_id, rating, notes FROM ratings WHERE run_id = ? "
                    "ORDER BY created_at ASC, rowid ASC",
                    (run_id,),
                ):
                    cid = str(rt["candidate_id"])
                    key = (run_id, cid)
                    rec = ratings_by_parent.setdefault(key, {
                        "run_id": run_id,
                        "candidate_id": cid,
                        "rating": None,
                        "notes": "",
                        "elected": False,
                        "implementation_status": "",
                    })
                    if rt["rating"] is not None:
                        rec["rating"] = int(round(float(rt["rating"])))
                    raw_note = str(rt["notes"] or "")
                    if raw_note.strip():
                        blocks = note_blocks.setdefault(key, [])
                        if not any(b.strip() == raw_note.strip() for b in blocks):
                            blocks.append(raw_note)
                            rec["notes"] = "\n".join(blocks)

                for el in conn.execute(
                    "SELECT candidate_id, elected, implementation_status, rationale FROM elections WHERE run_id = ?",
                    (run_id,),
                ):
                    cid = str(el["candidate_id"])
                    key = (run_id, cid)
                    rec = ratings_by_parent.setdefault(key, {
                        "run_id": run_id,
                        "candidate_id": cid,
                        "rating": None,
                        "notes": "",
                        "elected": False,
                        "implementation_status": "",
                    })
                    rec["elected"] = bool(el["elected"])
                    rec["implementation_status"] = str(el["implementation_status"] or "")
                    raw_rat = str(el["rationale"] or "")
                    if raw_rat.strip():
                        blocks = note_blocks.setdefault(key, [])
                        if not any(b.strip() == raw_rat.strip() for b in blocks):
                            blocks.append(raw_rat)
                            rec["notes"] = "\n".join(blocks)

                for cr in conn.execute(
                    "SELECT candidate_id, arm, stratum, raw_text, score, meta_json "
                    "FROM candidates WHERE run_id = ? ORDER BY candidate_id",
                    (run_id,),
                ):
                    cid = str(cr["candidate_id"])
                    bc = b_cands.get(cid, {})
                    jm = jsonl_meta.get(cid, {})
                    meta_j: dict[str, Any] = {}
                    if cr["meta_json"]:
                        try:
                            parsed_m = json.loads(cr["meta_json"])
                            if isinstance(parsed_m, dict):
                                meta_j = parsed_m
                        except ValueError:
                            pass
                    vr = ver_by_cid.get(cid, {
                        "verified": True,
                        "verifier_tier": "V2",
                        "score": float(cr["score"] or 0.0),
                    })
                    if "temperature" in bc and bc["temperature"] is not None:
                        raw_t = bc["temperature"]
                    elif meta_j.get("temperature") is not None:
                        raw_t = meta_j.get("temperature")
                    else:
                        raw_t = jm.get("temperature")
                    items.append({
                        "run_id": run_id,
                        "candidate_id": cid,
                        "source_kind": "fuzzy",
                        "model_id": str(bc.get("model_id") or meta_j.get("model_id") or jm.get("model_id") or jm.get("model") or ""),
                        "stratum": str(cr["stratum"] or bc.get("stratum") or jm.get("stratum") or "mid"),
                        "temperature": _safe_float_val(raw_t, 0.7),
                        "raw_text": str(cr["raw_text"] or bc.get("raw_text") or ""),
                        "axes": axes_by_cid.get(cid, {}),
                        "schema_gaps": list(bc.get("schema_gaps") or []),
                        "verified": bool(vr["verified"]),
                        "verifier_tier": str(vr["verifier_tier"]),
                        "score": _safe_float_val(vr.get("score"), 0.0),
                    })
        finally:
            conn.close()

    bundle_has_run = bool(bundle) and str(bundle.get("run_id") or "").strip() == run_id
    if not db_has_run and not bundle_has_run:
        raise FileNotFoundError(f"run_id not found in SQLite or bundle.json: {run_id}")

    seen_cids = {it["candidate_id"] for it in items}
    if bundle:
        for c in bundle.get("candidates") or []:
            if not isinstance(c, dict):
                continue
            cid = str(c.get("candidate_id") or "")
            if not cid or cid in seen_cids:
                continue
            seen_cids.add(cid)
            vr = b_ver.get(cid, {"verified": True, "verifier_tier": "V2", "score": _safe_float_val(c.get("score"), 0.0)})
            items.append({
                "run_id": run_id,
                "candidate_id": cid,
                "source_kind": "fuzzy",
                "model_id": str(c.get("model_id") or ""),
                "stratum": str(c.get("stratum") or "mid"),
                "temperature": _safe_float_val(c.get("temperature"), 0.7),
                "raw_text": str(c.get("raw_text") or ""),
                "axes": b_axes.get(cid, {}),
                "schema_gaps": list(c.get("schema_gaps") or []),
                "verified": bool(vr["verified"]),
                "verifier_tier": str(vr["verifier_tier"]),
                "score": _safe_float_val(vr.get("score"), 0.0),
            })
    if not db_has_run and bundle:
        rs_path = root / "runs" / run_id / "review_state.json"
        if rs_path.is_file():
            try:
                rs = json.loads(rs_path.read_text(encoding="utf-8"))
                if isinstance(rs, dict):
                    for cid, rval in (rs.get("ratings") or {}).items():
                        rec = ratings_by_parent.setdefault((run_id, str(cid)), {
                            "run_id": run_id, "candidate_id": str(cid),
                            "rating": None, "notes": "", "elected": False, "implementation_status": "",
                        })
                        if isinstance(rval, (int, float)) and not isinstance(rval, bool):
                            rec["rating"] = int(round(float(rval)))
                    for cid, nval in (rs.get("notes") or {}).items():
                        rec = ratings_by_parent.setdefault((run_id, str(cid)), {
                            "run_id": run_id, "candidate_id": str(cid),
                            "rating": None, "notes": "", "elected": False, "implementation_status": "",
                        })
                        if isinstance(nval, str) and nval.strip():
                            rec["notes"] = nval
                    for cid, elv in (rs.get("elections") or {}).items():
                        if isinstance(elv, dict):
                            rec = ratings_by_parent.setdefault((run_id, str(cid)), {
                                "run_id": run_id, "candidate_id": str(cid),
                                "rating": None, "notes": "", "elected": False, "implementation_status": "",
                            })
                            rec["elected"] = bool(elv.get("elected", False))
                            rec["implementation_status"] = str(elv.get("implementation_status") or "")
            except (OSError, ValueError):
                pass

    if not run_meta["prompt_sha256"] and run_meta["prompt_text"]:
        run_meta["prompt_sha256"] = hashlib.sha256(run_meta["prompt_text"].encode("utf-8")).hexdigest()[:16]

    # Append Local & Frontier Council drafts/syntheses from bundle.json when present
    items.extend(_extract_council_items(
        bundle, run_id, "council", "local_council_draft", "local_council_synthesis", "LC",
    ))
    items.extend(_extract_council_items(
        bundle, run_id, "frontier_council", "frontier_council_draft", "frontier_council_synthesis", "FC",
    ))

    return items, run_meta, ratings_by_parent


def list_compatible_pools(data_root: str | Path) -> list[dict[str, Any]]:
    """Group SQLite runs sharing the same non-empty prompt_sha256 (count >= 2)."""
    db_path = Path(data_root) / "fuzzy.sqlite"
    if not db_path.is_file():
        return []
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT r.run_id, r.task_id, r.domain, t.prompt_sha256, t.prompt_text "
            "FROM runs r JOIN tasks t ON r.task_id = t.task_id "
            "WHERE t.prompt_sha256 IS NOT NULL AND TRIM(t.prompt_sha256) != '' "
            "ORDER BY r.run_id ASC"
        ).fetchall()
        grouped: dict[str, list[sqlite3.Row]] = {}
        for r in rows:
            sha = str(r["prompt_sha256"]).strip()
            grouped.setdefault(sha, []).append(r)

        pools: list[dict[str, Any]] = []
        for sha, rlist in grouped.items():
            if len(rlist) < 2:
                continue
            rids = [str(r["run_id"]) for r in rlist]
            placeholders = ",".join("?" for _ in rids)
            total_cands = conn.execute(
                f"SELECT COUNT(*) FROM candidates WHERE run_id IN ({placeholders})", rids
            ).fetchone()[0]
            rated_cnt = conn.execute(
                f"SELECT COUNT(DISTINCT run_id || '::' || candidate_id) FROM ratings "
                f"WHERE run_id IN ({placeholders}) AND rating IS NOT NULL",
                rids,
            ).fetchone()[0]
            elected_cnt = conn.execute(
                f"SELECT COUNT(*) FROM elections WHERE run_id IN ({placeholders}) AND elected = 1",
                rids,
            ).fetchone()[0]
            latest = rlist[-1]
            pools.append({
                "pool_id": sha[:12],
                "prompt_sha256": sha,
                "title": str(latest["task_id"] or sha[:12]),
                "domain": str(latest["domain"] or "general"),
                "run_ids": rids,
                "total_candidates": int(total_cands),
                "rated_count": int(rated_cnt),
                "elected_count": int(elected_cnt),
            })
        pools.sort(key=lambda p: (-p["total_candidates"], p["pool_id"]))
        return pools
    finally:
        conn.close()


def build_spark_deck_payload(
    data_root: str | Path,
    run_ids: list[str],
    *,
    tau: float = 0.65,
    w_emb: float = 0.65,
    allow_prompt_mismatch: bool = False,
    title: str | None = None,
    embed_fn: Any | None = None,
) -> dict[str, Any]:
    """Build a JSON-serializable Blind Spark Deck payload for 1+ runs."""
    if not isinstance(run_ids, list) or not run_ids or not all(isinstance(r, str) and r.strip() for r in run_ids):
        raise ValueError("run_ids must be a non-empty list of non-empty strings")

    all_items: list[dict[str, Any]] = []
    all_ratings: dict[tuple[str, str], dict[str, Any]] = {}
    runs_meta: list[dict[str, Any]] = []
    hard_axes: list[str] = []
    soft_axes: list[str] = []
    hard_constraints: list[str] = []
    prompt_text = ""
    prompt_sha256 = ""
    agreement_views: Any = {}
    drift_map: Any = {}
    derived_title = ""
    derived_domain = ""

    for rid in run_ids:
        its, meta, rmap = load_run_items_for_sparks(data_root, rid)
        all_items.extend(its)
        all_ratings.update(rmap)
        runs_meta.append({
            "run_id": rid,
            "prompt_sha256": meta["prompt_sha256"],
            "hard_constraints": [] if len(run_ids) > 1 and not meta["hard_constraints"] else meta["hard_constraints"],
        })
        for ax in meta["hard_axes"]:
            if ax not in hard_axes:
                hard_axes.append(ax)
        for ax in meta["soft_axes"]:
            if ax not in soft_axes and ax not in hard_axes:
                soft_axes.append(ax)
        soft_axes = [ax for ax in soft_axes if ax not in hard_axes]
        if meta["hard_constraints"]:
            hard_constraints = list(meta["hard_constraints"])
        if meta["prompt_text"] and not prompt_text:
            prompt_text = meta["prompt_text"]
        if meta["prompt_sha256"] and not prompt_sha256:
            prompt_sha256 = meta["prompt_sha256"]
        if meta["agreement_views"]:
            agreement_views = meta["agreement_views"]
        if meta["drift_map"]:
            drift_map = meta["drift_map"]
        derived_title = meta["task_id"] or derived_title
        derived_domain = meta["domain"] or derived_domain

    # Only normalize hard_constraints to [] if at least one pooled legacy run had no bundle constraints
    if len(run_ids) > 1 and any(not rm["hard_constraints"] for rm in runs_meta):
        for rm in runs_meta:
            rm["hard_constraints"] = []

    report = build_two_step_spark_report(
        all_items,
        hard_axes=hard_axes,
        soft_axes=soft_axes,
        prompt_text=prompt_text,
        tau=tau,
        w_emb=w_emb,
        embed_fn=embed_fn,
        runs_meta=runs_meta,
        allow_prompt_mismatch=allow_prompt_mismatch,
        ratings_by_parent=all_ratings,
    )

    council_archive: list[dict[str, Any]] = []
    raw_candidates_index: dict[str, dict[str, Any]] = {}
    for it in all_items:
        pid = f"{it['run_id']}::{it['candidate_id']}"
        rmeta = all_ratings.get((it["run_id"], it["candidate_id"]), {})
        rec = {
            "parent_id": pid,
            "run_id": it["run_id"],
            "candidate_id": it["candidate_id"],
            "source_kind": it["source_kind"],
            "model_id": it.get("model_id") or "",
            "stratum": it.get("stratum") or "mid",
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
        if it["source_kind"] != "fuzzy":
            council_archive.append(rec)

    deck_id = run_ids[0] if len(run_ids) == 1 else (prompt_sha256[:12] if prompt_sha256 else hashlib.sha256("|".join(run_ids).encode("utf-8")).hexdigest()[:12])
    payload = _to_json_safe(report)
    if not isinstance(payload, dict):
        payload = {}
    mode_val = payload.get("mode")
    if not isinstance(mode_val, str) or not mode_val.strip():
        mode_val = "exploratory_pooled" if len(run_ids) > 1 else "single_protocol"
    payload.update({
        "mode": mode_val,
        "deck_id": deck_id,
        "title": title or derived_title or deck_id,
        "domain": derived_domain or "general",
        "run_ids": list(run_ids),
        "prompt_text": prompt_text,
        "prompt_sha256": prompt_sha256,
        "hard_constraints": hard_constraints,
        "hard_axes": hard_axes,
        "soft_axes": soft_axes,
        "agreement_views": _to_json_safe(agreement_views),
        "drift_map": _to_json_safe(drift_map),
        "council_archive": council_archive,
        "raw_candidates_index": raw_candidates_index,
    })
    return payload


def render_concept_brief_markdown(
    spark: dict[str, Any],
    *,
    intent_state: str,
    confirmed_direction: str = "",
    task_title: str = "",
    prompt_text: str = "",
    representative_text: str = "",
    params_1a_u: list[dict[str, Any]] | None = None,
    params_1a_c: list[dict[str, Any]] | None = None,
    runner_ups: list[dict[str, Any]] | None = None,
) -> str:
    """Render a portable D15 Markdown Concept Brief strictly gated on confirmed intent."""
    if not isinstance(intent_state, str) or intent_state not in VALID_INTENT_STATES:
        raise ValueError(f"Invalid intent_state: {intent_state!r} (expected one of {sorted(VALID_INTENT_STATES)})")
    if intent_state != "confirmed":
        raise ValueError("Only sparks with intent_state='confirmed' may be exported as authoritative Concept Briefs.")
    if not isinstance(spark, dict):
        raise ValueError("spark must be a dict")

    spark_id = str(spark.get("spark_id") or "SP-000")
    n_fuzzy = spark.get("n_fuzzy", 0)
    res_state = str(spark.get("residual_state") or "S3")
    rep_parent = spark.get("representative_parent")
    if isinstance(rep_parent, (list, tuple)) and len(rep_parent) >= 2:
        rep_label = f"{rep_parent[0]}::{rep_parent[1]}"
    else:
        rep_label = str(rep_parent or "unknown")
    members = spark.get("members") or []
    orig_tier = str(members[0].get("verifier_tier") or "V2") if members and isinstance(members[0], dict) else "V2"

    raw_direction = str(confirmed_direction) if confirmed_direction is not None else ""
    has_direction = bool(raw_direction.strip())
    if has_direction:
        ver_status = "VERIFICATION STATUS: NEEDS RE-VERIFICATION (Human Override Applied)"
    else:
        ver_status = "VERIFICATION STATUS: Unmodified Spark (Original Tier Applies)"

    concept_title = str(spark.get("concept_title") or "").strip()
    heading = task_title.strip() if task_title and task_title.strip() else spark_id
    if concept_title:
        heading = f"{concept_title} ({heading})"
    lines: list[str] = [
        f"# Concept Brief — {heading}",
        "",
        f"- **Spark ID:** `{spark_id}`",
        *([f"- **Concept:** {concept_title}"] if concept_title else []),
        f"- **Fuzzy Support (`N_F`):** {n_fuzzy}",
        f"- **Residual State:** `{res_state}`",
        f"- **Representative:** `{rep_label}`",
        f"- **Original Verifier Tier:** `{orig_tier}`",
        f"- **{ver_status}**",
        "",
    ]
    if prompt_text and prompt_text.strip():
        lines.extend([
            "> **Task Prompt Excerpt:** " + " ".join(prompt_text.strip().split())[:400],
            "",
        ])

    # Section 1: Confirmed Human Direction (Authoritative)
    lines.extend([
        "## 1. Confirmed Human Direction & Overrides (Authoritative)",
        "",
        "*Human direction below supersedes the raw AI Spark wherever they differ.*",
        "",
    ])
    if has_direction:
        lines.append(raw_direction)
    else:
        lines.append("No modifications; proceed with the triggering Spark verbatim below.")
    lines.append("")

    # Section 2: Triggering Fuzzy Spark (Verbatim) + isolated Prior-Run Observations
    raw_rep = str(representative_text) if representative_text is not None else ""
    body_text = raw_rep if raw_rep.strip() else str(spark.get("lead_text") or "")
    lines.extend([
        "## 2. Triggering Fuzzy Spark (Verbatim)",
        "",
        body_text or "(No representative text supplied.)",
        "",
    ])

    hard_attrs = spark.get("hard_attributes") or {}
    if isinstance(hard_attrs, dict) and hard_attrs:
        lines.append("### 1B Critical Hard Attributes")
        lines.append("")
        for k, v in sorted(hard_attrs.items()):
            lines.append(f"- **{k}:** {v}")
        lines.append("")

    sizing = spark.get("scoped_sizing") or {}
    if isinstance(sizing, dict) and sizing:
        lines.append("### Intra-Spark Scoped Sizing")
        lines.append("")
        for k, vals in sorted(sizing.items()):
            if isinstance(vals, list):
                rendered = ", ".join(str(x.get("value", x)) if isinstance(x, dict) else str(x) for x in vals[:6])
            else:
                rendered = str(vals)
            lines.append(f"- **{k}:** {rendered}")
        lines.append("")

    variations = spark.get("variation_notes") or []
    if isinstance(variations, list) and variations:
        lines.append("### Member-Cited Variation Notes")
        lines.append("")
        for v in variations:
            if isinstance(v, dict):
                lines.append(f"- `[{v.get('parent_id', '')}]` {v.get('note', '')}")
        lines.append("")

    prior_notes = spark.get("concatenated_notes") or []
    if isinstance(prior_notes, list) and prior_notes:
        lines.extend([
            "### Prior-Run Observations (Unconfirmed Context)",
            "",
            "*Historical notes below are preserved for context only and are NOT authoritative overrides unless restated in Section 1.*",
            "",
        ])
        for pn in prior_notes:
            if isinstance(pn, dict) and str(pn.get("note") or "").strip():
                lines.append(f"- `[{pn.get('parent_id', '')}]` {str(pn['note']).strip()}")
        lines.append("")

    # Section 3: Layer 1A (Design FOR)
    lines.extend([
        "## 3. Layer 1A (Design FOR) — Governing Constraints & Risks",
        "",
    ])
    p_u = list(params_1a_u or [])
    p_c = list(params_1a_c or [])
    if p_u:
        lines.append("### 1A-U: Problem-Level Universal Parameters")
        lines.append("")
        for item in p_u:
            if isinstance(item, dict):
                lines.append(
                    f"- **{item.get('name', 'unnamed')}** (N_F={item.get('n_fuzzy_draws', 0)}): "
                    f"{item.get('description', '')}"
                )
        lines.append("")
    if p_c:
        lines.append("### 1A-C: Architecture-Conditional Parameters")
        lines.append("")
        for item in p_c:
            if isinstance(item, dict):
                att = f" [attached: `{item['attached_1b_attr']}`]" if item.get("attached_1b_attr") else ""
                lines.append(f"- **{item.get('name', 'unnamed')}**{att}: {item.get('description', '')}")
        lines.append("")
    if not p_u and not p_c:
        lines.append("_No Layer 1A parameters supplied._")
        lines.append("")

    # Section 4: High-Rated Unselected Runner-Ups
    lines.extend([
        "## 4. High-Rated Unselected Runner-Ups (Rating >= 4)",
        "",
    ])
    r_ups = [
        ru for ru in (runner_ups or [])
        if isinstance(ru, dict)
        and not bool(ru.get("elected", False))
        and str(ru.get("intent_state") or "") != "confirmed"
        and str(ru.get("spark_id") or "") != spark_id
        and isinstance(ru.get("rating"), (int, float))
        and not isinstance(ru.get("rating"), bool)
        and float(ru["rating"]) >= 4.0
    ]
    if r_ups:
        for ru in r_ups:
            lines.append(
                f"- **`{ru.get('spark_id', 'SP-?')}`** (Rating: {ru.get('rating', '-')}/5) — "
                f"{str(ru.get('lead_text') or '')[:320]}"
            )
        lines.append("")
    else:
        lines.append("_No high-rated unselected runner-ups._")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"

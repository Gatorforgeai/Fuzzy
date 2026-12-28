"""Fuzzy v0.3 Blind Unified Spark Deck HTML renderer (Wave 3C).

Assembles the self-contained HTML shell from fuzzy.viewer_spark_css and
fuzzy.viewer_spark_js with XSS-safe JSON bootstrap embedding.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

try:
    from fuzzy.viewer_spark_css import get_spark_deck_css
    from fuzzy.viewer_spark_js import get_spark_deck_js
except ImportError:  # pragma: no cover
    from viewer_spark_css import get_spark_deck_css
    from viewer_spark_js import get_spark_deck_js

__all__ = ["render_spark_deck_html", "write_spark_deck_viewer"]


def _safe_json_for_script(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=True, default=str)
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_spark_deck_html(
    deck_payload: dict[str, Any],
    *,
    live_api: str = "",
    saved_state: dict[str, Any] | None = None,
) -> str:
    """Render the self-contained Fuzzy v0.3 Blind Unified Spark Deck HTML."""
    if not isinstance(deck_payload, dict):
        raise ValueError("deck_payload must be a dict")

    title = str(deck_payload.get("title") or deck_payload.get("deck_id") or "Fuzzy Spark Deck")
    mode = str(deck_payload.get("mode") or "single_protocol")
    run_ids = deck_payload.get("run_ids") or []
    stats = deck_payload.get("stats") or {}
    total_draws = int(stats.get("total_input_draws") or 0)
    total_sparks = int(stats.get("total_sparks") or len(deck_payload.get("sparks") or []))
    prompt_text = str(deck_payload.get("prompt_text") or "").strip()
    hard_constraints = deck_payload.get("hard_constraints") or []

    bootstrap = {
        "deck": deck_payload,
        "live_api": str(live_api or ""),
        "saved_state": saved_state if isinstance(saved_state, dict) else {},
    }
    bootstrap_json = _safe_json_for_script(bootstrap)
    css = get_spark_deck_css()
    js = get_spark_deck_js()

    mode_label = "Exploratory Pooled" if mode == "exploratory_pooled" else "Single Protocol"
    backend_str = str(deck_payload.get("clustering_backend") or stats.get("clustering_backend") or "")
    backend_pill = ""
    if backend_str.startswith("llm:"):
        backend_pill = '<span class="pill pill-ok">Semantic Grouped</span>'
    run_summary = f"{len(run_ids)} run" + ("" if len(run_ids) == 1 else "s") + f" · {total_draws} draws → {total_sparks} Sparks"

    hc_html = ""
    if hard_constraints:
        hc_items = "".join(f"<li>{html.escape(str(hc))}</li>" for hc in hard_constraints)
        hc_html = f'<div style="margin-top:10px;"><strong>Hard Constraints:</strong><ul style="margin:4px 0 0 0;padding-left:18px;">{hc_items}</ul></div>'

    runs_list_html = ", ".join(f"<code>{html.escape(str(r))}</code>" for r in run_ids)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} — Fuzzy v0.3 Blind Spark Deck</title>
<style>
{css}
</style>
</head>
<body>
<header class="topbar">
  <div style="display:flex;flex-wrap:wrap;align-items:center;gap:10px;">
    <a href="/" class="btn" style="text-decoration:none;">&larr; Dashboard</a>
    <strong style="font-size:1.1em;">{html.escape(title)}</strong>
    <span class="pill">{html.escape(mode_label)}</span>
    {backend_pill}
    <span class="pill">{html.escape(run_summary)}</span>
    <span id="save-status" class="pill">Loading...</span>
  </div>
  <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
    <button type="button" id="btn-prompt" class="btn">Prompt &amp; Scope</button>
    <button type="button" id="btn-blind" class="btn btn-primary">Blind Mode: ON (Reveal)</button>
    <button type="button" id="btn-htail" class="btn">Hide N_F (H_tail): OFF</button>
    <button type="button" id="btn-briefs" class="btn btn-primary">Generate Concept Briefs (.md)</button>
  </div>
</header>

<main style="max-width:1600px;width:100%;box-sizing:border-box;margin:0 auto;padding:16px 20px;">
  <section id="prompt-drawer" class="card hidden" style="margin-bottom:14px;">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
      <strong>What Fuzzy Was Looking At (Exact Prompt &amp; Scope)</strong>
      <span class="pill">Runs: {runs_list_html or "n/a"}</span>
    </div>
    <div style="white-space:pre-wrap;font-size:0.92em;line-height:1.5;">{html.escape(prompt_text or "(No prompt text stored)")}</div>
    {hc_html}
  </section>

  <nav class="tabs" role="tablist">
    <button type="button" class="tab active" data-tab="deck">Blind Spark Deck</button>
    <button type="button" class="tab" data-tab="matrix">7-State Residual Matrix &amp; Stats</button>
    <button type="button" class="tab" data-tab="overview">Model &times; Temp 6-Box &amp; Council</button>
  </nav>

  <section id="tab-deck">
    <div id="panel-1a"></div>
    <div class="card" style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin:12px 0;">
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
        <label style="font-size:0.88em;">Sort:
          <select id="sort-select" class="btn">
            <option value="nf_desc">N_F Support (High &rarr; Low)</option>
            <option value="confirmed_first">Selected for Development First</option>
            <option value="rare_first">Rare First (N_F = 1, 2)</option>
            <option value="rating_desc">Suggestion Rating (High &rarr; Low)</option>
          </select>
        </label>
        <label style="font-size:0.88em;">Filter:
          <select id="filter-select" class="btn">
            <option value="all">All Sparks</option>
            <option value="unreviewed">Unreviewed Only</option>
            <option value="confirmed">Selected for Development (.md)</option>
            <option value="has_notes">Has My Notes</option>
            <option value="rated4">Rated &ge; 4</option>
            <option value="skipped">Skipped / Note Only</option>
            <option value="rare">Rare Fuzzy (N_F = 1, 2)</option>
            <option value="recurring">Recurring Fuzzy (N_F &ge; 3)</option>
            <option value="council_only">Council-Only (N_F = 0)</option>
          </select>
        </label>
        <label style="font-size:0.88em;">Per Page:
          <select id="pagesize-select" class="btn">
            <option value="20" selected>20</option>
            <option value="50">50</option>
            <option value="0">All</option>
          </select>
        </label>
        <input id="search-input" type="search" class="btn" placeholder="Search Sparks, concepts, notes..." style="min-width:220px;text-align:left;">
      </div>
      <span id="spark-count-summary" class="pill">Loading Sparks...</span>
    </div>
    <div id="pagination-top"></div>
    <div id="spark-list"></div>
    <div id="pagination-bottom"></div>
  </section>

  <section id="tab-matrix" class="hidden"></section>
  <section id="tab-overview" class="hidden"></section>
</main>

<div id="modal-backdrop" class="modal-backdrop hidden">
  <div class="modal-box card">
    <h3 style="margin-top:0;">Generate Concept Briefs (.md)</h3>
    <p style="font-size:0.9em;opacity:0.85;">Review every Spark marked <strong>Take to Development (.md)</strong> and your human notes below before writing standalone Markdown Concept Briefs. Skipped and unselected Sparks are excluded.</p>
    <div id="modal-confirmed-list" style="max-height:320px;overflow:auto;margin:12px 0;"></div>
    <div id="modal-status" style="font-size:0.9em;margin-bottom:10px;"></div>
    <div style="display:flex;justify-content:flex-end;gap:8px;">
      <button type="button" id="btn-close-modal" class="btn">Cancel</button>
      <button type="button" id="btn-confirm-export" class="btn btn-primary">Write .md Concept Briefs</button>
    </div>
  </div>
</div>

<script id="spark-deck-data" type="application/json">{bootstrap_json}</script>
<script>
{js}
</script>
</body>
</html>
"""


def write_spark_deck_viewer(
    deck_payload: dict[str, Any],
    output_path: str | Path,
    *,
    live_api: str = "",
    saved_state: dict[str, Any] | None = None,
) -> Path:
    """Render and write the v0.3 Blind Spark Deck HTML to output_path."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        render_spark_deck_html(deck_payload, live_api=live_api, saved_state=saved_state),
        encoding="utf-8",
    )
    return out

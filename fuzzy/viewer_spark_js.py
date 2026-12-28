"""Fuzzy v0.3 Blind Unified Spark Deck client-side JavaScript module.

Exports SPARK_DECK_JS and get_spark_deck_js() -> str for embedding inside
fuzzy/viewer_spark.py. Kept cleanly separated so CSS, JS, and HTML stay
modular and syntax-verifiable via `node --check`.
"""
from __future__ import annotations

__all__ = ["SPARK_DECK_JS", "get_spark_deck_js"]

SPARK_DECK_JS: str = r"""
(function () {
  "use strict";

  function byId(id) { return document.getElementById(id); }

  function escHtml(s) {
    if (s === null || s === undefined) return "";
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function hashSeed(str) {
    let h = 2166136261;
    const s = String(str || "");
    for (let i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function firstSentences(text, maxN, maxChars) {
    const clean = String(text || "").replace(/\s+/g, " ").trim();
    if (!clean) return "";
    const parts = clean.split(/(?<=[.!?])\s+/);
    let out = "";
    let count = 0;
    for (let i = 0; i < parts.length; i++) {
      const p = parts[i].trim();
      if (!p) continue;
      if (out && (out.length + p.length + 1 > maxChars || count >= maxN)) break;
      out = out ? (out + " " + p) : p;
      count++;
    }
    if (!out) return clean.slice(0, maxChars);
    return out.length > maxChars ? (out.slice(0, maxChars - 3) + "...") : out;
  }

  const STATE_LABELS = {
    S1: "Universal Consensus (Local + Frontier + Fuzzy)",
    S2: "Frontier + Fuzzy (Local Council Missed)",
    S3: "Fuzzy-Only Discovery (Both Councils Missed)",
    S4: "Frontier Council-Only (Fuzzy & Local Missed)",
    S5: "Local Council + Fuzzy (Frontier Missed)",
    S6: "Both Councils Found (Fuzzy Missed)",
    S7: "Local Council-Only (Fuzzy & Frontier Missed)"
  };

  let DATA = null;
  let DECK = null;
  let LIVE_API = "";
  let STORAGE_KEY = "fuzzy_spark_state_default";

  const state = {
    blind: true,
    hideNf: false,
    promptOpen: false,
    layer1aOpen: false,
    activeTab: "deck",
    sortBy: "nf_desc",
    filterBy: "all",
    stateFilter: "",
    search: "",
    page: 1,
    pageSize: 20,
    openDrawers: {},
    expandedMembers: {},
    sparks: {}
  };

  let activeSpeech = null;
  let activeSpeechBtn = null;
  const noteTimers = {};

  function setSaveStatus(text, kind) {
    const el = byId("save-status");
    if (!el) return;
    el.textContent = text;
    el.className = "pill " + (kind === "ok" ? "pill-ok" : (kind === "err" ? "pill-err" : "pill-muted"));
  }

  function defaultSparkState(sp) {
    let bestRating = null;
    let hasElected = false;
    const pr = sp.per_run_ratings || [];
    for (let i = 0; i < pr.length; i++) {
      const r = pr[i].rating;
      if (typeof r === "number" && r >= 1 && r <= 5) {
        if (bestRating === null || r > bestRating) bestRating = Math.round(r);
      }
      if (pr[i].elected) hasElected = true;
    }
    const priorNotes = (sp.concatenated_notes || [])
      .map(function (n) { return String(n.note || "").trim(); })
      .filter(function (t) { return Boolean(t); });
    const dedupedNotes = [];
    priorNotes.forEach(function (t) {
      if (dedupedNotes.indexOf(t) === -1) dedupedNotes.push(t);
    });
    return {
      rating: bestRating,
      intent_state: hasElected ? "confirmed" : "observation",
      notes: dedupedNotes.join("\n"),
      manualSkip: false
    };
  }

  function isNegativeNote(text) {
    const t = String(text || "").trim().toLowerCase();
    if (!t) return false;
    if (/^(no|nope|nah|pass|skip|reject|drop|ignore|never|do not|don't|dont)\b/.test(t)) return true;
    return /\b(reject|rejected|rejecting|skip|skipped|skipping|nope|pass on|not ready|not needed|not worth|not useful|not interested|too complex|drop this|exclude|ignore|never mind|bad idea|no thanks|cancel|omit|(?:do not|don't|dont|won't|wont)\s+(?:want|use|include|build|need|implement|keep|add|do|pursue|take))\b/.test(t);
  }

  function getSparkState(sparkId) {
    if (!state.sparks[sparkId]) {
      const sp = (DECK.sparks || []).find(function (x) { return x.spark_id === sparkId; });
      state.sparks[sparkId] = sp ? defaultSparkState(sp) : { rating: null, intent_state: "observation", notes: "" };
    }
    return state.sparks[sparkId];
  }

  function persistLocal() {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ sparks: state.sparks }));
      return true;
    } catch (_e) {
      return false;
    }
  }

  function isHttpStaticDemo() {
    if (LIVE_API) return false;
    try {
      const proto = String((window.location && window.location.protocol) || "").toLowerCase();
      return proto === "http:" || proto === "https:";
    } catch (_e) {
      return false;
    }
  }

  function persistSpark(sparkId) {
    const savedLocal = persistLocal();
    const sp = (DECK.sparks || []).find(function (x) { return x.spark_id === sparkId; });
    if (!sp) return;
    const st = getSparkState(sparkId);
    if (!LIVE_API) {
      const modeLabel = isHttpStaticDemo() ? "Interactive Public Demo" : "Offline Mode";
      if (savedLocal) {
        setSaveStatus(modeLabel + " (Saved in Browser)", "muted");
      } else {
        setSaveStatus(modeLabel + " (Browser Storage Unavailable)", "err");
      }
      return;
    }
    setSaveStatus("Saving...", "muted");
    fetch(LIVE_API + "/state", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        spark_id: sparkId,
        representative_parent: sp.representative_parent,
        rating: st.rating,
        intent_state: st.intent_state,
        notes: st.notes
      })
    })
      .then(function (resp) {
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        return resp.json();
      })
      .then(function () {
        setSaveStatus("Saved to SQLite", "ok");
      })
      .catch(function (err) {
        setSaveStatus("Save error: " + String(err.message || err), "err");
      });
  }

  function preserveScrollRender(fn) {
    const y = window.scrollY;
    fn();
    window.requestAnimationFrame(function () {
      window.scrollTo(0, y);
    });
  }

  function getHtailExcerpt(sp) {
    const members = sp.members || [];
    const verified = members.filter(function (m) { return m.verified; });
    const pool = verified.length ? verified : members;
    if (!pool.length) return sp.lead_text || "";
    const idx = hashSeed(String(DECK.deck_id || "") + ":" + String(sp.spark_id || "")) % pool.length;
    const chosen = pool[idx];
    const rawIdx = (DECK.raw_candidates_index || {})[chosen.parent_id];
    const txt = (rawIdx && rawIdx.raw_text) ? rawIdx.raw_text : (chosen.excerpt || sp.lead_text || "");
    return firstSentences(txt, 7, 900);
  }

  function updateHeaderButtons() {
    const btnBlind = byId("btn-blind");
    if (btnBlind) {
      btnBlind.textContent = state.blind ? "Blind Mode: ON (Reveal)" : "Provenance Revealed (Re-Blind)";
      btnBlind.className = "btn " + (state.blind ? "btn-primary" : "btn-warn");
    }
    const btnHtail = byId("btn-htail");
    if (btnHtail) {
      btnHtail.textContent = state.hideNf ? "Hide N_F (H_tail): ON" : "Hide N_F (H_tail): OFF";
      btnHtail.className = "btn " + (state.hideNf ? "btn-warn" : "");
    }
    const filterSel = byId("filter-select");
    if (filterSel) {
      ["rare", "recurring", "council_only"].forEach(function (val) {
        const opt = filterSel.querySelector('option[value="' + val + '"]');
        if (opt) opt.disabled = state.hideNf;
      });
      if (state.hideNf && (state.filterBy === "rare" || state.filterBy === "recurring" || state.filterBy === "council_only")) {
        state.filterBy = "all";
        filterSel.value = "all";
      }
    }
    const sortSel = byId("sort-select");
    if (sortSel) sortSel.disabled = state.hideNf;
    const drawer = byId("prompt-drawer");
    if (drawer) {
      drawer.classList.toggle("hidden", !state.promptOpen);
    }
    const confirmedCount = (DECK.sparks || []).filter(function (sp) {
      return getSparkState(sp.spark_id).intent_state === "confirmed";
    }).length;
    const nominatedCount = (DECK.sparks || []).filter(function (sp) {
      return getSparkState(sp.spark_id).intent_state === "nominated";
    }).length;
    const btnBriefs = byId("btn-briefs");
    if (btnBriefs) {
      btnBriefs.textContent = "Generate Concept Briefs (.md) [" + confirmedCount + " Selected" +
        (nominatedCount ? (" · " + nominatedCount + " Pending") : "") + "]";
    }
  }

  function isMechanicalDomain() {
    const d = String((DECK && DECK.domain) || "").trim().toLowerCase();
    return d === "mechanical" || d === "cad" || d === "engineering" || d === "hardware" || d === "optics";
  }

  function isSparkReviewed(sp, st) {
    if (st && st.reviewed) return true;
    if (st && typeof st.rating === "number" && st.rating >= 1) return true;
    if (st && (st.intent_state === "confirmed" || st.intent_state === "reject")) return true;
    if (st && String(st.notes || "").trim()) return true;
    if (sp && (sp.per_run_ratings || []).length > 0) return true;
    return false;
  }

  function renderLayer1A() {
    const el = byId("panel-1a");
    if (!el) return;
    const uList = DECK.params_1a_u || [];
    const cList = DECK.params_1a_c || [];
    const mech = isMechanicalDomain();

    // Hide engineering Layer 1A section completely on non-engineering runs when empty
    if (!mech && !uList.length && !cList.length) {
      el.innerHTML = "";
      return;
    }

    const bodyCls = state.layer1aOpen ? "" : "hidden";

    let html = '<div class="param-panel card">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;">';
    html += '<div><strong>' + (mech ? "Layer 1A — Design FOR (Governing Constraints &amp; Risks)" : "Optional Extracted Constraints") + '</strong> ';
    html += '<span class="pill">1A-U Universal: ' + uList.length + '</span> ';
    html += '<span class="pill">1A-C Conditional: ' + cList.length + '</span></div>';
    html += '<button type="button" class="btn" id="btn-toggle-1a">' + (state.layer1aOpen ? "Collapse" : "Expand") + '</button>';
    html += '</div>';

    html += '<div class="' + bodyCls + '" style="margin-top:12px;">';
    if (!uList.length && !cList.length) {
      html += '<p style="opacity:0.75;margin:0;">No Layer 1A constraint items extracted for this deck yet.</p>';
    } else {
      html += '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;">';
      html += '<div><h4 style="margin:0 0 8px 0;">1A-U · Problem-Level Universal</h4>';
      if (!uList.length) {
        html += '<div style="opacity:0.7;">None extracted.</div>';
      } else {
        html += '<ul style="margin:0;padding-left:18px;">';
        uList.slice(0, 12).forEach(function (p) {
          const nfTag = state.hideNf ? "" : ' <span class="pill">N_F=' + escHtml(p.n_fuzzy_draws) + '</span>';
          html += '<li style="margin-bottom:6px;"><strong>' + escHtml(p.name) + '</strong>' + nfTag + '<div style="opacity:0.85;font-size:0.9em;">' + escHtml(p.description) + '</div></li>';
        });
        html += '</ul>';
      }
      html += '</div>';

      html += '<div><h4 style="margin:0 0 8px 0;">1A-C · Architecture-Conditional</h4>';
      if (!cList.length) {
        html += '<div style="opacity:0.7;">None extracted.</div>';
      } else {
        html += '<ul style="margin:0;padding-left:18px;">';
        cList.slice(0, 12).forEach(function (p) {
          const att = p.attached_1b_attr ? ' <span class="pill">[' + escHtml(p.attached_1b_attr) + ']</span>' : "";
          html += '<li style="margin-bottom:6px;"><strong>' + escHtml(p.name) + '</strong>' + att + '<div style="opacity:0.85;font-size:0.9em;">' + escHtml(p.description) + '</div></li>';
        });
        html += '</ul>';
      }
      html += '</div></div>';
    }
    html += '</div></div>';
    el.innerHTML = html;

    const btn = byId("btn-toggle-1a");
    if (btn) {
      btn.addEventListener("click", function () {
        state.layer1aOpen = !state.layer1aOpen;
        preserveScrollRender(renderLayer1A);
      });
    }
  }

  function filteredSparks() {
    const q = state.search.trim().toLowerCase();
    let list = (DECK.sparks || []).filter(function (sp) {
      const st = getSparkState(sp.spark_id);
      if (!state.hideNf) {
        if (state.stateFilter && sp.residual_state !== state.stateFilter) return false;
        if (state.filterBy === "rare" && !(sp.n_fuzzy === 1 || sp.n_fuzzy === 2)) return false;
        if (state.filterBy === "recurring" && !(sp.n_fuzzy >= 3)) return false;
        if (state.filterBy === "council_only" && sp.n_fuzzy !== 0) return false;
      }
      if (state.filterBy === "unreviewed" && isSparkReviewed(sp, st)) return false;
      if (state.filterBy === "confirmed" && st.intent_state !== "confirmed") return false;
      if (state.filterBy === "skipped" && st.intent_state !== "reject") return false;
      if (state.filterBy === "has_notes" && !String(st.notes || "").trim()) return false;
      if (state.filterBy === "rated4" && !(typeof st.rating === "number" && st.rating >= 4)) return false;
      if (q) {
        const hay = (
          String(sp.spark_id || "") + " " +
          String(sp.concept_title || "") + " " +
          String(sp.concept_summary || "") + " " +
          String(sp.lead_text || "") + " " +
          JSON.stringify(sp.hard_attributes || {}) + " " +
          String(st.notes || "") + " " +
          (sp.concatenated_notes || []).map(function (n) { return n.note || ""; }).join(" ")
        ).toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });

    if (state.hideNf) {
      list = list.slice().sort(function (a, b) {
        return hashSeed(String(DECK.deck_id) + ":" + a.spark_id) - hashSeed(String(DECK.deck_id) + ":" + b.spark_id);
      });
      return list;
    }

    const intentRank = { confirmed: 0, nominated: 1, observation: 2, reject: 3 };
    list = list.slice().sort(function (a, b) {
      const sa = getSparkState(a.spark_id);
      const sb = getSparkState(b.spark_id);
      if (state.sortBy === "rare_first") {
        const ra = (a.n_fuzzy === 1 || a.n_fuzzy === 2) ? 0 : (a.n_fuzzy >= 3 ? 1 : 2);
        const rb = (b.n_fuzzy === 1 || b.n_fuzzy === 2) ? 0 : (b.n_fuzzy >= 3 ? 1 : 2);
        if (ra !== rb) return ra - rb;
        if (a.n_fuzzy !== b.n_fuzzy) return a.n_fuzzy - b.n_fuzzy;
      } else if (state.sortBy === "rating_desc") {
        const rta = typeof sa.rating === "number" ? sa.rating : -1;
        const rtb = typeof sb.rating === "number" ? sb.rating : -1;
        if (rta !== rtb) return rtb - rta;
      } else if (state.sortBy === "confirmed_first") {
        const ia = intentRank[sa.intent_state] !== undefined ? intentRank[sa.intent_state] : 2;
        const ib = intentRank[sb.intent_state] !== undefined ? intentRank[sb.intent_state] : 2;
        if (ia !== ib) return ia - ib;
      }
      if (a.n_fuzzy !== b.n_fuzzy) return b.n_fuzzy - a.n_fuzzy;
      return String(a.spark_id).localeCompare(String(b.spark_id));
    });
    return list;
  }

  function renderSparkCard(sp) {
    const sid = sp.spark_id;
    const st = getSparkState(sid);
    const members = sp.members || [];
    const tier = members.length ? (members[0].verifier_tier || "V2") : "V2";
    const drawerOpen = Boolean(state.openDrawers[sid]);

    let badges = '<span class="pill"><strong>' + escHtml(sid) + '</strong></span> ';
    if (!state.hideNf) {
      const nfLabel = sp.n_fuzzy === 0 ? "Council-Only (N_F=0)" : ("N_F = " + sp.n_fuzzy + (sp.n_fuzzy <= 2 ? " · Rare" : " · Recurring"));
      badges += '<span class="pill">' + escHtml(nfLabel) + '</span> ';
    }
    badges += '<span class="pill">' + escHtml(tier) + '</span> ';
    if (sp.is_schema_gap_protected) {
      badges += '<span class="pill">Schema Gap Protected</span> ';
    }
    if (!state.hideNf && st.carried_from && st.carried_from.length) {
      const cfTitle = state.blind
        ? "Your previous markups and notes were carried into this grouped Spark"
        : ("Merged markups from: " + st.carried_from.join(", "));
      badges += '<span class="pill pill-ok" title="' + escHtml(cfTitle) + '">&#10003; Prior Marks Preserved</span> ';
    }
    if (!state.blind) {
      badges += '<span class="pill" title="' + escHtml(STATE_LABELS[sp.residual_state] || "") + '">' + escHtml(sp.residual_state) + '</span> ';
      const cf = sp.council_flags || {};
      if (cf.in_local_council_draft || cf.in_local_council_synthesis) {
        badges += '<span class="pill">Local Council</span> ';
      }
      if (cf.in_frontier_council_draft || cf.in_frontier_council_synthesis) {
        badges += '<span class="pill">Frontier Council</span> ';
      }
    }

    const leadBody = state.hideNf ? getHtailExcerpt(sp) : (sp.lead_text || "");

    let html = '<article class="card spark-card" data-spark-id="' + escHtml(sid) + '">';
    html += '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">';
    html += '<div>' + badges + '</div>';
    if (!state.hideNf) {
      html += '<span class="pill" style="opacity:0.85;">' + members.length + ' member' + (members.length === 1 ? "" : "s") + '</span>';
    }
    html += '</div>';

    if (sp.concept_title) {
      html += '<h3 class="spark-concept-title">' + escHtml(sp.concept_title) + '</h3>';
    }
    if (!state.hideNf && sp.concept_summary) {
      html += '<div class="spark-concept-summary">' + escHtml(sp.concept_summary) + '</div>';
    }

    html += '<div class="lead-text">' + escHtml(leadBody) + '</div>';

    // Hard attributes + intra-Spark sizing + conditional 1A-C risks (hidden in strict H_tail blind mode)
    if (!state.hideNf) {
      const ha = sp.hard_attributes || {};
      const haKeys = Object.keys(ha);
      const sz = sp.scoped_sizing || {};
      const szKeys = Object.keys(sz).filter(function (k) { return !/^[a-z%]+_\d+$/i.test(k); });
      const cRisks = sp.conditional_1a_risks || [];
      if (haKeys.length || szKeys.length || cRisks.length) {
        html += '<div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0;">';
        haKeys.forEach(function (k) {
          html += '<span class="pill">1B ' + escHtml(k) + ': ' + escHtml(ha[k]) + '</span>';
        });
        szKeys.slice(0, 6).forEach(function (k) {
          const vals = (sz[k] || []).slice(0, 3).map(function (v) { return v.value; }).join(", ");
          html += '<span class="pill">' + escHtml(k) + ': ' + escHtml(vals) + '</span>';
        });
        cRisks.slice(0, 3).forEach(function (r) {
          html += '<span class="pill">1A-C Risk: ' + escHtml(r.name) + '</span>';
        });
        html += '</div>';
      }

      const rawVars = sp.variation_notes || [];
      const vars = rawVars.map(function (v) {
        const cleaned = String(v.note || "")
          .replace(/\bsizing:[a-z%]+_\d+=[^;]+;?\s*/gi, "")
          .replace(/^;\s*|;\s*$/g, "")
          .trim();
        return { parent_id: v.parent_id, note: cleaned };
      }).filter(function (v) { return Boolean(v.note); });
      if (vars.length) {
        html += '<div class="variation-box"><strong>Member-Cited Variation Notes</strong><ul style="margin:6px 0 0 0;padding-left:18px;">';
        vars.forEach(function (v) {
          const refLabel = state.blind ? "Member" : v.parent_id;
          html += '<li><code>[' + escHtml(refLabel) + ']</code> ' + escHtml(v.note) + '</li>';
        });
        html += '</ul></div>';
      }

      const perRun = sp.per_run_ratings || [];
      if (perRun.length) {
        html += '<div class="variation-box" style="opacity:0.9;">';
        html += '<strong>Preserved Prior Marks:</strong> ';
        if (perRun.length > 3) {
          let maxR = null;
          let elCnt = 0;
          perRun.forEach(function (r) {
            if (typeof r.rating === "number" && (maxR === null || r.rating > maxR)) maxR = r.rating;
            if (r.elected) elCnt++;
          });
          const summaryTxt = perRun.length + " prior ratings" +
            (maxR !== null ? (" · highest " + maxR + "/5") : "") +
            (elCnt > 0 ? (" · " + elCnt + " previously elected") : "");
          html += '<span class="pill">' + escHtml(summaryTxt) + '</span>';
        } else {
          perRun.forEach(function (r) {
            const lbl = state.blind ? "Prior Run" : (r.run_id.slice(-6) + "/" + r.candidate_id);
            const rt = r.rating !== null && r.rating !== undefined ? (r.rating + "/5") : "unrated";
            const el = r.elected ? " · Selected for Dev" : "";
            html += '<span class="pill">' + escHtml(lbl + ": " + rt + el) + '</span> ';
          });
        }
        html += '</div>';
      }
    }

    // Plain-English Triage Bar: Suggestion Rating + Take to Development (.md) / Skip
    html += '<div class="triage-bar">';
    html += '<div style="display:flex;align-items:center;flex-wrap:wrap;gap:6px;">';
    html += '<span style="font-size:0.85em;opacity:0.85;margin-right:4px;">Suggestion Rating:</span>';
    for (let r = 1; r <= 5; r++) {
      const act = st.rating === r ? " btn-primary" : "";
      html += '<button type="button" class="btn rate-btn' + act + '" data-spark="' + escHtml(sid) + '" data-rating="' + r + '">' + r + '</button>';
    }
    html += '</div>';

    const isDev = st.intent_state === "confirmed";
    const isNom = st.intent_state === "nominated";
    const isSkip = st.intent_state === "reject";
    html += '<div style="display:flex;align-items:center;flex-wrap:wrap;gap:6px;">';
    const devCls = isDev ? "intent-btn intent-confirmed active" : (isNom ? "intent-btn intent-nominated active" : "intent-btn intent-confirmed");
    const devLbl = isDev ? "&#10003; Take to Development (.md)" : (isNom ? "Draft / Nominated (Click to Confirm for .md)" : "Take to Development (.md)");
    html += '<button type="button" class="' + devCls + '" data-spark="' + escHtml(sid) + '" data-action="toggle_dev">' + devLbl + '</button>';
    html += '<button type="button" class="intent-btn intent-reject' + (isSkip ? " active" : "") + '" data-spark="' + escHtml(sid) + '" data-action="toggle_skip">' + (isSkip ? "Skipped / Note Only" : "Note Only / Skip") + '</button>';
    html += '</div>';
    html += '</div>';

    // Editable Human Notes / Direction (pre-filled with preserved prior notes!) + Voice dictation
    html += '<div style="display:flex;gap:10px;align-items:flex-start;margin-top:10px;width:100%;">';
    html += '<textarea class="note-box" rows="3" style="flex:1 1 auto;width:100%;min-width:0;min-height:92px;box-sizing:border-box;" data-spark="' + escHtml(sid) + '" placeholder="Your notes or direction (typing a note auto-selects Take to Development unless you click Note Only / Skip)...">' + escHtml(st.notes || "") + '</textarea>';
    html += '<button type="button" class="btn voice-btn" style="flex:0 0 auto;" data-spark="' + escHtml(sid) + '" title="Voice dictation into note">&#127908;</button>';
    html += '</div>';
    const showHint = isDev && Boolean(String(st.notes || "").trim());
    html += '<div class="override-hint' + (showHint ? "" : " hidden") + '">Your direction supersedes the AI Spark in the .md Concept Brief (stamped <strong>NEEDS RE-VERIFICATION</strong>).</div>';

    // Support-ordered Member Drawer
    if (!state.hideNf) {
      html += '<div style="margin-top:10px;">';
      html += '<button type="button" class="btn drawer-toggle" data-spark="' + escHtml(sid) + '">' + (drawerOpen ? "Hide Members" : ("Show Supporting Members (" + members.length + ")")) + '</button>';
      if (drawerOpen) {
        html += '<div class="member-drawer">';
        members.forEach(function (m, idx) {
          const mKey = sid + "::" + m.parent_id;
          const isExp = Boolean(state.expandedMembers[mKey]);
          const fullRec = (DECK.raw_candidates_index || {})[m.parent_id];
          const body = isExp && fullRec && fullRec.raw_text ? fullRec.raw_text : (m.excerpt || "");
          const titleLine = state.blind
            ? ("#" + (idx + 1) + (idx === 0 ? " Representative" : " Supporting Member") + " · Tier " + (m.verifier_tier || "V2"))
            : ("#" + (idx + 1) + " " + m.parent_id + " · " + (m.source_kind || "fuzzy") + " · " + (m.model_id || "model") + " · T=" + m.temperature + " · d=" + m.support_distance);
          html += '<div class="member-card">';
          html += '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">';
          html += '<strong>' + escHtml(titleLine) + '</strong>';
          html += '<button type="button" class="btn member-expand" data-mkey="' + escHtml(mKey) + '">' + (isExp ? "Compact Preview" : "Full Text") + '</button>';
          html += '</div>';
          html += '<div style="white-space:pre-wrap;font-size:0.9em;line-height:1.45;">' + escHtml(body) + '</div>';
          html += '</div>';
        });
        html += '</div>';
      }
      html += '</div>';
    }

    html += '</article>';
    return html;
  }

  function syncCardDom(card, sid) {
    if (!card) return;
    const st = getSparkState(sid);
    card.querySelectorAll(".rate-btn").forEach(function (b) {
      const val = parseInt(b.getAttribute("data-rating"), 10);
      b.classList.toggle("btn-primary", st.rating === val);
    });
    const isDev = st.intent_state === "confirmed";
    const isNom = st.intent_state === "nominated";
    const isSkip = st.intent_state === "reject";
    const devBtn = card.querySelector('[data-action="toggle_dev"]');
    if (devBtn) {
      devBtn.className = isDev
        ? "intent-btn intent-confirmed active"
        : (isNom ? "intent-btn intent-nominated active" : "intent-btn intent-confirmed");
      devBtn.innerHTML = isDev
        ? "&#10003; Take to Development (.md)"
        : (isNom ? "Draft / Nominated (Click to Confirm for .md)" : "Take to Development (.md)");
    }
    const skipBtn = card.querySelector('[data-action="toggle_skip"]');
    if (skipBtn) {
      skipBtn.classList.toggle("active", isSkip);
      skipBtn.textContent = isSkip ? "Skipped / Note Only" : "Note Only / Skip";
    }
    const hint = card.querySelector(".override-hint");
    if (hint) {
      hint.classList.toggle("hidden", !(isDev && Boolean(String(st.notes || "").trim())));
    }
  }

  function updateSummaryBar(shownCount) {
    const countEl = byId("spark-count-summary");
    if (!countEl) return;
    const allSp = DECK.sparks || [];
    let devCnt = 0;
    let noteCnt = 0;
    let ratedCnt = 0;
    let unrevCnt = 0;
    allSp.forEach(function (sp) {
      const s = getSparkState(sp.spark_id);
      if (s.intent_state === "confirmed") devCnt++;
      if (String(s.notes || "").trim()) noteCnt++;
      if (typeof s.rating === "number" && s.rating >= 1) ratedCnt++;
      if (!isSparkReviewed(sp, s)) unrevCnt++;
    });
    const showing = typeof shownCount === "number" ? shownCount : filteredSparks().length;
    let msg = "Showing " + showing + " of " + allSp.length + " Sparks";
    if (!state.hideNf) {
      msg += " · " + unrevCnt + " Unreviewed · " + devCnt + " Selected for Dev · " + noteCnt + " With Notes · " + ratedCnt + " Rated";
      if (state.stateFilter) msg += " (State: " + state.stateFilter + ")";
    }
    countEl.textContent = msg;
  }

  function bindDeckEvents() {
    const listEl = byId("spark-list");
    if (!listEl) return;

    listEl.querySelectorAll(".rate-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const sid = btn.getAttribute("data-spark");
        const val = parseInt(btn.getAttribute("data-rating"), 10);
        const st = getSparkState(sid);
        st.rating = (st.rating === val) ? null : val;
        st.reviewed = true;
        syncCardDom(btn.closest(".spark-card"), sid);
        updateSummaryBar();
        persistSpark(sid);
      });
    });

    listEl.querySelectorAll(".intent-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const sid = btn.getAttribute("data-spark");
        const act = btn.getAttribute("data-action");
        const st = getSparkState(sid);
        if (act === "toggle_dev") {
          if (st.intent_state === "confirmed") {
            st.intent_state = "observation";
            st.manualSkip = true;
          } else {
            st.intent_state = "confirmed";
            st.manualSkip = false;
          }
        } else if (act === "toggle_skip") {
          if (st.intent_state === "reject") {
            st.intent_state = "observation";
            st.manualSkip = false;
          } else {
            st.intent_state = "reject";
            st.manualSkip = true;
          }
        }
        st.reviewed = true;
        syncCardDom(btn.closest(".spark-card"), sid);
        updateHeaderButtons();
        updateSummaryBar();
        persistSpark(sid);
      });
    });

    listEl.querySelectorAll(".note-box").forEach(function (ta) {
      ta.addEventListener("input", function () {
        const sid = ta.getAttribute("data-spark");
        const st = getSparkState(sid);
        st.notes = ta.value;
        st.reviewed = true;
        if (st.notes.trim() && !st.manualSkip && st.intent_state !== "reject" && !isNegativeNote(st.notes)) {
          if (st.intent_state !== "confirmed") {
            st.intent_state = "confirmed";
            updateHeaderButtons();
          }
        }
        syncCardDom(ta.closest(".spark-card"), sid);
        updateSummaryBar();
        if (noteTimers[sid]) window.clearTimeout(noteTimers[sid]);
        noteTimers[sid] = window.setTimeout(function () {
          persistSpark(sid);
        }, 650);
      });
      ta.addEventListener("blur", function () {
        const sid = ta.getAttribute("data-spark");
        if (noteTimers[sid]) {
          window.clearTimeout(noteTimers[sid]);
          delete noteTimers[sid];
        }
        const st = getSparkState(sid);
        st.notes = ta.value;
        persistSpark(sid);
      });
    });

    listEl.querySelectorAll(".voice-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const sid = btn.getAttribute("data-spark");
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) {
          setSaveStatus("Browser voice dictation unsupported here — open in Chrome/Edge or use desktop voice dictation", "muted");
          return;
        }
        if (activeSpeech) {
          try { activeSpeech.stop(); } catch (_e) {}
          activeSpeech = null;
          if (activeSpeechBtn) activeSpeechBtn.textContent = "\uD83C\uDFA4";
          activeSpeechBtn = null;
          return;
        }
        const rec = new SR();
        rec.lang = "en-US";
        rec.interimResults = false;
        rec.maxAlternatives = 1;
        activeSpeech = rec;
        activeSpeechBtn = btn;
        btn.textContent = "\u23F9";
        rec.onresult = function (ev) {
          const transcript = ev.results && ev.results[0] && ev.results[0][0] ? ev.results[0][0].transcript : "";
          if (!transcript) return;
          const card = btn.closest(".spark-card");
          const ta = card ? card.querySelector(".note-box") : null;
          const st = getSparkState(sid);
          const merged = (st.notes ? (st.notes.trimEnd() + " ") : "") + transcript.trim();
          st.notes = merged;
          st.reviewed = true;
          if (ta) ta.value = merged;
          if (merged.trim() && !st.manualSkip && st.intent_state !== "reject" && !isNegativeNote(merged)) {
            st.intent_state = "confirmed";
            updateHeaderButtons();
          }
          syncCardDom(card, sid);
          updateSummaryBar();
          persistSpark(sid);
        };
        rec.onerror = function (ev) {
          btn.textContent = "\uD83C\uDFA4";
          activeSpeech = null;
          activeSpeechBtn = null;
          const errCode = (ev && ev.error) ? String(ev.error) : "blocked";
          setSaveStatus("Voice mic unavailable (" + errCode + ") — open this page in Chrome/Edge or use desktop dictation", "muted");
        };
        rec.onend = function () {
          btn.textContent = "\uD83C\uDFA4";
          activeSpeech = null;
          activeSpeechBtn = null;
        };
        rec.start();
      });
    });

    listEl.querySelectorAll(".drawer-toggle").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const sid = btn.getAttribute("data-spark");
        state.openDrawers[sid] = !state.openDrawers[sid];
        preserveScrollRender(renderSparkList);
      });
    });

    listEl.querySelectorAll(".member-expand").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const mkey = btn.getAttribute("data-mkey");
        state.expandedMembers[mkey] = !state.expandedMembers[mkey];
        preserveScrollRender(renderSparkList);
      });
    });
  }

  function renderPaginationBar(el, totalItems, totalPages, startIdx, endIdx) {
    if (!el) return;
    if (totalPages <= 1) {
      el.innerHTML = "";
      return;
    }
    let html = '<div class="pagination-bar">';
    html += '<button type="button" class="btn page-prev"' + (state.page <= 1 ? " disabled" : "") + '>&larr; Previous</button>';
    html += '<span class="pill">Page ' + state.page + ' of ' + totalPages + ' (Sparks ' + (startIdx + 1) + '&ndash;' + endIdx + ' of ' + totalItems + ')</span>';
    html += '<button type="button" class="btn page-next"' + (state.page >= totalPages ? " disabled" : "") + '>Next &rarr;</button>';
    html += '</div>';
    el.innerHTML = html;
    const prev = el.querySelector(".page-prev");
    if (prev) {
      prev.addEventListener("click", function () {
        if (state.page > 1) {
          state.page -= 1;
          renderSparkList();
          window.scrollTo(0, 0);
        }
      });
    }
    const next = el.querySelector(".page-next");
    if (next) {
      next.addEventListener("click", function () {
        if (state.page < totalPages) {
          state.page += 1;
          renderSparkList();
          window.scrollTo(0, 0);
        }
      });
    }
  }

  function renderSparkList() {
    const listEl = byId("spark-list");
    if (!listEl) return;
    const sparks = filteredSparks();
    updateSummaryBar(sparks.length);
    if (!sparks.length) {
      renderPaginationBar(byId("pagination-top"), 0, 1, 0, 0);
      renderPaginationBar(byId("pagination-bottom"), 0, 1, 0, 0);
      listEl.innerHTML = '<div class="card">No Sparks match the current filter.</div>';
      return;
    }
    const perPage = state.pageSize > 0 ? state.pageSize : sparks.length;
    const totalPages = Math.max(1, Math.ceil(sparks.length / perPage));
    if (state.page > totalPages) state.page = totalPages;
    if (state.page < 1) state.page = 1;
    const startIdx = (state.page - 1) * perPage;
    const endIdx = Math.min(sparks.length, startIdx + perPage);
    const slice = sparks.slice(startIdx, endIdx);

    renderPaginationBar(byId("pagination-top"), sparks.length, totalPages, startIdx, endIdx);
    listEl.innerHTML = slice.map(renderSparkCard).join("\n");
    renderPaginationBar(byId("pagination-bottom"), sparks.length, totalPages, startIdx, endIdx);
    bindDeckEvents();
  }

  function renderMatrixTab() {
    const el = byId("tab-matrix");
    if (!el) return;
    const stats = DECK.stats || {};
    const counts = DECK.state_counts || {};
    const redPct = ((stats.reading_reduction_ratio || 0) * 100).toFixed(1);
    const rarePct = ((stats.rare_pool_share || 0) * 100).toFixed(1);

    let html = '<div class="card" style="margin-bottom:14px;">';
    html += '<h3 style="margin-top:0;">Compression &amp; Discovery Summary</h3>';
    if (state.hideNf) {
      html += '<p style="opacity:0.85;margin:0;">Strict <strong>Hide N_F (H_tail)</strong> mode is ON. Support-derived aggregate statistics (Recurring, Rare, Council-Only counts and Rare Pool Share) are hidden until H_tail mode is turned off.</p>';
    } else {
      html += '<div style="display:flex;flex-wrap:wrap;gap:10px;">';
      html += '<span class="pill">Input Draws: ' + escHtml(stats.total_input_draws || 0) + '</span>';
      html += '<span class="pill">Total Sparks: ' + escHtml(stats.total_sparks || 0) + '</span>';
      html += '<span class="pill">Reading Reduction: ' + escHtml(redPct) + '%</span>';
      html += '<span class="pill">Recurring (N_F&ge;3): ' + escHtml(stats.recurring_fuzzy_sparks || 0) + '</span>';
      html += '<span class="pill">Rare Fuzzy (N_F=1,2): ' + escHtml(stats.rare_fuzzy_sparks || 0) + ' (' + escHtml(rarePct) + '%)</span>';
      html += '<span class="pill">Council-Only (N_F=0): ' + escHtml(stats.council_only_sparks || 0) + '</span>';
      html += '<span class="pill">&tau; = ' + escHtml(DECK.tau) + '</span>';
      html += '</div>';
    }

    if (DECK.jsd_disabled_reason) {
      html += '<div class="variation-box" style="margin-top:10px;"><strong>JSD Diagnostics Notice:</strong> ' + escHtml(DECK.jsd_disabled_reason) + '</div>';
    }
    if ((DECK.pooling_warnings || []).length) {
      html += '<div class="variation-box" style="margin-top:10px;"><strong>Pooling Warnings:</strong> ' + escHtml(DECK.pooling_warnings.join(" | ")) + '</div>';
    }
    html += '</div>';

    html += '<div class="card" style="margin-bottom:14px;">';
    html += '<h3 style="margin-top:0;">7-State Residual Matrix (S1–S7)</h3>';
    if (state.blind || state.hideNf) {
      html += '<p style="opacity:0.85;">Blind / H_tail Mode is currently ON. Reveal provenance and disable H_tail mode above to inspect Council provenance and residual state breakdowns.</p>';
    } else {
      html += '<table class="matrix-table"><thead><tr><th>State</th><th>Meaning</th><th>Sparks</th><th>Action</th></tr></thead><tbody>';
      ["S1", "S2", "S3", "S4", "S5", "S6", "S7"].forEach(function (code) {
        const cnt = counts[code] || 0;
        html += '<tr><td><strong>' + escHtml(code) + '</strong></td><td>' + escHtml(STATE_LABELS[code]) + '</td><td>' + escHtml(cnt) + '</td>';
        html += '<td><button type="button" class="btn jump-state" data-state="' + escHtml(code) + '"' + (cnt ? "" : " disabled") + '>Filter in Deck</button></td></tr>';
      });
      html += '</tbody></table>';
    }
    html += '</div>';

    const av = DECK.agreement_views || {};
    const core = av.agreement_core || [];
    if (core.length) {
      html += '<div class="card"><h3 style="margin-top:0;">Agreement Core (Cross-Family Consensus Axes)</h3><ul>';
      core.forEach(function (item) {
        html += '<li><strong>' + escHtml(item.axis || item.name || "Axis") + ':</strong> ' + escHtml(item.dominant_value || item.value || JSON.stringify(item)) + '</li>';
      });
      html += '</ul></div>';
    }

    el.innerHTML = html;
    el.querySelectorAll(".jump-state").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.stateFilter = btn.getAttribute("data-state") || "";
        switchTab("deck");
      });
    });
  }

  function renderOverviewTab() {
    const el = byId("tab-overview");
    if (!el) return;
    if (state.blind) {
      el.innerHTML = '<div class="card"><h3 style="margin-top:0;">Model &times; Temperature 6-Box Overview &amp; Council Archive</h3><p>Blind Mode is currently ON to preserve unbiased evaluation. Click <strong>Blind Mode: ON (Reveal)</strong> in the top bar to inspect per-model boxes and Council drafts.</p></div>';
      return;
    }

    const idxMap = DECK.raw_candidates_index || {};
    const allItems = Object.keys(idxMap).map(function (k) { return idxMap[k]; });
    const fuzzyOnly = allItems.filter(function (c) { return c.source_kind === "fuzzy"; });

    const groups = {};
    fuzzyOnly.forEach(function (c) {
      const m = c.model_id || "local-model";
      const t = "T=" + String(c.temperature !== undefined ? c.temperature : "?");
      const key = m + " · " + t;
      if (!groups[key]) groups[key] = [];
      groups[key].push(c);
    });

    let html = '<div class="card" style="margin-bottom:14px;">';
    html += '<h3 style="margin-top:0;">Model &times; Temperature 6-Box Summary (2–3 Sentences Max)</h3>';
    html += '<div class="six-grid">';
    Object.keys(groups).sort().forEach(function (gKey) {
      const list = groups[gKey];
      html += '<div class="card" style="margin:0;"><h4 style="margin:0 0 8px 0;">' + escHtml(gKey) + ' <span class="pill">' + list.length + '</span></h4>';
      html += '<ol style="margin:0;padding-left:18px;">';
      list.slice(0, 6).forEach(function (c) {
        const rt = c.rating ? (' <span class="pill">' + escHtml(c.rating) + '/5</span>') : "";
        html += '<li style="margin-bottom:8px;font-size:0.9em;"><strong>' + escHtml(c.candidate_id) + '</strong>' + rt + ': ' + escHtml(firstSentences(c.raw_text, 2, 240)) + '</li>';
      });
      if (list.length > 6) {
        html += '<li style="opacity:0.7;list-style:none;">+ ' + (list.length - 6) + ' additional draws in this stratum</li>';
      }
      html += '</ol></div>';
    });
    html += '</div></div>';

    const council = DECK.council_archive || [];
    html += '<div class="card"><h3 style="margin-top:0;">Council Archive (' + council.length + ' items)</h3>';
    if (!council.length) {
      html += '<p style="opacity:0.75;">No Local or Frontier Council drafts recorded in this deck.</p>';
    } else {
      council.forEach(function (c) {
        html += '<div class="member-card" style="margin-bottom:10px;">';
        html += '<strong>' + escHtml(c.candidate_id + " · " + c.source_kind + " · " + (c.model_id || "council")) + '</strong>';
        html += '<div style="margin-top:6px;white-space:pre-wrap;font-size:0.9em;">' + escHtml(firstSentences(c.raw_text, 6, 900)) + '</div>';
        html += '</div>';
      });
    }
    html += '</div>';
    el.innerHTML = html;
  }

  function switchTab(tabName) {
    state.activeTab = tabName;
    const tabIds = { deck: "tab-deck", matrix: "tab-matrix", overview: "tab-overview" };
    document.querySelectorAll(".tab[data-tab]").forEach(function (btn) {
      btn.classList.toggle("active", btn.getAttribute("data-tab") === tabName);
    });
    Object.keys(tabIds).forEach(function (t) {
      const panel = byId(tabIds[t]);
      if (panel) panel.classList.toggle("hidden", t !== tabName);
    });
    if (tabName === "deck") {
      renderLayer1A();
      renderSparkList();
    } else if (tabName === "matrix") {
      renderMatrixTab();
    } else if (tabName === "overview") {
      renderOverviewTab();
    }
  }

  function openBriefsModal() {
    const backdrop = byId("modal-backdrop");
    const listEl = byId("modal-confirmed-list");
    const statusEl = byId("modal-status");
    const confirmBtn = byId("btn-confirm-export");
    if (!backdrop || !listEl) return;

    const confirmed = (DECK.sparks || []).filter(function (sp) {
      return getSparkState(sp.spark_id).intent_state === "confirmed";
    });
    const nominated = (DECK.sparks || []).filter(function (sp) {
      return getSparkState(sp.spark_id).intent_state === "nominated";
    });

    if (statusEl) statusEl.textContent = "";
    let html = "";
    if (!confirmed.length) {
      html += '<p>No Sparks are marked <strong>Take to Development (.md)</strong> yet. Toggle Take to Development on any Spark (or type a constructive direction note) first.</p>';
      if (confirmBtn) confirmBtn.disabled = true;
    } else {
      html += '<ul style="padding-left:18px;">';
      confirmed.forEach(function (sp) {
        const st = getSparkState(sp.spark_id);
        const hasOverride = Boolean(String(st.notes || "").trim());
        const badge = hasOverride
          ? ' <span class="pill" style="color:#fbbf24;">NEEDS RE-VERIFICATION (Human Override Applied)</span>'
          : ' <span class="pill">Unmodified Spark</span>';
        const titleSuffix = sp.concept_title ? (" — " + sp.concept_title) : "";
        html += '<li style="margin-bottom:8px;"><strong>' + escHtml(sp.spark_id + titleSuffix) + '</strong>' + badge;
        if (hasOverride) {
          html += '<div style="font-size:0.88em;opacity:0.9;margin-top:2px;">Override: ' + escHtml(st.notes) + '</div>';
        }
        html += '</li>';
      });
      html += '</ul>';
      if (confirmBtn) confirmBtn.disabled = false;
    }
    if (nominated.length) {
      html += '<div class="variation-box" style="margin-top:10px;"><strong>Pending Confirmation (Draft / Nominated — Not Exported Yet):</strong><ul style="margin:6px 0 0 0;padding-left:18px;">';
      nominated.forEach(function (sp) {
        const titleSuffix = sp.concept_title ? (" — " + sp.concept_title) : "";
        html += '<li><strong>' + escHtml(sp.spark_id + titleSuffix) + '</strong> — click <em>Draft / Nominated (Click to Confirm for .md)</em> on the card to confirm.</li>';
      });
      html += '</ul></div>';
    }
    listEl.innerHTML = html;
    backdrop.classList.remove("hidden");
  }

  function exportConfirmedBriefs() {
    const statusEl = byId("modal-status");
    const confirmed = (DECK.sparks || []).filter(function (sp) {
      return getSparkState(sp.spark_id).intent_state === "confirmed";
    });
    if (!confirmed.length) return;
    if (!LIVE_API) {
      if (statusEl) {
        statusEl.textContent = isHttpStaticDemo()
          ? "Interactive Public Demo — install Fuzzy locally and run `fuzzy serve` to write .md Concept Briefs to disk."
          : "Offline snapshot — open via `fuzzy serve` to write .md Concept Briefs to disk.";
      }
      return;
    }
    const overrides = {};
    const sparkIds = [];
    confirmed.forEach(function (sp) {
      sparkIds.push(sp.spark_id);
      overrides[sp.spark_id] = String(getSparkState(sp.spark_id).notes || "");
    });
    if (statusEl) statusEl.textContent = "Writing Concept Briefs...";
    fetch(LIVE_API + "/generate-briefs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ spark_ids: sparkIds, overrides: overrides })
    })
      .then(function (resp) {
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        return resp.json();
      })
      .then(function (res) {
        if (statusEl) {
          statusEl.textContent = "Generated " + (res.count || 0) + " Concept Brief(s) in " + (res.briefs_dir || "disk");
        }
      })
      .catch(function (err) {
        if (statusEl) statusEl.textContent = "Export error: " + String(err.message || err);
      });
  }

  function init() {
    const rawEl = byId("spark-deck-data");
    if (!rawEl) return;
    try {
      DATA = JSON.parse(rawEl.textContent || "{}");
    } catch (_e) {
      return;
    }
    DECK = DATA.deck || {};
    LIVE_API = String(DATA.live_api || "");
    STORAGE_KEY = "fuzzy_spark_state_" + String(DECK.storage_deck_id || DECK.deck_id || "default");
    state.layer1aOpen = isMechanicalDomain();

    // Seed per-spark state from localStorage fallback first, then authoritative SQLite saved_state
    try {
      const localSaved = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "{}");
      if (localSaved && localSaved.sparks) {
        Object.keys(localSaved.sparks).forEach(function (sid) {
          state.sparks[sid] = localSaved.sparks[sid];
        });
      }
    } catch (_e) {}

    const serverSaved = (DATA.saved_state && DATA.saved_state.sparks) ? DATA.saved_state.sparks : {};
    Object.keys(serverSaved).forEach(function (sid) {
      state.sparks[sid] = serverSaved[sid];
    });

    setSaveStatus(
      LIVE_API ? "Live SQLite Ready" : (isHttpStaticDemo() ? "Interactive Public Demo" : "Offline Mode"),
      LIVE_API ? "ok" : "muted"
    );

    const btnBlind = byId("btn-blind");
    if (btnBlind) {
      btnBlind.addEventListener("click", function () {
        state.blind = !state.blind;
        updateHeaderButtons();
        preserveScrollRender(function () { switchTab(state.activeTab); });
      });
    }

    const btnHtail = byId("btn-htail");
    if (btnHtail) {
      btnHtail.addEventListener("click", function () {
        state.hideNf = !state.hideNf;
        if (state.hideNf) {
          state.blind = true;
          state.stateFilter = "";
        }
        updateHeaderButtons();
        preserveScrollRender(function () { switchTab(state.activeTab); });
      });
    }

    const btnPrompt = byId("btn-prompt");
    if (btnPrompt) {
      btnPrompt.addEventListener("click", function () {
        state.promptOpen = !state.promptOpen;
        updateHeaderButtons();
      });
    }

    const btnBriefs = byId("btn-briefs");
    if (btnBriefs) btnBriefs.addEventListener("click", openBriefsModal);

    const btnCloseModal = byId("btn-close-modal");
    if (btnCloseModal) {
      btnCloseModal.addEventListener("click", function () {
        const b = byId("modal-backdrop");
        if (b) b.classList.add("hidden");
      });
    }

    const btnConfirmExport = byId("btn-confirm-export");
    if (btnConfirmExport) btnConfirmExport.addEventListener("click", exportConfirmedBriefs);

    document.querySelectorAll(".tab[data-tab]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        switchTab(btn.getAttribute("data-tab") || "deck");
      });
    });

    const sortSel = byId("sort-select");
    if (sortSel) {
      sortSel.addEventListener("change", function () {
        state.sortBy = sortSel.value;
        state.page = 1;
        preserveScrollRender(renderSparkList);
      });
    }

    const filterSel = byId("filter-select");
    if (filterSel) {
      filterSel.addEventListener("change", function () {
        state.filterBy = filterSel.value;
        state.stateFilter = "";
        state.page = 1;
        preserveScrollRender(renderSparkList);
      });
    }

    const pageSizeSel = byId("pagesize-select");
    if (pageSizeSel) {
      pageSizeSel.addEventListener("change", function () {
        state.pageSize = parseInt(pageSizeSel.value, 10) || 0;
        state.page = 1;
        preserveScrollRender(renderSparkList);
      });
    }

    const searchInput = byId("search-input");
    if (searchInput) {
      searchInput.addEventListener("input", function () {
        state.search = searchInput.value;
        state.page = 1;
        preserveScrollRender(renderSparkList);
      });
    }

    updateHeaderButtons();
    switchTab("deck");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
"""


def get_spark_deck_js() -> str:
    """Return the self-contained ES6 JavaScript for the v0.3 Blind Spark Deck."""
    return SPARK_DECK_JS

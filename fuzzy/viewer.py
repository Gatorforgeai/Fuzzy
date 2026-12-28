import json
import math
from pathlib import Path

_JS = r"""
var activeTab = 0, filterTemp = "", filterStratum = "", blindMode = false, showDisagreement = false;
var pageByModel = Object.create(null), ratings = Object.create(null), elections = Object.create(null);
var notes = Object.create(null);
var expandedCards = Object.create(null);
var activeModalCleanup = null;
var showPrompt = false;
var liveApi = (typeof D.live_api === "string") ? D.live_api : "";
var noteTimers = Object.create(null);
var noteSaves = Object.create(null);
var saveSeq = 0;
var LANES = ["Development_Brief", "Lane1_Forge", "Design_CAD", "Research_Backlog"];
var STAGES = [
  ["none", "Not Selected"],
  ["in_development", "Take to Development (.md)"],
  ["in_forge", "Direct to Implementation (Skip Dev)"]
];
var knownModels = [];

function el(tag, cls, txt) {
  var e = document.createElement(tag);
  if (tag === "button") e.type = "button";
  if (cls) e.className = cls;
  if (txt != null) e.textContent = txt;
  return e;
}

function hasOwn(x, k) {
  return x != null && typeof x === "object" && Object.prototype.hasOwnProperty.call(x, k);
}

function isEmpty(v) {
  if (v == null || v === "") return true;
  if (Array.isArray(v) && v.length === 0) return true;
  if (typeof v === "object" && !Array.isArray(v) && Object.keys(v).length === 0) return true;
  return false;
}

function normKey(k) {
  return String(k).toLowerCase().replace(/[\s_-]+/g, "");
}

function ciGet(obj, keys) {
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) return null;
  var ks = Object.keys(obj);
  for (var i = 0; i < keys.length; i++) {
    var k = keys[i];
    if (!k) continue;
    var nk = normKey(k);
    if (!nk) continue;
    for (var j = 0; j < ks.length; j++) {
      if (normKey(ks[j]) === nk && obj[ks[j]] != null) return obj[ks[j]];
    }
  }
  return null;
}

function deepFind(obj, keys, depth) {
  depth = depth || 0;
  if (depth > 4 || !obj || typeof obj !== "object") return null;
  if (!Array.isArray(obj)) {
    var direct = ciGet(obj, keys);
    if (direct != null) return direct;
  }
  var ks = Object.keys(obj);
  for (var i = 0; i < ks.length; i++) {
    var v = obj[ks[i]];
    if (v != null && typeof v === "object") {
      var found = deepFind(v, keys, depth + 1);
      if (found != null) return found;
    }
  }
  return null;
}

function findInRoots(keys) {
  var roots = [D.synthesis, D.fuzzy_synthesis, D.agreement_views, D.drift_map, D.run, D];
  for (var i = 0; i < roots.length; i++) {
    if (roots[i] != null && typeof roots[i] === "object") {
      var v = deepFind(roots[i], keys, 0);
      if (v != null) return v;
    }
  }
  return null;
}

function resolveCid(c, index) {
  if (!c || typeof c !== "object") return "idx_" + (index != null ? index : 0);
  var cid = c.candidate_id != null && String(c.candidate_id) !== "" ? String(c.candidate_id) : null;
  if (cid === null) {
    var alt = ciGet(c, ["candidateId", "id"]);
    if (alt != null && String(alt) !== "") cid = String(alt);
  }
  if (cid === null) cid = "idx_" + (index != null ? index : 0);
  return cid;
}

function findCandidateByCid(cid) {
  var rc = D.candidates || [];
  for (var i = 0; i < rc.length; i++) {
    var c = rc[i];
    if (!c || typeof c !== "object") continue;
    if (resolveCid(c, i) === cid) return c;
  }
  return null;
}

function buildKnownModels() {
  var ms = [];
  var rc = D.candidates || [];
  for (var i = 0; i < rc.length; i++) {
    var c = rc[i];
    if (!c || typeof c !== "object") continue;
    if (c.model_id != null && String(c.model_id) !== "") {
      var m1 = String(c.model_id);
      if (ms.indexOf(m1) < 0) ms.push(m1);
    }
    if (c.model != null && String(c.model) !== "") {
      var m2 = String(c.model);
      if (ms.indexOf(m2) < 0) ms.push(m2);
    }
  }
  ms.sort(function (a, b) { return b.length - a.length; });
  knownModels = ms;
}

function getRunId() {
  return D.run_id || (D.run && D.run.run_id) || "default";
}

function saveState() {
  try {
    var key = "fuzzy_state_" + getRunId();
    var data = { ratings: ratings, elections: elections, notes: notes };
    localStorage.setItem(key, JSON.stringify(data));
  } catch (e) {}
}

function hydrateFromSavedState() {
  var data = D.saved_state;
  if (!data || typeof data !== "object" || Array.isArray(data)) return;
  if (data.ratings && typeof data.ratings === "object") {
    var rks = Object.keys(data.ratings);
    for (var i = 0; i < rks.length; i++) {
      var rv = data.ratings[rks[i]];
      if (typeof rv === "string" && /^[1-5]$/.test(rv)) rv = parseInt(rv, 10);
      if (typeof rv === "number" && Number.isInteger(rv) && rv >= 1 && rv <= 5) {
        ratings[rks[i]] = rv;
      }
    }
  }
  if (data.elections && typeof data.elections === "object") {
    var eks = Object.keys(data.elections);
    for (var j = 0; j < eks.length; j++) {
      var ek = eks[j];
      var ev = data.elections[ek];
      if (ev && typeof ev === "object") {
        var eo = Object.create(null);
        var evks = Object.keys(ev);
        for (var k = 0; k < evks.length; k++) {
          eo[evks[k]] = ev[evks[k]];
        }
        elections[ek] = eo;
      }
    }
  }
  if (data.notes && typeof data.notes === "object") {
    var nks = Object.keys(data.notes);
    for (var m = 0; m < nks.length; m++) {
      notes[nks[m]] = data.notes[nks[m]];
    }
  }
}

function loadState() {
  hydrateFromSavedState();
  if (liveApi) return;
  try {
    var key = "fuzzy_state_" + getRunId();
    var raw = localStorage.getItem(key);
    if (!raw) return;
    var data = JSON.parse(raw);
    if (!data || typeof data !== "object") return;
    if (data.ratings && typeof data.ratings === "object") {
      var rks = Object.keys(data.ratings);
      for (var i = 0; i < rks.length; i++) {
        var rv = data.ratings[rks[i]];
        if (typeof rv === "string" && /^[1-5]$/.test(rv)) rv = parseInt(rv, 10);
        if (typeof rv === "number" && Number.isInteger(rv) && rv >= 1 && rv <= 5) {
          ratings[rks[i]] = rv;
        }
      }
    }
    if (data.elections && typeof data.elections === "object") {
      var eks = Object.keys(data.elections);
      for (var j = 0; j < eks.length; j++) {
        var ek = eks[j];
        var ev = data.elections[ek];
        if (ev && typeof ev === "object") {
          var eo = Object.create(null);
          var evks = Object.keys(ev);
          for (var k = 0; k < evks.length; k++) {
            eo[evks[k]] = ev[evks[k]];
          }
          elections[ek] = eo;
        }
      }
    }
    if (data.notes && typeof data.notes === "object") {
      var nks = Object.keys(data.notes);
      for (var m = 0; m < nks.length; m++) {
        notes[nks[m]] = data.notes[nks[m]];
      }
    }
  } catch (e) {}
}

function setDbStatus(text, cls) {
  var pill = document.getElementById("db-status");
  if (!pill) return;
  pill.textContent = text;
  pill.className = "db-status" + (cls ? " " + cls : "");
}

function syncCandidateToServer(cid, opts) {
  if (!liveApi) return Promise.resolve();
  var seq = ++saveSeq;
  setDbStatus("DB: Saving...", "saving-badge");
  var body = {
    candidate_id: cid,
    rating: ratings[cid] || null,
    clear_rating: !hasOwn(ratings, cid),
    notes: notes[cid] || "",
    implementation_status: (elections[cid] && elections[cid].implementation_status) || "none",
    target_lane: (elections[cid] && (elections[cid].target_lane || elections[cid].lane)) || LANES[0]
  };
  return fetch(liveApi + "/state", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  }).then(function (resp) {
    if (!resp.ok) throw new Error("State save failed: " + resp.status);
    return resp;
  }).then(function (resp) {
    if (seq === saveSeq) {
      var now = new Date();
      function pad(n) { return n < 10 ? "0" + n : String(n); }
      var hhmmss = pad(now.getHours()) + ":" + pad(now.getMinutes()) + ":" + pad(now.getSeconds());
      setDbStatus("DB: Saved (" + hhmmss + ")", "ok-badge");
    }
    return resp;
  }).catch(function (err) {
    if (seq === saveSeq) setDbStatus("DB: SAVE FAILED", "warn-badge");
    return null;
  });
}

function syncNoteToServer(cid) {
  var pending = syncCandidateToServer(cid);
  noteSaves[cid] = pending;
  return pending;
}

function flushNoteTimers() {
  var pending = [];
  var seen = Object.create(null);
  var timerKeys = Object.keys(noteTimers);
  var saveKeys = Object.keys(noteSaves);
  var allKeys = timerKeys.concat(saveKeys);
  for (var i = 0; i < allKeys.length; i++) {
    var cid = allKeys[i];
    if (seen[cid]) continue;
    seen[cid] = true;
    var hadTimer = hasOwn(noteTimers, cid);
    clearTimeout(noteTimers[cid]);
    delete noteTimers[cid];
    var save = noteSaves[cid];
    delete noteSaves[cid];
    pending.push(hadTimer ? syncCandidateToServer(cid) : (save || syncCandidateToServer(cid)));
  }
  return pending;
}

function scrubObj(x) {
  if (x == null || typeof x === "string" || typeof x === "number" || typeof x === "boolean") return x;
  if (Array.isArray(x)) return x.map(scrubObj);
  if (typeof x === "object") {
    var o = {};
    var ks = Object.keys(x);
    for (var i = 0; i < ks.length; i++) {
      var k = ks[i];
      if (blindMode && (k === "model" || k === "model_id" || k === "temperature")) {
        o[k] = "[hidden]";
      } else {
        o[k] = scrubObj(x[k]);
      }
    }
    return o;
  }
  return x;
}

function maskModels(s) {
  if (!blindMode || s == null) return s == null ? "" : String(s);
  var out = String(s);
  for (var i = 0; i < knownModels.length; i++) {
    var m = knownModels[i];
    if (!m) continue;
    var ml = m.toLowerCase();
    var pos = 0;
    while (true) {
      var idx = out.toLowerCase().indexOf(ml, pos);
      if (idx < 0) break;
      out = out.slice(0, idx) + "[hidden]" + out.slice(idx + ml.length);
      pos = idx + 8;
    }
  }
  out = out.replace(/\b(?:T|temp|temperature)\s*[:=]\s*[-+]?\d+(?:\.\d+)?/gi, "[hidden]");
  return out;
}

function fmtVal(x) {
  if (x == null) return "";
  var s = typeof x === "object" ? JSON.stringify(scrubObj(x), null, 2) : String(x);
  return blindMode ? maskModels(s) : s;
}

function getRawText(c) {
  if ("raw_text" in c && c.raw_text != null) return String(c.raw_text);
  if ("text" in c && c.text != null) return String(c.text);
  if ("content" in c && c.content != null) return String(c.content);
  return JSON.stringify(scrubObj(c), null, 2);
}

function makeExcerpt(txt) {
  if (!txt) return "";
  var collapsed = String(txt).replace(/\r\n?/g, "\n").replace(/\n{3,}/g, "\n\n");
  var sents = collapsed.match(/[^.!?]+[.!?]*/g);
  var joined = sents ? sents.slice(0, 6).join("").trim() : collapsed.trim();
  if (joined.length > 650) return joined.slice(0, 647) + "...";
  return joined;
}

function extractProse(obj) {
  if (obj == null) return "";
  if (typeof obj === "string") return obj;
  if (typeof obj === "object" && !Array.isArray(obj)) {
    var keys = ["text", "synthesis", "content", "response"];
    for (var i = 0; i < keys.length; i++) {
      var v = obj[keys[i]];
      if (typeof v === "string" && v.trim() !== "") return v;
    }
    return "";
  }
  return "";
}

function renderBaselineMeta(obj) {
  if (obj == null || typeof obj !== "object") return "";
  var parts = [];
  var model = ciGet(obj, ["model", "model_id"]);
  if (model != null) parts.push("Model: " + (blindMode ? "[hidden]" : String(model)));
  var temp = ciGet(obj, ["temperature", "temp"]);
  if (temp != null) parts.push("Temp: " + (blindMode ? "[hidden]" : String(temp)));
  var tokens = ciGet(obj, ["completion_tokens", "tokens"]);
  if (tokens != null) parts.push("Tokens: " + String(tokens));
  var latency = ciGet(obj, ["latency_ms", "latency"]);
  if (latency != null) parts.push("Latency: " + String(latency) + "ms");
  return parts.length ? parts.join(" | ") : "";
}

function sanUrl(raw) {
  if (raw == null) return null;
  var val = null;
  if (typeof raw === "object" && !Array.isArray(raw)) {
    var keys = ["url", "glb_path", "stl_path", "step_path", "thumb_path"];
    for (var i = 0; i < keys.length; i++) {
      if (raw[keys[i]] != null) {
        val = raw[keys[i]];
        break;
      }
    }
  } else if (typeof raw === "string") {
    val = raw;
  } else {
    return null;
  }
  if (val == null || typeof val !== "string" || !val) return null;
  for (var j = 0; j < val.length; j++) {
    var ch = val.charCodeAt(j);
    if (ch < 0x20 || ch === 0x7f) return null;
  }
  if (val.indexOf("\\") >= 0) return null;
  if (val.indexOf("//") === 0) return null;
  var pp = val;
  var qi = pp.indexOf("?");
  if (qi >= 0) pp = pp.substring(0, qi);
  var hi = pp.indexOf("#");
  if (hi >= 0) pp = pp.substring(0, hi);
  if (!pp) return null;
  var low = val.toLowerCase();
  if (low.indexOf("http://") === 0 || low.indexOf("https://") === 0) return val;
  var lpp = pp.toLowerCase();
  if (!(lpp.endsWith(".glb") || lpp.endsWith(".stl") || lpp.endsWith(".step") || lpp.endsWith(".png"))) return null;
  if (pp.indexOf(":") >= 0) return null;
  return val;
}

function sanCad(p) {
  if (p == null) return [];
  if (typeof p === "object" && !Array.isArray(p)) {
    var arr = [];
    var ks = Object.keys(p);
    for (var i = 0; i < ks.length; i++) arr.push(p[ks[i]]);
    p = arr;
  }
  if (!Array.isArray(p)) return [];
  var out = [];
  for (var j = 0; j < p.length; j++) {
    var s = sanUrl(p[j]);
    if (s != null) out.push(s);
  }
  return out;
}

function getFilteredCandidates() {
  var rc = D.candidates || [];
  var out = [];
  for (var i = 0; i < rc.length; i++) {
    var c = rc[i];
    if (!c || typeof c !== "object") continue;
    if (filterTemp !== "" && (c.temperature == null || String(c.temperature) !== filterTemp)) continue;
    if (filterStratum !== "" && (c.stratum == null || String(c.stratum) !== filterStratum)) continue;
    out.push(c);
  }
  return out;
}

function ensureElection(cid) {
  if (!elections[cid]) elections[cid] = { elected: false, lane: LANES[0], target_lane: LANES[0] };
  if (!elections[cid].lane) elections[cid].lane = LANES[0];
  if (!elections[cid].target_lane) elections[cid].target_lane = elections[cid].lane || LANES[0];
}

function triggerDownload(filename, content, mime) {
  var blob = new Blob([content], { type: mime || "application/json" });
  var url = URL.createObjectURL(blob);
  var a = el("a");
  a.href = url;
  a.download = filename;
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  setTimeout(function () {
    if (a.parentNode) a.parentNode.removeChild(a);
    URL.revokeObjectURL(url);
  }, 1500);
}

function showToast(msg) {
  var toast = document.getElementById("toast");
  if (!toast) {
    toast = el("div", "toast");
    toast.id = "toast";
    document.body.appendChild(toast);
  }
  toast.textContent = msg;
  toast.style.display = "block";
  clearTimeout(toast._timer);
  toast._timer = setTimeout(function () { toast.style.display = "none"; }, 4000);
}

function openExportModal(title, filename, content, mime) {
  if (activeModalCleanup) { activeModalCleanup(); activeModalCleanup = null; }
  var existing = document.getElementById("export-modal");
  if (existing) existing.parentNode.removeChild(existing);
  var prevX = window.scrollX || 0, prevY = window.scrollY || 0;
  var opener = document.activeElement;
  var overlay = el("div", "modal-overlay");
  overlay.id = "export-modal";
  overlay.setAttribute("role", "dialog");
  overlay.setAttribute("aria-modal", "true");
  var drawer = el("div", "modal-drawer");
  var hdr = el("div", "modal-header");
  hdr.appendChild(el("h3", null, title));
  drawer.appendChild(hdr);
  var ta = el("textarea", "modal-textarea");
  ta.readOnly = true;
  ta.value = content;
  drawer.appendChild(ta);
  var btns = el("div", "modal-buttons");
  if (filename) {
    var dl = el("button", null, "Download " + filename);
    dl.addEventListener("click", function () {
      triggerDownload(filename, content, mime || "application/json");
      showToast("Downloaded " + filename);
    });
    btns.appendChild(dl);
  }
  var cp = el("button", null, "Copy to Clipboard");
  cp.addEventListener("click", function () {
    function fallback() {
      try {
        ta.select();
        var ok = document.execCommand("copy");
        showToast(ok ? "Copied to clipboard" : "Copy failed - select text and Ctrl+C");
      } catch (e) {
        showToast("Copy failed - select text and Ctrl+C");
      }
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(content).then(function () {
        showToast("Copied to clipboard");
      }).catch(function () {
        fallback();
      });
    } else {
      fallback();
    }
  });
  btns.appendChild(cp);
  var cl = el("button", null, "Close");
  btns.appendChild(cl);
  drawer.appendChild(btns);
  overlay.appendChild(drawer);
  document.body.appendChild(overlay);

  function closeModal() {
    if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
    document.removeEventListener("keydown", onKey);
    activeModalCleanup = null;
    try { window.scrollTo(prevX, prevY); } catch (e3) {}
    try { requestAnimationFrame(function () { try { window.scrollTo(prevX, prevY); } catch (e4) {} }); } catch (e5) {}
    try { if (opener && opener.focus) opener.focus({ preventScroll: true }); } catch (e6) {}
  }
  function onKey(ev) {
    if (ev.key === "Escape" || ev.keyCode === 27) {
      closeModal();
    }
  }
  cl.addEventListener("click", closeModal);
  overlay.addEventListener("click", function (ev) {
    if (ev.target === overlay) closeModal();
  });
  document.addEventListener("keydown", onKey);
  activeModalCleanup = closeModal;
}

function syncBypass(cid) {
  if (!elections[cid]) return;
  var st = elections[cid].implementation_status || "none";
  elections[cid].bypassed_development = st === "in_forge";
}

function updateExportRatingsCount() {
  var n = Object.keys(ratings).length;
  var btn = document.getElementById("btn-export-ratings");
  if (btn) {
    btn.textContent = n > 0 ? "Export Ratings JSON (" + n + ")" : "Export Ratings JSON";
  }
}

function getDevMarkedIds() {
  var ids = [];
  var ks = Object.keys(elections);
  for (var i = 0; i < ks.length; i++) {
    var cid = ks[i];
    if (elections[cid] && elections[cid].implementation_status === "in_development" && findCandidateByCid(cid) != null) {
      ids.push(cid);
    }
  }
  ids.sort();
  return ids;
}

function updateDevBriefCount() {
  var btn = document.getElementById("btn-gen-briefs");
  if (!btn) return;
  var n = getDevMarkedIds().length;
  btn.textContent = n > 0 ? "Generate Dev Briefs (.md) (" + n + ")" : "Generate Dev Briefs (.md)";
}

function buildOfflineDevBriefs(ids) {
  var docs = [];
  for (var i = 0; i < ids.length; i++) {
    var c = findCandidateByCid(ids[i]);
    if (c) docs.push(buildDevMarkdown(c, ids[i]));
  }
  return docs.join("\n\n---\n\n");
}

function openOfflineDevBriefs(ids) {
  var content = buildOfflineDevBriefs(ids);
  openExportModal("Generated Development Briefs (.md)", "dev_briefs.md", content, "text/markdown");
  return content;
}

function generateDevBriefs() {
  var ids = getDevMarkedIds();
  if (ids.length === 0) {
    showToast("Mark at least one card 'Take to Development (.md)' first.");
    return;
  }
  if (!liveApi) {
    var content = buildOfflineDevBriefs(ids);
    showToast("Generated " + ids.length + " .md brief(s).");
    triggerDownload("dev_briefs.md", content, "text/markdown");
    openExportModal("Generated Development Briefs (.md)", "dev_briefs.md", content, "text/markdown");
    return;
  }
  var pending = flushNoteTimers();
  Promise.all(pending).then(function () {
    return fetch(liveApi + "/generate-briefs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ candidate_ids: ids })
    });
  }).then(function (resp) {
    if (!resp.ok) throw new Error("Brief generation failed: " + resp.status);
    return resp.json();
  }).then(function (resp) {
    if (!resp || resp.ok === false) throw new Error("Brief generation failed");
    var files = Array.isArray(resp.files) ? resp.files : [];
    var paths = Array.isArray(resp.paths) ? resp.paths : [];
    var seenPaths = Object.create(null);
    var savedPaths = [];
    var i;
    for (i = 0; i < files.length; i++) {
      var fp = files[i] && files[i].path;
      if (fp != null && String(fp) !== "" && !seenPaths[String(fp)]) {
        seenPaths[String(fp)] = true;
        savedPaths.push(String(fp));
      }
    }
    for (i = 0; i < paths.length; i++) {
      var pp = (paths[i] && typeof paths[i] === "object") ? paths[i].path : paths[i];
      if (pp != null && String(pp) !== "" && !seenPaths[String(pp)]) {
        seenPaths[String(pp)] = true;
        savedPaths.push(String(pp));
      }
    }
    var docs = [];
    var usedCids = Object.create(null);
    for (i = 0; i < files.length; i++) {
      var f = files[i] || {};
      var fcid = f.candidate_id != null ? String(f.candidate_id) : "";
      if (fcid) usedCids[fcid] = true;
      var md = typeof f.markdown === "string" && f.markdown !== "" ? f.markdown : null;
      if (md == null) {
        if (!fcid) {
          for (var fi = 0; fi < ids.length; fi++) {
            if (!usedCids[ids[fi]]) {
              fcid = ids[fi];
              usedCids[fcid] = true;
              break;
            }
          }
        }
        if (fcid) {
          var fc = findCandidateByCid(fcid);
          if (fc) md = buildDevMarkdown(fc, fcid);
        }
      }
      if (md != null && md !== "") docs.push(md);
    }
    for (i = 0; i < ids.length; i++) {
      if (!usedCids[ids[i]]) {
        var missing = findCandidateByCid(ids[i]);
        if (missing) docs.push(buildDevMarkdown(missing, ids[i]));
      }
    }
    var lines = ["Saved paths:"];
    if (savedPaths.length) {
      for (i = 0; i < savedPaths.length; i++) lines.push("- " + savedPaths[i]);
    } else {
      lines.push("(none reported)");
    }
    var modalText = lines.join("\n") + "\n\n" + docs.join("\n\n---\n\n");
    if (blindMode) modalText = maskModels(modalText);
    var savedCount = (resp && resp.count != null) ? resp.count : (files.length || paths.length || ids.length);
    showToast("Saved " + savedCount + " .md brief(s) to dev_briefs/");
    openExportModal("Saved Development Briefs (.md)", null, modalText, "text/markdown");
  }).catch(function () {
    openOfflineDevBriefs(ids);
    showToast("Live brief generation failed - generated offline Markdown instead.");
  });
}

function updateRateBar(buttons, statusSpan, cid) {
  for (var i = 0; i < buttons.length; i++) {
    if (ratings[cid] === (i + 1)) buttons[i].className = "rated";
    else buttons[i].className = "";
  }
  statusSpan.textContent = ratings[cid] ? "Rated: " + ratings[cid] + "/5" : "";
}

function renderRunBanner() {
  var banner = document.getElementById("run-banner");
  if (!banner) return;
  while (banner.firstChild) banner.removeChild(banner.firstChild);
  var taskTitle = D.task_id || (D.run && D.run.task_id) || "Fuzzy Run";
  document.title = "Fuzzy - " + taskTitle;
  banner.appendChild(el("h2", null, taskTitle));
  var runId = D.run_id || (D.run && D.run.run_id) || "";
  var profile = D.profile || (D.run && D.run.profile) || "";
  var created = D.created_at || (D.run && D.run.created_at) || "";
  var candCount = (D.candidates || []).length;
  var modelsTxt = blindMode ? "[hidden in Blind Mode]" : knownModels.join(", ");
  var metaParts = [];
  if (runId) metaParts.push("Run ID: " + runId);
  if (profile) metaParts.push("Domain/Profile: " + (blindMode ? maskModels(profile) : profile));
  if (created) metaParts.push("Created: " + String(created));
  metaParts.push("Draws: " + candCount);
  metaParts.push("Models: " + modelsTxt);
  banner.appendChild(el("div", "run-meta", metaParts.join(" | ")));
  var prompt = D.prompt || (D.run && D.run.prompt) || "";
  var hc = D.hard_constraints || (D.run && D.run.hard_constraints) || findInRoots(["hard_constraints", "constraints"]);
  var hasContent = (prompt && String(prompt).trim()) || (hc != null && !isEmpty(hc));
  var toggle = el("button", null, showPrompt ? "Hide Prompt & Hard Constraints" : "Show Prompt & Hard Constraints");
  toggle.addEventListener("click", function () {
    showPrompt = !showPrompt;
    toggle.textContent = showPrompt ? "Hide Prompt & Hard Constraints" : "Show Prompt & Hard Constraints";
    var panel = document.getElementById("prompt-panel");
    if (panel) panel.style.display = showPrompt ? "block" : "none";
  });
  banner.appendChild(toggle);
  var panel = el("div", "pane");
  panel.id = "prompt-panel";
  panel.style.display = showPrompt ? "block" : "none";
  if (!hasContent) {
    panel.appendChild(el("p", null, "(none provided)"));
  } else {
    if (prompt && String(prompt).trim()) {
      panel.appendChild(el("strong", null, "Prompt:"));
      var pd = el("div", "prose");
      pd.textContent = blindMode ? maskModels(String(prompt)) : String(prompt);
      panel.appendChild(pd);
    }
    if (hc != null && !isEmpty(hc)) {
      panel.appendChild(el("strong", null, "Hard Constraints:"));
      var ul = el("ul");
      if (Array.isArray(hc)) {
        for (var hi = 0; hi < hc.length; hi++) {
          var li = el("li");
          var itemText = typeof hc[hi] === "object" && hc[hi] !== null ? fmtVal(hc[hi]) : String(hc[hi]);
          li.textContent = blindMode ? maskModels(itemText) : itemText;
          ul.appendChild(li);
        }
      } else if (typeof hc === "object" && !Array.isArray(hc)) {
        var hks = Object.keys(hc);
        for (var hi2 = 0; hi2 < hks.length; hi2++) {
          var li2 = el("li");
          var kStr = blindMode ? maskModels(String(hks[hi2])) : String(hks[hi2]);
          var vStr = blindMode ? maskModels(fmtVal(hc[hks[hi2]])) : fmtVal(hc[hks[hi2]]);
          li2.textContent = kStr + ": " + vStr;
          ul.appendChild(li2);
        }
      } else {
        var li3 = el("li");
        li3.textContent = blindMode ? maskModels(String(hc)) : String(hc);
        ul.appendChild(li3);
      }
      panel.appendChild(ul);
    }
  }
  banner.appendChild(panel);
}

function buildDevMarkdown(c, cid) {
  var lines = [];
  cid = cid != null ? String(cid) : (c.candidate_id != null ? String(c.candidate_id) : "");
  var cur = elections[cid];
  var stage = (cur && cur.implementation_status) || "in_development";
  var lane = (cur && (cur.target_lane || cur.lane)) || LANES[0];
  var runId = D.run_id || (D.run && D.run.run_id) || "";
  var maskedCid = blindMode ? maskModels(cid) : cid;
  var maskedRunId = blindMode ? maskModels(runId) : runId;
  lines.push("---");
  lines.push("candidate_id: " + JSON.stringify(maskedCid));
  if (c.model != null) lines.push("model: " + JSON.stringify(blindMode ? "[HIDDEN (Blind Mode)]" : String(c.model)));
  if (c.model_id != null) lines.push("model_id: " + JSON.stringify(blindMode ? "[HIDDEN (Blind Mode)]" : String(c.model_id)));
  if (c.temperature != null) lines.push("temperature: " + JSON.stringify(blindMode ? "[HIDDEN (Blind Mode)]" : String(c.temperature)));
  if (c.stratum != null) lines.push("stratum: " + JSON.stringify(blindMode ? maskModels(String(c.stratum)) : String(c.stratum)));
  lines.push("run_id: " + JSON.stringify(maskedRunId));
  lines.push("implementation_status: " + JSON.stringify(stage));
  lines.push("bypassed_development: " + (stage === "in_forge"));
  lines.push("target_lane: " + JSON.stringify(lane));
  lines.push("---");
  lines.push("");
  lines.push("# Development Brief: " + (blindMode ? maskModels(cid || "Candidate") : (cid || "Candidate")));
  lines.push("");
  lines.push("## Verbatim Candidate Text");
  lines.push("");
  var raw = getRawText(c);
  lines.push(blindMode ? maskModels(raw) : raw);
  lines.push("");
  lines.push("## Provenance");
  lines.push("");
  if (c.model != null) lines.push("- Model: " + (blindMode ? "[HIDDEN (Blind Mode)]" : maskModels(String(c.model))));
  if (c.model_id != null) lines.push("- Model ID: " + (blindMode ? "[HIDDEN (Blind Mode)]" : maskModels(String(c.model_id))));
  if (c.temperature != null) lines.push("- Temperature: " + (blindMode ? "[HIDDEN (Blind Mode)]" : String(c.temperature)));
  if (c.stratum != null) lines.push("- Stratum: " + (blindMode ? maskModels(String(c.stratum)) : String(c.stratum)));
  lines.push("- Run ID: " + maskedRunId);
  if (cid) lines.push("- Candidate ID: " + maskedCid);
  lines.push("");
  var hc = findInRoots(["hard_constraints", "constraints"]);
  if (hc != null && !isEmpty(hc)) {
    lines.push("## Run Hard Constraints");
    lines.push("");
    lines.push(fmtVal(hc));
    lines.push("");
  }
  var ac = findInRoots(["agreement_map", "consensus_core"]);
  if (ac != null && !isEmpty(ac)) {
    lines.push("## Agreement Core");
    lines.push("");
    lines.push(fmtVal(ac));
    lines.push("");
  }
  lines.push("## Open Decisions");
  lines.push("");
  var dSpecs = [
    ["Unresolved Levers", ["unresolved_levers", "unstated_levers"]],
    ["Model Prior Splits", ["model_prior_splits"]],
    ["Reporting Asymmetries", ["reporting_asymmetries"]],
    ["Drift Map", ["drift_map", "drift"]]
  ];
  var foundAny = false;
  for (var di = 0; di < dSpecs.length; di++) {
    var val = findInRoots(dSpecs[di][1]);
    if (val != null && !isEmpty(val)) {
      lines.push("### " + dSpecs[di][0]);
      lines.push("");
      lines.push(fmtVal(val));
      lines.push("");
      foundAny = true;
    }
  }
  if (!foundAny) lines.push("(none identified)");
  lines.push("");
  lines.push("## High-Rated Unselected Candidates (Rating >= 4)");
  lines.push("");
  lines.push("> _Preserved intact as high-rated runner-up context -- NOT blended into the primary proposal._");
  lines.push("");
  var hiRated = [];
  var rkKeys = Object.keys(ratings);
  for (var hri = 0; hri < rkKeys.length; hri++) {
    var rk = rkKeys[hri];
    if (rk === cid) continue;
    var score = Number(ratings[rk]);
    if (!(score >= 4)) continue;
    if (findCandidateByCid(rk) == null) continue;
    var eStat = (elections[rk] && elections[rk].implementation_status) || "none";
    if (eStat === "in_development" || eStat === "ready_for_impl") continue;
    hiRated.push({ rk: rk, score: score });
  }
  hiRated.sort(function (a, b) {
    if (b.score !== a.score) return b.score - a.score;
    return a.rk < b.rk ? -1 : (a.rk > b.rk ? 1 : 0);
  });
  if (hiRated.length === 0) {
    lines.push("(none rated >= 4 outside development)");
    lines.push("");
  } else {
    for (var hri2 = 0; hri2 < hiRated.length; hri2++) {
      var hr = hiRated[hri2];
      var hrCid = hr.rk;
      var hrScore = hr.score;
      var hrStatus = (elections[hrCid] && elections[hrCid].implementation_status) || "none";
      lines.push("### " + (blindMode ? maskModels(hrCid) : hrCid) + " (Rating: " + hrScore + "/5, Status: " + (blindMode ? maskModels(hrStatus) : hrStatus) + ")");
      lines.push("");
      var hrCand = findCandidateByCid(hrCid);
      if (hrCand) {
        if (hrCand.model != null) lines.push("- Model: " + (blindMode ? "[HIDDEN (Blind Mode)]" : maskModels(String(hrCand.model))));
        if (hrCand.model_id != null) lines.push("- Model ID: " + (blindMode ? "[HIDDEN (Blind Mode)]" : maskModels(String(hrCand.model_id))));
        if (hrCand.temperature != null) lines.push("- Temperature: " + (blindMode ? "[HIDDEN (Blind Mode)]" : String(hrCand.temperature)));
        lines.push("");
        var hrRaw = getRawText(hrCand);
        var hrExcerpt = makeExcerpt(hrRaw);
        lines.push(blindMode ? maskModels(hrExcerpt) : hrExcerpt);
        lines.push("");
      }
      if (notes[hrCid] && String(notes[hrCid]).trim()) {
        lines.push("Review Notes:");
        lines.push(blindMode ? maskModels(String(notes[hrCid])) : String(notes[hrCid]));
        lines.push("");
      }
    }
  }
  lines.push("## Discussion & Refinement Notes");
  lines.push("");
  if (notes[cid] && String(notes[cid]).trim()) {
    lines.push(blindMode ? maskModels(String(notes[cid])) : String(notes[cid]));
  } else {
    lines.push("> _To be filled in during development review._");
  }
  lines.push("");
  lines.push("## Implementation Readiness Gate");
  lines.push("");
  lines.push("- [ ] All hard constraints satisfied");
  lines.push("- [ ] Agreement Core axes verified");
  lines.push("- [ ] No schema gaps remain for intact candidate");
  lines.push("- [ ] Implementation lane assignment confirmed");
  lines.push("");
  return lines.join("\n");
}

function renderMetricCard(obj, fallbackDm, fallbackTie) {
  if (obj == null || typeof obj !== "object") return el("div", "card", "(none)");
  var card = el("div", "card");
  var cid = ciGet(obj, ["candidate_id", "candidateId", "id"]);
  if (cid != null) {
    var cidDisplay = blindMode ? maskModels(String(cid)) : String(cid);
    card.appendChild(el("div", "cid-line", "Candidate ID: " + cidDisplay));
  }
  var vt = ciGet(obj, ["verifier_tier", "verifierTier", "tier"]);
  if (vt != null) card.appendChild(el("div", null, "Verifier Tier: " + String(vt)));
  var cc = ciGet(obj, ["consensus_count", "cc"]);
  var mc = ciGet(obj, ["model_count", "mc"]);
  if (cc != null || mc != null) {
    card.appendChild(el("div", null, "Agreement (C_c/M): " + (cc != null ? String(cc) : "?") + "/" + (mc != null ? String(mc) : "?")));
  }
  var pv = ciGet(obj, ["prevalence"]);
  var clo = ciGet(obj, ["prevalence_ci_low", "ci_low", "ciLo"]);
  var chi = ciGet(obj, ["prevalence_ci_high", "ci_high", "ciHi"]);
  if (pv != null) {
    var pvTxt = "Prevalence: " + String(pv);
    if (clo != null || chi != null) {
      pvTxt += " (95% Wilson CI: [" + (clo != null ? String(clo) : "?") + ", " + (chi != null ? String(chi) : "?") + "])";
    }
    card.appendChild(el("div", null, pvTxt));
  } else if (clo != null || chi != null) {
    card.appendChild(el("div", null, "95% Wilson CI: [" + (clo != null ? String(clo) : "?") + ", " + (chi != null ? String(chi) : "?") + "]"));
  }
  var dm = ciGet(obj, ["default_markers", "d_m"]);
  if (dm == null) dm = fallbackDm;
  if (dm != null && !isEmpty(dm)) card.appendChild(el("div", null, "Default Markers (D_m): " + fmtVal(dm)));
  var hv = ciGet(obj, ["hard_values"]);
  var sg = ciGet(obj, ["schema_gaps"]) || (hv && ciGet(hv, ["schema_gaps"]));
  if (sg != null && !isEmpty(sg)) card.appendChild(el("div", null, "Schema Gaps: " + fmtVal(sg)));
  var st = ciGet(obj, ["sensitivity_tie"]);
  if (st == null) st = fallbackTie;
  if (st) card.appendChild(el("span", "warn-badge", "Sensitivity Tie Warning"));
  if (cid != null) {
    var tcid = String(cid);
    var foundC = findCandidateByCid(tcid);
    if (foundC) {
      var isMarked = !!(elections[tcid] && elections[tcid].implementation_status === "in_development");
      var tb = el("button", null, isMarked ? "Selected for Development (.md)" : "Select for Development (.md)");
      tb.addEventListener("click", function () {
        ensureElection(tcid);
        var cur = elections[tcid];
        var nowMarked = cur.implementation_status === "in_development";
        cur.implementation_status = nowMarked ? "none" : "in_development";
        cur.elected = !nowMarked;
        cur.bypassed_development = false;
        tb.textContent = nowMarked ? "Select for Development (.md)" : "Selected for Development (.md)";
        updateDevBriefCount();
        saveState();
        syncCandidateToServer(tcid);
      });
      card.appendChild(tb);
    }
  }
  return card;
}

function renderTab1(main) {
  var hdr = el("h2", null, "Fuzzy Runs (By Model x Temp)");
  main.appendChild(hdr);
  var rc = D.candidates || [];
  if (!blindMode) {
    var fb = el("div", "ctrl");
    fb.appendChild(el("label", null, "Temp: "));
    var tsel = el("select");
    var temps = [];
    for (var i = 0; i < rc.length; i++) {
      if (rc[i] && rc[i].temperature != null) {
        var tv = String(rc[i].temperature);
        if (temps.indexOf(tv) < 0) temps.push(tv);
      }
    }
    var ao = el("option", null, "(all)");
    ao.value = "";
    tsel.appendChild(ao);
    for (var ti = 0; ti < temps.length; ti++) {
      var to = el("option", null, temps[ti]);
      to.value = temps[ti];
      tsel.appendChild(to);
    }
    tsel.value = filterTemp;
    tsel.addEventListener("change", function () { filterTemp = tsel.value; render(); });
    fb.appendChild(tsel);
    fb.appendChild(document.createTextNode("  "));
    fb.appendChild(el("label", null, "Stratum: "));
    var ssel = el("select");
    var strs = [];
    for (var si = 0; si < rc.length; si++) {
      if (rc[si] && rc[si].stratum != null) {
        var sv = String(rc[si].stratum);
        if (strs.indexOf(sv) < 0) strs.push(sv);
      }
    }
    var ao2 = el("option", null, "(all)");
    ao2.value = "";
    ssel.appendChild(ao2);
    for (var sj = 0; sj < strs.length; sj++) {
      var so = el("option", null, strs[sj]);
      so.value = strs[sj];
      ssel.appendChild(so);
    }
    ssel.value = filterStratum;
    ssel.addEventListener("change", function () { filterStratum = ssel.value; render(); });
    fb.appendChild(ssel);
    main.appendChild(fb);
  }
  var fc = getFilteredCandidates();
  var groups = Object.create(null);
  for (var gi = 0; gi < fc.length; gi++) {
    var cand = fc[gi];
    var mk = (cand.model_id || cand.model || "unknown");
    if (!groups[mk]) groups[mk] = [];
    groups[mk].push(cand);
  }
  var gk = Object.keys(groups);
  if (gk.length === 0) {
    main.appendChild(el("p", null, "(no candidates match)"));
    return;
  }
  var cpp = D.cards_per_page || 6;
  for (var bi = 0; bi < gk.length; bi++) {
    (function (mk) {
      var box = el("div", "pane");
      if (!blindMode) box.appendChild(el("h3", null, mk));
      var items = groups[mk];
      var totalPages = Math.max(1, Math.ceil(items.length / cpp));
      if (pageByModel[mk] == null || pageByModel[mk] < 0) pageByModel[mk] = 0;
      if (pageByModel[mk] >= totalPages) pageByModel[mk] = totalPages - 1;
      var pg = pageByModel[mk];
      var pag = el("div", "pag");
      var pb = el("button", null, "Prev");
      pb.addEventListener("click", function () { if (pageByModel[mk] > 0) { pageByModel[mk]--; render(); } });
      pag.appendChild(pb);
      pag.appendChild(el("span", null, " Page " + (pg + 1) + "/" + totalPages + " "));
      var nb = el("button", null, "Next");
      nb.addEventListener("click", function () { if (pageByModel[mk] < totalPages - 1) { pageByModel[mk]++; render(); } });
      pag.appendChild(nb);
      box.appendChild(pag);

      var start = pg * cpp;
      var end = Math.min(start + cpp, items.length);
      for (var j = start; j < end; j++) {
        (function (c, cIdx) {
          var card = el("div", "card");
          var globalIdx = -1;
          for (var gci = 0; gci < rc.length; gci++) {
            if (rc[gci] === c) { globalIdx = gci; break; }
          }
          var cid = resolveCid(c, globalIdx >= 0 ? globalIdx : cIdx);
          var meta = "#" + (blindMode ? maskModels(cid) : cid);
          if (!blindMode) {
            if (c.stratum != null) meta += " | " + String(c.stratum);
            if (c.temperature != null) meta += " | T=" + String(c.temperature);
          }
          card.appendChild(el("div", "cid-line", meta));
          var raw = getRawText(c);
          var dispRaw = blindMode ? maskModels(raw) : raw;
          card.appendChild(el("p", null, makeExcerpt(dispRaw)));
          var expanded = !!expandedCards[cid];
          var pre = el("pre", null, dispRaw);
          pre.style.display = expanded ? "block" : "none";
          var eb = el("button", null, expanded ? "Collapse" : "Expand");
          var ebBottom = el("button", null, "Collapse");
          ebBottom.style.display = expanded ? "inline-block" : "none";
          function toggleExpand() {
            expandedCards[cid] = !expandedCards[cid];
            var isExp = !!expandedCards[cid];
            pre.style.display = isExp ? "block" : "none";
            eb.textContent = isExp ? "Collapse" : "Expand";
            ebBottom.style.display = isExp ? "inline-block" : "none";
            if (!isExp) {
              var r = card.getBoundingClientRect();
              if (r.top < 12 || r.bottom > window.innerHeight) {
                try { card.scrollIntoView({ block: "nearest" }); } catch (e2) {}
                try { eb.focus({ preventScroll: true }); } catch (e3) {}
              }
            }
          }
          eb.addEventListener("click", toggleExpand);
          ebBottom.addEventListener("click", toggleExpand);
          card.appendChild(eb);
          card.appendChild(pre);
          card.appendChild(ebBottom);

          var rbar = el("div", "rbar");
          rbar.appendChild(el("label", null, "Suggestion Rating (1-5): "));
          var statusSpan = el("span", "rate-status", ratings[cid] ? "Rated: " + ratings[cid] + "/5" : "");
          var rateButtons = [];
          for (var s = 1; s <= 5; s++) {
            (function (sv) {
              var sb = el("button", null, String(sv));
              if (ratings[cid] === sv) sb.className = "rated";
              sb.addEventListener("click", function () {
                ratings[cid] = sv;
                updateRateBar(rateButtons, statusSpan, cid);
                updateExportRatingsCount();
                showToast("Rated " + cid + ": " + sv + "/5");
                saveState();
                syncCandidateToServer(cid);
              });
              rateButtons.push(sb);
              rbar.appendChild(sb);
            })(s);
          }
          rbar.appendChild(statusSpan);
          var clearBtn = el("button", null, "Clear");
          clearBtn.addEventListener("click", function () {
            delete ratings[cid];
            updateRateBar(rateButtons, statusSpan, cid);
            updateExportRatingsCount();
            showToast("Cleared rating for " + cid);
            saveState();
            syncCandidateToServer(cid);
          });
          rbar.appendChild(clearBtn);
          card.appendChild(rbar);

          var nbar = el("div", "nbar");
          nbar.appendChild(el("label", null, "Review Notes:"));
          var noteTa = el("textarea", "note-box");
          noteTa.rows = 2;
          noteTa.placeholder = "Jot 1-3 lines of review notes...";
          noteTa.value = notes[cid] || "";
          noteTa.addEventListener("input", function () {
            var v = noteTa.value.trim();
            if (v) notes[cid] = noteTa.value;
            else delete notes[cid];
            saveState();
            if (liveApi) {
              clearTimeout(noteTimers[cid]);
              noteTimers[cid] = setTimeout(function () {
                delete noteTimers[cid];
                syncNoteToServer(cid);
              }, 400);
            }
          });
          noteTa.addEventListener("blur", function () {
            if (!liveApi) return;
            clearTimeout(noteTimers[cid]);
            delete noteTimers[cid];
            syncNoteToServer(cid);
          });
          nbar.appendChild(noteTa);
          card.appendChild(nbar);

          var wbar = el("div", "ebar");
          wbar.appendChild(el("label", null, "Workflow: "));
          var stSel = el("select");
          var curStage = (elections[cid] && elections[cid].implementation_status) || "none";
          for (var si2 = 0; si2 < STAGES.length; si2++) {
            var so = el("option", null, STAGES[si2][1]);
            so.value = STAGES[si2][0];
            if (curStage === STAGES[si2][0]) so.selected = true;
            stSel.appendChild(so);
          }
          var bypassBadge = el("span", "warn-badge", "Bypassing Development (logged in feedback loop)");
          bypassBadge.style.display = (curStage === "in_forge") ? "inline-block" : "none";
          stSel.addEventListener("change", function () {
            ensureElection(cid);
            var stage = stSel.value;
            elections[cid].implementation_status = stage;
            elections[cid].elected = stage !== "none";
            elections[cid].bypassed_development = stage === "in_forge";
            bypassBadge.style.display = (stage === "in_forge") ? "inline-block" : "none";
            updateDevBriefCount();
            saveState();
            syncCandidateToServer(cid);
          });
          wbar.appendChild(stSel);
          wbar.appendChild(document.createTextNode("  "));
          wbar.appendChild(bypassBadge);
          wbar.appendChild(document.createTextNode("  "));

          wbar.appendChild(el("label", null, "Lane: "));
          var lsel = el("select");
          var curL = (elections[cid] && (elections[cid].target_lane || elections[cid].lane)) || LANES[0];
          for (var li = 0; li < LANES.length; li++) {
            var lo = el("option", null, LANES[li]);
            lo.value = LANES[li];
            if (curL === LANES[li]) lo.selected = true;
            lsel.appendChild(lo);
          }
          lsel.addEventListener("change", function () {
            ensureElection(cid);
            elections[cid].lane = lsel.value;
            elections[cid].target_lane = lsel.value;
            saveState();
            syncCandidateToServer(cid);
          });
          wbar.appendChild(lsel);
          card.appendChild(wbar);
          box.appendChild(card);
        })(items[j], j);
      }
      main.appendChild(box);
    })(gk[bi]);
  }
}

function renderCreativeSection(main, title, data) {
  var sec = el("div", "pane");
  sec.appendChild(el("h3", null, title));
  if (isEmpty(data)) {
    sec.appendChild(el("p", null, "(not run)"));
  } else if (Array.isArray(data)) {
    for (var i = 0; i < Math.min(data.length, 4); i++) {
      var item = data[i];
      var prose = extractProse(item);
      var meta = renderBaselineMeta(item);
      var card = el("div", "card");
      if (meta) card.appendChild(el("div", "meta-line", meta));
      if (prose) {
        var pd = el("div", "prose");
        pd.textContent = blindMode ? maskModels(prose) : prose;
        card.appendChild(pd);
      } else {
        card.appendChild(el("div", "prose", fmtVal(item)));
      }
      sec.appendChild(card);
    }
  } else if (typeof data === "object") {
    var prose = extractProse(data);
    if (prose) {
      var meta = renderBaselineMeta(data);
      var card = el("div", "card");
      if (meta) card.appendChild(el("div", "meta-line", meta));
      var sections = prose.split(/(?=^(?:MAIN ANSWER|ALTERNATIVE\s+\d+)\s*:)/im);
      var nonEmpty = [];
      for (var si = 0; si < sections.length; si++) {
        if (sections[si].trim() !== "") nonEmpty.push(sections[si]);
      }
      if (nonEmpty.length > 1) {
        for (var ss = 0; ss < Math.min(nonEmpty.length, 5); ss++) {
          var sc = el("div", "card");
          var sd = el("div", "prose");
          sd.textContent = blindMode ? maskModels(nonEmpty[ss].trim()) : nonEmpty[ss].trim();
          sc.appendChild(sd);
          card.appendChild(sc);
        }
      } else {
        var pd2 = el("div", "prose");
        pd2.textContent = blindMode ? maskModels(prose) : prose;
        card.appendChild(pd2);
      }
      sec.appendChild(card);
    } else {
      var ks = Object.keys(data).slice(0, 4);
      for (var j = 0; j < ks.length; j++) {
        var kLabel = blindMode ? maskModels(ks[j]) : ks[j];
        sec.appendChild(el("div", "card", kLabel + ": " + fmtVal(data[ks[j]])));
      }
    }
  } else {
    sec.appendChild(el("div", "card", fmtVal(data)));
  }
  main.appendChild(sec);
}

function tryParseJsonArray(str) {
  if (typeof str !== "string") return null;
  var cleaned = str.replace(/```json\s*/gi, "").replace(/```\s*/g, "").trim();
  try { var p = JSON.parse(cleaned); if (Array.isArray(p)) return p; } catch (e) {}
  var start = cleaned.indexOf("[");
  var end = cleaned.lastIndexOf("]");
  if (start >= 0 && end > start) {
    var sub = cleaned.substring(start, end + 1);
    try { var p2 = JSON.parse(sub); if (Array.isArray(p2)) return p2; } catch (e) {}
  }
  return null;
}

function renderRankings(rkd, ranks) {
  if (typeof ranks === "string") {
    var parsed = tryParseJsonArray(ranks);
    if (parsed != null && Array.isArray(parsed)) {
      for (var ri = 0; ri < parsed.length; ri++) {
        var item = parsed[ri];
        var label = "#" + (ri + 1);
        if (typeof item === "object" && item != null) {
          var name = ciGet(item, ["name", "draft", "id", "model"]);
          var reason = ciGet(item, ["reason", "rationale", "justification"]);
          label += " " + (name != null ? String(name) : ("Draft " + (ri + 1)));
          if (reason != null) label += " -- " + String(reason);
        } else {
          label += " " + String(item);
        }
        rkd.appendChild(el("div", null, blindMode ? maskModels(label) : label));
      }
    } else {
      var rp = el("div", "prose");
      rp.textContent = blindMode ? maskModels(ranks) : ranks;
      rkd.appendChild(rp);
    }
  } else if (Array.isArray(ranks)) {
    for (var ri2 = 0; ri2 < ranks.length; ri2++) {
      var item2 = ranks[ri2];
      var label2 = "#" + (ri2 + 1);
      if (typeof item2 === "object" && item2 != null) {
        var name2 = ciGet(item2, ["name", "draft", "id", "model"]);
        var reason2 = ciGet(item2, ["reason", "rationale", "justification"]);
        label2 += " " + (name2 != null ? String(name2) : ("Draft " + (ri2 + 1)));
        if (reason2 != null) label2 += " -- " + String(reason2);
      } else {
        label2 += " " + String(item2);
      }
      rkd.appendChild(el("div", null, blindMode ? maskModels(label2) : label2));
    }
  } else {
    rkd.appendChild(el("pre", null, fmtVal(ranks)));
  }
}

function renderTab2(main) {
  main.appendChild(el("h2", null, "Council & Baselines"));
  var cc = D.council || D.karpathy_council;
  var csec = el("div", "pane");
  csec.appendChild(el("h3", null, "Karpathy Council"));
  if (isEmpty(cc)) {
    csec.appendChild(el("p", null, "(not run)"));
  } else if (typeof cc === "object" && !Array.isArray(cc)) {
    var synProse = extractProse(ciGet(cc, ["synthesis"])) || extractProse(ciGet(cc, ["text"]));
    if (synProse) {
      var sd = el("div", "card");
      sd.appendChild(el("strong", null, "Chairman Synthesis:"));
      var sp = el("div", "prose");
      sp.textContent = blindMode ? maskModels(synProse) : synProse;
      sd.appendChild(sp);
      csec.appendChild(sd);
    } else {
      var synRaw = ciGet(cc, ["synthesis", "text"]);
      if (synRaw != null && !isEmpty(synRaw)) {
        var sd2 = el("div", "card");
        sd2.appendChild(el("strong", null, "Chairman Synthesis:"));
        sd2.appendChild(el("pre", null, fmtVal(synRaw)));
        csec.appendChild(sd2);
      }
    }
    var resps = ciGet(cc, ["drafts", "responses"]);
    if (resps != null && !isEmpty(resps)) {
      var rd = el("div", "card");
      rd.appendChild(el("strong", null, "Individual Drafts:"));
      if (Array.isArray(resps)) {
        for (var i = 0; i < resps.length; i++) {
          var draft = resps[i];
          var dc = el("div", "card");
          var dmeta = renderBaselineMeta(draft);
          var draftModel = (draft && typeof draft === "object") ? ciGet(draft, ["model", "model_id"]) : null;
          if (dmeta && draftModel != null) {
            dc.appendChild(el("div", "meta-line", dmeta));
          } else if (dmeta) {
            dc.appendChild(el("div", "meta-line", "Draft " + (i + 1) + " | " + dmeta));
          } else {
            dc.appendChild(el("div", "meta-line", "Draft " + (i + 1)));
          }
          var dprose = extractProse(draft);
          var dp = el("div", "prose");
          var dtext = dprose ? dprose : fmtVal(draft);
          dp.textContent = blindMode ? maskModels(dtext) : dtext;
          dc.appendChild(dp);
          rd.appendChild(dc);
        }
      } else if (typeof resps === "object") {
        var rks = Object.keys(resps);
        for (var j = 0; j < rks.length; j++) {
          var draftObj = resps[rks[j]];
          var dc2 = el("div", "card");
          var dmeta2 = (draftObj && typeof draftObj === "object") ? renderBaselineMeta(draftObj) : "";
          var draftModel2 = (draftObj && typeof draftObj === "object") ? ciGet(draftObj, ["model", "model_id"]) : null;
          if (dmeta2 && draftModel2 != null) {
            dc2.appendChild(el("div", "meta-line", dmeta2));
          } else if (dmeta2) {
            dc2.appendChild(el("div", "meta-line", "Draft " + (j + 1) + " | " + dmeta2));
          } else {
            dc2.appendChild(el("div", "meta-line", "Draft " + (j + 1)));
          }
          var dprose2 = extractProse(draftObj);
          var dp2 = el("div", "prose");
          var dtext2 = dprose2 ? dprose2 : fmtVal(draftObj);
          dp2.textContent = blindMode ? maskModels(dtext2) : dtext2;
          dc2.appendChild(dp2);
          rd.appendChild(dc2);
        }
      } else {
        rd.appendChild(el("div", "prose", fmtVal(resps)));
      }
      csec.appendChild(rd);
    }
    var ranks = ciGet(cc, ["rankings"]);
    if (ranks != null && !isEmpty(ranks)) {
      var rkd = el("div", "card");
      rkd.appendChild(el("strong", null, "Rankings:"));
      renderRankings(rkd, ranks);
      csec.appendChild(rkd);
    }
    var synCheck = ciGet(cc, ["synthesis", "text"]);
    if (synCheck == null && resps == null && ranks == null) {
      csec.appendChild(el("pre", null, fmtVal(cc)));
    }
  } else {
    csec.appendChild(el("pre", null, fmtVal(cc)));
  }
  main.appendChild(csec);

  var bt = D.base_T0 != null ? D.base_T0 : D.base_t0;
  var bs = el("div", "pane");
  bs.appendChild(el("h3", null, "Local Base T=0"));
  if (isEmpty(bt)) {
    bs.appendChild(el("p", null, "(not run)"));
  } else {
    var btProse = extractProse(bt);
    var btMeta = renderBaselineMeta(bt);
    if (btProse) {
      if (btMeta) bs.appendChild(el("div", "meta-line", btMeta));
      var btp = el("div", "prose");
      btp.textContent = blindMode ? maskModels(btProse) : btProse;
      bs.appendChild(btp);
    } else {
      bs.appendChild(el("pre", null, fmtVal(bt)));
    }
  }
  main.appendChild(bs);

  renderCreativeSection(main, "1-Shot Creative (capped 4)", D.creative);

  var fb = D.frontier_base;
  var fs = el("div", "pane");
  fs.appendChild(el("h3", null, "Frontier Base"));
  if (isEmpty(fb)) {
    fs.appendChild(el("p", null, "(not run)"));
  } else {
    var fbProse = extractProse(fb);
    var fbMeta = renderBaselineMeta(fb);
    if (fbProse) {
      if (fbMeta) fs.appendChild(el("div", "meta-line", fbMeta));
      var fbp = el("div", "prose");
      fbp.textContent = blindMode ? maskModels(fbProse) : fbProse;
      fs.appendChild(fbp);
    } else {
      fs.appendChild(el("pre", null, fmtVal(fb)));
    }
  }
  main.appendChild(fs);

  renderCreativeSection(main, "Frontier 1-Shot Creative (capped 4)", D.frontier_creative);
}

function renderTab3(main) {
  main.appendChild(el("h2", null, "Agreement Map + Body & Tail"));
  var am = findInRoots(["agreement_map", "consensus_core"]);
  var asec = el("div", "pane");
  asec.appendChild(el("h3", null, "Agreement Map (Consensus Core)"));
  if (isEmpty(am)) asec.appendChild(el("p", null, "(none)"));
  else asec.appendChild(el("pre", null, fmtVal(am)));

  var jfObj = findInRoots(["agreement_joint_feasibility"]);
  var jfState;
  if (jfObj === true || jfObj === false) {
    jfState = jfObj;
  } else if (jfObj && typeof jfObj === "object" && "joint_feasible" in jfObj) {
    jfState = jfObj.joint_feasible;
  } else {
    jfState = findInRoots(["agreement_joint_feasible"]);
  }
  var jfEx = (jfObj && typeof jfObj === "object" && Array.isArray(jfObj.joint_exemplar_ids)) ? jfObj.joint_exemplar_ids : findInRoots(["agreement_exemplar_ids"]);
  var jfWarn = (jfObj && typeof jfObj === "object" && jfObj.warning) ? jfObj.warning : findInRoots(["agreement_joint_warning"]);
  if (jfState === true) {
    asec.appendChild(el("span", "ok-badge", "Jointly Feasible Exemplar: " + (Array.isArray(jfEx) && jfEx.length ? jfEx.join(", ") : "verified")));
  } else if (jfState === false) {
    asec.appendChild(el("span", "warn-badge", "Joint-Infeasibility Warning (Condorcet)"));
    asec.appendChild(el("p", null, jfWarn ? fmtVal(jfWarn) : "No single intact verified candidate satisfies all Consensus Core axes simultaneously."));
  }
  main.appendChild(asec);

  var togBtn = el("button", null, showDisagreement ? "Hide Disagreement & Open Decisions" : "Show Disagreement & Open Decisions");
  togBtn.addEventListener("click", function () { showDisagreement = !showDisagreement; render(); });
  main.appendChild(togBtn);

  if (showDisagreement) {
    var dw = el("div", "pane");
    dw.appendChild(el("h3", null, "Disagreement & Open Decisions"));
    var dSpecs = [
      ["Unresolved Levers", ["unresolved_levers", "unstated_levers"]],
      ["Model Prior Splits", ["model_prior_splits"]],
      ["Reporting Asymmetries", ["reporting_asymmetries"]],
      ["Drift Map", ["drift_map", "drift"]]
    ];
    for (var di = 0; di < dSpecs.length; di++) {
      var val = findInRoots(dSpecs[di][1]);
      var sub = el("div", "card");
      sub.appendChild(el("strong", null, dSpecs[di][0] + ":"));
      if (isEmpty(val)) sub.appendChild(el("p", null, "(none)"));
      else sub.appendChild(el("pre", null, fmtVal(val)));
      dw.appendChild(sub);
    }
    main.appendChild(dw);
  }

  var synDm = findInRoots(["default_markers", "d_m"]);
  var synTie = findInRoots(["sensitivity_tie"]);
  var bodyData = findInRoots(["body"]);
  var bsec = el("div", "pane");
  bsec.appendChild(el("h3", null, "Body (Primary Intact Candidate)"));
  if (isEmpty(bodyData)) bsec.appendChild(el("p", null, "(none)"));
  else bsec.appendChild(renderMetricCard(bodyData, synDm, synTie));
  main.appendChild(bsec);

  var tailData = findInRoots(["surviving_tail", "tail"]);
  var tsec = el("div", "pane");
  tsec.appendChild(el("h3", null, "Surviving Tail Sparks"));
  if (isEmpty(tailData)) {
    tsec.appendChild(el("p", null, "(none)"));
  } else if (Array.isArray(tailData)) {
    for (var ti = 0; ti < tailData.length; ti++) tsec.appendChild(renderMetricCard(tailData[ti], null, null));
  } else if (typeof tailData === "object") {
    tsec.appendChild(renderMetricCard(tailData, null, null));
  } else {
    tsec.appendChild(el("p", null, fmtVal(tailData)));
  }
  main.appendChild(tsec);

  var udData = findInRoots(["unmapped_discoveries"]);
  var osec = el("div", "pane");
  osec.appendChild(el("h3", null, "Open Discovery Track (Unmapped V0/V1 Schema Gaps)"));
  if (isEmpty(udData)) {
    osec.appendChild(el("p", null, "(none)"));
  } else if (Array.isArray(udData)) {
    for (var odi = 0; odi < udData.length; odi++) osec.appendChild(renderMetricCard(udData[odi], null, null));
  } else if (typeof udData === "object") {
    osec.appendChild(renderMetricCard(udData, null, null));
  } else {
    osec.appendChild(el("p", null, fmtVal(udData)));
  }
  main.appendChild(osec);

  var uvData = findInRoots(["unverified_tail"]);
  var usec = el("div", "pane");
  usec.appendChild(el("h3", null, "Unverified Tail"));
  if (isEmpty(uvData)) {
    usec.appendChild(el("p", null, "(none)"));
  } else if (Array.isArray(uvData)) {
    for (var ui = 0; ui < uvData.length; ui++) usec.appendChild(renderMetricCard(uvData[ui], null, null));
  } else if (typeof uvData === "object") {
    usec.appendChild(renderMetricCard(uvData, null, null));
  } else {
    usec.appendChild(el("p", null, fmtVal(uvData)));
  }
  main.appendChild(usec);

  var csec = el("div", "pane");
  csec.appendChild(el("h3", null, "CAD Files"));
  var urls = sanCad(D.cad_previews);
  if (urls.length === 0) {
    csec.appendChild(el("p", null, "(no CAD files)"));
  } else {
    for (var ci = 0; ci < urls.length; ci++) {
      var a = el("a");
      a.href = urls[ci];
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = blindMode ? maskModels(urls[ci]) : urls[ci];
      csec.appendChild(a);
      csec.appendChild(el("br"));
    }
  }
  csec.appendChild(el("p", null, "F3D CLI hint: f3d <file>"));
  main.appendChild(csec);
}

function exportRatings() {
  var runId = D.run_id || (D.run && D.run.run_id) || "";
  var maskedNotes = notes;
  if (blindMode) {
    maskedNotes = Object.create(null);
    var nks = Object.keys(notes);
    for (var i = 0; i < nks.length; i++) {
      maskedNotes[nks[i]] = maskModels(String(notes[nks[i]]));
    }
  }
  var obj = { run_id: runId, ratings: ratings, notes: maskedNotes };
  var content = JSON.stringify(obj, null, 2);
  triggerDownload("ratings.json", content, "application/json");
  showToast("Exported ratings.json");
  openExportModal("Export Ratings JSON", "ratings.json", content, "application/json");
}

function exportElections() {
  var arr = [];
  var ks = Object.keys(elections);
  for (var i = 0; i < ks.length; i++) {
    var k = ks[i];
    var e = elections[k];
    if (e) {
      var electedVal = (typeof e.elected === "boolean") ? e.elected : false;
      var stage = e.implementation_status || "none";
      var laneVal = e.target_lane || e.lane || LANES[0];
      var bypass = (typeof e.bypassed_development === "boolean") ? e.bypassed_development : (stage === "in_forge");
      var noteVal = notes[k] || "";
      var maskedNote = blindMode ? maskModels(String(noteVal)) : noteVal;
      arr.push({
        candidate_id: k,
        elected: electedVal,
        implementation_status: stage,
        bypassed_development: bypass,
        target_lane: laneVal,
        lane: laneVal,
        rationale: maskedNote,
        notes: maskedNote
      });
    }
  }
  var obj = { schema_version: "1.1", run_id: D.run_id || (D.run && D.run.run_id) || "", elections: arr };
  var content = JSON.stringify(obj, null, 2);
  triggerDownload("elections.json", content, "application/json");
  showToast("Exported elections.json");
  openExportModal("Export Elections JSON", "elections.json", content, "application/json");
}

function render(resetScroll) {
  var sx = window.scrollX || 0, sy = window.scrollY || 0;
  buildKnownModels();
  renderRunBanner();
  var main = document.getElementById("main");
  while (main.firstChild) main.removeChild(main.firstChild);
  if (!liveApi) {
    main.appendChild(el("div", "offline-banner", "OFFLINE STATIC FILE -- Embedded preview panes may discard ratings on reload and block downloads. Run \"fuzzy serve\" and open http://127.0.0.1:8765 in Chrome/Edge for live SQLite auto-save."));
  }
  if (blindMode) {
    var banner = el("div", "blind-banner");
    banner.appendChild(el("strong", null, "BLIND MODE ACTIVE"));
    banner.appendChild(document.createTextNode(" -- Model names, model IDs, and temperatures are hidden. Click \"Blind Mode: ON (Click to Reveal)\" in the header to toggle off."));
    main.appendChild(banner);
  }
  var btns = document.querySelectorAll(".tab-btn");
  for (var i = 0; i < btns.length; i++) {
    if (i === activeTab) btns[i].classList.add("active");
    else btns[i].classList.remove("active");
  }
  if (activeTab === 0) renderTab1(main);
  else if (activeTab === 1) renderTab2(main);
  else renderTab3(main);
  if (resetScroll === true) {
    try { window.scrollTo(0, 0); } catch (e) {}
  } else {
    try { window.scrollTo(sx, sy); } catch (e2) {}
    try { requestAnimationFrame(function () { try { window.scrollTo(sx, sy); } catch (e3) {} }); } catch (e4) {}
  }
}

function init() {
  D.cad_previews = sanCad(D.cad_previews);
  loadState();
  var bannerDiv = el("div", "run-banner");
  bannerDiv.id = "run-banner";
  var main = document.getElementById("main");
  document.body.insertBefore(bannerDiv, main);
  var hdr = el("div", "nav");
  var t1 = el("button", "tab-btn active", "Fuzzy Runs (By Model x Temp)");
  t1.addEventListener("click", function () { activeTab = 0; render(true); });
  hdr.appendChild(t1);
  var t2 = el("button", "tab-btn", "Council & Baselines");
  t2.addEventListener("click", function () { activeTab = 1; render(true); });
  hdr.appendChild(t2);
  var t3 = el("button", "tab-btn", "Agreement Map + Body & Tail");
  t3.addEventListener("click", function () { activeTab = 2; render(true); });
  hdr.appendChild(t3);
  var db = el("span", "db-status");
  db.id = "db-status";
  hdr.appendChild(db);
  var gb = el("button", null, "Generate Dev Briefs (.md)");
  gb.id = "btn-gen-briefs";
  gb.addEventListener("click", generateDevBriefs);
  hdr.appendChild(gb);
  var bb = el("button", null, "Blind Mode: OFF");
  bb.id = "btn-blind";
  bb.addEventListener("click", function () {
    blindMode = !blindMode;
    bb.textContent = blindMode ? "Blind Mode: ON (Click to Reveal)" : "Blind Mode: OFF";
    if (blindMode) bb.classList.add("blind-on");
    else bb.classList.remove("blind-on");
    render();
  });
  hdr.appendChild(bb);
  if (!liveApi) {
    var er = el("button", null, "Export Ratings JSON");
    er.id = "btn-export-ratings";
    er.addEventListener("click", exportRatings);
    hdr.appendChild(er);
    var ee = el("button", null, "Export Elections JSON");
    ee.addEventListener("click", exportElections);
    hdr.appendChild(ee);
  }
  document.body.insertBefore(hdr, main);
  setDbStatus(liveApi ? "DB: Live SQLite" : "OFFLINE FILE", liveApi ? "ok-badge" : "warn-badge");
  updateExportRatingsCount();
  updateDevBriefCount();
  render();
}
init();
"""


def _coerce(obj, seen=None):
    if seen is None:
        seen = set()
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        oid = id(obj)
        if oid in seen:
            return {}
        seen.add(oid)
        out = {(k if isinstance(k, str) else str(k)): _coerce(v, seen) for k, v in obj.items()}
        seen.discard(oid)
        return out
    if isinstance(obj, (list, tuple)):
        oid = id(obj)
        if oid in seen:
            return []
        seen.add(oid)
        out = [_coerce(v, seen) for v in obj]
        seen.discard(oid)
        return out
    return str(obj)


def _sanitize_url(raw):
    if raw is None:
        return None
    val = None
    if isinstance(raw, dict):
        for key in ("url", "glb_path", "stl_path", "step_path", "thumb_path"):
            v = raw.get(key)
            if v is not None:
                val = v
                break
    elif isinstance(raw, str):
        val = raw
    else:
        return None
    if val is None or not isinstance(val, str) or not val:
        return None
    for ch in val:
        o = ord(ch)
        if o < 0x20 or o == 0x7f:
            return None
    if "\\" in val or val.startswith("//"):
        return None
    path_part = val
    qi = path_part.find("?")
    if qi >= 0:
        path_part = path_part[:qi]
    hi = path_part.find("#")
    if hi >= 0:
        path_part = path_part[:hi]
    if not path_part:
        return None
    low = val.lower()
    if low.startswith("http://") or low.startswith("https://"):
        return val
    pp = path_part.lower()
    if not (pp.endswith(".glb") or pp.endswith(".stl") or pp.endswith(".step") or pp.endswith(".png")):
        return None
    if ":" in path_part:
        return None
    return val


def _sanitize_cad(previews):
    if previews is None:
        return []
    if isinstance(previews, dict):
        previews = list(previews.values())
    if not isinstance(previews, list):
        return []
    result = []
    for item in previews:
        s = _sanitize_url(item)
        if s is not None:
            result.append(s)
    return result


def _build_payload(run_bundle, cards_per_page):
    safe = _coerce(run_bundle)
    if not isinstance(safe, dict):
        safe = {}
    safe["cards_per_page"] = cards_per_page
    raw_candidates = safe.get("raw_candidates")
    if isinstance(raw_candidates, list):
        sanitized_raw = [c for c in raw_candidates if isinstance(c, dict)]
        safe["raw_candidates"] = sanitized_raw
    else:
        sanitized_raw = []
        if "raw_candidates" in safe:
            safe["raw_candidates"] = []
    candidates = safe.get("candidates")
    if isinstance(candidates, list) and len(candidates) > 0 and all(isinstance(c, dict) for c in candidates):
        safe["candidates"] = candidates
    else:
        safe["candidates"] = sanitized_raw
    safe["cad_previews"] = _sanitize_cad(safe.get("cad_previews"))
    return safe


def render_viewer_html(run_bundle: dict, cards_per_page: int = 6) -> str:
    if not isinstance(run_bundle, dict):
        raise TypeError("run_bundle must be a dict")
    if isinstance(cards_per_page, bool) or not isinstance(cards_per_page, int):
        raise ValueError("cards_per_page must be an int >= 1")
    if cards_per_page < 1:
        raise ValueError("cards_per_page must be >= 1")

    payload = _build_payload(run_bundle, cards_per_page)
    json_str = json.dumps(payload, allow_nan=False, ensure_ascii=True, default=str)
    json_str = json_str.replace("</", "<\\/")
    json_str = json_str.replace("<!--", "<\\u0021--")

    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8">'
        '<title>Fuzzy Viewer</title>'
        '<style>'
        'body{font-family:monospace;margin:16px;background:#111;color:#eee}'
        '.nav{margin-bottom:12px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}'
        '.nav button{cursor:pointer;padding:4px 8px;background:#222;color:#eee;border:1px solid #555}'
        '.tab-btn.active{background:#8cf;color:#000;font-weight:bold}'
        '.run-banner{border:1px solid #555;padding:10px;margin:0 0 10px;background:#1a1a1a;border-radius:6px}'
        '.run-banner h2{margin:0 0 6px;color:#8cf}'
        '.run-meta{font-size:0.9em;color:#9df;margin-bottom:6px}'
        '.run-banner button{cursor:pointer;padding:4px 8px;background:#222;color:#eee;border:1px solid #555;margin-bottom:6px}'
        '.db-status{display:inline-block;padding:2px 6px;font-weight:bold}'
        '.saving-badge{background:#555;color:#fff;padding:2px 6px;display:inline-block;margin:4px 0;font-weight:bold}'
        '.pane{border:1px solid #444;padding:10px;margin:10px 0;background:#1a1a1a}'
        '.pane h3{margin-top:0;color:#8cf}'
        '.card{border:1px solid #555;padding:8px;margin:6px 0;background:#222}'
        '.cid-line{font-weight:bold;color:#9df;margin-bottom:4px}'
        '.ctrl,.pag,.rbar,.ebar,.nbar{margin:6px 0}'
        '.ctrl select,.ebar select{background:#333;color:#eee;border:1px solid #554;padding:2px 4px}'
        '.pag button{margin-right:4px;cursor:pointer}'
        '.rbar label{margin-right:4px}'
        '.rbar button{background:#2a2a2a;color:#eee;border:1px solid #555;padding:2px 8px;margin-right:4px;cursor:pointer}'
        '.rbar button.rated{background:#0a0;color:#fff;border-color:#0f0;font-weight:bold}'
        '.rate-status{display:inline-block;min-width:74px;margin-left:6px;color:#9df;font-size:0.9em}'
        '.nbar label{display:block;margin-bottom:2px}'
        '.note-box{width:100%;background:#151515;color:#eee;border:1px solid #333;padding:6px;box-sizing:border-box;resize:vertical;font-family:monospace;font-size:13px}'
        '.rated{background:#0a0;color:#fff}'
        '.warn-badge{background:#a40;color:#fff;padding:2px 6px;display:inline-block;margin:4px 0;font-weight:bold}'
        '.ok-badge{background:#184;color:#fff;padding:2px 6px;display:inline-block;margin:4px 0;font-weight:bold}'
        '.blind-on{border-color:#f80;color:#f80}'
        'pre{white-space:pre-wrap;word-break:break-word;background:#151515;padding:6px;border:1px solid #333}'
        '.offline-banner{background:#730;color:#fff;padding:8px 12px;margin:0 0 10px;border:1px solid #f80;border-radius:4px;font-weight:bold}'
        '.blind-banner{background:#a40;color:#fff;padding:8px 12px;margin:0 0 10px;font-weight:bold;border-radius:4px}'
        '.prose{white-space:pre-wrap;line-height:1.5;background:#151515;padding:8px;border:1px solid #333;margin:4px 0}'
        '.meta-line{color:#9df;font-size:0.9em;margin-bottom:4px}'
        '.toast{position:fixed;top:0;left:0;right:0;background:#0a0;color:#fff;padding:8px;text-align:center;z-index:10002;display:none}'
        '.modal-overlay{position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.7);z-index:10001;display:flex;align-items:center;justify-content:center}'
        '.modal-drawer{background:#1a1a1a;border:1px solid #555;padding:16px;max-width:600px;width:90%;max-height:80vh;overflow:auto;border-radius:6px}'
        '.modal-header{margin-bottom:8px}'
        '.modal-textarea{width:100%;height:300px;background:#111;color:#eee;border:1px solid #555;padding:8px;font-family:monospace;font-size:13px;resize:vertical;box-sizing:border-box}'
        '.modal-buttons{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}'
        '.modal-buttons button{cursor:pointer;padding:6px 12px;background:#333;color:#eee;border:1px solid #555}'
        '.modal-buttons button:hover{background:#444}'
        '</style></head><body>'
        '<div id="main"></div>'
        '<script type="application/json" id="payload">' + json_str + '</script>'
        '<script>'
        'var D=JSON.parse(document.getElementById("payload").textContent);'
        + _JS +
        '</script></body></html>'
    )


def write_viewer(run_bundle: dict, output_path: str | Path, cards_per_page: int = 6) -> Path:
    if not isinstance(run_bundle, dict):
        raise TypeError("run_bundle must be a dict")
    if isinstance(cards_per_page, bool) or not isinstance(cards_per_page, int):
        raise ValueError("cards_per_page must be an int >= 1")
    if cards_per_page < 1:
        raise ValueError("cards_per_page must be >= 1")
    html = render_viewer_html(run_bundle, cards_per_page)
    p = Path(output_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html, encoding="utf-8")
    return p

"""Stylesheet for the Fuzzy v0.3 Blind Unified Spark Deck viewer.

Stdlib-only module exporting ``SPARK_DECK_CSS`` and ``get_spark_deck_css()``.
Kept separate from ``fuzzy/viewer_spark.py`` so the HTML/JS renderer remains
compact while the deck renders a crisp dark-slate engineering interface with
clear hierarchy for Blind/Reveal pills, 1A (Design FOR) parameter strips,
1B Spark cards, human intent controls, the voice dictation button, member
drawers, S1..S7 residual matrices, and confirmation modals.
"""

__all__ = ["SPARK_DECK_CSS", "get_spark_deck_css"]


SPARK_DECK_CSS: str = """
/* Fuzzy v0.3 Blind Unified Spark Deck - dark-slate engineering theme */
:root {
  --bg-0: #0b1016;
  --bg-1: #111823;
  --bg-2: #16202e;
  --bg-3: #1c2838;
  --line: #243347;
  --line-soft: #1b2838;
  --text: #e6edf6;
  --text-dim: #9fb0c6;
  --text-mute: #6f8299;
  --accent: #4ea3ff;
  --accent-soft: rgba(78, 163, 255, 0.14);
  --ok: #3fcf8e;
  --warn: #f2b24b;
  --bad: #ff6b6b;
  --violet: #b58cff;
  --cyan: #4fd6e0;
  --radius: 10px;
  --radius-sm: 6px;
  --shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}

*,
*::before,
*::after {
  box-sizing: border-box;
}

html,
body {
  margin: 0;
  padding: 0;
  max-width: 100%;
  overflow-x: hidden;
  background: var(--bg-0);
  color: var(--text);
  font-family: var(--sans);
  font-size: 15px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}

body {
  background-image: radial-gradient(circle at 12% -8%, rgba(78, 163, 255, 0.10), transparent 46%);
  background-repeat: no-repeat;
  background-attachment: fixed;
}

::selection {
  background: rgba(78, 163, 255, 0.35);
  color: #ffffff;
}

img,
svg {
  max-width: 100%;
  height: auto;
}

pre,
code,
kbd,
samp {
  font-family: var(--mono);
}

pre {
  max-width: 100%;
  overflow-x: auto;
  padding: 10px 12px;
  border: 1px solid var(--line-soft);
  border-radius: var(--radius-sm);
  background: rgba(11, 16, 22, 0.65);
  font-size: 0.8rem;
  line-height: 1.55;
}

.deck-shell {
  width: 100%;
  max-width: 1500px;
  margin: 0 auto;
  padding: 18px 22px 64px;
}

/* Header */
.topbar {
  position: sticky;
  top: 0;
  z-index: 40;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  margin: 0 -22px 18px;
  background: rgba(11, 16, 22, 0.92);
  border-bottom: 1px solid var(--line);
  backdrop-filter: blur(8px);
}

.topbar-title {
  font-size: 1rem;
  font-weight: 650;
  letter-spacing: 0.02em;
  color: var(--text);
}

.topbar-spacer {
  flex: 1 1 auto;
}

/* Pills and badges: Blind/Reveal, N_F support, V0/V1/V2 tiers */
.pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: var(--bg-3);
  color: var(--text);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  line-height: 1.4;
  white-space: nowrap;
}

.pill-blind {
  border-color: rgba(181, 140, 255, 0.55);
  background: rgba(181, 140, 255, 0.14);
  color: #d9c6ff;
}

.pill-reveal {
  border-color: rgba(63, 207, 142, 0.55);
  background: rgba(63, 207, 142, 0.14);
  color: #b8f5d9;
}

.pill-nf {
  border-color: rgba(79, 214, 224, 0.55);
  background: rgba(79, 214, 224, 0.14);
  color: #bff3f7;
  font-variant-numeric: tabular-nums;
}

.pill-tier {
  border-color: var(--line);
  background: var(--bg-2);
  color: var(--text-dim);
}

.pill-v0 {
  border-color: rgba(111, 130, 153, 0.65);
  background: rgba(111, 130, 153, 0.18);
  color: #cddaea;
}

.pill-v1 {
  border-color: rgba(242, 178, 75, 0.55);
  background: rgba(242, 178, 75, 0.15);
  color: #ffdca3;
}

.pill-v2 {
  border-color: rgba(78, 163, 255, 0.6);
  background: rgba(78, 163, 255, 0.16);
  color: #c9e3ff;
}

.pill-ok {
  border-color: rgba(63, 207, 142, 0.5);
  background: rgba(63, 207, 142, 0.14);
  color: #b8f5d9;
}

.pill-warn {
  border-color: rgba(242, 178, 75, 0.5);
  background: rgba(242, 178, 75, 0.14);
  color: #ffdca3;
}

.pill-bad {
  border-color: rgba(255, 107, 107, 0.5);
  background: rgba(255, 107, 107, 0.14);
  color: #ffc4c4;
}

/* Buttons */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--line);
  background: var(--bg-3);
  color: var(--text);
  font-family: inherit;
  font-size: 0.85rem;
  font-weight: 600;
  line-height: 1.2;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease, transform 140ms ease;
}

.btn:hover {
  background: #22324a;
  border-color: #31465f;
}

.btn:active {
  transform: translateY(1px);
}

.btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.btn:disabled,
.btn[disabled] {
  opacity: 0.45;
  cursor: not-allowed;
  transform: none;
}

.btn-primary {
  border-color: rgba(78, 163, 255, 0.7);
  background: linear-gradient(180deg, #2a74c4, #1f5a9c);
  color: #f2f8ff;
}

.btn-primary:hover {
  border-color: rgba(78, 163, 255, 0.9);
  background: linear-gradient(180deg, #3483d6, #2464ad);
}

.btn-ghost {
  background: transparent;
  border-color: var(--line-soft);
  color: var(--text-dim);
}

.btn-ghost:hover {
  background: rgba(78, 163, 255, 0.10);
  border-color: var(--line);
  color: var(--text);
}

.btn-sm {
  padding: 5px 10px;
  font-size: 0.78rem;
}

/* Tabs */
.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 4px;
  margin-bottom: 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--bg-1);
}

.tab {
  appearance: none;
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-dim);
  font-family: inherit;
  font-size: 0.84rem;
  font-weight: 600;
  line-height: 1.2;
  padding: 8px 14px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease;
}

.tab:hover {
  color: var(--text);
  background: rgba(78, 163, 255, 0.08);
}

.tab.active,
.tab[aria-selected="true"] {
  color: #f2f8ff;
  background: var(--accent-soft);
  border-color: rgba(78, 163, 255, 0.45);
}

.tab:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

/* Cards */
.card {
  background: var(--bg-1);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px 18px;
  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.03) inset;
  overflow-wrap: anywhere;
}

.card + .card {
  margin-top: 12px;
}

.card-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 0 0 10px;
  font-size: 0.95rem;
  font-weight: 650;
  color: var(--text);
}

.card-meta {
  color: var(--text-mute);
  font-size: 0.78rem;
  font-family: var(--mono);
}

/* 1B Spark cards */
.spark-card {
  position: relative;
  margin-bottom: 14px;
  padding: 18px 20px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: linear-gradient(180deg, rgba(28, 40, 56, 0.92), rgba(19, 28, 40, 0.96));
  box-shadow: var(--shadow);
  overflow-wrap: anywhere;
}

.spark-card::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  bottom: 0;
  width: 3px;
  border-radius: var(--radius) 0 0 var(--radius);
  background: linear-gradient(180deg, var(--accent), rgba(78, 163, 255, 0.15));
}

.spark-card-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.spark-card-index {
  font-family: var(--mono);
  font-size: 0.8rem;
  color: var(--text-mute);
}

/* Extractive lead text */
.lead-text {
  margin: 8px 0 14px;
  padding: 14px 16px;
  border: 1px solid var(--line-soft);
  border-left: 3px solid var(--ok);
  border-radius: var(--radius-sm);
  background: rgba(63, 207, 142, 0.06);
  color: #eaf2fb;
  font-size: 1.02rem;
  line-height: 1.72;
  letter-spacing: 0.005em;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.lead-text-label {
  display: block;
  margin-bottom: 6px;
  color: #8fe3bd;
  font-size: 0.7rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  white-space: normal;
}

/* Variation box */
.variation-box {
  margin: 10px 0;
  padding: 12px 14px;
  border: 1px dashed rgba(181, 140, 255, 0.45);
  border-radius: var(--radius-sm);
  background: rgba(181, 140, 255, 0.07);
  color: #dcd0f5;
  font-size: 0.9rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.variation-box-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  color: #c9b2ff;
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.variation-box ul {
  margin: 6px 0 0;
  padding-left: 18px;
}

/* Triage bar and human intent controls */
.triage-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 14px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: rgba(11, 16, 22, 0.55);
}

.triage-label {
  margin-right: 2px;
  color: var(--text-mute);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.triage-bar .intent-btn {
  flex: 0 0 auto;
}

.intent-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 7px 13px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: var(--bg-2);
  color: var(--text-dim);
  font-family: inherit;
  font-size: 0.8rem;
  font-weight: 650;
  line-height: 1.2;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease, box-shadow 140ms ease;
}

.intent-btn:hover {
  color: var(--text);
  background: var(--bg-3);
  border-color: #33485f;
}

.intent-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.intent-btn.active,
.intent-btn[aria-pressed="true"] {
  color: #f2f8ff;
  background: var(--accent-soft);
  border-color: rgba(78, 163, 255, 0.65);
  box-shadow: 0 0 0 1px rgba(78, 163, 255, 0.25) inset;
}

.intent-observation {
  border-color: rgba(111, 130, 153, 0.7);
  color: #cddaea;
}

.intent-observation:hover {
  border-color: rgba(111, 130, 153, 0.95);
  background: rgba(111, 130, 153, 0.16);
}

.intent-observation.active,
.intent-observation[aria-pressed="true"] {
  border-color: rgba(159, 176, 198, 0.9);
  background: rgba(159, 176, 198, 0.2);
  color: #ffffff;
  box-shadow: 0 0 0 1px rgba(159, 176, 198, 0.3) inset;
}

.intent-reject {
  border-color: rgba(255, 107, 107, 0.55);
  color: #ffb3b3;
}

.intent-reject:hover {
  background: rgba(255, 107, 107, 0.14);
  border-color: rgba(255, 107, 107, 0.85);
  color: #ffdada;
}

.intent-reject.active,
.intent-reject[aria-pressed="true"] {
  background: rgba(255, 107, 107, 0.22);
  border-color: rgba(255, 107, 107, 0.95);
  color: #fff1f1;
  box-shadow: 0 0 0 1px rgba(255, 107, 107, 0.3) inset;
}

.intent-nominated {
  border-color: rgba(242, 178, 75, 0.55);
  color: #ffdca3;
}

.intent-nominated:hover {
  background: rgba(242, 178, 75, 0.14);
  border-color: rgba(242, 178, 75, 0.85);
  color: #ffedd0;
}

.intent-nominated.active,
.intent-nominated[aria-pressed="true"] {
  background: rgba(242, 178, 75, 0.22);
  border-color: rgba(242, 178, 75, 0.95);
  color: #fff7e8;
  box-shadow: 0 0 0 1px rgba(242, 178, 75, 0.3) inset;
}

.intent-confirmed {
  border-color: rgba(63, 207, 142, 0.6);
  color: #b8f5d9;
}

.intent-confirmed:hover {
  background: rgba(63, 207, 142, 0.14);
  border-color: rgba(63, 207, 142, 0.9);
  color: #e4fff3;
}

.intent-confirmed.active,
.intent-confirmed[aria-pressed="true"] {
  background: rgba(63, 207, 142, 0.24);
  border-color: rgba(63, 207, 142, 0.95);
  color: #ffffff;
  box-shadow: 0 0 0 1px rgba(63, 207, 142, 0.35) inset;
}

/* Note box */
.note-box {
  display: block;
  flex: 1 1 auto;
  width: 100%;
  min-width: 0;
  min-height: 88px;
  box-sizing: border-box;
  margin: 0;
  padding: 11px 14px;
  border: 1px solid rgba(78, 163, 255, 0.35);
  border-left: 3px solid var(--accent);
  border-radius: var(--radius-sm);
  background: rgba(15, 23, 42, 0.72);
  color: #e6f0fb;
  font-family: inherit;
  font-size: 0.94rem;
  line-height: 1.55;
  resize: vertical;
  overflow-wrap: anywhere;
}

.note-box.warn {
  border-color: rgba(242, 178, 75, 0.32);
  border-left-color: var(--warn);
  background: rgba(242, 178, 75, 0.09);
  color: #ffe6bd;
}

.note-box.danger {
  border-color: rgba(255, 107, 107, 0.32);
  border-left-color: var(--bad);
  background: rgba(255, 107, 107, 0.09);
  color: #ffd2d2;
}

.note-box-title {
  display: block;
  margin-bottom: 4px;
  font-size: 0.7rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  opacity: 0.9;
}

/* Voice dictation button and indicator */
.voice-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  width: 42px;
  height: 42px;
  padding: 0;
  border-radius: 50%;
  border: 1px solid rgba(78, 163, 255, 0.55);
  background: rgba(78, 163, 255, 0.12);
  color: #d6e8ff;
  font-family: inherit;
  font-size: 1.05rem;
  line-height: 1;
  cursor: pointer;
  transition: background-color 140ms ease, border-color 140ms ease, transform 140ms ease, box-shadow 140ms ease;
}

.voice-btn:hover {
  background: rgba(78, 163, 255, 0.2);
  border-color: rgba(78, 163, 255, 0.85);
}

.voice-btn:active {
  transform: scale(0.96);
}

.voice-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.voice-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.voice-btn.recording,
.voice-btn[aria-pressed="true"] {
  border-color: rgba(255, 107, 107, 0.85);
  background: rgba(255, 107, 107, 0.2);
  color: #fff0f0;
  animation: voice-pulse 1.4s ease-in-out infinite;
}

.voice-indicator {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #ffb3b3;
  font-size: 0.78rem;
  font-weight: 650;
}

@keyframes voice-pulse {
  0% {
    box-shadow: 0 0 0 0 rgba(255, 107, 107, 0.45);
  }
  70% {
    box-shadow: 0 0 0 10px rgba(255, 107, 107, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(255, 107, 107, 0);
  }
}

@media (prefers-reduced-motion: reduce) {
  .voice-btn.recording,
  .voice-btn[aria-pressed="true"] {
    animation: none;
  }
}

/* Support-ordered member drawers */
.member-drawer {
  margin-top: 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: rgba(11, 16, 22, 0.5);
  overflow: hidden;
}

.member-drawer > summary {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  cursor: pointer;
  color: var(--text-dim);
  font-size: 0.82rem;
  font-weight: 650;
  list-style: none;
}

.member-drawer > summary::-webkit-details-marker {
  display: none;
}

.member-drawer > summary:hover {
  color: var(--text);
  background: rgba(78, 163, 255, 0.06);
}

.member-drawer[open] > summary {
  border-bottom: 1px solid var(--line-soft);
  color: var(--text);
}

.member-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: 10px;
  padding: 12px 14px 14px;
}

.member-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding: 11px 13px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--bg-2);
  font-size: 0.84rem;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.member-card-rank {
  font-family: var(--mono);
  font-size: 0.7rem;
  color: var(--text-mute);
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.member-card-name {
  font-weight: 650;
  color: var(--text);
}

.member-card-support {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #bff3f7;
  font-family: var(--mono);
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
}

.member-card-order {
  color: var(--text-mute);
  font-size: 0.72rem;
}

/* 1A (Design FOR) parameter panel */
.param-panel {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 18px;
  margin: 8px 0 16px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-left: 3px solid var(--violet);
  border-radius: var(--radius-sm);
  background: rgba(181, 140, 255, 0.06);
}

.param-panel-title {
  flex: 1 0 100%;
  margin: 0;
  color: #c9b2ff;
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
}

.param-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 96px;
}

.param-key {
  color: var(--text-mute);
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
}

.param-value {
  color: var(--text);
  font-family: var(--mono);
  font-size: 0.85rem;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}

/* S1..S7 residual matrix tables */
.matrix-scroll {
  width: 100%;
  max-width: 100%;
  overflow-x: auto;
  border-radius: var(--radius-sm);
}

.matrix-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: auto;
  margin: 10px 0 14px;
  font-size: 0.8rem;
  font-variant-numeric: tabular-nums;
}

.matrix-table caption {
  caption-side: top;
  text-align: left;
  padding-bottom: 8px;
  color: var(--text-dim);
  font-size: 0.78rem;
}

.matrix-table th,
.matrix-table td {
  padding: 7px 8px;
  border: 1px solid var(--line-soft);
  text-align: center;
  vertical-align: middle;
  overflow-wrap: anywhere;
}

.matrix-table thead th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--bg-3);
  color: var(--text-dim);
  font-size: 0.7rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.matrix-table tbody th {
  background: var(--bg-2);
  color: var(--text);
  font-weight: 650;
  text-align: left;
}

.matrix-table tbody tr:nth-child(even) td {
  background: rgba(255, 255, 255, 0.015);
}

.matrix-table td.residual {
  font-family: var(--mono);
  font-weight: 700;
}

.matrix-table td.res-s1 {
  background: rgba(255, 107, 107, 0.16);
  color: #ffc4c4;
}

.matrix-table td.res-s2 {
  background: rgba(255, 138, 76, 0.16);
  color: #ffd0b3;
}

.matrix-table td.res-s3 {
  background: rgba(242, 178, 75, 0.16);
  color: #ffe0a8;
}

.matrix-table td.res-s4 {
  background: rgba(196, 194, 76, 0.16);
  color: #eeedb0;
}

.matrix-table td.res-s5 {
  background: rgba(79, 214, 224, 0.16);
  color: #bff3f7;
}

.matrix-table td.res-s6 {
  background: rgba(78, 163, 255, 0.16);
  color: #c9e3ff;
}

.matrix-table td.res-s7 {
  background: rgba(63, 207, 142, 0.16);
  color: #b8f5d9;
}

.matrix-table td.res-unknown {
  background: rgba(111, 130, 153, 0.16);
  color: var(--text-mute);
}

/* Confirmation modals */
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 80;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 22px;
  background: rgba(4, 8, 13, 0.76);
  backdrop-filter: blur(4px);
}

.modal-box {
  width: 100%;
  max-width: 560px;
  max-height: calc(100vh - 44px);
  overflow-y: auto;
  padding: 20px 22px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--bg-1);
  color: var(--text);
  box-shadow: var(--shadow);
}

.modal-title {
  margin: 0 0 8px;
  font-size: 1rem;
  font-weight: 700;
  color: var(--text);
}

.modal-body {
  margin: 0 0 16px;
  color: var(--text-dim);
  font-size: 0.9rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.modal-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
}

/* Six-up grid */
.six-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin: 12px 0;
}

.six-grid-cell {
  min-width: 0;
  padding: 11px 12px;
  border: 1px solid var(--line-soft);
  border-radius: var(--radius-sm);
  background: var(--bg-2);
  font-size: 0.82rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

/* Concept titles and pagination */
.spark-concept-title {
  margin: 4px 0 4px;
  font-size: 1.15rem;
  font-weight: 700;
  color: #f8fbff;
  letter-spacing: 0.005em;
  line-height: 1.3;
}

.spark-concept-summary {
  margin: 0 0 10px;
  font-size: 0.92rem;
  color: var(--text-dim);
  line-height: 1.48;
}

.pagination-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin: 12px 0;
  padding: 10px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--bg-1);
}

.override-hint {
  font-size: 0.82em;
  margin-top: 4px;
  color: #fbbf24;
}

/* Utility classes */
.hidden {
  display: none !important;
}

.muted {
  color: var(--text-mute);
}

.mono {
  font-family: var(--mono);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 960px) {
  .six-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .deck-shell {
    padding: 14px 14px 48px;
  }
  .topbar {
    margin: 0 -14px 14px;
    padding: 10px 14px;
  }
}

@media (max-width: 640px) {
  .six-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
"""


def get_spark_deck_css() -> str:
    """Return the complete Fuzzy Spark Deck stylesheet."""
    return SPARK_DECK_CSS

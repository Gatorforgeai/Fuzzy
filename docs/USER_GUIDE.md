# Fuzzy User Guide & Workflow Manual

> **Version:** v0.3.0-beta (Protocol Paper v2.2.2 — `D0–D15`) · **License:** MIT  
> **See also:** [Mathematical & Engineering Foundations (Paper v2.2.2)](MATHEMATICAL_FOUNDATIONS.md)

This guide explains how to run **Fuzzy**, interpret its outputs without averaging incompatible designs, review and annotate conceptually grouped **Sparks** in the **v0.3 Blind Unified Spark Deck (`fuzzy serve` at `/spark/<run_id>` and multi-run `/pool/<pool_id>`)**, optionally enable cached OpenRouter Semantic Concept Grouping (`?mode=semantic`), generate portable **`D15` Markdown Concept Briefs** directly to disk before building them, and track real-world outcomes in `fuzzy.sqlite`.

---

## 1. What Fuzzy Is (and When to Use It)

Most AI tools sample once at low temperature (`1x1`) or run a small council (`3x1`) that blends competing architectures into a single compromised answer.

**Fuzzy** uses three distinct local open-weight model families on a single workstation GPU to generate a stratified design space (up to **72 drafts** across **4 temperature tiers**: `T = 0.20, 0.70, 0.95, 1.10`) at near-zero marginal API cost, verifies drafts deterministically on CPU (`V0`/`V1`), and pairs them with **one fixed frontier judge** (`D9`) that extracts structured decision axes without ever blending incompatible candidates.

### When Fuzzy Adds High Value
- **Early conceptual architecture & feature design** (software systems, concurrency pipelines, offline mobile apps, API contracts) where missing constraints are expensive.
- **Mechanical, optical, and hardware concept exploration** where competing structural load paths cannot be averaged together.
- **Debugging gnarly systemic failures** (race conditions, lifecycle bugs, thermal/creep failure modes) where one rare tail insight beats 70 conventional repeats.

### When Fuzzy Is Overkill
- Routine boilerplate, syntax fixes, straightforward single-library CRUD, or closed-form factual lookups.

---

## 2. End-to-End Fuzzy Workflow

Fuzzy treats generated outputs as **raw conceptual seeds that deserve human review and development before implementation**—not automatic production specs.

```text
  1. EXPLORE                2. REVIEW & AUTO-SAVE          3. DEVELOP (.md)               4. BUILD & FEEDBACK LOOP
  ──────────────────────    ───────────────────────────    ───────────────────────────    ────────────────────────────────
  fuzzy lint / fuzzy run    fuzzy serve (127.0.0.1:8765)   Click Generate Dev Briefs (.md) Ratify & hand off to Code / CAD
  3 local families × 4 T -> • Inspect Run Context Header -> • Writes brief_*.md to disk  -> • Normal path: developed_before_impl=1
  V0/V1 checks + D9 Judge   • Rate ideas (1-5) & Notes     • Exact verbatim candidate      • Bypass path: bypassed_development=1
  Agreement + Body + Tail   • Pick Workflow Stage          • Pre-filled Review Notes       • Log shipped / rejected / dropped
                            • Auto-saved to fuzzy.sqlite   • High-rated (>=4) runner-ups     outcomes in fuzzy.sqlite
```

### The Workflow Stages (Plain English)

Notice how **viewer triage** and **downstream development** are cleanly separated so there are no duplicate or ambiguous choices:

| Where It Happens | Stage Label | Database Status | Meaning | Feedback-Loop Flag |
| :--- | :--- | :--- | :--- | :--- |
| **In `viewer.html`** | `Not Selected` | *(not elected)* | Reviewed, rated, or noted—not advancing right now. | — |
| **In `viewer.html`** | `Take to Development (.md)` | `in_development` | **Default path for promising ideas.** Transcribes the intact candidate + your review notes + open drift questions into an editable Markdown Development Brief (`.md`) for discussion and refinement before implementation. | `developed_before_impl = 1`, `bypassed_development = 0` |
| **In `viewer.html`** | `Direct to Implementation (Skip Dev)` | `in_forge` | **Explicit fast-track / bypass.** Skips `.md` development and moves a simple/obvious raw candidate straight toward code or CAD. Displays a warning badge and records the bypass so outcomes can be compared empirically. | `developed_before_impl = 0`, `bypassed_development = 1` |
| **Downstream (`.md` / CLI / DB)** | `Ready for Implementation` | `ready_for_impl` | Set **after** you have reviewed, discussed, and ratified the `.md` Development Brief (not shown in the initial viewer because no `.md` development loop-back has happened yet). | `developed_before_impl = 1`, `bypassed_development = 0` |
| **Downstream (Code / CAD)** | `in_forge` / `in_cad` / `printed_tested` / `shipped` / `rejected` / `dropped` | *(same)* | Tracks implementation and final real-world outcome in `fuzzy.sqlite`. | Preserves whether the idea was developed before implementation or bypassed |

---

## 3. Sampling Ladder & Model Rosters (`--roster`)

### The Nested `2 / 4 / 8 / 10` Discovery Ladder (Default)

Each local model runs in a single VRAM-resident batch (3 model loads total per run) across four temperature tiers designed to nest cleanly at `N = 6, 12, 18, 24` draws per model:

| Stratum | Temperature | `min_p` | Draws @ `N=6` | Draws @ `N=12` | Draws @ `N=24` (72 total) | Role |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Low** | `0.20` | — | 1 | 2 | 2 (or 4 in balanced) | Mode anchor / conventional default |
| **Mid** | `0.70` | — | 1 | 2 | 4 (or 8 in balanced) | Credible engineering variants |
| **High** | `0.95` | `0.05` | 2 | 4 | 8 | Architectural breadth |
| **Tail** | `1.10` | `null` *(disabled)* | 2 | 4 | 10 (or 4 in balanced) | High-variance creative tail sparks |

- **Output token ceiling:** Default `concept_max_tokens` and `expansion_max_tokens` are set to **`16384`** so long reasoning/code models finish cleanly without length truncation.
- **Fallback policy:** Pass `--policy uniform` for uniform `T=1.0` ablation runs, or switch `allocation: balanced` (`4/8/8/4`) in config if a specific task shows excessive high-temperature defect rates.

### Named Model Rosters (`--roster fast | strong | frosty`)

Define multiple 3-family model rosters under `model_rosters:` in `config.local.yaml` (see `config.example.yaml`) and switch between them per run via `--roster`:

| Roster | Profile | Typical Use Case |
| :--- | :--- | :--- |
| **`fast`** *(default)* | 3 fast, 100% VRAM-resident distinct model families | Everyday exploration, rapid iteration, Stage A screening batches (~15–20 min on a 24 GB GPU for 72 draws) |
| **`strong`** *(alias: **`frosty`**)* | Swaps the 3rd slot to a heavyweight MoE / large reasoning family | Deep architectural or mechanical trade-studies where extra reasoning depth justifies longer runtime (~35–45 min) |

Example `config.local.yaml` snippet:
```yaml
model_rosters:
  fast:
    - id: "qwen-family-local:latest"
      family: "qwen"
    - id: "second-family-local:latest"
      family: "second-family"
    - id: "third-fast-local:latest"
      family: "third-family"
  strong:
    - id: "qwen-family-local:latest"
      family: "qwen"
    - id: "second-family-local:latest"
      family: "second-family"
    - id: "heavy-moe-local:latest"
      family: "fourth-family"
  frosty:
    # Alias for strong (or customize your own 3-family mix)
    - id: "qwen-family-local:latest"
      family: "qwen"
    - id: "second-family-local:latest"
      family: "second-family"
    - id: "heavy-moe-local:latest"
      family: "fourth-family"
```

---

## 4. CLI Reference

All commands run via `fuzzy <subcommand>` or `python -m fuzzy <subcommand>`.

### Exit Codes
- `0` — Success
- `2` — Bad arguments, invalid config, unknown `--roster`, missing `run_id`, or `lint` `BLOCK`
- `3` — Inference / endpoint / frontier judge error (`ArbiterError`)

- **Default config resolution:** Fuzzy automatically looks for `config.local.yaml` first, then `config.yaml`, so once you copy `config.example.yaml` to `config.local.yaml` you can omit `--config`.

### `fuzzy lint` — Pre-Flight Prompt Quality Check (Offline, <1s)
Checks for empty prompts, missing hard constraints, or internal contradictions before spending GPU time.
```bash
fuzzy lint examples/telescope_focuser_bracket.md --config config.local.yaml
```

### `fuzzy run` — Execute a Full Fuzzy Exploration Run
```bash
# Standard 36-draw (N=12/model) run on the default fast roster
fuzzy run examples/telescope_focuser_bracket.md \
  --profile mechanical \
  --n 12 \
  --roster fast \
  --title "16-Inch Dobsonian Focuser Bracket" \
  --config config.local.yaml

# Deep 72-draw (N=24/model) run on the heavyweight strong/frosty roster
fuzzy run examples/async_frame_pipeline.md \
  --profile software \
  --n 24 \
  --roster strong \
  --title "Real-Time Async Frame Pipeline" \
  --config config.local.yaml

# Offline dry-run (validates prompt, roster, storage, and viewer without network/GPU)
fuzzy run examples/basque_cheesecake.md --profile recipe --n 6 --roster frosty --dry-run
```

**Key flags:**
- `--profile {software,mechanical,recipe,general}` — Selects deterministic `V0`/`V1` verifier and optional CAD preview extraction.
- `--n {6,12,18,24}` — Draws per model (`3 * N` total candidates).
- `--policy {ladder,uniform}` — Stratified `2/4/8/10` ladder (default) or uniform `T=1.0`.
- `--roster <name>` — Selects a named 3-model roster from `config.local.yaml` (`fast`, `strong`, `frosty`, or custom).
- `--no-scout` — Skips the Option C `3x2` (`1024`-token) ambiguity Scout probe (useful for blind benchmarks).
- `--skip-baselines` — Skips Local Base T=0, 1-Shot Creative, Karpathy Council, and Frontier baselines.
- `--title "<text>"` — Human-readable title displayed in the Viewer Run Context Header and Markdown briefs.
- `--data-root <dir>` — Overrides the output directory (default from config; holds `fuzzy.sqlite`, `runs/`, `development/`, `handoffs/`).
- `--dry-run` — Generates synthetic placeholder outputs offline to verify the full pipeline.

### `fuzzy report` — Regenerate `brief.md` & `viewer.html` Offline
Rebuilds synthesis, drift statistics, `brief.md`, and `viewer.html` from an already-completed run directory without calling any LLM.
```bash
fuzzy report <run_id> --config config.local.yaml
```

### `fuzzy rerun` — Repeat a Saved Run with New Settings
Re-executes the exact archived `prompt.md` and `hard_constraints.json` from a prior `run_id` using a new `--n`, `--policy`, or `--roster`, linking lineage back to the original run.
```bash
fuzzy rerun <prior_run_id> --n 24 --roster strong --config config.local.yaml
```

### `fuzzy serve` — Live SQLite-Backed Review Server (Recommended)
Starts a zero-dependency loopback-only (`127.0.0.1`) HTTP server wired directly to `<data_root>/fuzzy.sqlite` and per-run atomic `review_state.json` backups. Open the printed URL in a full desktop browser (Chrome, Edge, Firefox) so every rating, review note, and workflow change persists immediately to disk and can never be lost on reload or viewer updates.
```bash
# Serve all runs under data_root at http://127.0.0.1:8765/
fuzzy serve --config config.local.yaml

# Open directly to a specific run in your default browser
fuzzy serve --run <run_id> --open --config config.local.yaml
```
**Key flags:**
- `--run <run_id>` — Prints (and optionally opens) the direct `/run/<run_id>` URL.
- `--host {127.0.0.1,localhost,::1}` — Loopback-only bind host (default `127.0.0.1`; non-loopback hosts are rejected).
- `--port <int>` — Port (default `8765`).
- `--open` — Opens the URL in the system default browser.
- `--data-root <dir>` — Overrides the data directory containing `fuzzy.sqlite` and `runs/`.

### `fuzzy develop` — Transcribe an Idea into a Markdown Development Brief (CLI)
Exports an intact candidate from `fuzzy.sqlite` into a standalone Markdown Development Brief (`.md`) and records `implementation_status = "in_development"` in `fuzzy.sqlite`.
```bash
fuzzy develop <run_id> F-014 \
  --project "MyProject" \
  --rationale "Clean offline state model; refine gesture ergonomics before coding" \
  --config config.local.yaml
```
By default this writes `<data_root>/development/<run_id>_<candidate_id>_dev.md` (override with `--out PATH`).

---

## 5. Using the Interactive Viewer (`fuzzy serve` & Offline `viewer.html`)

Every run produces a 100% self-contained, zero-CDN `viewer.html` inside `<data_root>/runs/<run_id>/`, and the **same UI** runs live against `fuzzy.sqlite` when served via **`fuzzy serve`** (`http://127.0.0.1:8765/run/<run_id>`).

- **Live SQLite Mode (`fuzzy serve` — Recommended for real review sessions):**
  - The top bar shows a green **`DB: Live SQLite`** -> **`DB: Saved (HH:MM:SS)`** status pill.
  - Every rating click (`1–5` or `Clear`), Review Note edit (debounced `400ms` + immediate on blur), Workflow stage change, Lane change, and Tab 3 development toggle writes **immediately** into `fuzzy.sqlite` AND mirrors atomically to `runs/<run_id>/review_state.json`.
  - Reloading (`Ctrl+R` / Refresh) or upgrading `viewer.py` always re-hydrates directly from `fuzzy.sqlite` with zero data loss.
- **Offline Static File Mode (`file://` `viewer.html` or hosted static demo):**
  - Displays an unmissable **`OFFLINE STATIC FILE`** warning banner at the top explaining that embedded preview panes may discard `file://` `localStorage` on reload and block `blob:` downloads. Use `fuzzy serve` in a full browser for any substantive review session.

### Run Context Header (Always Visible Above Tabs)
At the top of the page (and in the browser tab title `Fuzzy - <Task Title>`), the **Run Context Header** tells you immediately what Fuzzy was evaluating:
- **Task Title, Run ID, Domain/Profile, Created timestamp, Total Draws, and Models** (automatically masked under Blind Mode).
- **`Show Prompt & Hard Constraints` button:** Toggles an in-place drawer displaying the **exact verbatim prompt** and bulleted **hard constraints** fed to the models, without collapsing your open candidate cards.

### Header Controls
- **Three Top Tabs:** Switch between raw runs, Council/Baselines, and the Agreement/Body/Tail synthesis.
- **`Generate Dev Briefs (.md) (N)`:** Single top-bar button displaying the live count `N` of candidates marked **`Take to Development (.md)`** (from Tab 1 or Tab 3).
  - In **Live Mode (`fuzzy serve`)**: flushes any pending note edits, writes all `N` Markdown briefs directly to `<data_root>/runs/<run_id>/dev_briefs/brief_<cid>_<hash>.md` (each automatically carrying its Review Notes and `## 6. High-Rated Unselected Candidates (Rating >= 4)` from `fuzzy.sqlite`), shows a confirmation toast, and opens the Preview Modal listing every saved disk path + full Markdown.
  - In **Offline Mode**: builds combined Markdown for all `N` marked candidates and opens the Copy/Download Modal.
- **`Blind Mode: OFF` / `Blind Mode: ON (Click to Reveal)`:** Hides model names, model IDs, and temperatures across all three tabs, shows a bold **`BLIND MODE ACTIVE`** banner, and masks model names, notes, and explicit `T=` temperature labels inside exported JSON and `.md` briefs.
- **`Export Ratings JSON (N)` & `Export Elections JSON` (offline static `file://` mode only):** Hidden in live `fuzzy serve` mode (where SQLite + `review_state.json` auto-save replaces manual JSON exports); shown only when viewing a standalone static `viewer.html`.

### Tab 1 — `Fuzzy Runs (By Model x Temp)`
- **One box per local model** with `Prev` / `Next` pagination (default 6 cards per page) plus `Temp` and `Stratum` filters (hidden during Blind Mode).
- **Readable ~650-character / 6-sentence card previews** with top and bottom `Expand` / `Collapse` controls that keep your scroll position anchored to the card (`expandedCards` stays open across updates).
- **`Suggestion Rating (1-5):`** Click `1`–`5` (or `Clear`) to score a candidate in place without collapsing cards or jumping the viewport (`Rated: X/5`).
- **`Review Notes:`** Compact 2–3 line resizable note box on every card. Saves automatically to `fuzzy.sqlite` (or `localStorage` offline) without losing focus, pre-fills `## 4. Discussion & Refinement Notes` in `.md` briefs, and exports with ratings and elections.
- **`Workflow:` selector** (3 clean stages — no redundant per-card Transcribe button):
  - `Not Selected`
  - `Take to Development (.md)` *(increments the top-bar `Generate Dev Briefs (.md) (N)` counter automatically)*
  - `Direct to Implementation (Skip Dev)` *(shows orange warning badge: `Bypassing Development (logged in feedback loop)`)*
- **`Lane:` selector:** `Development_Brief`, `Lane1_Forge`, `Design_CAD`, or `Research_Backlog`.

### Tab 2 — `Council & Baselines`
Compares Fuzzy against conventional baselines in clean, human-readable prose:
- **Karpathy Council (`3x1`):** Chairman synthesis, individual anonymized/labeled model drafts, and formatted peer rankings.
- **Local Base (`T=0.0`):** Single greedy baseline from the primary local model.
- **1-Shot Creative:** Single-call request for one main answer + up to 4 unconventional alternatives, split into readable cards.
- **Frontier Base & Frontier 1-Shot Creative:** Metered frontier reference outputs when a frontier judge is enabled.

### Tab 3 — `Agreement Map + Body & Tail`
The anti-averaging synthesis dashboard:
- **Agreement Map (*Consensus Core*):** Axes where all local model families independently converge (passing small-sample Miller–Madow entropy, stratified permutation, and reporting-asymmetry guards).
- **Joint-Feasibility Badge (D11 Condorcet Check):**
  - Green **`Jointly Feasible Exemplar`** badge listing intact verified candidate IDs that simultaneously satisfy every Consensus Core axis, **or**
  - Orange **`Joint-Infeasibility Warning (Condorcet)`** when majority-agreed axes conflict pairwise and no single intact design satisfies all of them at once.
- **`Show Disagreement & Open Decisions` toggle:** Reveals *Unresolved Levers* (ambiguous prompt requirements), *Model Prior Splits* (systematic inter-family disagreement), *Reporting Asymmetries*, and the full Drift Map.
- **Body (Primary Intact Candidate):** Highest-support intact verified exemplar with verifier tier (`V0`/`V1`/`V2`), cross-model agreement ($C_c/M$), and 95% Wilson prevalence interval—plus an in-place **`Select for Development (.md)`** toggle button.
- **Surviving Tail Sparks:** Verified rare minority architectures preserved verbatim—never averaged into the Body—each with its own in-place **`Select for Development (.md)`** toggle.
- **Open Discovery Track (D11):** Intact `V0`/`V1`-verified candidates that introduce valid architectural concepts outside the initial 9-sample frozen axis schema, ensuring discovery is never frozen.
- **Unverified Tail & CAD Files:** Lists V2/unverified creative sparks and sanitized `.glb`/`.stl`/`.step`/`.png` links with `f3d <file>` preview hint for mechanical runs.

---

## 6. Idea Development (`.md`) & Feedback Loop (`fuzzy.sqlite`)

All runs, candidates, axes, verifications, ratings, and elections persist in `<data_root>/fuzzy.sqlite` (SQLite WAL mode).

### Anatomy of a Development Brief (`.md`)
Whether generated via the top-bar **`Generate Dev Briefs (.md) (N)`** button in `fuzzy serve` or via CLI (`fuzzy develop <run_id> <candidate_id>`), every Development Brief contains:
1. **YAML Frontmatter:** `run_id`, `candidate_id`, `target_project`, `implementation_status`, `bypassed_development`, `target_lane`.
2. **Intact Candidate Proposal (Verbatim):** Exact un-blended text from the winning candidate.
3. **Provenance, Decision Vector & Verification:** Model/stratum/temperature (masked if exported in Blind Mode), extracted axes, and `V0`/`V1`/`V2` status.
4. **Hard Constraints, Agreement Core & Open Decisions:** Every unresolved lever and prior split surfaced before implementation begins.
5. **High-Rated Unselected Candidates (`Rating >= 4`):** Automatically carries forward every *other* candidate from the same run that you rated **`4` or `5` (out of 5)** and did **not** select for development—sorted highest rating first, with its **Review Notes** and ~650-char excerpt, explicitly preserved intact as unmerged runner-up context so strong secondary ideas never fall through the cracks.
6. **Discussion & Refinement Notes:** Pre-populated with your **Review Notes** from the viewer, ready to expand during human discussion.
7. **Implementation Readiness Gate:** Explicit checkboxes to ratify before promoting the brief to `ready_for_impl`.

### Querying the Development vs. Bypass Feedback Loop
`FuzzyDB` automatically tracks whether ideas taken to implementation passed through `.md` development (`developed_before_impl = 1`) or skipped straight to code/CAD (`bypassed_development = 1`):

```python
from fuzzy.database import FuzzyDB

with FuzzyDB("fuzzy_data/fuzzy.sqlite") as db:
    # Ingest exported UI elections (including Review Notes -> rationale)
    import json
    with open("elections.json", encoding="utf-8") as f:
        db.import_ui_elections(json.load(f))

    # Inspect feedback loop scorecard
    print(db.get_development_feedback_summary())
```

The summary reports:
- `in_development_count`
- `implemented_via_development_count` vs. `implemented_bypassing_development_count`
- `shipped_via_dev` vs. `shipped_bypass`
- `rejected_or_dropped_via_dev` vs. `rejected_or_dropped_bypass`
- `bypassed_items` (exact list of candidates taken directly to implementation prior to development, along with their stratum, rationale, and outcome notes).

---

## 7. Writing High-Signal Prompts (GIGO Prevention)

Fuzzy shines when the **hard constraints are explicit** while the **architectural solution space stays open**:
1. **State hard constraints as crisp bullets** (limits, offline requirements, envelope dimensions, safety invariants) so `fuzzy lint` and `V0`/`V1` verifiers can enforce them.
2. **Do not prescribe one architecture** if you want Fuzzy to discover alternatives—ask for *one* cohesive design per candidate (`Propose ONE concrete, internally consistent design`) so individual drafts don't hedge across three incompatible options.
3. **Ask for explicit trade-offs and failure modes** so the Frontier Judge can extract sharp hard/soft decision axes.
4. **For mechanical/optical CAD previews:** Instruct candidates to include an optional fenced `python` block using `build123d` assigning the final part to `result` so `cad_preview.py` can render `.stl`/`.glb` and thumbnails automatically.

---

## 8. Troubleshooting & Roadmap

- **Model truncated (`done_reason=length`):** Ensure `sampling.concept_max_tokens` and `sampling.expansion_max_tokens` are set to `16384` and `sampling.scout.max_tokens` is `4096` in `config.local.yaml`. Increasing *input* context (`num_ctx`) does not fix *output* token truncation. Non-fatal truncation during Scout or Baselines logs a warning and continues to the local discovery batch automatically.
- **Silent CPU offload / slow local inference:** Check `ollama ps` (Fuzzy checks `/api/ps` automatically when talking directly to Ollama and warns/aborts if a model splits off GPU unexpectedly). For 100% VRAM speed on 24 GB GPUs, use `--roster fast`.
- **Transient Frontier Judge empty responses (`content: null`):** Fuzzy automatically retries once per candidate and skips a persistently failing single candidate rather than aborting a completed 72-draw local run; fatal auth/service errors (`401`/`403`/`409`/`503`) still fail fast.
- **Ratings lost or downloads blocked when opening static `viewer.html` in an embedded preview pane:** Always use `fuzzy serve` and open `http://127.0.0.1:8765` in a full browser (Chrome, Edge, Firefox). Every click writes straight into `fuzzy.sqlite` and `runs/<run_id>/review_state.json`, and `Generate Concept Briefs (.md)` writes `.md` files directly to disk.

---

## 9. v0.3 Blind Unified Spark Deck & Semantic Concept Grouping (`D12–D15`)

`fuzzy serve` serves the **v0.3 Blind Unified Spark Deck** alongside the original per-run viewer:
- **Single-run Spark Deck:** `http://127.0.0.1:8765/spark/<run_id>`
- **Multi-run Compatible Pool:** `http://127.0.0.1:8765/pool/<pool_id>` (automatically groups runs sharing the same `prompt_sha256`, preserving all prior-run ratings, elected marks, and notes losslessly)
- **Grouping Modes:**
  - Default `?mode=auto`: uses a permanently cached OpenRouter semantic concept grouping (`semantic_groupings` table in `fuzzy.sqlite`) if present, otherwise runs fast offline local clustering (`?tau=0.65`).
  - Pass `?mode=semantic` (with `OPENROUTER_API_KEY` set) to run a one-time source-blind LLM conceptual grouping pass (`semantic_grouper.py`) that collapses verbose poetic duplicates into crisp plain-English Sparks while preserving every genuine `N_F = 1–2` outlier and carrying over 100% of prior triage marks into an isolated `<deck_id>__semantic` SQLite namespace.
  - Pass `?mode=tfidf` to inspect the offline deterministic clustering view at any time.
- **Triage & Portable `D15` Concept Briefs:** Rate Sparks (`1–5`), toggle **`Take to Development (.md)`** or **`Note Only / Skip`**, filter by **`Unreviewed Only`**, toggle **Blind Mode** or strict **`Hide N_F (H_tail)`**, inspect the **7-State Residual Matrix (`S1–S7`)**, and click **`Generate Concept Briefs (.md)`** to write confirmed-only briefs to `<data_root>/spark_briefs/<deck_id>/` (automatically stamping `VERIFICATION STATUS: NEEDS RE-VERIFICATION (Human Override Applied)` whenever Section 1 human direction supersedes the AI Spark).

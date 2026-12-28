# Fuzzy

**Local models are finally smart enough to brainstorm with — so Fuzzy runs 72 drafts at a time across 3 model families and temperatures, then groups them into distinct ideas without blending them together.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Status: Beta](https://img.shields.io/badge/Status-v0.3.0--beta-blue.svg)](CHANGELOG.md)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](pyproject.toml)

> **[Read Paper v2.2.2](https://gatorforgeai.github.io/Fuzzy/)** · **[Interactive v0.3 Spark Deck Demo (Porter Telescope)](https://gatorforgeai.github.io/Fuzzy/demo/spark_demo.html)** · **[Classic 72-Draw Demo](https://gatorforgeai.github.io/Fuzzy/demo/viewer.html)** · **[User Guide](https://gatorforgeai.github.io/Fuzzy/guide.html)**

---

## Why Fuzzy Exists

Not long ago, turning up the temperature on a local model mostly got you nonsense. You could run it all night for free, but there was no reason to read the output.

That changed fast. The open-weight models that fit on a single 24 GB GPU now understand a design problem well enough to contribute real ideas. They aren't always right, and they aren't frontier models — but once running them costs pennies of electricity instead of metered API tokens, you don't have to settle for one safe consensus answer. You can ask for **72 drafts across 3 different model families from cold (`T=0.2`) to hot (`T=1.1`)** and go looking for the idea you never would have thought to ask for.

**One real example:** Asked for design improvements on a 6-inch Porter garden telescope (`70` local drafts across 3 families + a Local AI Council), Fuzzy compressed the raw drafts into **25 distinct concepts** with plain-English titles — preserving rare single-draw hardware ideas alongside consensus improvements without averaging incompatible designs together. You review them in **Blind Mode** (hiding which model or temperature wrote what), keep the good ones, and export a clean Markdown Concept Brief with your overrides.

```text
Local GPU (Near-Zero Marginal Cost)             Local CPU (V0/V1) + Optional Frontier Judge
┌────────────────────────────────────┐         ┌────────────────────────────────────────────┐
│ 3 Open-Weight Model Families       │         │ • Deterministic V0/V1 checks & build123d   │
│ × 4 Temperatures (0.2 → 1.1)       │ ──────▶ │ • Source-blind Spark clustering (no blend) │
│   24 draws/model + Local Council   │         │ • Blind browser review UI (fuzzy serve)    │
│   (single-load VRAM batching)      │         │ • Portable Markdown Concept Brief export   │
└────────────────────────────────────┘         └────────────────────────────────────────────┘
```

---

## 5-Minute Quickstart

### 1. Install
```bash
git clone https://github.com/Gatorforgeai/Fuzzy.git
cd Fuzzy
pip install -e .
# Optional experimental mechanical CAD (.stl/.glb/.step) support:
pip install -e ".[cad]"
```

### 2. Configure Your Local Endpoint & Optional API Keys
```bash
cp config.example.yaml config.local.yaml
```
Point `endpoint.base_url` at any OpenAI-compatible local server (Ollama at `http://127.0.0.1:11434/v1`, vLLM, or llama.cpp).

- **100% Air-Gapped Local Mode:** Set `frontier_judge.enabled: false` in `config.local.yaml` — clustering falls back automatically to deterministic local TF-IDF similarity with zero API calls.
- **Frontier Judge + Semantic Concept Grouping (Optional):** Export the keys below (or use OpenRouter for both):
```bash
# Frontier structured extraction / judge (D9):
export FUZZY_FRONTIER_API_KEY="your-key-here"

# Optional OpenRouter LLM semantic concept grouping (?mode=semantic):
export OPENROUTER_API_KEY="your-openrouter-key-here"
```

### 3. Run, Review Blind, & Export Briefs
```bash
# 1. Lint your prompt's hard constraints offline (<1s)
fuzzy lint examples/telescope_focuser_bracket.md --config config.local.yaml

# 2. Try an offline dry-run first (no GPU or API key required)
fuzzy run examples/telescope_focuser_bracket.md --profile mechanical --n 6 --dry-run --config config.local.yaml

# 3. Run a full local exploration (N=6 Quick, 12 Standard, 24 Deep; --roster fast | strong | frosty)
fuzzy run examples/telescope_focuser_bracket.md --profile mechanical --n 12 --roster fast --config config.local.yaml
# Optional: pass --render-cad on mechanical runs to execute model-generated build123d Python locally
# (OFF by default — executes unsandboxed Python with API keys/tokens scrubbed from the subprocess env).

# 4. Open the live local review UI (loopback-only SQLite server)
fuzzy serve --config config.local.yaml --open
```

Inside `fuzzy serve`, open `/spark/<run_id>` (or `/pool/<pool_id>` for multi-run pools). Pass `?mode=semantic` (with `OPENROUTER_API_KEY` set) for cached source-blind LLM conceptual grouping. Every rating (`1–5`), note, and `Take to Development (.md)` selection saves immediately to local SQLite (`fuzzy.sqlite`) and exports clean `.md` Concept Briefs with your confirmed overrides.

---

## Honest Beta Status (`v0.3.0-beta`)

- **What works today:** Complete 28-module Python package (`fuzzy`), 27 deterministic test probes (`python` & `python -O`), `2/4/8/10` stratified local sampling, `T=0.0` Local AI Council + opt-in 7-call Frontier Council, **Blind Unified Spark Deck** (`fuzzy serve`) with local TF-IDF clustering + optional OpenRouter LLM semantic concept grouping (`?mode=semantic`), portable Markdown Concept Brief export, opt-in headless `build123d` `.stl`/`.glb`/`.step` + F3D preview generation (`--render-cad`), and a pre-registered 15-task Stage A benchmark bank (`benchmarks/stage_a_tasks.json`, `fuzzy/stage_a.py`).
- **What is limited or in progress:**
  - **Verifiers (`fuzzy/verifier.py`):** Currently implements `V0` Python syntax checking (`ast.parse`) and lightweight `V1` deterministic text/dimension sanity checks (such as negative-dimension detection) — it does **not** run unit tests or physics solvers automatically. Domain-specific verifiers can be plugged in.
  - **Opt-in CAD execution (`--render-cad`):** Off by default. Passing `--render-cad` on `--profile mechanical` executes model-generated `build123d` Python in a local subprocess (unsandboxed, with API keys/tokens scrubbed from the subprocess environment) — only enable it on machines/environments where you are comfortable running LLM-generated Python.
  - **Local vs. Semantic Clustering:** Offline local mode uses deterministic TF-IDF lexical similarity (zero extra dependencies); `OPENROUTER_API_KEY` enables optional source-blind LLM semantic concept grouping (`?mode=semantic`). *(A standalone SQLite-cached OpenRouter embedding helper lives in `fuzzy/embeddings.py` for library use, not wired into the default deck pipeline yet.)*
  - **Benchmarks:** The formal 15-task Stage A screening pilot is pre-registered in [Paper v2.2.2](docs/MATHEMATICAL_FOUNDATIONS.md) and `fuzzy/stage_a.py`, but the completed benchmark tables are not published yet.

Bug reports, local model trios, custom domain verifiers, and UI PRs are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Paper, Methodology & Docs

If you want the full statistics, clustering math, and experimental design behind Fuzzy (power tables, Miller–Madow correction, Condorcet joint-feasibility checks, `S1–S7` Council residual tracking, and pre-registered `D0–D15` decisions):

- **[Paper v2.2.2 — Statistical, Information-Theoretic, and Engineering Foundations](docs/MATHEMATICAL_FOUNDATIONS.md)** ([KaTeX HTML site](https://gatorforgeai.github.io/Fuzzy/))
- **[User Guide & Workflow Manual](docs/USER_GUIDE.md)** ([HTML version](https://gatorforgeai.github.io/Fuzzy/guide.html))
- **[Interactive v0.3 Blind Spark Deck Demo](https://gatorforgeai.github.io/Fuzzy/demo/spark_demo.html)** & **[Classic 72-Draw Demo](https://gatorforgeai.github.io/Fuzzy/demo/viewer.html)**
- **[Pre-Registered 15-Task Stage A Benchmark Bank](benchmarks/stage_a_tasks.json)**
- **[Changelog](CHANGELOG.md)** · **[Contributing](CONTRIBUTING.md)**

## License

[MIT](LICENSE)

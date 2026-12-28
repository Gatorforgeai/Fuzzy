# Fuzzy: Affordable Conceptual Design Exploration via Temperature-Stratified Local LLMs, Blind Spark Clustering, and Asymmetric Frontier Judgment

**Document Status:** Technical Reference · Version 2.2.2 — **Theory Locked & Implemented in `v0.3.0-beta` (Pending Stage A Empirical Benchmark Data)** (2026-12-28)  
**Project:** Fuzzy  
**Scope:** Economic and statistical thesis, prior-art positioning, temperature-stratified local exploration math, two-step source-blind Council + Fuzzy Spark clustering (`1A Design FOR` / `1B Design TO`), asymmetric local-generator / cheap-extractor / flagship-judge anti-averaging architecture, domain verification, experimental power, and revisitable design decisions. Preserves all independently verified v2.1 mathematics and ratified decisions **D0–D11** (with targeted clarifications to **D0** and **D9**), and incorporates two full peer reviews (`R1`, `R2`) plus a third follow-up verification audit (`R3`) into **D12–D15**. Paper theory is **frozen at v2.2.2** pending empirical clustering validation on dev runs and Stage A data.

> *Public repository edition generated cleanly from the authoritative v2.2.2 technical reference. **Implementation note (`v0.3.0-beta`):** the default offline clustering pipeline currently ships with deterministic pure-Python TF-IDF similarity (zero extra dependencies), while `OPENROUTER_API_KEY` enables optional source-blind LLM semantic concept grouping (`?mode=semantic`; a standalone SQLite-cached embedding helper also lives in `fuzzy/embeddings.py` but is not yet wired into the default deck pipeline). Built-in verifiers currently cover `V0` Python syntax checking (`ast.parse`), opt-in `--render-cad` `build123d` geometry builds (off by default; API keys scrubbed from subprocess env), and lightweight `V1` text/dimension sanity checks (such as negative-dimension detection); full unit-test runners and domain physics screens are pluggable.*

### Final Lock Amendments in v2.2.2 (Third-Pass Verification Audit — Theory Frozen Pending `v0.3` Empirical Data)
- **Open Clustering Vocabulary & `other != other` Veto Guard (`D13`, §5.2):** Froze clustering *axes* while keeping clustering *values open* (adding novel rare values dynamically and enforcing that `other` never matches `other`), closing the 87.5% rare-idea veto blind spot while keeping the closed 9-sample vocabulary strictly for §6 statistics.
- **Exact-Text Pre-Dedup Only (`D13`, §3.6 & §5.2):** Removed embedding pre-dedup prior to the Hard-Attribute Veto (which could silently merge negations or subtle structural opposites before extraction); collapse **only whitespace-normalized exact-text duplicates**, carrying all collapsed `parent_ids` forward to preserve $N_F$ and sizing counts.
- **Finite Veto Sentinel for Complete-Linkage (`D13`, §5.2):** Replaced `float('inf')` with a large finite veto distance (`VETO_DISTANCE = 10.0` against `[0, 1]` normalized distances, always cutting at $\tau < 1.0$) for SciPy `linkage` compatibility.
- **Separate Extractor vs. Flagship Judge Roles (`D9` Amended, §3.6, §5.1, §8.1):** Split D9 explicitly into **D9a (Structured Extractor)** (fast inexpensive tier or air-gapped local, audited vs. flagship on dev tasks *before* Stage A) and **D9b (Flagship Chair / `V2` Critic)** (always chairing comparator Arms `B` and `D` so Fuzzy never faces a weakened cheap chair).
- **Honest Economic Rival & Volume-Fair Stage A Gates (`D0` Amended, §8.1–§8.4):** Added **`Arm H_24`** (flagship 24-sample rival) directly to Stage A human-rated core arms and `D0`'s revisit trigger; capped every arm at its **top 10 `1A-U` constraints** (ranked by a pre-registered non-$N_F$ rule so volume cannot game recall); calibrated Stage B `EXPAND` sequential thresholds to **$\ge 56/90$** or **$\ge 62/100$** wins to hold one-sided false-pass risk $\le 2.5\%$.
- **Calibrated Clustering Audits & Unbiased `H_tail` Packaging (`D13`–`D14`, §5.2 & §8.2):** Use boundary pairs strictly to tune $\tau$ on dev tasks, and a random/stratified pair sample for the `15%`/`25%` error-rate triggers; draw a **random verified member** (not `#1` best) during formal blind `H_tail` evaluation; report **Rare-Spark Pool Share** directly beside **Discovery Share**; define explicit deterministic preamble stripping and allow naturally shorter (`2–5` sentence) atomic feature leads.

### Prior Resolution Pass in v2.2.1 (Converged Fixes From `R1` & `R2` — `D12–D15`)
- **Two-Step Blind Clustering, Fuzzy-Only $N_F$, & Complete 7-State Residual Matrix (`D12`, §5.1 & §8.1):** Eliminated comparator contamination in complete-linkage clustering by clustering anonymized **Fuzzy-only** proposals first to freeze Sparks and exact $N_F$ counts (strictly excluding Council drafts and Chairman syntheses from $N_F$), then blindly mapping Local Council (`T = 0.0`, default, \$0 marginal API) and opt-in Frontier Council (`T = 0.0`) items onto frozen Sparks (or creating first-class `N_F = 0` Council-Only Sparks) inside one 100%-blind deck. Expanded the post-Reveal Residual Matrix to all **7** non-empty source combinations, replaced raw residual % with within-task **Council-Residual Enrichment**, and upgraded stylometric checks to deterministic format normalization [23] + balanced accuracy / AUC.
- **Deterministic Local-Embedding + Gower Complete-Linkage, Extractive Summaries, & Universal vs. Conditional `1A` Split (`D13`, §5.2):** Resolved the clustering-algorithm contradiction by specifying **free local sentence embeddings + frozen-schema Gower distance + Python Hard-Attribute Veto (`same frozen axis, different canonical value → ∞`) + real Python complete-linkage** (frontier LLM tie-breaking only borderline pairs). Replaced abstractive multi-member Spark summaries with **6–10 sentence extractive #1 representative leads** + a separate member-cited **Cluster Variation Note** (eliminating cross-member Frankenstein blending [25], fixing `H_tail` blinding [23], and cutting 13 API calls). Split `1A (Design FOR)` into **Problem-Level Universal Constraints (`1A-U`)** vs. **Architecture-Conditional Risks (`1A-C`)**, added atomic `depends_on` / `applicability` metadata [24], disabled §6 axis-level JSD on multi-proposal (`K_r > 1`) runs, and switched pair audits to **boundary pairs** (nearest cross-cluster / farthest within-cluster).
- **Asymmetric Tier Economics & Dollar-Sized `Arm H_eq` (`D0` / `D12–D13`, §3.6 & §8.1):** Separated cheap fast structured-extraction tiers (and \$0 air-gapped local mode) from flagship creative generation, added local embedding pre-dedup + prompt caching, sized `Arm H_eq` directly by measured frontier dollars (allowing `>24` draws if an expensive extractor is used), and added a Stage A cheap-vs-flagship extraction fidelity audit.
- **Reframed Exploratory $H_{\text{tail}}$, Manageable Stage A Load, & Prompt-Guarded Multi-Run Pooling (`D14`, §5.3 & §8.2):** Standardized identical normalized extractive cards for all Sparks during blind `H_tail` evaluation, recognized Stage A `H_tail` as an exploratory estimate with within-task permutation CI (default UI sort `N_F` Highest → Lowest + 1-click *Rare First* toggle), added **Total Discovery Share from Rare Sparks** and **Incremental Decision Value per Minute of Human Review**, restricted Stage A human rating to core arms (auto-scoring ablations), kept Stage B primary comparison single-pass, and guarded multi-run pooling with `prompt_sha256` / constraint checks, cheap `V0`/`V1` re-verification, and per-run ratings.
- **Observation / Rejection vs. Confirmed Authoritative Direction (`D15`, §5.4):** Separated rejection/observation notes (never auto-promoted) from nominated draft notes and explicitly confirmed **Section 1: Authoritative Human Direction & Overrides** (importing pooled prior-run comments strictly as unconfirmed observations).

### Prior Lock — Amendments in v2.1 (Ratified `D11`, Independently Verified 2026-12-25)
- **Open Discovery Track ("Freeze statistics, never freeze discovery", D11):** Kept the 9-sample frozen schema strictly for statistical estimation while surfacing `V0`/`V1`-verified candidates with non-empty `schema_gaps` in an intact Open Discovery Track (§5), eliminating the 87.5% schema-freeze blind spot.
- **Agreement Core Joint-Feasibility Check (D11):** Added a mandatory Condorcet / joint-feasibility check on the Consensus Core (§6.1) verifying whether $\ge 1$ intact verified candidate simultaneously satisfies all Consensus Core axis values (citing an exemplar `candidate_id` or emitting an explicit Joint-Infeasibility Warning).
- **De-Confounded Benchmarks & Arm H (§8):** Frontier-chaired Arm B (`Council`), set Body non-inferiority against `Frontier Base` (A2), added **Arm H** (`1 × 24` Frontier at `T = 1.0` + equal-dollar slice `Arm H_eq`), capped every arm at $\le 5$ presented candidates under identical `V0`/`V1` verification, mandated an always-independent secondary A/B judge family, moved noisy Stage A `D0`/`D5` kill rules to Stage B / 80% upper confidence bounds, and adopted a fixed-sequence Stage B gate (`Arm B` first, then `C2`).
- **Hardware, Economics, & Statistical Precision:** Corrected 24 GB VRAM ceiling (`~7B–32B` dense / sparse MoE $\le 20\text{ GB}$ active; `70B` dense requires 48+ GB), replaced asserted cost multiples with measured ratios and `100% GPU` residency checks, stated [22] plainly, added the `72.4% -> 47.3%` shared-blind-spot sensitivity caveat, clarified `> 30%` Reporting Asymmetry as the operative selective-reporting guard, labeled the §6.6 Unresolved-Lever vs. Spec-Tightening boundary low-confidence at $N=12\text{–}24$, and relaxed duplicate-seed aborts to `>= 3` identical distinct-seed draws at `T >= 0.95` (warning-only on `low`/`mid`).

### Prior Revision — v2.0 (Ratified `D0–D10`, 2026-12-25)
- Reframed the core thesis (`D0`) around **high-capability open-weight local LLMs** on commodity 24 GB workstation GPUs at near-zero marginal token cost (`2/4/8/10` Discovery ladder `D8`, fixed frontier judge `D9`, dual Agreement & Divergence Map `D10`, and retired v1.1 $S_c$ in favor of separate Default / Prevalence / Consensus Count / Merit metrics `D7`).

---

## Abstract

Historically, repeated multi-sample LLM exploration ($N = 18\text{–}72+$ generations across temperatures) was an academic benchmark technique—too expensive on metered frontier APIs for everyday engineering design. The rapid maturation of **high-capability open-weight local LLMs** running on single consumer workstation GPUs changes that equation fundamentally. Once local models cross the threshold of coherent conceptual reasoning, marginal generation cost collapses toward zero (wall-clock time and electricity rather than per-token API fees), unlocking an entirely new regime of **affordable, temperature-stratified creative exploration**.

**Fuzzy** exploits this economic and architectural inflection point through an **asymmetric, source-blind ideation design**:
1. **Abundant Localized Creative Thinking + Deterministic Council Anchor:** Query $M=3$ distinct open-weight local model families repeatedly across a four-tier temperature ladder (`T = 0.20 / 0.70 / 0.95 / 1.10`, active Discovery allocation `2/4/8/10`) alongside a deterministic **Local Council (`T = 0.0`)** at near-zero marginal API cost (with an optional, strictly opt-in **Frontier Council (`T = 0.0`)** for research calibration).
2. **Two-Step Source-Blind Spark Clustering & `1A / 1B` Extraction (`D12–D13`):** Strip all model, temperature, and Council labels before extraction. Decompose responses into atomic proposals, extract **Layer `1A` (`Design FOR`)** universal governing parameters and architecture-conditional failure modes, freeze **Layer `1B` (`Design TO`)** Fuzzy Sparks via deterministic local-embedding + Gower distance + Python Hard-Attribute Veto complete-linkage (zero Frankenstein averaging, zero comparator contamination), and blindly map Council proposals onto the frozen Sparks (creating `N_F = 0` Council-Only Sparks where unmapped). Present every Spark with an extractive, preamble-free 6–10 sentence #1 representative lead and a separate member-cited Variation Note.
3. **Deterministic Verification & Agreement/Divergence Mapping:** Filter higher local-tail defect rates through explicitly labeled verifier tiers (`V0` executable tests/CAD kernels, `V1` closed-form engineering screens, `V2` calibrated frontier critic), verify Condorcet joint feasibility on the Consensus Core (`D11`), and re-attach provenance only after blind clustering—revealing the **7-State Residual Matrix** separating Council coverage from verified Residual Tail Sparks.
4. **Ideation-Only Concept Brief with Confirmed Human Overrides (`D15`):** Stop cleanly at ideation. Separate observations/rejections from explicitly confirmed human direction, preserving confirmed direction as **Section 1: Authoritative Human Direction & Overrides** above the verbatim triggering Spark, `1A` governing parameters, `1B` critical attributes/sizing, and High-Rated Unselected Runner-Ups ($\ge 4$)—leaving downstream build, CAD, or software-engineering instruction sheets to the receiving workflow.

This paper formalizes the statistical detection power, temperature-stratification mechanics, blind unified `1A`/`1B` Spark clustering, verification profiles, controlled Phase-1 benchmarks (including double-blind testing of the $N \in \{1, 2\}$ Rare-Spark premise), and revisitable design decisions (`D0–D15`).

---

## 1. Core Hypothesis: The Local-LLM Exploration Inflection Point

### 1.1 Why Local Open-Weight Models Unlock a New Regime of Affordable Creativity

Standard LLM usage treats inference as scarce and metered: a user sends one prompt to a frontier model at low or default temperature ($T \le 0.7$) and accepts a single mode-seeking response. Two structural barriers made broader exploration impractical until recently:

1. **Metered API economics:** Generating 54–72 diverse architectural proposals from frontier APIs multiplies direct token fees (with the net savings ratio depending on live token pricing and frontier-extraction overhead, measured directly in §8), confining typical workflows to single-shot queries (`1×1`) or minimal `3×1` councils that hide alternatives and mask missing specifications.
2. **Post-training mode collapse and local-to-global mismatch:** Autoregressive decoding from $P_\theta(y_t \mid x, y_{<t})$ at low temperature concentrates mass on locally probable tokens rather than globally optimal designs. Preference optimization (RLHF/DPO) further compresses output distributions toward typical, consensus-sounding phrasing—a narrowing traced by Zhang et al. to typicality bias in human preference data [15]. Even at $T=1.0$, post-trained models under-sample valid unconventional ideas.

**The v2.0–v2.2 Inflection Point (Testable Capability Hypothesis).** Modern open-weight local LLMs—typically **~7B–32B dense models** (or sparse MoE models with $\le 20\text{ GB}$ active footprint) running across 6 parallel slots on a single 24 GB workstation GPU, and 70B-class dense models on 48+ GB workstation GPUs—reduce marginal sample cost to local electricity and unattended wall-clock time. Prior repeated-sampling work on SWE-bench Lite already showed that five samples from a cheaper open model (DeepSeek) solved more issues at lower dollar cost than a single GPT-4o or Claude 3.5 Sonnet sample when paired with a software test oracle [7]. Whether modern local models are now strong enough across mechanical, software, and procedural design tasks to support competitive conceptual exploration is an **explicit Stage A empirical hypothesis**, tested directly via `A1` vs. `A2` head-to-head parity and local vs. frontier `V0`/`V1` pass rates (§8).

This shifts the design question completely. Instead of asking a single frontier model to be simultaneously exhaustive, creative, and bug-free in one pass, **Fuzzy treats multiple local model families varied across temperature $T$ as an affordable creative ideation engine**:
- **Temperature stratification (`T = 0.20 → 1.10`)** pushes local models off their narrow post-trained mode into unusual structural topologies, alternative load paths, unstated governing constraints (`1A Design FOR`), and non-obvious edge cases.
- **Cross-family local diversity ($M = 3$)** samples distinct pretraining corpora, architectures, and alignment lineages on the same workstation GPU via single-load batching.
- **Asymmetric Frontier Judgment + Deterministic Verification + Blind Spark Clustering** compensates directly for the primary weaknesses of high-temperature local sampling—higher defect rates, verbosity, and reading fatigue across 72 raw drafts. Abundant local ideation supplies *coverage*; local CPU verifiers (`V0`/`V1`) and a single fixed source-blind frontier orchestrator (`D9`, `D12`, `D13`) supply *rigorous filtering, `1A`/`1B` structure, and un-averaged Spark clustering* at a bounded, measured API footprint.

**Testable Core Hypothesis:** On open-ended design and ideation tasks with non-trivial constraints, high-multiplicity temperature-stratified exploration across $M=3$ open-weight local model families—blindly clustered alongside a deterministic `T=0` Council anchor, filtered by deterministic verifiers, and curated without averaging by a fixed frontier judge—delivers higher **Verified Discovery Rate**, higher **Council-Residual Spark discovery** (especially among rare $N \in \{1, 2\}$ Sparks), higher **`1A Design FOR` missing-constraint recall**, and comparable or superior **blind design-review utility** relative to local baselines (`Local Base T=0`, `Local Council 3×1`) and metered frontier single-call baselines (`Frontier Base`, `Frontier 1-shot Creative`), at a fraction of the API cost of multi-sample frontier exploration (§8).

### 1.2 Separating Seven Conflated Properties

A foundational safeguard—especially critical when sampling local models at high temperature—is that **generation frequency is evidence of model prior preference, not engineering correctness.** Fuzzy tracks seven properties separately:

| Property | Operational Meaning | How Fuzzy Measures It |
| :--- | :--- | :--- |
| **Probability** | Likelihood a local model generates a solution under a fixed sampler | Raw within-tier count $k_{m,t,c} / n_{m,t}$ with 95% Wilson interval (deduplicated per parent draw, §5.2) |
| **Consensus** | Agreement across distinct local model families | Consensus Count $C_c$: number of models with $\ge 2$ unique parent-draw sightings in `mid+high` (§4.4) |
| **Correctness** | Satisfaction of hard physical, logical, or test constraints | Verifier tier `V0`/`V1` pass; `V2` frontier critic opinion labeled as opinion (§5) |
| **Robustness** | Stability under perturbation or edge conditions | Failure-mode stress tests, `1A` governing-parameter coverage, and sensitivity checks |
| **Novelty** | Structural departure from the dominant design family and `T=0` Council anchor | Hard-attribute partition distance from Body + zero-Council membership (`Council-Residual`, §5.1) |
| **Rarity** | Low prevalence in the sampled local distribution | Unique supporting draw count $N \in \{1, 2\}$ or estimated prevalence $\le 10\%$ (§4.4); never used as an automatic merit signal |
| **Utility** | Value to the human decision-maker, including surfaced `1A` omissions and riff-triggering `1B` Sparks | Double-blind A/B evaluation, Verified Discovery Rate, and blind Rating vs. $N$ diagnostic (§8.2) |

A high-leverage idea may appear in only 1 or 2 of 72 local draws because it combines uncommon primitives (e.g., an independent structural load path, a crash-safe out-of-band snapshot, or a novel UX interaction that triggers a human riff). Conversely, a shared training misconception can appear in 90% of local draws across all three families and inside the `T=0` Council. Frequency never overrides deterministic verification, and rarity never disqualifies a verified candidate.

Where no deterministic verifier exists, curation relies on the frontier LLM critic (`V2`) and human judgment. Because LLM errors can still correlate across model scales and families [14], every candidate and Spark explicitly carries its highest passed verifier-tier label (`V0`, `V1`, or `V2`).

---

## 2. Positioning Against Prior Art

Prior research proved that repeated sampling expands solution coverage—even allowing smaller open models to rival stronger single-shot models when paired with verification [7]. Yet existing systems either target metered frontier ensembles, discard minority discoveries by majority voting/blending, anchor visibly to an unblinded Chairman synthesis, or assume a code-only test oracle. Fuzzy synthesizes these mechanisms specifically for **affordable local-GPU creative exploration paired with blind unified Spark clustering and asymmetric frontier judgment**:

| System | Compute / Sampling Regime | Primary Mechanism | Final Output | Gap Fuzzy Targets |
| :--- | :--- | :--- | :--- | :--- |
| **Single LLM (Local or Frontier)** | $1 \times 1$ | Autoregressive mode decoding | One answer | Hides alternatives, ambiguity, and missing `1A` specs |
| **Self-Consistency** [1] | $1 \times N$ | Majority vote over reasoning paths | Majority answer | Needs discrete answers; discards creative minorities |
| **Universal Self-Consistency** [16] | $1 \times N$ | LLM selects most consistent free-form response | One selected response | Selects the mode; minority designs dropped by construction |
| **Mixture-of-Agents (MoA)** [2] | Multi-layer agents | Aggregator rewrites proposals into one answer | Single synthesized answer | Hypothesized to blend incompatible architectures; tested via Frankenstein defect rate (§8) |
| **Self-MoA** [3] | $1 \times N$ (strong model) | Repeated sampling + single-model synthesis | Single blended answer | Still one blended output; beats mixed MoA by +6.6% on AlpacaEval 2.0, motivating a local single-model repeated-sampling control (§8.1) |
| **LLM Council** [4] | $M \times 1$ | Anonymous peer ranking + Chairman synthesis | Ranked opinions + one synthesis | $N=1$ per model misses intra-model creative tail; Chairman merges prose; no residual tail mapping |
| **Verbalized Sampling** [15] | $1 \times 1$ ($k$ responses in one call) | Model verbalizes a distribution with probabilities | Diverse list | No verification, no multi-family sampling; sharpest low-cost rival—tested on both local and frontier models (Arms C1/C2) |
| **Prompt-Diversified Sampling** [10] | $1 \times N$, perturbed prompts | Prompt perturbation before Best-of-N | Single selected answer | Diversity via prompts rather than model families + temperature; single output |
| **Semantic Entropy** [5] | $1 \times N$ | Bidirectional-entailment clustering of meanings | Scalar uncertainty | Detects uncertainty; does not preserve, structure, or compare designs |
| **Semantic Entropy Probes** [6] | $1 \times 1$ | Linear probe on hidden states | Cheap scalar estimate | Single-pass estimator; no candidate exploration |
| **Large Language Monkeys** [7] | $1 \times N$ (to 250) | Repeated sampling for coverage | Pool containing a solution | Proved repeated sampling lifts coverage sharply (15.9% → 56% on SWE-bench Lite); selection unsolved without a verifier |
| **CodeT / AlphaCode** [8, 9] | $1 \times N$ | Test-driven filtering + behavioral clustering | Top-ranked program | Code-only; assumes an automated test oracle |
| **Fuzzy (v2.2.2)** | **Local $M \times T \times N$ + Local `T=0` Council (+ Opt-In Frontier Council) + Cheap/Local Extractor (`D9a`) & Flagship Judge (`D9b`)** | Two-step source-blind Fuzzy-freeze + Council mapping, atomic `1A-U`/`1A-C` + `1B` extraction, local-embedding + Gower + open-value Python veto complete-linkage, extractive Spark leads, tiered verification | **`1A Design FOR` Parameter Map + `1B` Blind $N_F$-Ranked Sparks (Body & Residual Tail) + Agreement/Divergence Map + Confirmed Human-Override Concept Brief** | Turns near-zero-cost local GPU compute into verified, un-averaged, Council-benchmarked conceptual ideation |

Four empirical findings directly shape Fuzzy's local-exploration design and benchmarks:
1. Deliberate prompt perturbation expands solution coverage beyond stationary fixed-prompt sampling [10], tested directly via the `perspectives` ablation (§8.1).
2. Empirical evaluation of 4,000 LLM-generated engineering design solutions [22] found that human-crowdsourced solutions scored as more diverse than LLM solutions across every design topic—an empirical diversity ceiling Fuzzy measures directly against rather than assuming away.
3. Distinct language models still exhibit substantial open-ended homogeneity ("Artificial Hivemind") [11], reinforcing the need for both distinct local model lineages and elevated-temperature tail exploration.
4. Model errors are strongly correlated—when two models both miss a leaderboard question, they select the *same* wrong answer roughly 60% of the time [14]—motivating correlated-model power modeling (§3.4) and strict verifier-tier labeling (§5).

---

## 3. Sample Size ($N$), Detection Power, and Local-GPU Exploration Budgets

*(Equations and simulation tables in §3.1–§3.5 are preserved verbatim from verified Paper v2.1.)*

### 3.1 Single-Model Detection at the Native Rate ($T = 1.0$)

Suppose a materially distinct, viable design family occurs with native probability $p$ in independent draws from one local model at $T = 1.0$. The probabilities of observing it **at least once** and **at least twice** (distinguishing an isolated sighting from a reproducible concept) are:

$$P(X \ge 1) = 1 - (1 - p)^N, \qquad P(X \ge 2) = 1 - (1 - p)^N - N p (1 - p)^{N-1}$$

| $N$ | $P(X \ge 1)$ at 5% | at 10% | at 15% | at 20% | $P(X \ge 2)$ at 10% | at 20% |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 5.0% | 10.0% | 15.0% | 20.0% | 0.0% | 0.0% |
| 3 | 14.3% | 27.1% | 38.6% | 48.8% | 2.8% | 10.4% |
| **6** | 26.5% | 46.9% | 62.3% | 73.8% | 11.4% | 34.5% |
| **12** | 46.0% | 71.8% | 85.8% | 93.1% | 34.1% | 72.5% |
| **18** | 60.3% | 85.0% | 94.6% | 98.2% | 55.0% | 90.1% |
| **24** | 70.8% | 92.0% | 98.0% | 99.5% | 70.8% | 96.7% |
| 30 | 78.5% | 95.8% | 99.2% | 99.9% | 81.6% | 98.9% |
| 48 | 91.5% | 99.4% | >99.9% | >99.9% | 96.0% | >99.9% |

Guaranteeing 95% probability of at least one sighting requires $N \ge \lceil \ln(0.05) / \ln(1 - p) \rceil$: $N = 14, 19, 29,$ and $59$ for $p = 20\%, 15\%, 10\%,$ and $5\%$.

**Table 3.1 assumes every draw occurs at the native rate ($T=1.0$).** Temperature stratification alters branch probabilities; §3.2–3.4 compute exact ladder-adjusted power.

### 3.2 Four-Tier Nested Allocations: Active Discovery Baseline (Ratified D8) vs. Lower-Temperature Fallback

All allocations fit 6-lane parallel local-GPU execution ($N \in \{6, 12, 18, 24\}$ per model) and are **strictly nested** so smaller slices can be evaluated offline from a single $N=24$ pool (within each tier, draw order is randomized with a unique seed per draw, §5):

| Slice ($N$ / model) | **Discovery (`1/1/2/2`, Active — Ratified D8)** `low / mid / high / tail` | `mid+high` draws/model | **Balanced (`1/2/2/1`, Lower-Temp Fallback)** `low / mid / high / tail` | `mid+high` draws/model |
| ---: | :---: | ---: | :---: | ---: |
| 6 | `1 / 1 / 2 / 2` | 3 | `1 / 2 / 2 / 1` | 4 |
| 12 | `1 / 2 / 4 / 5` | 6 | `2 / 4 / 4 / 2` | 8 |
| 18 | `2 / 3 / 6 / 7` | 9 | `3 / 6 / 6 / 3` | 12 |
| **24** | **`2 / 4 / 8 / 10`** | **12** | **`4 / 8 / 8 / 4`** | **16** |

Each tier serves a distinct operational role in localized creative exploration:
- **`low` ($T=0.20$):** marks each local model's near-deterministic default (supplementing the `T=0.0` Local Council anchor).
- **`mid` ($T=0.70$):** supplies conventional alternatives and stabilizes consensus/divergence estimates.
- **`high` ($T=0.95$) and `tail` ($T=1.10$):** carry the primary creative discovery budget.

**Engineering Tradeoff and Lower-Temperature Fallback Policy:**
- **Discovery `2/4/8/10` (Active — Ratified D8):** directs 18 of 24 draws per local model into `high` + `tail`, lifting single-model 10% discovery from `15.3` to `20.8` native-equivalent draws (`63.1%` vs. `46.0%` at $N=24$).
- **Balanced `4/8/8/4` (Lower-Temperature Fallback):** retained as the explicit nested fallback (`1/2/2/1` unit at $N=6$) if empirical Stage A distributions or local defect rates push back toward lower temperatures ($Y_{1.1} < Y_{1.0}$ or `tail` defect rate $>40\%$), or on domains where higher `mid+high` density (16 vs. 12 draws/model) is required.

### 3.3 Exact Ladder-Adjusted Single-Model Detection

Under the illustrative binary-branch model of §4.1, one draw at temperature $T$ is worth $p_T / p$ native ($T=1.0$) draws:

| Native $p$ | $T=0.20$ | $T=0.70$ | $T=0.95$ | $T=1.10$ |
| ---: | ---: | ---: | ---: | ---: |
| 5% | 0.00 | 0.29 | 0.86 | 1.29 |
| 10% | 0.00 | 0.42 | 0.90 | 1.19 |
| 20% | 0.00 | 0.61 | 0.94 | 1.10 |

With per-draw probabilities $q_i = p_{m,t}$ (non-identically distributed across models and tiers), discovery is an exact **Poisson-binomial** event:

$$P(X \ge 1) = 1 - \prod_i (1 - q_i), \qquad P(X \ge 2) = 1 - \prod_i (1 - q_i) - \sum_i q_i \prod_{j \ne i} (1 - q_j)$$

Single-model $P(X \ge 2)$ across both four-tier allocations versus uniform $T=1.0$ (exact Poisson-binomial, native $p = 10\% / 15\% / 20\%$):

| $N$ | **Discovery `1/1/2/2` (Active D8)** Eff. draws (10%) · $P(X \ge 2)$ | **Balanced `1/2/2/1` (Fallback)** Eff. draws (10%) · $P(X \ge 2)$ | **Uniform $T=1.0$** Eff. draws (10%) · $P(X \ge 2)$ |
| ---: | :---: | :---: | :---: |
| 6 | `4.6` · 6.9 / 14.5 / 23.8% | `3.8` · 4.9 / 11.2 / 19.9% | `6.0` · 11.4 / 22.4 / 34.5% |
| 12 | `10.4` · 28.0 / 47.9 / 65.2% | `7.7` · 17.4 / 34.5 / 52.2% | `12.0` · 34.1 / 55.7 / 72.5% |
| 18 | `15.0` · 45.2 / 68.5 / 83.9% | `11.5` · 32.1 / 55.7 / 74.7% | `18.0` · 55.0 / 77.6 / 90.1% |
| **24** | **`20.8` · 63.1 / 84.3 / 94.2%** | **`15.3` · 46.0 / 71.6 / 87.5%** | **`24.0` · 70.8 / 89.4 / 96.7%** |

*Reference:* v1.1's three-tier `4/10/10` (`0.20/0.70/0.95`) yielded `13.2` effective native draws and `38.3%` single-model $P(X \ge 2)$ at $p=10\%$. Relative to uniform $T=1.0$, Discovery `2/4/8/10` sacrifices only ~13% of native-equivalent draws in exchange for a default anchor and conventional alternatives, and achieves nearly the same single-model discovery at $N=18$ (`45.2%`) that Balanced `4/8/8/4` achieves at $N=24$ (`46.0%`). Whether the ladder outperforms uniform $T=1.0$ on verified local-model outcomes is tested directly in Stage A (§8.1).

### 3.4 Multi-Model Detection and the Independence Problem

Three open-weight local model families are **not** three independent draws from reality: they share overlapping web corpora, synthetic distillation datasets, and prompt omissions [11, 14].

Two statistical facts frame correlated multi-model power:
1. **Homogeneous fixed-$p$ bound:** If all three models share the exact same fixed within-model draw probability $p$ with independent within-model draws, even arbitrary between-model dependence satisfies $P(X \ge 2) \ge 1 - \frac{3}{2}(1-p)^N$ (e.g., $\ge 88.0\%$ at $N=24, p=10\%$ for uniform $T=1.0$).
2. **Heterogeneous model-affinity model ($\rho = 0.3$):** Different local model lineages hold markedly different affinities for specialized engineering concepts. Modeling each model's native probability as $p_m \sim \text{Beta}(\alpha, \beta)$ with mean $p$ and intraclass correlation $\rho = \frac{1}{\alpha + \beta + 1} = 0.3$ (then applying per-tier temperature scaling) allows some local families to hold near-zero probability while others hold higher probability, capturing realistic model-to-model heterogeneity.

Pooled $P(X \ge 2)$ across $M=3$ local model families for native $p = 10\% / 15\% / 20\%$ (exact Poisson-binomial for independent & 1-model bounds; 200,000 Rao-Blackwellized Beta-binomial trials for $\rho=0.3$):

| Allocation & $N$ (Total $3N$) | All 3 Share $p$ (Independent) | Heterogeneous Models ($\rho = 0.3$)* | Only 1 Model Knows Idea |
| :--- | :---: | :---: | :---: |
| **Discovery `1/1/2/2` (Active — Ratified D8)** | | | |
| 6 (18) | 40.9 / 64.1 / 80.5% | 38.4 / 55.3 / 68.9% | 6.9 / 14.5 / 23.8% |
| **12 (36)** | **83.4 / 96.0 / 99.2%** | **58.4 / 75.6 / 86.3%** | **28.0 / 47.9 / 65.2%** |
| 18 (54) | 94.8 / 99.4 / >99.9% | 66.3 / 82.3 / 91.2% | 45.2 / 68.5 / 83.9% |
| 24 (72) | 98.9 / >99.9 / >99.9% | 72.4 / 87.0 / 94.2% | 63.1 / 84.3 / 94.2% |
| **Balanced `1/2/2/1` (Lower-Temp Fallback)** | | | |
| 6 (18) | 32.1 / 55.7 / 74.7% | 35.8 / 52.3 / 66.1%† | 4.9 / 11.2 / 19.9% |
| **12 (36)** | **68.2 / 89.4 / 97.3%** | **52.0 / 69.6 / 81.7%** | **17.4 / 34.5 / 52.2%** |
| 18 (54) | 87.0 / 97.9 / 99.8% | 60.7 / 77.7 / 88.0% | 32.1 / 55.7 / 74.7% |
| 24 (72) | 95.1 / 99.6 / >99.9% | 66.3 / 82.4 / 91.3% | 46.0 / 71.6 / 87.5% |
| **Uniform $T=1.0$ (Reference)** | | | |
| 12 (36) | 88.7 / 97.9 / 99.7% | 61.3 / 78.2 / 88.3% | 34.1 / 55.7 / 72.5% |
| 24 (72) | 99.5 / >99.9 / >99.9% | 74.6 / 88.5 / 95.1% | 70.8 / 89.4 / 96.7% |

*\*Each model's native $p_m \sim \text{Beta}(\alpha, \beta)$ with mean $p$ and $\alpha + \beta = (1-\rho)/\rho = 7/3$ ($\rho=0.3$), then tier-transformed. 200,000 Rao-Blackwellized simulations (seed `20261225`). Note: this Beta model captures **heterogeneous model affinities** across families, not shared cross-family blind spots. In an illustrative extreme where all three families share the same latent concept difficulty, the `72.4%` Discovery $N=24$ figure drops to **~47.3%**—a sensitivity scenario reinforcing that sampling diversity never replaces missing domain knowledge.*  
*†At very small effective sample size ($N=6$, Balanced `eff10=3.8`), heterogeneity concentrates sightings in higher-affinity models, which lifts $P(X \ge 2)$ slightly (`35.8%` vs. `32.1%`) when the pooled expected count is near 1.*

**Knee of the curve:**
- **Shared concepts:** the knee lies at **$N = 12$ per model ($36$ total)** under Discovery `1/1/2/2` (+42.5 pp from 18→36, +11.4 pp from 36→54, +4.1 pp from 54→72 at 10%).
- **Concepts unique to a single local family:** the effective sample size is $N$, not $3N$, shifting the knee to **$N = 18$–$24$ per model**. Because local draws carry near-zero marginal dollar cost, running $N = 24$ ($72$ total) is economically practical whenever single-family rare insights matter.

### 3.5 Discovery Power vs. Estimation Accuracy, Error Duplication, and Junk Singletons

1. **Wide intervals at small $N$.** Observing a Spark in 3 of 24 draws yields $\hat{p} = 12.5\%$ with a 95% Wilson confidence interval of **[4.3%, 31.0%]** [13]. Fuzzy reports raw counts, tier provenance (post-Reveal), and Wilson intervals—never bare percentages.
2. **Error duplication scales with $N$.** Suppose 10% of local draws contain one of 20 distinct recurring errors (each at probability $0.005$). The expected number of distinct errors sighted at least twice rises from **0.28 at 36 total draws** to **1.02 at 72 draws**. At $N_{\text{total}} = 72$, frequency-based flags require **$\ge 3$ sightings**, and verification gates promotion regardless of count.
3. **Local junk singletons.** Most local defects appear once. At a 10% defect rate, expect $\sim 0.1 \times N_{\text{total}}$ junk singletons (~7 at 72 draws; proportionally higher if a local model degrades at $T=1.10$). Because junk singletons compete directly with genuine `N=1` creative Sparks, promotion of any singleton to a **Verified Surviving Tail Spark** requires `V0` or `V1` verification (§4.4), while `V2`-only singletons remain clearly labeled as unverified creative sparks.

### 3.6 The Economics of Asymmetric Local-GPU Exploration (v2.2.2 Asymmetric-Tier Budget Accounting)

The statistical case for $N=24$ per model ($72$ total draws) rests on **asymmetric tier economics**—exploiting zero-API-cost local generation alongside an inexpensive structured-extraction tier (`D9a`, or 100% air-gapped local mode)—rather than running an expensive flagship generator as a per-draft JSON parser:
- **Local generation & similarity phase (\$0.00 marginal API spend):** Generating 72 local concept drafts plus the 7-call Local `T=0` Council (`3` drafts + `3` peer rankings + `1` Chairman synthesis; ~25k–100k output tokens total depending on prompt length and reasoning-model verbosity) across 3 single-loaded models on a 24 GB workstation GPU with 6 parallel slots runs unattended on local hardware (exact wall-clock time is logged per run; e.g., ~15–25 minutes on a fast 3-family 100%-VRAM roster). Offline similarity (deterministic local TF-IDF in `v0.3.0-beta`, or optional local/OpenRouter embeddings) computes mechanism distances *after* `1A`/`1B` extraction. On local servers such as Ollama, runs verify **`100% GPU` residency** (`ollama ps` `size_vram == size`) rather than assuming zero silent CPU offload.
- **v2.2.2 Extraction & judgment API footprint (`D9a`/`D9b` + `D12–D13`):** Peer review (`R1`, `R2`) showed that using an expensive flagship model (`~$8/$40` per 1M input/output tokens) for 76 verbose `1A`/`1B` extractions plus 13 abstractive summaries can cost `~$4.44/run`, exceeding a 24-draw flagship frontier baseline (`~$2.22/run`), whereas using a fast structured-extraction tier cuts the exact same workload to **pennies** (e.g., `~$0.05–$0.25/run` on Mini/Flash-Lite class APIs, or **`$0.00/run`** in air-gapped local mode). Fuzzy enforces four structural cost controls:
  1. **Explicit `D9a` vs. `D9b` Role Separation (Amended `D9`):** Use a fast, inexpensive structured-extraction model (**`D9a`**, or local-only mode) for atomic `1A`/`1B` JSON extraction, and reserve the flagship frontier model (**`D9b`**) for `V2` judging, sparse borderline tie-breaking, and chairing comparator Arms `B` and `D` (so comparators are never weakened by a cheap chair). Cheap-vs-flagship `D9a` extraction fidelity (lost minority ideas, missed negations, and mis-extracted hard constraints) is audited on held-out dev tasks **before** Stage A begins.
  2. **Exact-Text Pre-Dedup Only & Prompt Caching:** Collapse **only whitespace-normalized exact-text duplicate drafts** before API extraction (carrying all collapsed `parent_ids` forward so zero $N_F$ votes or sizing values are lost)—never embedding pre-dedup before the Hard-Attribute Veto, since embeddings miss negations and subtle structural differences while exact extraction on `D9a` costs pennies. Enable prompt caching on the repeated system/schema instruction block (typically ~1.5k input tokens per call).
  3. **Zero Abstractive Summary Calls:** Switching Spark lead cards to **extractive representative excerpts** (§5.2) eliminates the 13 extra frontier summary calls completely while improving anti-averaging integrity.
  4. **Opt-In Frontier Council (`D12`):** Disabled by default (`frontier_council.enabled: false`) so local-LLM users incur zero extra frontier generation fees; when enabled for research calibration, its 7 calls (`3` drafts + `3` peer rankings + `1` synthesis at $T=0$) are metered separately in the run cost ledger.
- **Honest Economic Rivals (`Arm H_24` & `Arm H_eq`, §8.1):** Because cheap extraction shrinks `Arm H_eq` to `0–3` draws (and when a budget buys `<1` flagship draw—as in `$0` air-gapped local mode—`Arm H_eq` is explicitly reported as *economically infeasible under that budget*), beating `Arm H_eq` alone is too weak a test of `D0`. Stage A logs exact live API dollars across every Fuzzy stage, sizes `Arm H_eq` by total measured frontier dollars, **and human-rates `Arm H_24` (the ~$2 flagship 24-sample rival)** directly inside `D0`'s revisit trigger. If Fuzzy cannot match or beat a ~$2 frontier run on decision value, then privacy, data sovereignty, and offline/air-gapped ownership—not raw quality-per-dollar—become the honest documented case.
- **Two-stage expansion:** When two-stage drafting is enabled, full multi-thousand-token implementations are expanded by the **originating local model** only for surviving medoids and `V0`/`V1`-viable singletons (§5), avoiding wasted tokens on rejected or duplicate drafts.

---

## 4. Temperature Stratification, `min_p`, and Localized Creative Thinking

### 4.1 Softmax Branch Distortion (Illustrative)

Modeling a single binary token decision with native ($T=1.0$) probability $p_{1.0} = 0.10$ and logit gap $\Delta = \ln 9 \approx 2.197$:

$$p_T = \frac{1}{1 + \exp(\Delta / T)}$$

| $T$ | Share of a 10% Native Branch | Role in Localized Exploration |
| ---: | ---: | :--- |
| 0.00 | ~0.0% (greedy argmax) | **Local & opt-in Frontier Council deterministic anchor (`D12`)** *(optionally doubles as Default marker $D_m$ to avoid duplicating `T=0.20` draws)* |
| 0.20 | 0.002% | Anchors the local model's near-deterministic default (`low` tier) |
| 0.70 | 4.2% | Explores coherent conventional alternatives (`mid` tier) |
| 0.95 | 9.0% | Near-native local spread with mild sharpening (`high` tier) |
| 1.00 | 10.0% | Unbiased native distribution |
| **1.10** | **11.9%** | **Creative `tail` tier (localized divergent thinking)** |
| 1.20 | 13.8% | Aggressive exploration; monitor local coherence closely |

**Direction, not magnitude.** Design topologies diverge across multiple sequential tokens, so real temperature effects compound across a response. Per-token temperature is also not identical to whole-sequence tempering, and identical $T$ values calibrate differently across distinct local model families and quantizations—making complete sampler provenance (model tag, quantization, sampler order, seed) mandatory in every run log.

### 4.2 `min_p` Truncation and Sampler-Order Sensitivity

`min_p` discards any token whose probability falls below $\text{min\_p} \times p_{\max}$. On an untempered two-way branch:
- `min_p = 0.05` prunes any minority below $0.05 / 1.05 \approx 4.76\%$.
- `min_p = 0.15` prunes any minority below $0.15 / 1.15 \approx 13.0\%$.

Two operational rules follow:
- **`tail` ($T=1.10$):** omit `min_p` (or keep it very loose, $\le 0.02$) so creative local branches are never clipped before sampling.
- **`high` ($T=0.95$):** retain `min_p = 0.05` strictly as a configurable ablation parameter.

**Sampler order matters.** The thresholds above assume `min_p` runs *before* temperature scaling. Local inference servers differ in sampler chain order. When applied *after* temperature $T$, the tested ratio is $(p_{\text{minor}} / p_{\max})^{1/T} \ge \text{min\_p}$, shifting the effective untempered cutoff to $p_{\text{minor}} / p_{\max} \ge \text{min\_p}^T$ (harsher when $T < 1$, looser when $T > 1$). Verify the local serving stack's sampler order before any ablation. Notably, a critical reanalysis of min-p found no consistent quality or diversity edge over standard samplers [17].

### 4.3 Design Rationale for the Local Creative `tail` Tier ($T = 1.10$)

Setting $T = 1.10$ flattens token distributions slightly beyond native $T=1.0$, partially counteracting post-training typicality collapse (§1.1) [15] while keeping exploration moderately bounded pending empirical calibration across $T \in \{0.95, 1.0, 1.1, 1.2\}$. Under the binary branch model, one `tail` draw yields ~1.19 native-equivalent draws at $p=10\%$, against ~0.90 at $T=0.95$ (§3.3).

Because varying temperature across $T \in [0, 1]$ has not shown significant effects on problem-solving accuracy [18], the `tail` tier is justified strictly as a **localized discovery mechanism**, paired with downstream verification—never as an accuracy booster.

**Status:** Owner decision (D6 + D8), explicitly gated by the Stage A temperature ablation ($T \in \{0.95, 1.0, 1.1, 1.2\}$) measuring productive yield $Y_t$ and `V0`/`V1` defect rate per local model family.

### 4.4 Separate Scoring Metrics (Ratified, D7 — Extended for Fuzzy-Only Parent-Draw Deduplication)

Frequency, prevalence, cross-model agreement, novelty, and engineering merit are reported separately and never collapsed into one blended score. Under §5.1–§5.2, cluster counts $k_{m,t,c}$ and **$N_F(S_j)$** strictly count **unique Fuzzy parent draws only** (never including Local Council drafts, Frontier Council drafts, or Chairman syntheses, which are carried as separate provenance flags; atomic splitting never double-counts):

1. **Default Marker ($D_m$).** Local model $m$'s modal `low`-tier Spark cluster (or directly its `T=0.0` Local Council draft when `low`-tier deduplication is enabled, since $T=0.20$ gives a 10% branch only 0.002% probability). Default anchors never enter prevalence or consensus counts.
2. **Prevalence ($\hat{\pi}_{m,c} = k_{m,c} / n_m$).** Computed over model $m$'s `mid` + `high` Fuzzy draws with a 95% Wilson interval (strictly excluding Council draws from Fuzzy's internal prevalence denominator); pooled prevalence is the equal-weight mean across models. Because `mid` ($T=0.70$) mildly suppresses minorities, $\hat{\pi}$ slightly understates native prevalence for rare clusters—a known bias used only for the internal rarity flag.
3. **Consensus Count ($C_c \in \{0, \dots, M\}$).** The number of distinct local model families with **$\ge 2$ unique Fuzzy parent-draw sightings** of Spark $c$ in `mid` + `high`. `tail` draws and Council items are excluded so high-variance local exploration and deterministic anchors never inflate consensus. On multi-proposal (`K_r > 1`) prompts, $C_c$ is always displayed alongside each family's mean proposals/draw $\bar{K}_m$ (§5.2).
4. **Discovery Value & Council-Residual Status (Internal Diagnostic).** Flags verified Sparks with ($C_c \le 1$ and pooled prevalence $\le 10\%$) or $N_F \in \{1, 2\}$ or appearing solely in `tail` or carrying **zero Local/Frontier Council matches** (`Council-Residual`, §5.1) that introduce a new load path, eliminate a subsystem, expose a hidden `1A-U` failure mode, or relax an unstated assumption:
   - Passing **`V0` or `V1`** → eligible as a **Verified Surviving Tail Spark**.
   - Passing **`V2` only** → displayed explicitly as **Unverified Tail Spark**, never mislabeled as deterministically verified.
5. **Engineering Merit.** Strictly independent of temperature and frequency. Hard constraints gate first (pass/fail); feasible candidates are scored on:
   - Verified requirement satisfaction (35%)
   - Robustness and failure resistance (25%)
   - Simplicity and maintainability (15%)
   - Functional quality / performance (15%)
   - Implementation practicality (10%)

   Because these weights are provisional, Fuzzy perturbs each weight by $\pm 10\text{ pp}$ (renormalizing the remaining weights). If the top-ranked candidate changes under any perturbation, the brief reports a **sensitivity tie**.

**Why v1.1's $S_c$ was retired:** v1.1 defined $S_c = \frac{1}{M}\sum_m (0.40 f_{m,L,c} + 0.45 f_{m,M,c} + 0.15 f_{m,H,c})$, which understated 10% minorities by **$3.34\times$** ($0.0322 / 0.9678 = 0.0333$ vs. native $0.1111$) and assigned the exact same score (`33.3%`) to a single-model quirk (`100/0/0`) and genuine cross-model agreement (`33/33/33`).

**Productive Yield per Tier:**

$$Y_t = \frac{\text{Verified, materially distinct Sparks sighted at tier } t}{\text{Generated tokens at tier } t / 1000}$$

Fuzzy reports both **Coverage Yield** (every verified Spark sighted at tier $t$) and **Unique Yield** (verified Sparks sighted *only* at tier $t$).

---

## 5. Asymmetric Anti-Averaging Architecture & Blind `1A / 1B` Spark Clustering

Fuzzy decouples **cheap local creative ideation** from **strict deterministic verification and source-blind frontier judgment**, while enforcing the **zero Frankenstein merging** invariant structurally: no model may freely blend incompatible architectures into a composite answer. Every recommended Spark points verbatim to immutable `candidate_id` records. Combining ideas from two distinct Sparks requires generating a *new* candidate with explicit `parent_ids` (or a human-authored Concept Brief override, §5.4) and running full verification from scratch.

```mermaid
flowchart TD
    A[User Prompt] --> B[Stage 1: Hard-Constraint Lint + optional 3x2 Local Scout]
    B --> C1[Stage 2a: LOCAL GPU — 3-Family Fuzzy Pool 2/4/8/10 + Local Council T=0.0]
    B -.->|Opt-in Only| C2[Stage 2b: Optional Frontier Council T=0.0]
    C1 --> D[Immutable SQLite + JSONL Store + Seed Diagnostics + Guarded Prior-Run Pool]
    C2 -.-> D
    D --> E[Stage 3: SOURCE-BLIND NORMALIZATION — Strip Headers/Markdown/Provenance + Exact-Text Dedup Only]
    E --> F[Stage 4: D9a STRUCTURED EXTRACTOR — Blind 1A-U/1A-C + 1B Atomic Proposal Extraction]
    F --> G1[Layer 1A: Universal 1A-U Constraints + Conditional 1A-C Risks Ranked by N_F]
    F --> G2[Layer 1B Step 1: Freeze Fuzzy-Only Sparks via Local Embed + Gower + Open-Value Finite Veto Complete-Linkage]
    G2 --> G3[Layer 1B Step 2: Blindly Map Anonymized Council Items -> Frozen Sparks or N_F=0 Council-Only Sparks]
    G3 --> H[Stage 5: Fuzzy-Only N_F Deduplication + Tiered V0/V1/V2 Verification + Open Discovery Track]
    H --> I[Stage 6: Extractive #1 Representative Lead + Member-Cited Variation Note + Scoped Sizing]
    I --> J[Stage 7: Agreement & Divergence Map K_r=1 + Condorcet Joint-Feasibility Check]
    J --> K[Stage 8: Post-Hoc 7-State Provenance Attachment — Masked in Blind Mode Until Reveal]
    K --> L[Unified Blind Spark Deck UI + Confirmed Human Direction -> Portable Concept Brief .md]
```

### 5.1 Three-Layer Asymmetric Guarantees & Two-Step Source-Blind Mapping (`D9`, `D11`, Proposed `D12`)

1. **Local GPU Exploration Layer + Deterministic `T = 0.0` Council Anchor:**
   - **Immutable prompt fidelity (Option A + C).** Pre-flight extracts verbatim hard constraints and flags contradictions without silently rewriting the sampler prompt. Optional `3×2` local Scout surfaces missing constraints hit by $\ge 2$ families (using a configurable reasoning-safe `scout.max_tokens`, default `4096`); `--no-scout` keeps blind benchmarks fair.
   - **Deterministic Local Council (`T = 0.0`, default, \$0 marginal API cost — Proposed `D12`).** Each of the $M=3$ local families generates one greedy draft at **`T = 0.0`** (plus anonymous peer ranking and Chairman synthesis at `T = 0.0`), establishing a reproducible deterministic mode anchor without leaking temperature variance into the Council baseline. *Practical greedy-loop safeguard:* if a local quantization hits a length/repetition truncation at strict `T = 0.0`, the runner retries that single call once at `T = 0.1` and records the fallback explicitly in provenance metadata. Because `T = 0.0` nearly duplicates `low` ($T = 0.20$), implementations may optionally reuse the `T = 0.0` draft as each family's Default marker $D_m$.
   - **Optional Frontier Council (`T = 0.0`, strictly opt-in — Proposed `D12`).** Disabled by default (`frontier_council.enabled: false`) so local-LLM users incur zero extra frontier generation cost. When explicitly enabled (3 distinct frontier families at `T = 0.0` + Chairman synthesis), its drafts and synthesis undergo identical anonymization and post-freeze blind mapping for high-water-mark calibration.
   - **Single-load 6-lane scheduling, VRAM verification & seed diagnostics (D11).** On a 24 GB workstation GPU with 6 parallel slots, Local Model A loads once and runs all its draws, then B, then C (3 VRAM loads total). GPU residency (`100% GPU` on `ollama ps`) is checked before batching. Every draw receives a unique seed (or unseeded RNG). `low`/`mid` collisions are logged as a **seed-collision diagnostic** without aborting; Fuzzy hard-aborts as a broken-seed fault only when `high`/`tail` strata ($T \ge 0.95$) produce **$\ge 3$ byte-identical long ($\ge 16$ raw chars) outputs across $\ge 3$ distinct seeds**.

2. **Two-Step Source-Blind Clustering (Zero Comparator Contamination) & 7-State Residual Matrix (`D9`, `D11`, Proposed `D12`):**
   - **Why Naive Unified Clustering Contaminates Comparators (Peer-Review Proof, `R2`):** Placing Council responses *inside* agglomerative complete-linkage clustering alongside Fuzzy draws can physically alter Fuzzy's own clusters—even under perfect anonymization. Consider complete-linkage threshold $\tau = 0.30$ with Fuzzy A at `0.00`, Fuzzy B at `0.25`, and Council C at `0.40`. Without C, A and B merge into one Spark ($N_F = 2$). Inserting C causes `{B, C}` to merge first (`0.15 < 0.25`), pushing max distance from A to `0.40 > 0.30` and manufacturing an artificial $N_F = 1$ Fuzzy singleton! Stripping provenance later cannot undo that split.
   - **Two-Step Blind Pipeline (Preserves Independence AND Unified Blind Review):**
     1. *Deterministic Normalization & Blind Extraction:* Strip all model IDs, temperatures, `"Council"`/`"Frontier"` labels, Chairman framing ("As Chairman..."), markdown styling, and heading boilerplate across every item (following blind style-normalization practice [23]) before passing opaque items (`Item-01 .. Item-M`) to the extractor.
     2. *Step 1 — Freeze Fuzzy Sparks:* Run deterministic complete-linkage clustering (§5.2) strictly over the anonymized **Fuzzy-only** proposals to **freeze** Fuzzy Sparks $\{S_1, \dots, S_J\}$ and each Spark's exact Fuzzy-only support count **$N_F(S_j)$**. Council drafts and Chairman syntheses **never** enter $N_F(S_j)$ and never mutate Fuzzy's partition.
     3. *Step 2 — Blind Post-Freeze Council Mapping & Unmatched Council Clustering:* Map each anonymized Local Council and (opt-in) Frontier Council proposal onto the frozen Sparks using the exact same distance metric and Hard-Attribute Veto. A Council proposal attaches as a provenance match (`in_local_council_draft`, `in_local_council_synthesis`, `in_frontier_council_draft`, `in_frontier_council_synthesis`) to the nearest compatible frozen Spark with complete-linkage distance $\le \tau$. Remaining **unmatched Council proposals** are then clustered separately among themselves using the same complete-linkage rule and veto so that an idea independently discovered by *both* Councils (and missed by Fuzzy) cleanly merges into one **`S6` (`N_F = 0`, Council-Only Consensus)** Spark rather than duplicating into separate `S4` and `S7` singletons. All Council-Only Sparks carry **$N_F = 0$** (Council-only control, excluded from Fuzzy's rare-Spark $N_F \in \{1, 2\}$ credit).
     4. *Unified Blind Deck & Stylometry Audit:* Both Fuzzy Sparks and Council-Only Sparks render in ONE 100%-blind deck using the identical normalized extractive card format (zero provenance badges until explicit Reveal). Stage A audits stylometric leakage via **balanced accuracy / AUC** on class-balanced Local-vs-Council/Frontier probe subsets (replacing uninformative raw accuracy under 95/5 class imbalance).
   - **Post-Hoc Provenance & Complete 7-State Residual Matrix (`D12`):** Three binary sources (`Local Council T=0`, `Opt-In Frontier Council T=0`, `Local Fuzzy T=0.2–1.1`) induce $2^3 - 1 = 7$ non-empty presence states (collapsing to 3 states—*Both*, *Fuzzy-Residual*, *Local-Council-Only*—when Frontier Council is disabled). Every Spark classifies exhaustively with zero unclassified states:

| State (Post-Reveal) | Local Council (`T=0`) | Opt-In Frontier Council (`T=0`) | Local Fuzzy (`T=0.2–1.1`) | Diagnostic Interpretation |
| :--- | :---: | :---: | :---: | :--- |
| **S1 — Full Baseline Core** | Present | Present | Present | Conventional consensus across all tiers |
| **S2 — Frontier Recovery** | Absent | Present | **Present** | Local temperature exploration recovered a frontier-level concept missed by `T=0` Local Council |
| **S3 — Pure Residual Tail Spark** | Absent | Absent | **Present** | **Verified Residual Discovery:** missed by *both* deterministic `T=0` Councils |
| **S4 — Honest Local Ceiling** | Absent | Present | Absent | Frontier-level concept all 72 local Fuzzy draws and Local Council failed to reach |
| **S5 — Local-Only Mode** | Present | Absent | **Present** | Local family mode absent from Frontier `T=0` (verify via `V0`/`V1` for local bias vs. domain gem) |
| **S6 — Council-Only Consensus** | Present | Present | Absent | Deterministic `T=0` mode missed by Fuzzy's higher-temp ladder (flags excess temperature dilution) |
| **S7 — Greedy Local Quirk** | Present | Absent | Absent | Produced solely by `T=0` Local Council; absent from both Fuzzy and Frontier Council |

   - **Freeze the statistics, never freeze discovery (`D9a`/`D9b` + `D11`).** A single fixed structured extractor (**`D9a`**, inexpensive frontier tier by default; air-gapped local fallback supported; validated against the flagship model on dev tasks before Stage A) freezes $\le 12$ `hard` and `soft` statistical axes and a closed value vocabulary from 9 stratified anonymized Fuzzy samples strictly for valid §6 statistical testing, while keeping **clustering values open** (§5.2) and running a parallel **Open Discovery Track** preserving any `V0`/`V1`-verified candidate carrying `schema_gaps` outside the frozen axes—eliminating the 87.5% schema-freeze blind spot. A separate flagship frontier model (**`D9b`**) performs `V2` judging and chairs comparator Arms `B` and `D`. Every extracted axis value requires normalized verbatim quote grounding (unmatched values become `unstated`), audited on a random 10% sample.

3. **Deterministic Structural & Verification Layer (Local CPU):**
   - **Labeled verifier tiers:** `V0` Executable (compilation, unit/concurrency/stress tests, `build123d` solid validity), `V1` Calculation (closed-form physics/optics/ratio screens), and `V2` Frontier Critic (calibrated against human labels on a held-out set, explicitly marked as non-deterministic opinion).
   - **Deterministic Finalist Expansion rule:** Compact local concept drafts expand to full implementations by fixed rule (expand every Spark representative and every singleton not rejected by draft-runnable `V0`/`V1` checks; `V2` orders priority only and never drops candidates; budget-exceeding items are listed as **unexpanded**).

---

### 5.2 Universal Two-Stage Spark Clustering: `1A (Design FOR)` and `1B (Design TO)` (Proposed `D13`)

A clustering architecture limited strictly to single-solution fixed-axis tables fails on multi-feature brainstorming, fault-tree debugging, and red-teaming (where one response lists 3–5 orthogonal ideas that do not share a fixed 6-axis grid). Conversely, asking users to manually pick between brittle "modes" fractures the product. **Proposed `D13` replaces mode-switching with one unified two-stage deterministic blind pipeline whose design target is covering ~90% of real-world engineering and creative applications:**

| Application Family (~90% Design Target) | Typical Atomic Count $K_r$ per Response | Layer `1A` (`Design FOR` — Governing Parameters) | Layer `1B` (`Design TO` — Competing Solution Sparks) |
| :--- | :---: | :--- | :--- |
| **1. Mechanical / Hardware Architecture** | $K_r = 1$ | `1A-U` cantilever moment, tilt limit; `1A-C` FDM Z-shear, CF-Al CTE | Competing load paths & topologies (Hard-Attribute Veto) + intra-Spark sizing |
| **2. Software / UI / Systems Architecture** | $K_r = 1$ | `1A-U` latency/durability budget; `1A-C` lock contention, webview restrictions | Competing concurrency/navigation/state paradigms + intra-Spark bounds |
| **3. Feature & Product Ideation** | $K_r \in [1, 5]$ | `1A-U` user-workflow constraints (eyes-free use, offline durability) | Distinct atomic feature Sparks (each Council/Fuzzy feature split & clustered cleanly) |
| **4. Root-Cause Debugging & Diagnosis** | $K_r \in [1, 3]$ | `1A-U` observable failure symptoms, environmental triggers, measurement gaps | Distinct causal-mechanism hypotheses + diagnostic verification steps |
| **5. Process / Recipe / Tuning Regimes** | $K_r = 1$ | `1A-U` thermal gradient, scaling geometry, material stability limits | Distinct process regimes (Hard-Attribute Veto) + intra-Spark knob distributions |
| **6. Red-Teaming / Security / Strategy** | $K_r \in [1, 5]$ | `1A-U` attack surface boundaries, irreversibility constraints, resource ceilings | Distinct threat vectors or strategic bets (obvious high-$N_F$ vs. rare $N_F=1,2$ blind spots) |
| **7. Creative Framing / Angles / Hooks** | $K_r \in [1, 5]$ | `1A-U` audience priors, tone/credibility constraints | Distinct central hooks/metaphors (clichés at high $N_F$, fresh angles at $N_F=1,2$) |

*Explicit ~10% Non-Goals (Not Chased):* exact multi-file compiler/SAT semantic equivalence, continuous high-dimensional numeric Pareto sweeps (better served by numerical optimizers), and open-ended literary fiction/poetry lacking structural mechanisms.

#### Stage 1 — Blind Atomic Proposal & `1A / 1B` Extraction (Exact-Text Pre-Dedup Only)
Following atomic-decomposition practice established in FActScore [24], whitespace-normalized exact-text duplicate drafts are collapsed once (preserving every collapsed `parent_id` for $N_F$ and sizing counts; embedding pre-dedup is **forbidden** before extraction/veto so negations and subtle structural contrasts are never merged blindly). Each unique anonymized response $r$ then undergoes one structured `D9a` extraction pass emitting:
1. **`1A` Governing Parameters Split Into Two Distinct Classes (`design_for_parameters`):**
   - **`1A-U` (Problem-Level Universal Constraints):** Physical, operational, safety, or human requirements that apply to *every* candidate solution regardless of chosen architecture (e.g., optical collimation tolerance, weight budget, eyes-free operation; verbatim-quote grounded).
   - **`1A-C` (Architecture-Conditional Failure Modes):** Failure modes or constraints triggered *only* by a specific `1B` architectural attribute (e.g., FDM Z-layer delamination, differential CF-to-Al CTE mismatch), explicitly linked to their triggering `1B` attribute.
2. **`1B` Atomic Solution Proposals (`proposals`, $1 \le K_r \le K_{\max}$, default $K_{\max} = 5$):**
   - Cohesive architectures, recipes, or diagnoses emit $K_r = 1$; multi-feature, multi-risk, or multi-hypothesis responses emit $K_r \in [2, 5]$ atomic proposals.
   - Each atomic proposal $p_{r,k}$ stores: immutable parent pointer `(run_id, candidate_id)` (plus any exact-duplicate `parent_ids`), verbatim source span, **Core Mechanism / Thesis** (one concrete sentence), **Clustering Attributes** (`hard` and `soft` values on the frozen axes with an **open value vocabulary**—novel values are added dynamically rather than collapsed into `other`, while §6 statistics still map unseen values to `other` against the 9-sample closed set), **Dependencies & Applicability** (`depends_on` sibling proposal IDs and `applicability`: `universal` vs. `conditional_on`), and **Quantitative Target Parameters** (scoped numeric/sizing choices).

#### Stage 2A — Layer `1A` (`Design FOR`): Universal vs. Conditional Parameter Map
Because governing constraints and failure modes are **additive** (analogous to Failure Modes and Effects Analysis, FMEA), extracted `1A-U` and `1A-C` items are clustered separately by local-embedding equivalence and ranked by **unique supporting Fuzzy parent draws** $N_{F,\text{param}}$ (with Council presence flagged post-Reveal):
- **Problem-Level `1A-U` Parameters:** High-$N_F$ items form the universal engineering checklist; low-$N_F$ (`1, 2`) Council-Residual `1A-U` items surface blind-spot requirements missed by the Council. Only **`1A-U`** items are scored for Stage A constraint recall (under the fair top-10 cap in §8.2) and locked in optional Pass 2.
- **Architecture-Conditional `1A-C` Risks:** Displayed attached to their corresponding `1B` Spark attributes so choosing a monolithic metal architecture never inherits an FDM delamination constraint.
- **Optional Two-Pass Engineering Workflow:** For high-stakes designs, an engineer may run Pass 1 to harvest `1A-U` parameters, ratify hard constraints, and run Pass 2 (`fuzzy rerun`) to **Design TO** locked `1A-U` parameters. *(Benchmarking rule: Stage B primary comparisons remain single-pass; any two-pass experiment must provide the exact same locked `1A-U` constraints to comparator arms and account for Pass 1 compute/API spend.)*

#### Stage 2B — Layer `1B` (`Design TO`): Deterministic Local-Embedding + Gower Complete-Linkage Clustering
Fuzzy executes one unambiguous, deterministic Python clustering algorithm (eliminating any contradiction with batched LLM partitioning):
1. **Open-Value & Schema-Gap Hard-Attribute Veto With Finite Sentinel (Zero Rare-Idea Blind Spot, Zero Frankenstein Averaging):** Freeze the *axes* for clustering, but keep *values open*: whenever a rare proposal introduces a genuinely new `hard`-axis value outside the 9-sample §6 vocabulary, it receives a canonical new value slug instead of being collapsed into `other`. Furthermore, if a proposal introduces a **previously unrepresented architectural dimension (`schema_gap`)** not captured by the frozen axes at all, it is **protected from automatic merging** with any proposal lacking that matching `schema_gap`—ensuring novel architectural dimensions are verified independently and surfaced intact via the Open Discovery Track rather than absorbed into a conventional cluster pre-verification. On any shared frozen `hard` axis (or mismatched `schema_gap`), if two proposals hold **different non-`unstated` canonical values**—**OR if either proposal is coded `other` (enforcing `other != other`)**—their pairwise distance is set to a large finite veto sentinel **`VETO_DISTANCE = 10.0`** (against normalized non-vetoed distances in `[0, 1]`, with cut threshold strictly $\tau < 1.0$, avoiding SciPy `linkage`'s rejection of `float('inf')`). Incompatible architectures—including rare singletons and novel schema-gap designs—are mathematically incapable of merging.
2. **Hybrid Distance & Real Complete-Linkage in Python:** For non-vetoed pairs, compute pairwise distance in `[0, 1]` as a weighted combination of **free local sentence-embedding cosine distance** over Core Mechanism sentences and **Gower distance** [21] over open-vocabulary clustering attributes (where `other` vs. `other` contributes distance `1.0`, never `0.0`):
   $$d(p_i, p_j) = w_{\text{emb}} \, d_{\cos}(\mathbf{e}_i, \mathbf{e}_j) + (1 - w_{\text{emb}}) \, d_{\text{Gower}}(p_i, p_j) \in [0, 1]$$
   Run deterministic **complete-linkage hierarchical clustering** in Python (or SciPy `linkage`) cut at threshold $\tau < 1.0$ (calibrated strictly on held-out development tasks outside Stage A per D2, preventing single-linkage chaining; empirical cross-domain validation of whether one global $\tau$ separates mechanisms across application families is the first implementation milestone of `v0.3`). An optional bounded `D9b` tie-breaker adjudicates *only* the sparse borderline pairs falling within $[\tau - \delta, \tau + \delta]$ (skipped cleanly in air-gapped local mode), and **every tie-breaker decision is persisted immutably** (`pair_ids`, `decision`, `model`, `prompt_hash`) to guarantee deterministic replay. Unmatched proposals survive intact as **`N_F = 1` Singletons** or **`N_F = 2` Rare Pairs**.
3. **Fuzzy-Only Parent-Draw Deduplication ($\le 1$ Vote Per Parent Draw) & $K_r > 1$ JSD Guard:** Every Spark's Fuzzy count is strictly:
   $$N_F(S_j) = \left|\left\{\text{parent}(p) : p \in S_j,\; p \in \mathcal{U}_{\text{Fuzzy}}\right\}\right| \le 3N$$
   Council proposals attach post-freeze via provenance flags without incrementing $N_F(S_j)$. Within a single response, splitting into $K_r \le 5$ atomic proposals contributes **at most 1 vote** to any Spark $S_j$ (or `1A` parameter), preserving valid draw-level prevalence $\hat{\pi}_{m,j}$ and Wilson intervals. Because multi-proposal (`K_r > 1`) draws violate §6's single-category-per-draw assumption—and cross-model verbosity differences ($\bar{K}_A \gg \bar{K}_B$) confound cross-family divergence—**§6 categorical axis-level JSD is disabled whenever $K_r > 1$** (running strictly on single-architecture $K_r = 1$ tasks), and Consensus Count $C_j$ is always reported alongside per-family mean proposals/draw $\bar{K}_m$.
4. **Scoped Intra-Spark Parameter Sizing:** Quantitative target parameters (`rod_od`, `wall_thickness`, `queue_capacity`, `bake_temp`) are aggregated **strictly inside each compatible Spark $S_j$** as discrete distributions or min/median/max ranges (counting all exact-duplicate `parent_ids`), never averaged across incompatible Sparks.

#### Stage 3 — Extractive Spark Packaging, Blinding Parity, & Support-Ordered Members
By default, Sparks are ranked by **$N_F(S_j)$ highest → lowest**, with a 1-click **`Rare First (N_F = 1, 2)`** sort toggle (and `N_F = 0` Council-Only Sparks integrated seamlessly in Blind Mode):
- **Critical Attribute, Applicability, & Scoped Sizing Strip:** Shown automatically at the top of any Spark carrying load-bearing attributes, `depends_on` conditions, `1A-C` conditional risks, or quantitative targets.
- **Deterministic Extractive Lead + Separate Variation Note (Kills Frankenstein Leakage & Fixes Blinding):** Observed in development runs, 2–3 sentence summaries waste space on generic problem-statement restatement (*"The main friction is..."*), whereas abstractive multi-member paragraphs risk blending incompatible soft details across members (a documented failure mode where per-sentence grounding passes even though the combined paragraph describes no real entity [25]). Therefore:
  - **Lead Block (up to 6–10 sentences; naturally shorter `2–5` sentence cards permitted for concise atomic features):** Strictly **extractive from one intact verified member** (`#1` verified medoid in interactive UI; a **uniformly random verified member** during formal blind `H_tail` evaluation so common Sparks do not gain cherry-picking bias over singletons). The deterministic selector (1) strips markdown headings, list markers, and formatting cues [23], (2) skips leading sentences matching prompt-restatement boilerplate templates (e.g., `^(The main (friction|problem|challenge)|To address|In order to|Currently,)` or `>70%` lexical overlap with the prompt stem), and (3) keeps the first **up to 6–10 substantive sentences** (capped at ~800–1,100 chars, never padding shorter atomic proposals). Every Spark—`N_F = 0`, `N_F = 1`, or `N_F >= 2`—renders through this identical deterministic pipeline.
  - **Cluster Variation Note (for $N_F \ge 2$ in interactive UI; hidden during formal blind $H_{\text{tail}}$ tests):** A concise bullet list noting specific differences contributed by other Spark members, with every bullet citing its exact `candidate_id` (audited sentence-by-cited-member on a 10% sample; revisit trigger $>5\%$ ungrounded claims).
- **Support-Ordered Intact Members Underneath:** Expanding any Spark lists all unique supporting member draws ordered by a deterministic **Member Support Score** (distance to Spark medoid, verifier tier `V0` > `V1` > `V2`, and completeness), showing ~780–800 characters before full expansion.

*Two-Part Clustering Calibration & Audit Protocol (Prevents False Alarms):*
1. **Threshold Tuning (Held-Out Dev Tasks Outside Stage A):** Inspect the **nearest cross-cluster pairs** (catching over-splits) and **farthest within-cluster pairs** (catching false merges) specifically to calibrate $\tau$ and verify whether one global $\tau$ holds across application families before running Stage A.
2. **Error-Rate Audit (Stage A Revisit Trigger):** Estimate overall false-merge and cosmetic-over-split rates on a **random or stratified-weighted pair sample** (never raw boundary pairs alone, where high disagreement is expected even for strong clustering), applying the `>15%` false-merge and `>25%` cosmetic-over-split revisit triggers strictly to that population estimate.

---

### 5.3 Multi-Run Exploratory Pooling & Lossless Note Concatenation (Proposed `D14`)

Iterative real-world design frequently generates multiple historical runs for the same evolving problem (e.g., an initial 12-draw smoke test, a `4/8/8/4` run, and a `2/4/8/10` run on the same software product). Fuzzy supports **multi-run pooling** over a set of archived runs $\{R_1, \dots, R_L\}$ sharing a task, keyed uniquely by `(run_id, candidate_id)`:
- **Prompt & Hard-Constraint Compatibility Gate:** By default, pooling **blocks** when `prompt_sha256` or extracted hard constraints differ across runs. If the user explicitly overrides to pool across prompt revisions, Fuzzy (1) tags every older member visibly with its `prompt_revision`, (2) **re-runs cheap deterministic `V0`/`V1` verifiers** on older members against the *current* hard constraints (flagging any newly violated constraints), and (3) displays **ratings per run** rather than collapsing to a single "highest rating" across different prompt contexts.
- **Lossless Concatenation of Human Notes (Imported as Unconfirmed Observations):** Underlying per-candidate SQLite rows (`ratings`, `notes`, `elections`) are **never deleted or mutated** when runs are re-clustered or pooled. Each Spark Card rolls up and concatenates existing human notes tagged by `(run_id, candidate_id)` strictly as **Prior-Run Observations (Unconfirmed)**—never automatically elevating historical notes into authoritative instructions until explicitly confirmed (§5.4).
- **Strict Separation of Statistical Mode vs. Exploratory Pooled Mode:**
  - **Single-Protocol Mode** (one uniform run): computes full Wilson prevalence intervals, Consensus Count $C_c$, and (for $K_r = 1$ tasks) §6 Miller–Madow entropy and stratified permutation JSD.
  - **Exploratory Pooled Mode** (multiple heterogeneous runs): clearly flags itself as **Exploratory Pooled** and reports raw unique draw counts $N_F(S_j)$, run/model coverage (post-Reveal), per-run ratings, and concatenated observations **only**—never protocol-calibrated prevalence $\hat{\pi}$ or JSD.

---

### 5.4 Ideation-Only Product Boundary & Confirmed Human-Override Concept Briefs (Proposed `D15`)

Fuzzy is intentionally bounded as an **ideation and spark-discovery engine**, not a direct code-execution or CAD-commissioning tool. In real engineering sessions, a candidate frequently strikes a nerve that inspires a modified or sharper concept in the human's head—or triggers a blunt rejection (*"Reject this approach because of excessive flexure"*).
- **Three-State Human Intent Model (Prevents Accidental Promotion of Rejection Notes):**
  1. **`Observation / Reject`:** Default state for neutral notes, questions, or any note flagged `Reject / Skip` (never promoted to Development Briefs).
  2. **`Nominated (Draft Note)`:** Optional convenience highlight when typing a constructive note on an un-rejected Spark, paired with an immediate 1-click `Reject / Observation Only` toggle beside the note box.
  3. **`Confirmed for Development`:** Explicit user confirmation (inline checkbox or final checklist inside `Generate Concept Briefs (.md)`) required before any Spark and its human notes are emitted as authoritative overrides.
- **Portable, Workflow-Agnostic Concept Brief (`.md`):** Fuzzy terminates cleanly by exporting a standalone Markdown Concept Brief containing:
  1. **Section 1 — Confirmed Human Direction & Overrides (Authoritative):** Strictly the user's confirmed directives placed first, explicitly instructing downstream readers/agents that confirmed human direction supersedes the raw AI Spark wherever they differ. *(Unconfirmed observations and historical pooled notes appear separately as labeled context, never as authoritative instructions.)* **Verification invalidation rule:** whenever confirmed human overrides modify the triggering Spark's design, prior automated `V0`/`V1` badges are explicitly marked **`NEEDS RE-VERIFICATION (Human Override Applied)`** so downstream builders never treat pre-modification verification as valid for the modified concept.
  2. **Section 2 — Triggering Fuzzy Spark (Verbatim):** Intact representative `candidate_id` text, `1B` critical attributes, `depends_on` applicability, scoped parameter sizing, and verifier tier (`V0`/`V1`/`V2`).
  3. **Section 3 — `1A-U` Governing Constraints, `1A-C` Conditional Risks, & Open Decisions.**
  4. **Section 4 — High-Rated Unselected Runner-Ups (`Rating >= 4`):** Secondary intact Sparks preserved un-blended for context.
- **Downstream Decoupling & Stage A Separation:** Project-specific implementation playbooks (software build pipelines, repository conventions, CAD toolchains, issue-tracker workflows) live strictly **outside Fuzzy** in the receiving project/workflow. Stage A empirical scoring strictly separates **blind numerical quality ratings (`1–5`)** from **workflow nominations/confirmations**.

---

## 6. Agreement & Divergence Mapping (Ratified, D10 & D11)

*(Equations, small-sample bias corrections, permutation tests, FDR controls, missingness guards, and Condorcet Joint-Feasibility Check in §6.1–§6.6 are preserved intact from verified Paper v2.1; applied strictly in Single-Protocol Mode on single-architecture $K_r = 1$ runs over the `mid+high` Fuzzy draws so Council `T=0` draws, `tail` draws, and multi-proposal $K_r > 1$ lists never distort within-model entropy or between-model JSD.)*

### 6.1 Dual-View Motivation: Agreement Core First, Open Decisions Alongside

The same information-theoretic decomposition answers two complementary engineering questions from one frozen extraction pass (zero extra GPU inference):
1. **Agreement Map (Primary View — *What Every Local Family Agrees Belongs*, Axis-Level + Joint-Feasibility Check [D11]):** Highlights the table-stakes architectural axes where all three local model families converge cleanly (low within-model entropy $\bar{H}^*_{\text{within}} < 0.50$, low between-model divergence, cleared of missingness). Because marginal per-axis agreement can suffer from the **Condorcet / joint-infeasibility paradox**—for example, six desirable modules each appearing in `10/12` designs across all three models when physical space permits at most five, recreating Frankenstein averaging in the Agreement Map—Fuzzy enforces a **mandatory Joint-Feasibility Check (D11)**: it counts how many intact `V0`/`V1`-verified candidates *simultaneously* satisfy all Consensus Core axis values, citing an intact exemplar `candidate_id` when feasible ($\ge 1$) or emitting an explicit **Joint-Infeasibility Warning** when `0` *(explicitly tagged as convergent prior, never an automatic composite spec)*.
2. **Disagreement / Open-Decisions Map (Optional Companion View):** Surfaces the specific axes where local models genuinely scatter (*Unresolved Levers* caused by a loose prompt) or hold conflicting family priors (*Model Prior Splits*), pinpointing decisions the human must make before committing to code or hardware.

### 6.2 Scope and Minimum Data Floor

Computed per categorical axis $a$ whose $K_a$ categories come from the frozen schema (plus `other`). Three non-stationary sources are excluded so cold near-copies never fabricate artificial agreement and high-variance tail draws never fabricate artificial splits:
- **`T = 0.0` Council draws:** evaluated via post-Reveal Spark membership (§5.1), excluded from within-model Fuzzy entropy.
- **`low` ($T=0.20$):** reported via Default marker $D_m$.
- **`tail` ($T=1.10$):** reserved for creative discovery.

Each local model needs **$\ge 4$ stated draws** on axis $a$; otherwise the axis is marked *insufficient data*. Under Discovery `1/1/2/2`, `mid+high` supplies 3/6/9/12 draws per model at $N=6/12/18/24$ (making the map active from $N=12$); under Balanced `1/2/2/1`, it supplies 4/8/12/16 draws.

### 6.3 Exact Decomposition Identity and Normalization

Let $P_m$ be local model $m$'s empirical distribution over stated values of axis $a$, and let $\bar{P} = \frac{1}{M}\sum_{m=1}^M P_m$ be the equal-weight mean across models. In bits (base-2 logarithms):

$$H(\bar{P}) = \underbrace{\frac{1}{M}\sum_{m=1}^{M} H(P_m)}_{\bar{H}_{\text{within}}} + \underbrace{\frac{1}{M}\sum_{m=1}^{M} D_{\text{KL}}(P_m \,\|\, \bar{P})}_{\text{JSD}_{\text{between}}}$$

This identity holds by definition of generalized Jensen–Shannon divergence [12] strictly for unnormalized entropies in one base using the **equal-weight** mean $\bar{P}$ (not raw pooled counts when per-model stated counts differ).

**Display Normalization (Fixed Across Nested Slices):**
- $\bar{H}^*_{\text{within}} = \bar{H}_{\text{within}} / \log_2 K_a$, using the frozen schema's $K_a$ so scales stay constant across $N = 6 / 12 / 18 / 24$.
- $\text{JSD}^* = \text{JSD}_{\text{between}} / \min(\log_2 M, \log_2 K_a)$, since generalized JSD cannot exceed either $\log_2 M$ or $\log_2 K_a$ (for $M=3, K_a=2$, the clean normalization ceiling is 1 bit rather than $\log_2 3 \approx 1.585$ bits; the exact discrete maximum over deterministic models is $H(2/3, 1/3) \approx 0.918$ bits).

### 6.4 Small-Sample Bias, Stratified Permutation, and Multiplicity Control

Plug-in entropy is biased downward at small $n_m$, inflating plug-in JSD under the null. In a 20,000-trial simulation of three *identical* uniform models ($n_m = 12$ draws each, $K = 3$), plug-in JSD averaged **0.089 bits** and plug-in $\bar{H}_{\text{within}}$ read **0.129 bits low**.

Axis classification therefore uses the **Miller–Madow correction** [19]:

$$\hat{H}_{\text{MM}}(P_m) = \hat{H}(P_m) + \frac{\hat{K}_m - 1}{2 n_m \ln 2} \text{ bits}$$

where $\hat{K}_m$ is the number of observed categories in model $m$ (plug-in values remain in the additive display so terms sum exactly).

To separate genuine cross-family divergence from finite-sample noise, model labels are permuted **within each tier** (`mid` and `high` separately) across $B = 999$ permutations:

$$p_{\text{perm}}(a) = \frac{1 + \sum_{b=1}^{B} \mathbb{I}\!\left(\text{JSD}^{(b)}(a) \ge \text{JSD}^{\text{obs}}(a)\right)}{B + 1}$$

**Benjamini–Hochberg FDR control** at $q = 0.10$ is applied across all tested axes in a task [20]. Without it, 12 null axes tested independently at $\alpha = 0.05$ carry a $1 - 0.95^{12} = 46.0\%$ family-wise probability of at least one false split per task.

### 6.5 Missingness Test and Selective-Reporting Guard

Missingness threatens **both** Agreement Maps (claiming consensus when two models stayed silent) and Disagreement Maps (claiming conflict from reporting style):
1. **Differential omission rate:** Each model's `unstated` rate per axis is reported and tested by permuting model labels on the binary `stated`/`unstated` indicator.
2. **Selective reporting under equal omission rates:** Even at identical 50% omission rates, three models making identical internal `12/12` choices on binary axis A/B—where Model 1 states only A (`12/0`), Model 2 states only B (`0/12`), and Model 3 states `6/6`—generate **0.667 bits** of spurious conditional-on-stated JSD despite zero true architectural conflict.

Fuzzy mitigates both failure modes via (a) one fixed extractor (`D9a`, which standardizes extraction style though it cannot prevent omissions made by the local generators), (b) reporting **both** conditional-on-stated JSD and full-support JSD (with `unstated` as an explicit $(K_a+1)$-th category—note that full-support JSD halves the `0.667` artifact to `0.333` bits but does not remove it), and (c) tagging axes with $>30\%$ missingness as **Reporting Asymmetry**, retained as an **empirical warning threshold** (illustrative simulation at 25% value-dependent omission yields ~0.04–0.05 bits vs. ~0.044-bit null floor at 12 draws, without claiming a general worst-case mathematical bound). *(Optional low-cost extension: for `unstated` cells on critical axes, re-query the originating local model directly and record the answer separately as `probed`.)*

### 6.6 Diagnostic Matrix (Agreement Core vs. Open Decisions)

Miller–Madow corrected $\bar{H}^*_{\text{within}}$ counts as **High** at $\ge 0.50$ (initial threshold; calibrated in Stage A). $\text{JSD}_{\text{between}}$ counts as **High** when BH-adjusted $q < 0.10$ and the axis clears the missingness guard. Note that the boundary between **Unresolved Lever** and **Flag for Spec Tightening** is **low-confidence** at small $N$ (pre-BH power to detect a `70/30` vs. `30/70` split is only `16%` at $N=12$ [6 `mid+high` draws/model] and `48%` at $N=24$ [12 draws/model]; both cells remain open human decisions).

| $\bar{H}^*_{\text{within}}$ | $\text{JSD}_{\text{between}}$ | Interpretation | View & Actionable Output |
| :--- | :--- | :--- | :--- |
| **Low** | **Low** | Stable cross-family convergence *(still verify; not proof of correctness)* | **Agreement Map → Consensus Core** |
| **High** | **Low** | Prompt left a design degree of freedom open; multiple standard choices | **Open Decisions → Unresolved Lever** |
| **Low** | **High** | Local model families hold conflicting architectural priors *(cleared of missingness)* | **Open Decisions → Model Prior Split** |
| **High** | **High** | Ambiguous requirements or unstable local reasoning | **Open Decisions → Flag for Spec Tightening** |

---

## 7. Domain Evaluation and Verification Profiles

Domain fit is a testable empirical hypothesis evaluated in Stage A, not a pre-assigned score.

| Domain | Testable Prior Expectation (Local Swarm + Frontier Judge) | `V0` / `V1` Verifiers | Structural Representation (`1A` / `1B`) | Where Affordable Local Exploration Should Win |
| :--- | :--- | :--- | :--- | :--- |
| **Software Engineering & Product Ideation** | Moderate-to-high increment on ambiguous architecture/concurrency specs and open feature ideation; repeated sampling + behavioral filtering is proven [7, 8, 9] | **`V0`:** compilation, unit/concurrency/stress harness, resource-leak checks | `1A` operational/lifecycle hazards + `1B` hard architectural axes / atomic feature Sparks + behavioral signatures (AST descriptive only) | Async races, lifecycle & crash recovery, ambiguous UI/module architectures, rare $N=1,2$ product feature Sparks |
| **Mechanical & Optical Design** | Highest expected fit: mutually exclusive structural topologies and high cost of omitted physical constraints; note that [22] found human-crowdsourced solutions more diverse than LLM solutions across every design topic—an empirical ceiling Fuzzy must measure against | **`V0`:** `build123d` solid validity, envelope, clearance, interference. **`V1`:** structural, FDM, & optical screens below | `1A` loads/creep/thermal/optical boundary conditions + `1B` load-path/interface graph + intra-Spark sizing distributions | Plate vs. sandwich vs. truss vs. independent load path; omitted optical, clearance, creep, and thermal constraints |
| **Culinary / Procedural** | Negative control. Near-consensus expected on standard recipes | **`V1`:** ingredient-ratio sanity bounds, pan-area and batter-depth scaling, procedural consistency | `1A` thermal/scaling failure modes + `1B` process regime + intra-Spark ingredient-ratio distributions | Pan-geometry scaling and failure troubleshooting only |

**`V1` Calculation Screens for Mechanical and Optical Design:**
- **Cantilever bending:** tip deflection $\delta = \frac{FL^3}{3EI}$, end slope $\theta_{\text{tip}} = \frac{FL^2}{2EI}$, end-moment slope $\theta_M = \frac{ML}{EI}$.
- **Torsion:** $\theta = \frac{TL}{GJ}$, where $J$ is the torsion constant (distinct from polar moment of inertia for non-circular cross-sections).
- **FDM anisotropy and creep:** use build-direction (Z-axis) modulus and strength—typically far below in-plane values—and flag creep under sustained static load (especially PLA).
- **Optical constraints:** backfocus and focal-plane reach; clear aperture and vignetting; flexure-induced optical-axis tilt and collimation shift across altitude range; differential thermal expansion.

---

## 8. Phase-1 Experimental Design, Statistical Power, and Go/Kill Gate

### 8.1 Experimental Arms (De-Confounded Local & Frontier Comparisons, Updated for `D12`)

To test the v2.0–v2.2 hypothesis without frontier-judge confounding—and to calibrate Local Council vs. opt-in Frontier Council anchors directly—Fuzzy is compared against local baselines, deterministic `T=0` Councils, single-call frontier baselines, and multi-sample / equal-dollar frontier exploration:

1. **Arm A1 — `Local Base T=0`:** strongest single local model, greedy 1-shot (evaluated head-to-head against A2 in Stage A to test local capability directly).
2. **Arm A2 — `Frontier Base`:** single call to the frontier orchestrator model (default/greedy) — sets the **Body non-inferiority floor** so Fuzzy cannot pass merely by beating a weaker local 1-shot baseline.
3. **Arm B1 — `Local Council (3×1, T=0)` & Flagship-Chaired Control (`Arm B`):**
   - `Arm B1` (`Local Council T=0`): one `T=0.0` draft per local family + local Chairman synthesis, mapped post-freeze onto Fuzzy Sparks (`D12`, \$0 marginal API cost) to measure local Council-Residual discovery.
   - `Arm B` (`Flagship-Chaired Council 3×1, T=0`): the exact same 3 local `T=0.0` drafts synthesized by the **flagship `D9b` judge model** (never downgraded to the cheap `D9a` extractor) [4] — remains the primary de-confounded Stage B comparator so Fuzzy cannot claim a win against a weakened chair.
4. **Arm B2 — `Opt-In Frontier Council (3×1, T=0)` (`D12`):** three distinct frontier model families at `T=0.0` + Chairman synthesis, blindly mapped post-freeze onto Fuzzy Sparks on Stage A/research calibration runs to populate the **7-State Residual Calibration Matrix** (§5.1).
5. **Arm C1 — `Local 1-shot Creative` (`Verbalized Sampling`):** single local call requesting 4–5 distinct designs with probabilities [15].
6. **Arm C2 — `Frontier 1-shot Creative` (`Verbalized Sampling`):** single flagship `D9b` frontier call requesting 4–5 distinct designs with probabilities [15] — designated primary single-call frontier rival.
7. **Arm D — `Same-Pool Chair`:** Fuzzy's exact local $3N$ pool passed to an ordinary **flagship `D9b` Chairman** (isolates anti-averaging Spark clustering from raw local sampling without handicapping the chair).
8. **Arm E — `Best-of-N`:** same local $3N$ pool + verifier returning top-1 (or Universal Self-Consistency [16] in `V2`-only domains).
9. **Arm G — `Verified Diverse Shortlist`:** same local $3N$ pool, same `V0`/`V1` verification, deduplication, and reading-length budget ranked solely by engineering merit—with **no agreement/divergence statistics or minority machinery**.
10. **Arm H — `Flagship Multi-Sample Rival (Arm H_24 & Dollar-Sized Arm H_eq)` (`D0` Amended / `D11`):** one flagship `D9b` frontier model sampled at `T = 1.0` through the **exact same blind extraction, verification, and anti-averaging pipeline** on Stage A tasks. **`Arm H_24` (Flagship 24-Sample Rival, ~$2/run)** is the primary economic benchmark in Stage A human rating and `D0`'s revisit trigger; **`Arm H_eq` (Equal-Dollar Frontier)** is logged alongside it sized strictly by Fuzzy's measured total frontier dollars (note that under cheap `D9a` extraction or `$0` air-gapped local mode, `Arm H_eq` shrinks to `0–3` draws, making `Arm H_24` the meaningful quality bar).
11. **Arm F — `Fuzzy` (Local $3 \times N$ + Local Council `T=0` + Two-Step Blind Spark Clustering + `V0`/`V1`):** nested $N \in \{6, 12, 18, 24\}$ slices on Discovery `2/4/8/10`, plus equal-budget local ablations scored automatically (to keep human rating workload feasible):
    - Uniform $T = 1.0$
    - Balanced `4/8/8/4` lower-temperature fallback
    - `perspectives` prompt diversification [10]
    - Strongest single local model × $3N$ (**local `Self-MoA` control** [3])
    - Stage A temperature ablation ($T \in \{0.95, 1.0, 1.1, 1.2\}$) on software and hardware tasks *(cheap `D9a` vs. flagship `D9b` extraction fidelity is audited on held-out dev tasks **before** Stage A begins)*.

### 8.2 Core Metrics (Candidate-Capped, Volume-Fair, Cost-Aware, & Exploratory $H_{\text{tail}}$)

- **Manageable Stage A Human Rating Scope (`R1 Blocker 5` + `R3 Item 3`):** Blind human rating covers the **core comparison arms only** (`F`, `B`, `C2`, **`H_24`**, `A2`, `D`, plus `B2` calibration where opted in) — keeping Stage A human workload practical while holding Fuzzy accountable against the meaningful ~$2 flagship multi-sample rival. All temperature, allocation, perspective, and `Self-MoA` ablations are scored **automatically** on `V0`/`V1` pass rate, verified diversity, and capped top-10 `1A-U` stripped-constraint recall.
- **Uniform Verification & Presentation Cap (D11):** Every arm's candidate outputs are run through the **exact same `V0`/`V1` verifiers** and capped at **$\le 5$ presented Sparks/candidates per arm** (matching `C2`) for cross-arm VDR scoring so Fuzzy cannot inflate discovery counts merely by presenting more items.
- **Verified Diversity:** count of materially distinct `1B` Sparks passing `V0`/`V1`, compared at equal $N$ (`V2`-only Sparks reported separately).
- **`1A-U` Problem-Level Underspecified-Constraint Recall and Precision (Volume-Fair Top-10 Cap):** Measured by stripping ~5 known problem-level governing constraints (`1A-U`) per task and scoring every arm strictly on its **top 10 presented `1A-U` constraints** (preventing a 72-draw pool from beating a 1-call `C2` output purely by emitting 40 constraints). Constraints are ordered by a pre-registered deterministic rule that preserves rare insights rather than burying them under raw $N_F$: **stratified 5+5 allocation** (top 5 distinct consensus `1A-U` items by $N_F$ plus top 5 distinct rare/Council-Residual `1A-U` items ranked by `V0`/`V1`/severity impact, backfilling from remaining items if either half has $<5$). Precision is tracked alongside recall.
- **Verified Discovery Rate (Cross-Arm Metric):** fraction of tasks where any of an arm's $\le 5$ presented `V0`/`V1`-verified Sparks materially improves an engineering decision over `Frontier Base` (and separately over `Local Base T=0`) or exposes a fatal flaw in the majority design, under a pre-registered rubric with the rater blind to arm, tier, and cluster size $N_F$.
- **Council-Residual Enrichment (`D12`):** Rather than relying on raw residual percentage (which is confounded by 72 Fuzzy draws vs. 4 Council items), Fuzzy tests **enrichment**—comparing the residual share among blind high-rated verified Sparks against the residual share among all verified Sparks via **within-task permutation** (separately for Local Council `T=0` and opt-in Frontier Council `T=0`).
- **Exploratory Double-Blind Diagnostic of the $N_F \in \{1, 2\}$ Rare-Spark Premise (`H_tail`, Proposed `D14`):**
  - *Strict support classification (never credit `N_F = 0` Council-Only controls as Fuzzy discoveries):* **`N_F = 0`** = Council-Only Control (shown in blind evaluation, strictly excluded from Fuzzy's rare-Spark credit); **`N_F ∈ {1, 2}`** = Rare Fuzzy Discovery; **`N_F >= 3`** = Recurring Fuzzy Discovery.
  - *Strict format & representative blinding:* Every Spark evaluated in `H_tail`—whether `N_F = 0`, `N_F ∈ {1, 2}`, or `N_F >= 3`—renders a **uniformly random verified member** (eliminating best-member cherry-picking bias favoring $N_F \ge 2$ over singletons) through the **identical deterministic extractive normalizer** [23], with **provenance, `N_F`, and Cluster Variation Notes hidden**.
  - *Exploratory power & balanced sampling:* Two independent power simulations (`R1`: ~55–60% power for a 15 pp gap at 15 tasks; `R2`: ~23–39% task-level sign-test power at 12–18 tasks) confirm Stage A is an **exploratory estimate with confidence interval**, not an underpowered kill switch. Formal Stage A `H_tail` rates all $N_F \ge 3$ Sparks plus up to 8 uniformly sampled `V0`/`V1`-verified **$N_F \in \{1, 2\}$** Sparks per task (inverse-probability weighted where pooled; `N_F = 0` Council-Only controls tracked separately), stratified by `V0`/`V1` status and tested via **within-task permutation** (never naive pooled Fisher's exact test, which ignores within-task correlation).
  - *Four reported quantities (with Pool Share beside Discovery Share):* Rare Sparks do not need a higher *individual* hit rate to justify Fuzzy—yet raw discovery share alone can mislead if rare Sparks are 80% of the pool and only 60% of finds (under-representation). Fuzzy therefore reports:
    1. **Rare-Spark Discovery Share *and* Pool Share (Paired):** fraction of blind high-rated ($\ge 4$) verified Fuzzy Sparks originating in **$N_F \in \{1, 2\}$** reported directly beside the **$N_F \in \{1, 2\}$** share of the verified Fuzzy Spark pool (and separately for Council-Residual $N_F \in \{1, 2\}$);
    2. **Incremental Decision Value per Minute of Human Review:** high-value verified decisions/discoveries surfaced per minute of blind human triage;
    3. **Per-Spark Hit Rate (Stratified by `V0`/`V1`):** $P(\text{blind rating} \ge 4 \mid N_F \in \{1, 2\})$ vs. $P(\text{blind rating} \ge 4 \mid N_F \ge 3)$ with within-task permutation CI (`N_F = 0` Council-Only control rate reported separately);
    4. **Rank Correlation:** within-task Spearman correlation between blind rating and $\log N_F$ over Fuzzy Sparks ($N_F \ge 1$).
- **Clustering Audits, Stylometry, & Pre-Stage-A Extractor Check (`D9a`, `D12–D13`):** Dev-task cheap `D9a` vs. flagship `D9b` extraction fidelity audit (run *before* Stage A); dev-task boundary-pair tuning of $\tau$ + Stage A **random/stratified pair sample** audit for the `15%` false-merge / `25%` over-split triggers; sentence-vs-cited-member grounding audit (10% of Variation Notes [25]); and balanced-accuracy / AUC stylometry check.
- **Marginal Frontier API Cost per Verified Discovery:** actual live metered frontier input/output dollars spent across every Fuzzy stage (with cheap-extractor and air-gapped local baselines reported explicitly) per verified novel discovery, compared directly against dollar-sized `Arm H_eq`, `Arm H_24`, and `Arm C2`.
- **Frankenstein Defect Rate:** fraction of final recommendations combining mutually exclusive `hard`-axis values (including Agreement Map joint-infeasibility rate and any cross-member attribute leakage).
- **Coverage Headroom ($\text{Pass@N} - \text{Pass@1}$)** and **Selection Regret ($\text{Pass@N} - \text{Pass(selected)}$):** separate local sampling coverage from verifier/judge selection quality.
- **Dual Blind A/B Win Rate:** scored separately for (1) best single candidate at matched length/format, and (2) full decision brief:
  - Human domain evaluator is the primary rater (using explicit blind quality ratings, strictly decoupled from workflow nominations/confirmations per `D15`).
  - A secondary LLM judge **must always** come from a model family that generated **none** of the compared outputs (never the frontier orchestrator family that generated `A2`/`C2`/`H`/`B2` or judged `F`) and scores both presentation orders to control position bias.
  - Ties are dropped from the sign test, and the tie rate is always reported.

### 8.3 Exact Benchmark Power

*(Preserved verbatim from verified Paper v2.1.)*

Treating the **task** (never the $3N$ local draws) as the independent experimental unit, an **exact two-sided binomial sign test** against a 50% null ($\alpha = 0.05$, 80% power) requires:

| True Win Rate | Normal Approx. (v1.1) | Exact: first $n \ge 80\%$ | Exact: stays $\ge 80\%$ |
| ---: | ---: | ---: | ---: |
| 75% | 29 | **30** | **35** |
| 70% | 47 | **49** | **54** |
| 65% | 85 | **90** | **97** |
| 60% | 194 | **199** | **210** |

Exact binomial power exhibits a sawtooth profile as discrete critical counts jump. At $n = 36$, two-sided significance ($p < 0.05$) requires **$\ge 25/36$ wins** ($p = 0.0288$; `24/36` yields $p = 0.0653$), giving 83.3% power at a true 75% win rate.

### 8.4 Pre-Registered Screening and Go/Kill Gate

**Stage A — Calibration & Screening (12–18 tasks, 4–6 per domain; core arms human-rated, ablations auto-scored).** *Pre-Stage-A Dev Check:* before Stage A begins, run the `D9a` cheap-vs-flagship extraction fidelity check and tune clustering threshold $\tau$ via boundary pairs on held-out dev tasks outside Stage A. Stop and redesign during Stage A if either holds:
- Fuzzy's **top-10 capped `1A-U`** problem-level missing-constraint recall exceeds the designated primary single-call comparator **`Frontier 1-shot Creative` (Arm C2)** (likewise capped at top 10) by **$< 5\text{ pp}$** *(Local C1 is logged diagnostically without adding a second independent Stage A kill gate)*.
- Fuzzy's Frankenstein defect rate is strictly higher than—or fails to beat—`Same-Pool Chair`'s (`Arm D`, chaired by flagship `D9b`) whenever `Arm D` exhibits $>0$ Frankenstein defects *(if both Fuzzy and `Arm D` produce `0` Frankenstein defects across Stage A, the Frankenstein check is treated as **inconclusive**, never an automatic failure)*.

Stage A also benchmarks `A1` vs. `A2`, `Arm B2` (Opt-In Frontier Council 7-State calibration), and **`Arm H_24` / `Arm H_eq`**, runs the exploratory double-blind $H_{\text{tail}}$ ($N_F=1,2$) diagnostic (random verified member, Pool Share paired with Discovery Share), audits `D13` clustering error rates on a **random/stratified pair sample** (+ 10% Variation Note member-grounding audit) and balanced-accuracy stylometry, evaluates the revisit triggers for D1, D6, and D8 (including whether local `T=1.1` defect rates trigger the lower-temperature fallback), calibrates the $\bar{H}^*_{\text{within}} = 0.50$ threshold (D10), and measures the Arm G (*Verified Diverse Shortlist*) delta. Because 12–18 tasks carry high sampling variance (at $n=12\text{–}18$, a true $+15\text{ pp}$ discovery advantage still falls within `10 pp` `32–44%` of the time), hard `D0` and `D5` kill triggers are evaluated in **Stage B** (or triggered in Stage A only if the **upper 80% confidence bound** of Fuzzy's advantage falls below `10 pp`). Stage B primary comparisons remain **single-pass** (two-pass Pass 1 → Pass 2 experiments provide identical locked `1A-U` constraints to comparator arms and count Pass 1 cost).

*Rationale for 5 pp:* Simulating 60 paired stripped constraints with 30% discordance (ignoring task clustering, so optimistic), a 10 pp threshold rejects a true 10 pp advantage 45.3% of the time, whereas a 5 pp threshold passes a true 15 pp advantage 94.5% of the time while admitting a true 0 pp gap 27.7% of the time.

**Stage B — Decisive Blind A/B Screening (36 tasks, Fixed-Sequence Test).**
- **Body non-inferiority floor (vs. `Frontier Base`, Arm A2):** Fuzzy's top-ranked Body Spark must win **$\ge 15/36$** decisive comparisons against **`Frontier Base` (Arm A2)** (passes 87.9% at true 50% parity, 25.0% at true 35%; parity vs. `Local Base T=0` A1 is also reported). If Fuzzy's curated Body loses systematically to simply asking the frontier model once, D0 fails.
- **Fixed-sequence primary superiority gate (FWER controlled at $\alpha = 0.05$ without splitting $\alpha$):**
  1. **Step 1 (vs. `Flagship-Chaired Council 3×1`, Arm B):** gate on exact integer win counts:
     - **$\le 19/36$ wins ($< 55\%$) → KILL / REDESIGN**
     - **$20\text{–}24/36$ wins → EXPAND** to `90` or `100` total tasks, requiring **$\ge 56/90$** or **$\ge 62/100$** cumulative wins to advance (adjusting for the interim look at `36` so total one-sided false-pass risk stays $\le 2.5\%$), or narrow Fuzzy to its winning domains
     - **$\ge 25/36$ wins ($\ge 69.4\%$, two-sided $p = 0.029 < 0.05$) → PASS Step 1**
  2. **Step 2 (vs. `Frontier 1-shot Creative`, Arm C2 — tested at $\alpha = 0.05$ ONLY if Step 1 passes):** apply the identical integer gate ($\ge 25/36$ → **ADVANCE** to Phase 2; `20–24` → **EXPAND** with **$\ge 56/90$** or **$\ge 62/100$** cumulative wins; $\le 19$ → **KILL / REDESIGN**). Compare measured API cost and Verified Discovery Rate directly against **`Arm H_24`** (flagship 24-sample rival) and `Arm H_eq`.

Exact operating characteristics at $n = 36$:

| True Win Rate | `KILL` ($\le 19$) | `EXPAND` ($20\text{–}24$) | `ADVANCE` ($\ge 25$) |
| ---: | ---: | ---: | ---: |
| 50% | 69.1% | 29.4% | 1.4% |
| 55% | 45.8% | 48.6% | 5.6% |
| 60% | 23.6% | 60.2% | 16.2% |
| 65% | 8.8% | 55.5% | 35.6% |
| 70% | 2.2% | 36.9% | 60.9% |
| 75% | 0.3% | 16.4% | 83.3% |

Because `EXPAND` is the modal outcome for true win rates between 55% and 65%—and even a true 70% winner falls into `EXPAND` 36.9% of the time—Stage B serves as a **screening gate** rather than a hair-trigger automatic kill. Note also that `83.3%` power at a true 75% win rate applies to **each individual step**; passing *both* sequential gates (`Step 1` and `Step 2`) has approximately **`69.4%` joint probability** under independence (before applying the Body non-inferiority floor).

---

## 9. Cross-Frontier Synthesis & Revisitable Decision Log

Every architectural decision records its dissent, status, and an explicit empirical revisit trigger. Decisions **D0–D11** remain **RATIFIED** (with targeted v2.2.2 amendments to **D0** and **D9**); decisions **D12–D15** incorporate all converged findings from three independent audit rounds (`R1`, `R2`, `R3`) and are **FROZEN AT v2.2.2 FOR OWNER RATIFICATION & `v0.3` IMPLEMENTATION**.

| ID | Topic | Dissent | Recorded Decision (Date) | Revisit Trigger |
| :--- | :--- | :--- | :--- | :--- |
| **D0** | Core Hypothesis (Local Creative Exploration × Frontier Judgment) | Frontier multi-sample ensembles are cost-prohibitive; cheap extraction shrinks `Arm H_eq` to 0–3 draws, making `Arm H_24` the meaningful quality bar | **RATIFIED & AMENDED (2026-12-27, v2.2.2):** Position Fuzzy around high-capability open-weight **local LLMs** running at near-zero marginal cost as temperature-varied localized creative thinkers (`3 × N`), curated asymmetrically by deterministic `V0`/`V1` verifiers, cheap/local extraction (`D9a`), and bounded flagship judgment (`D9b`) | Stage B (or Stage A upper 80% CI bound $< 10\text{ pp}$): `Frontier 1-shot Creative` (C2), `Arm H_eq`, **or `Arm H_24` (~$2 flagship 24-sample rival)** matches or beats Fuzzy's Verified Discovery Rate & decision utility (reframing local value prop to privacy/offline use), OR Body fails A2 non-inferiority ($< 15/36$) |
| **D1** | Prompt quality & omitted constraints | Automated constraint extraction vs. risk of silently rewriting prompts | **RATIFIED — Option A + C (2026-12-21):** verbatim hard-constraint lint + optional `3×2` local Scout; never rewrite the sampler prompt; `--no-scout` for blind benchmarks | Scout misses $>30\%$ of stripped constraints in Stage A, or adds $>25\%$ false alarms |
| **D2** | Clustering vs. singleton preservation | Risk of over-merging incompatible designs vs. drowning users in cosmetic near-duplicates | **RATIFIED — Hard-axis partition + complete linkage (2026-12-21):** split strictly on `hard` axes, complete-linkage cluster `soft` axes, keep viable singletons *(extended by proposed D13)* | Manual pair audit shows $>15\%$ false merges or $>25\%$ cosmetic-only over-splits |
| **D3** | Code clustering representation | AST edit distance vs. behavioral tests vs. embeddings | **RATIFIED — Hard axes primary + behavioral tests (2026-12-21):** AST distance descriptive only | AST drift correlates strongly with hidden-test pass/fail in Stage A |
| **D4** | Fixed pool vs. adaptive sampling | Immediate adaptive expansion vs. local VRAM swap cost on single GPU | **RATIFIED — Single-load fixed pool in Phase 1 (2026-12-21):** run one local model fully before swapping; slice `6/12/18/24` offline; defer adaptive expansion to Phase 2 | Passing Stage B `ADVANCE` gate, or multi-GPU hardware removing swap cost |
| **D5** | Product framing & baselines | "Better single answer" vs. "missing-spec detector" vs. "creative tail" | **RATIFIED — Body + Surviving Tail (2026-12-21):** benchmark against local & frontier arms (capped $\le 5$ candidates, uniform `V0`/`V1`) on Body non-inferiority vs. A2 + denominator-fair Verified Discovery Rate; multi-page viewer + F3D `.glb`/`.stl` | Stage B (or Stage A upper 80% CI bound $< 10\text{ pp}$): `Frontier 1-shot Creative` (C2) matches Fuzzy's Verified Discovery Rate |
| **D6** | 4-tier ladder (`tail` at $T = 1.10$) | Original 3 tiers (`0.2/0.7/0.95`); $0.95$ remains colder than native $T=1.0$ | **RATIFIED — 4-tier ladder (2026-12-25):** `low` 0.20, `mid` 0.70, `high` 0.95, `tail` 1.10 (no/loose `min_p`, excluded from prevalence & consensus, eligible for `V0`/`V1` Surviving Tail) | Stage A temperature ablation: $Y_{1.1} < Y_{1.0}$, or local `tail` defect rate (fails `V0`/`V1` or incoherent) $>40\%$ |
| **D7** | Scoring (replaces $S_c$) | v1.1 weighted tiers `0.40/0.45/0.15` into one mean (3.34× minority understatement; `100/0/0` vs. `33/33/33` ambiguity) | **RATIFIED (2026-12-25):** Default marker $D_m$ + Prevalence $\hat{\pi}_{m,c}$ (Wilson CI) + Consensus Count $C_c \in \{0,\dots,M\}$ + $\pm 10\text{ pp}$ Merit tie rule (§4.4) | Revisit weights or tie-band width after Stage A calibration |
| **D8** | Tier allocation (`2/4/8/10` + fallback) | Discovery `2/4/8/10` maximizes minority discovery (`20.8` vs. `15.3` eff. draws); Balanced `4/8/8/4` gives 16 vs. 12 `mid+high` draws and lower `tail` exposure | **RATIFIED (2026-12-25):** Start with nested Discovery `2/4/8/10` (unit `1/1/2/2` at $N=6$, §3.2–3.4), with explicit nested fallback to Balanced `4/8/8/4` (`1/2/2/1` unit) if empirical distributions or defect rates push back | Stage A shows $Y_{1.1} < Y_{1.0}$ or `tail` defect rate $>40\%$ → fall back to Balanced `4/8/8/4`; uniform $T=1.0$ matches ladder → drop ladder |
| **D9** | Axis schema freeze & split Extractor (`D9a`) vs. Flagship Judge (`D9b`) | Rotating local extractors confounded extractor bias with inter-model drift; overloading one "frontier judge" term blurred cheap extraction with flagship chairing of Arms B/D | **RATIFIED & AMENDED (2026-12-27, v2.2.2):** Separate **D9a Structured Extractor** (fast inexpensive frontier tier or air-gapped local; freezes $\le 12$ §6 axes/values from 9 samples while keeping clustering values open; audited vs. flagship on dev tasks *before* Stage A) from **D9b Flagship Judge / Chair** (always chairs comparator Arms `B` and `D` and runs `V2` critic / borderline tie-breaks) + normalized verbatim quote grounding + 10% audit (§5) | Dev-task audit before Stage A shows cheap `D9a` disagrees with flagship `D9b` on $>15\%$ of values or loses $>10\%$ of minority ideas / hard constraints |
| **D10** | Agreement & Divergence Map statistics | Pooled plug-in entropy with unstratified permutation and no FDR/missingness control; framing Agreement Core vs. Disagreement splits | **RATIFIED (2026-12-25):** Dual **Agreement Map** (primary axis-level Consensus Core) + optional **Disagreement / Open Decisions** view; `mid+high` only, $\ge 4$ stated draws/model, Miller–Madow, within-tier permutation ($B=999$), BH FDR $q=0.10$, missingness permutation + full-support JSD / $>30\%$ Reporting Asymmetry operative guard (§6) | Stage A calibration of the $\bar{H}^*_{\text{within}} = 0.50$ threshold |
| **D11** | v2.1 Peer-Review Lock: Open Discovery, Joint Feasibility, De-Confounded Arms & Seed Rule | Schema freeze risks 87.5% blind spot; marginal Agreement Core risks Condorcet infeasibility; frontier judge confounds Council; `T=0.2` aborts bias diversity | **RATIFIED (2026-12-25):** Parallel **Open Discovery Track** for `V0`/`V1` `schema_gap` candidates (§5); mandatory **Joint-Feasibility Check** on Consensus Core (§6.1); **Frontier-Chaired Council (Arm B)** + **Arm H (`1×24` + Equal-Dollar)** + $\le 5$ uniform `V0`/`V1` cap + always-independent A/B judge + fixed-sequence Stage B gate (§8); warn-only `low`/`mid` seed collisions and hard-abort only on $\ge 3$ identical distinct-seed draws at $T \ge 0.95$ (§5) | Revisit after Stage A/B empirical data is collected |
| **D12** | Two-Step Blind Clustering, `T=0` Local Council, & Opt-In Frontier Council | Naive joint clustering contaminates Fuzzy's clusters via complete-linkage order; counting Council items in `N` hides rare Sparks; always-on Frontier Council breaks local economics | **READY FOR RATIFICATION (v2.2.2, 2026-12-27):** Cluster anonymized **Fuzzy-only** proposals first to freeze Sparks & exact Fuzzy-only $N_F$ (Chairman never votes) → blindly map **Local Council (`T=0.0`, default, \$0 API)** and **opt-in Frontier Council (`T=0.0`)** onto frozen Sparks (or create `N_F=0` Council-Only Sparks) in one 100%-blind deck; track all **7** presence states and within-task **Council-Residual Enrichment** (§5.1) | Stage A balanced-accuracy stylometric audit $>0.70$, `T=0.0` local truncation rate $>20\%$, OR Frontier Council API spend exceeds budget when opted in |
| **D13** | Universal Two-Stage `1A (Design FOR)` / `1B (Design TO)` Deterministic Spark Clustering | Closed 9-sample veto fails on rare `other` ideas; embedding pre-dedup bypasses veto; SciPy rejects `inf`; boundary-only pair audits trip false alarms | **READY FOR RATIFICATION (v2.2.2, 2026-12-27):** Exact-text dedup only (carrying `parent_ids`) → atomic decomposition ($1 \le K_r \le 5$, `depends_on`/`applicability` [24]) → split **`1A-U` (universal, top-10 capped recall)** vs. **`1A-C` (conditional)** → deterministic **local embeddings + Gower + open-value Python Veto (`other != other`, finite `VETO_DISTANCE=10.0`, $\tau<1.0$) + complete-linkage** → **$\le 1$ vote/Fuzzy draw** (disable §6 JSD when $K_r > 1$) → deterministic **extractive lead** (up to 6–10 sentences, shorter cards allowed) + member-cited **Variation Note** [23, 25] (§5.2) | Dev boundary pairs calibrate $\tau$ first; Stage A **random/stratified pair sample** shows $>15\%$ false merges or $>25\%$ cosmetic over-splits, or Variation Note audit shows $>5\%$ ungrounded claims |
| **D14** | Exploratory $H_{\text{tail}}$ ($N_F=1,2$) Diagnostic & Guarded Multi-Run Pooling | Stage A (`12–18` tasks) is underpowered for a formal $H_{\text{tail}}$ kill test; `#1` medoid biases $N_F \ge 2$ over singletons; Discovery Share needs Pool Share context; pooling mismatched prompts corrupts validity | **READY FOR RATIFICATION (v2.2.2, 2026-12-27):** Default UI sort $N_F$ Highest → Lowest (+ 1-click *Rare First* toggle); Stage A $H_{\text{tail}}$ shows a **random verified member** in identical normalized extractive format with provenance, $N_F$, and Variation Notes hidden, reporting **Discovery Share paired with Pool Share**, **Value/Minute**, and within-task permutation CI stratified by `V0`/`V1`; multi-run **Exploratory Pooled Mode** blocks mismatched `prompt_sha256`/constraints by default, re-runs cheap `V0`/`V1` on override, displays per-run ratings, and imports old notes as unconfirmed observations (§5.3, §8.2) | Stage A Discovery Share (vs. Pool Share) + Value/Minute analysis supports promoting *Rare First* or adjusting default Spark ordering |
| **D15** | Ideation-Only Boundary & Confirmed Human-Override Concept Briefs | Hardcoded build/Forge playbooks pollute a public ideation tool; auto-electing any comment risks promoting rejection notes as authoritative instructions | **READY FOR RATIFICATION (v2.2.2, 2026-12-27):** Stop Fuzzy cleanly at a portable **Concept Brief (`.md`)**; separate **Observation / Reject** vs. **Nominated (Draft Note)** vs. **Confirmed for Development** so only confirmed human direction enters **Section 1: Confirmed Human Direction & Overrides (Authoritative)** above verbatim Spark, `1A-U`/`1A-C` parameters, and High-Rated Runner-Ups ($\ge 4$); decouple downstream build sheets outside Fuzzy (§5.4) | User feedback indicates portable Concept Briefs require structured JSON export alongside `.md` for downstream automation |

---

## 10. References

1. Wang, X., Wei, J., Schuurmans, D., Le, Q., Chi, E., Narang, S., Chowdhery, A., & Zhou, D. (2022). *Self-Consistency Improves Chain of Thought Reasoning in Language Models*. arXiv:2203.11171. https://arxiv.org/abs/2203.11171
2. Wang, J., Wang, J., Athiwaratkun, B., Zhang, C., & Zou, J. (2024). *Mixture-of-Agents Enhances Large Language Model Capabilities*. arXiv:2406.04692. https://arxiv.org/abs/2406.04692
3. Li, W., Lin, Y., Xia, M., & Jin, C. (2026). *Rethinking Mixture-of-Agents: Is Mixing Different Large Language Models Beneficial?* Transactions on Machine Learning Research. arXiv:2502.00674. https://arxiv.org/abs/2502.00674
4. Karpathy, A. (2025). *LLM Council* (open-source repository). https://github.com/karpathy/llm-council
5. Farquhar, S., Kossen, J., Kuhn, L., & Gal, Y. (2024). *Detecting hallucinations in large language models using semantic entropy*. Nature, 630, 625–630. https://doi.org/10.1038/s41586-024-07421-0
6. Kossen, J., Han, J., Razzak, M., Schut, L., Malik, S., & Gal, Y. (2024). *Semantic Entropy Probes: Robust and Cheap Hallucination Detection in LLMs*. arXiv:2406.15927. https://arxiv.org/abs/2406.15927
7. Brown, B., Juravsky, J., Ehrlich, R., Clark, R., Le, Q. V., Ré, C., & Mirhoseini, A. (2024). *Large Language Monkeys: Scaling Inference Compute with Repeated Sampling*. arXiv:2407.21787. https://arxiv.org/abs/2407.21787
8. Chen, B., Zhang, F., Nguyen, A., Zan, D., Lin, Z., Lou, J.-G., & Chen, W. (2022). *CodeT: Code Generation with Generated Tests*. arXiv:2207.10397. https://arxiv.org/abs/2207.10397
9. Li, Y., Choi, D., Chung, J., Kushman, N., Schrittwieser, J., Leblond, R., et al. (2022). *Competition-Level Code Generation with AlphaCode*. Science, 378(6624), 1092–1097. https://doi.org/10.1126/science.abq1158
10. Wang, T., Liu, Z., Chen, Y., Light, J., Liu, W., Chen, H., Zhang, X., & Cheng, W. (2025). *On the Effect of Sampling Diversity in Scaling LLM Inference*. arXiv:2502.11027. https://arxiv.org/abs/2502.11027
11. Jiang, L., Chai, Y., Li, M., Liu, M., Fok, R., Dziri, N., Tsvetkov, Y., Sap, M., Albalak, A., & Choi, Y. (2025). *Artificial Hivemind: The Open-Ended Homogeneity of Language Models (and Beyond)*. NeurIPS 2025. arXiv:2510.22954. https://arxiv.org/abs/2510.22954
12. Lin, J. (1991). *Divergence Measures Based on the Shannon Entropy*. IEEE Transactions on Information Theory, 37(1), 145–151. https://doi.org/10.1109/18.61115
13. Wilson, E. B. (1927). *Probable Inference, the Law of Succession, and Statistical Inference*. Journal of the American Statistical Association, 22(158), 209–212. https://doi.org/10.1080/01621459.1927.10502953
14. Kim, E. M., Garg, A., Peng, K., & Garg, N. (2025). *Correlated Errors in Large Language Models*. Proceedings of ICML 2025, PMLR 267, 30038–30066. arXiv:2506.07962. https://arxiv.org/abs/2506.07962
15. Zhang, J., Yu, S., Chong, D., Sicilia, A., Tomz, M. R., Manning, C. D., & Shi, W. (2026). *Verbalized Sampling: How to Mitigate Mode Collapse and Unlock LLM Diversity*. Proceedings of ICML 2026, PMLR 306, 160073–160152. arXiv:2510.01171. https://arxiv.org/abs/2510.01171
16. Chen, X., Aksitov, R., Alon, U., Ren, J., Xiao, K., Yin, P., Prakash, S., Sutton, C., Wang, X., & Zhou, D. (2023). *Universal Self-Consistency for Large Language Model Generation*. arXiv:2311.17311. https://arxiv.org/abs/2311.17311
17. Schaeffer, R., Kazdan, J., & Denisov-Blanch, Y. (2025). *Min-p, Max Exaggeration: A Critical Analysis of Min-p Sampling in Language Models*. arXiv:2506.13681. https://arxiv.org/abs/2506.13681
18. Renze, M., & Guven, E. (2024). *The Effect of Sampling Temperature on Problem Solving in Large Language Models*. Findings of EMNLP 2024, 7346–7356. arXiv:2402.05201. https://arxiv.org/abs/2402.05201
19. Miller, G. A. (1955). *Note on the bias of information estimates*. In H. Quastler (Ed.), *Information Theory in Psychology: Problems and Methods* (pp. 95–100). Free Press.
20. Benjamini, Y., & Hochberg, Y. (1995). *Controlling the False Discovery Rate: A Practical and Powerful Approach to Multiple Testing*. Journal of the Royal Statistical Society: Series B, 57(1), 289–300.
21. Gower, J. C. (1971). *A General Coefficient of Similarity and Some of Its Properties*. Biometrics, 27(4), 857–871.
22. Ma, K., Grandi, D., McComb, C., & Goucher-Lambert, K. (2024). *Exploring the Capabilities of Large Language Models for Generating Diverse Design Solutions*. arXiv:2405.02345. https://arxiv.org/abs/2405.02345
23. Si, C., Yang, D., & Hashimoto, T. (2024). *Can LLMs Generate Novel Research Ideas? A Large-Scale Human Study with 100+ NLP Researchers*. arXiv:2409.04109. https://arxiv.org/abs/2409.04109
24. Min, S., Krishna, K., Lyu, X., Lewis, M., Yih, W., Koh, P. W., Iyyer, M., Zettlemoyer, L., & Hajishirzi, H. (2023). *FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation*. Proceedings of EMNLP 2023. arXiv:2305.14251. https://arxiv.org/abs/2305.14251
25. Chiang, C.-H., & Lee, H. (2024). *Merging Facts, Crafting Fallacies: Evaluating the Contradictory Nature of Aggregated Factual Claims in Long-Form Generations*. Findings of ACL 2024. arXiv:2402.05629. https://arxiv.org/abs/2402.05629

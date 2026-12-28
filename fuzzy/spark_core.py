"""Fuzzy Spark Core v0.3 — stdlib-only core primitives for Fuzzy Paper v2.2.2.

Two-step Spark clustering: exact-text dedup, blind text normalization,
deterministic extractive leads, pure-Python TF-IDF embeddings,
open-value + schema_gap finite veto distance, complete-linkage
clustering, and 7-state residual classification.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

VETO_DISTANCE: float = 10.0

VALID_SOURCE_KINDS: set[str] = {
    "fuzzy",
    "local_council_draft",
    "local_council_synthesis",
    "frontier_council_draft",
    "frontier_council_synthesis",
}

RESIDUAL_STATES: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S5", "S6", "S7")

_STOPWORDS: set[str] = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "shall",
    "should", "may", "might", "can", "could", "of", "in", "to", "for",
    "on", "with", "at", "by", "from", "as", "into", "it", "its", "this",
    "that", "these", "those", "and", "or", "not", "no", "but", "if",
    "then", "than", "so", "we", "our",
}

_SKIP_LEAD_RE = re.compile(
    r"(?i)^(the main (friction|problem|challenge|goal|issue)"
    r"|to address|in order to|currently,|this proposal|here is|below is)"
)

# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass
class AtomicProposal:
    proposal_id: str
    run_id: str
    candidate_id: str
    parent_ids: list[tuple[str, str]] = field(default_factory=list)
    source_kind: str = "fuzzy"
    model_id: str = ""
    stratum: str = "mid"
    temperature: float = 0.7
    mechanism: str = ""
    raw_span: str = ""
    hard_values: dict[str, str] = field(default_factory=dict)
    soft_values: dict[str, Any] = field(default_factory=dict)
    schema_gaps: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    applicability: str = "universal"
    sizing: dict[str, Any] = field(default_factory=dict)
    verifier_tier: str = "V2"
    verified: bool = True
    score: float = 0.0
    prompt_revision: str = ""

    def __post_init__(self) -> None:
        if not self.parent_ids:
            self.parent_ids = [(self.run_id, self.candidate_id)]


@dataclass
class Parameter1A:
    param_id: str
    kind: str
    name: str
    description: str = ""
    attached_1b_attr: str = ""
    n_fuzzy_draws: int = 0
    member_parent_ids: list[tuple[str, str]] = field(default_factory=list)
    council_flags: dict[str, bool] = field(default_factory=dict)
    quotes: list[dict[str, str]] = field(default_factory=list)


@dataclass
class SparkCluster:
    spark_id: str
    n_fuzzy: int
    support_class: str
    residual_state: str
    council_flags: dict[str, bool]
    representative_parent: tuple[str, str]
    lead_text: str
    variation_notes: list[dict[str, str]] = field(default_factory=list)
    hard_attributes: dict[str, str] = field(default_factory=dict)
    schema_gaps: list[str] = field(default_factory=list)
    is_schema_gap_protected: bool = False
    scoped_sizing: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    conditional_1a_risks: list[dict[str, Any]] = field(default_factory=list)
    members: list[dict[str, Any]] = field(default_factory=list)
    proposal_ids: list[str] = field(default_factory=list)
    parent_ids: list[tuple[str, str]] = field(default_factory=list)
    fuzzy_parent_ids: list[tuple[str, str]] = field(default_factory=list)
    per_run_ratings: list[dict[str, Any]] = field(default_factory=list)
    concatenated_notes: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class SparkClusteringReport:
    mode: str
    tau: float
    w_emb: float
    sparks: list[SparkCluster] = field(default_factory=list)
    rare_fuzzy_spark_ids: list[str] = field(default_factory=list)
    council_only_spark_ids: list[str] = field(default_factory=list)
    params_1a_u: list[Parameter1A] = field(default_factory=list)
    params_1a_c: list[Parameter1A] = field(default_factory=list)
    state_counts: dict[str, int] = field(default_factory=dict)
    boundary_pairs: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    tie_breaker_log: list[dict[str, Any]] = field(default_factory=list)
    exact_dedup_groups: list[dict[str, Any]] = field(default_factory=list)
    pooling_warnings: list[str] = field(default_factory=list)
    jsd_disabled_reason: str = ""
    stats: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# 1. canonical_slug
# ---------------------------------------------------------------------------


def canonical_slug(value: Any) -> str:
    """Normalize *value* to a lowercase ``[a-z0-9_]`` slug.

    Returns ``"unstated"`` for empty or null-like inputs; ``"other"``
    is preserved verbatim.
    """
    if value is None:
        return "unstated"
    s = re.sub(r"[^a-z0-9]+", "_", str(value).lower().strip()).strip("_")
    if not s:
        return "unstated"
    low = s.replace("__", "_")
    if low in {"unstated", "none", "n_a", "na", "unknown", "null"}:
        return "unstated"
    return "other" if low == "other" else low


# ---------------------------------------------------------------------------
# 2. normalize_for_exact_dedup
# ---------------------------------------------------------------------------


def normalize_for_exact_dedup(text: str) -> str:
    """Whitespace-normalize *text* (case-sensitive, char-exact)."""
    return re.sub(r"\s+", " ", text or "").strip()


# ---------------------------------------------------------------------------
# 3. exact_text_deduplicate
# ---------------------------------------------------------------------------


def exact_text_deduplicate(
    items: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Group *items* by ``(source_kind, exact-text)``; merge within groups."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    order: list[tuple[str, str]] = []
    for item in items:
        sk = str(item.get("source_kind") or "fuzzy")
        raw = item.get("raw_text")
        raw_text = "" if raw is None else str(raw)
        key = (sk, normalize_for_exact_dedup(raw_text))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(item)

    deduped: list[dict[str, Any]] = []
    groups_out: list[dict[str, Any]] = []
    for key in order:
        members = groups[key]
        all_pids: set[tuple[str, str]] = set()
        for m in members:
            for p in m.get("parent_ids", []):
                all_pids.add((str(p[0]), str(p[1])))
            rid = m.get("run_id")
            cid = m.get("candidate_id")
            all_pids.add(
                (str(rid) if rid is not None else "",
                 str(cid) if cid is not None else ""),
            )
        rep = dict(members[0])
        rep["parent_ids"] = sorted(all_pids)
        deduped.append(rep)
        pids = sorted(all_pids)
        if len(pids) >= 2:
            groups_out.append(
                {"source_kind": key[0], "parent_ids": pids, "count": len(pids)},
            )
    return deduped, groups_out


# ---------------------------------------------------------------------------
# 4. normalize_blind_text
# ---------------------------------------------------------------------------


def normalize_blind_text(text: str) -> str:
    """Blind-normalize *text*: strip Chairman prefixes, markdown, lists."""
    if not text:
        return ""
    text = re.sub(
        r"(?im)^[ \t]*(?:as[ \t]+(?:the[ \t]+)?chairman[^:\n]*:"
        r"|chairman[ \t]+synthesis:|draft[ \t]+\d+[ \t]*:)[ \t]*",
        "", text,
    )
    out: list[str] = []
    for line in text.split("\n"):
        line = re.sub(r"^\s*#{1,6}\s*", "", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        line = re.sub(r"__(.+?)__", r"\1", line)
        line = line.replace("**", "").replace("__", "").replace("`", "")
        line = re.sub(r"^\s*(?:[-*]\s+|\d+\.\s+)", "", line)
        line = re.sub(r"[ \t]+", " ", line).strip()
        out.append(line)
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 5. extract_deterministic_lead
# ---------------------------------------------------------------------------


def extract_deterministic_lead(
    text: str,
    prompt_text: str = "",
    max_sentences: int = 8,
    max_chars: int = 1050,
) -> str:
    """Return an extractive lead from *text* after noise removal."""
    if max_sentences < 1:
        max_sentences = 1
    cleaned = normalize_blind_text(text or "")
    if not cleaned.strip():
        return ""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", cleaned)
    sentences = [s.strip() for s in sentences if s.strip()]
    if not sentences:
        return ""

    prompt_words = {
        w.lower() for w in re.findall(r"[a-z]+", (prompt_text or "").lower())
        if w.lower() not in _STOPWORDS and len(w) > 2
    }

    def _is_short_heading(s: str) -> bool:
        return len(s.split()) <= 4 and not re.search(r"[.!?]$", s)

    def _overlap_with_prompt(s: str) -> float:
        words = {
            w.lower() for w in re.findall(r"[a-z]+", s.lower())
            if w.lower() not in _STOPWORDS and len(w) > 2
        }
        if not words or not prompt_words:
            return 0.0
        return len(words & prompt_words) / len(words)

    substantive: list[str] = []
    at_leading = True
    for s in sentences:
        if at_leading:
            if _is_short_heading(s):
                continue
            if _SKIP_LEAD_RE.match(s):
                continue
            if prompt_words and _overlap_with_prompt(s) > 0.70:
                continue
            at_leading = False
        substantive.append(s)

    if not substantive:
        substantive = sentences[:1]

    result: list[str] = []
    total = 0
    for s in substantive:
        add = len(s) + (1 if result else 0)
        if total + add > max_chars and result:
            break
        result.append(s)
        total += add
        if len(result) >= max_sentences:
            break
    return " ".join(result) if result else sentences[0]


# ---------------------------------------------------------------------------
# 6. embed_texts_local
# ---------------------------------------------------------------------------


def embed_texts_local(texts: list[str]) -> list[dict[str, float]]:
    """Pure-Python L2-normalized sparse TF-IDF embeddings."""
    if not texts:
        return []
    n = len(texts)
    tokenized: list[list[str]] = []
    for t in texts:
        if not t:
            tokenized.append([])
            continue
        words = re.findall(r"[a-z]+", t.lower())
        content = [w for w in words if w not in _STOPWORDS]
        toks: list[str] = list(content)
        toks.extend(
            f"{words[i]}_{words[i + 1]}"
            for i in range(len(words) - 1)
            if not (words[i] in _STOPWORDS and words[i + 1] in _STOPWORDS)
        )
        for w in content:
            for j in range(len(w) - 3):
                toks.append(f"##{w[j : j + 4]}")
        tokenized.append(toks)

    df: Counter[str] = Counter()
    for toks in tokenized:
        df.update(set(toks))

    result: list[dict[str, float]] = []
    for toks in tokenized:
        if not toks:
            result.append({})
            continue
        tf: Counter[str] = Counter(toks)
        vec: dict[str, float] = {}
        for term, count in tf.items():
            idf = math.log(n / (1 + df.get(term, 0))) + 1.0
            vec[term] = count * idf
        norm = math.sqrt(sum(v * v for v in vec.values()))
        if norm > 0:
            vec = {k: v / norm for k, v in vec.items()}
        result.append(vec)
    return result


# ---------------------------------------------------------------------------
# 7. cosine_distance
# ---------------------------------------------------------------------------


def cosine_distance(vec_a: Any, vec_b: Any) -> float:
    """Cosine distance (``1 − cos_sim``) for dense sequences or sparse dicts.

    Zero vectors return ``1.0``; result is clamped to ``[0.0, 1.0]``.
    """
    if not vec_a or not vec_b:
        return 1.0
    if isinstance(vec_a, dict):
        a: dict[Any, float] = vec_a
    else:
        a = {i: v for i, v in enumerate(vec_a)}
    if isinstance(vec_b, dict):
        b: dict[Any, float] = vec_b
    else:
        b = {i: v for i, v in enumerate(vec_b)}
    common = set(a) & set(b)
    dot = sum(a[k] * b[k] for k in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0 or nb == 0:
        return 1.0
    return max(0.0, min(1.0, 1.0 - dot / (na * nb)))


# ---------------------------------------------------------------------------
# 8. compute_pair_distance
# ---------------------------------------------------------------------------


def compute_pair_distance(
    a: AtomicProposal,
    b: AtomicProposal,
    emb_a: Any,
    emb_b: Any,
    hard_axes: list[str],
    soft_axes: list[str],
    numeric_ranges: dict[str, float],
    w_emb: float = 0.55,
) -> tuple[float, "str | None"]:
    """Pairwise distance with schema-gap and open-value hard veto."""
    ga = {
        canonical_slug(x)
        for x in a.schema_gaps
        if canonical_slug(x) != "unstated"
    }
    gb = {
        canonical_slug(x)
        for x in b.schema_gaps
        if canonical_slug(x) != "unstated"
    }
    if bool(ga) != bool(gb) or (ga and gb and ga.isdisjoint(gb)):
        return (VETO_DISTANCE, "schema_gap_veto")

    all_hard = list(dict.fromkeys(
        hard_axes + list(a.hard_values.keys()) + list(b.hard_values.keys())
    ))
    for ax in all_hard:
        va = canonical_slug(a.hard_values.get(ax, ""))
        vb = canonical_slug(b.hard_values.get(ax, ""))
        if va != "unstated" and vb != "unstated":
            if va != vb or va == "other" or vb == "other":
                return (VETO_DISTANCE, f"hard_veto:{ax}")

    d_emb = cosine_distance(emb_a, emb_b)

    sim_pairs: list[float] = []
    for ax in soft_axes:
        va = a.soft_values.get(ax)
        vb = b.soft_values.get(ax)
        if va is None or vb is None:
            continue
        if isinstance(va, (int, float)) and not isinstance(va, bool) and isinstance(vb, (int, float)) and not isinstance(vb, bool):
            rng = numeric_ranges.get(ax, 0.0)
            sim_pairs.append(1.0 - min(abs(float(va) - float(vb)) / rng, 1.0) if rng > 0 else (1.0 if va == vb else 0.0))
        else:
            ca = canonical_slug(str(va))
            cb = canonical_slug(str(vb))
            if ca == "unstated" or cb == "unstated":
                continue
            if ca == "other" or cb == "other":
                sim_pairs.append(0.0)
            else:
                sim_pairs.append(1.0 if ca == cb else 0.0)

    all_stated_hard = list(dict.fromkeys(
        list(a.hard_values.keys()) + list(b.hard_values.keys())
    ))
    for ax in all_stated_hard:
        va = a.hard_values.get(ax, "")
        vb = b.hard_values.get(ax, "")
        if not va or not vb:
            continue
        ca = canonical_slug(va)
        cb = canonical_slug(vb)
        if ca == "unstated" or cb == "unstated":
            continue
        if ca == "other" or cb == "other":
            sim_pairs.append(0.0)
        else:
            sim_pairs.append(1.0 if ca == cb else 0.0)

    if not sim_pairs:
        return (d_emb, None)
    d_gower = 1.0 - sum(sim_pairs) / len(sim_pairs)
    dist = max(0.0, min(1.0, w_emb * d_emb + (1.0 - w_emb) * d_gower))
    return (dist, None)


# ---------------------------------------------------------------------------
# 9. complete_linkage_cluster
# ---------------------------------------------------------------------------


def complete_linkage_cluster(
    n: int,
    dist_matrix: list[list[float]],
    tau: float,
) -> list[list[int]]:
    """Agglomerative complete-linkage clustering.

    Raises :class:`ValueError` on invalid *tau*, wrong matrix shape,
    or non-finite distance values.
    """
    if not (0.0 <= tau < 1.0):
        raise ValueError(f"tau must be in [0.0, 1.0), got {tau}")
    if len(dist_matrix) != n:
        raise ValueError(
            f"dist_matrix rows ({len(dist_matrix)}) != n ({n})"
        )
    for i in range(n):
        if len(dist_matrix[i]) != n:
            raise ValueError(f"dist_matrix row {i} has wrong column count")
        for j in range(n):
            val = dist_matrix[i][j]
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(
                    f"dist_matrix[{i}][{j}]={val!r} is not numeric"
                )
            if not math.isfinite(val):
                raise ValueError(
                    f"dist_matrix[{i}][{j}]={val} is not finite"
                )
    if n == 0:
        return []

    clusters: list[list[int]] = [[i] for i in range(n)]
    merged = True
    while merged:
        merged = False
        best: tuple[float, tuple, tuple] | None = None
        best_i = best_j = -1
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                max_d = max(
                    dist_matrix[a][b]
                    for a in clusters[i]
                    for b in clusters[j]
                )
                key = (max_d, tuple(sorted(clusters[i])), tuple(sorted(clusters[j])))
                if max_d <= tau and (best is None or key < best):
                    best = key
                    best_i, best_j = i, j
        if best is not None:
            new_cl = clusters[best_i] + clusters[best_j]
            clusters = [
                c for k, c in enumerate(clusters) if k not in (best_i, best_j)
            ]
            clusters.append(new_cl)
            merged = True

    return sorted([sorted(c) for c in clusters])


# ---------------------------------------------------------------------------
# 10. classify_residual_state
# ---------------------------------------------------------------------------


def classify_residual_state(
    in_local_council: bool,
    in_frontier_council: bool,
    in_fuzzy: bool,
) -> str:
    """Map three boolean flags to a 7-state residual label.

    ``(F, F, F)`` raises :class:`ValueError`.
    """
    table: dict[tuple[bool, bool, bool], str] = {
        (True, True, True): "S1",
        (False, True, True): "S2",
        (False, False, True): "S3",
        (False, True, False): "S4",
        (True, False, True): "S5",
        (True, True, False): "S6",
        (True, False, False): "S7",
    }
    key = (in_local_council, in_frontier_council, in_fuzzy)
    if key not in table:
        raise ValueError(
            f"No residual state for ({in_local_council}, "
            f"{in_frontier_council}, {in_fuzzy})"
        )
    return table[key]

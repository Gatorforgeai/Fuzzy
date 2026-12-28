"""Fuzzy v0.3 proposal extraction (FUZZY-UI-01 / Wave 1B-Extract).

Stdlib-only helpers for:
- zero-API heuristic atomic proposal extraction and 1A-U/1A-C constraint harvesting,
- D9a source-blind JSON extraction message building and parsing,
- multi-run pooling compatibility gating (prompt_sha256 / hard_constraints),
- deterministic blind H_tail member selection.
"""
from __future__ import annotations

import json
import random
import re
from typing import Any

try:
    from fuzzy.spark_core import (
        AtomicProposal,
        SparkCluster,
        canonical_slug,
        extract_deterministic_lead,
        normalize_blind_text,
    )
except ImportError:  # pragma: no cover - direct/standalone module execution
    from spark_core import (
        AtomicProposal,
        SparkCluster,
        canonical_slug,
        extract_deterministic_lead,
        normalize_blind_text,
    )


_SECTION_SPLIT_RE = re.compile(
    r"(?im)^[ \t]*(?:#{1,3}\s*(?:feature|idea|proposal|option|alternative|hypothesis)\s*\d+"
    r"|ALTERNATIVE\s+\d+\s*:)"
)

_SIZING_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*"
    r"(ms|s|sec|secs|seconds|min|mins|minutes|mm|cm|m|in|inch|inches|"
    r"g|kg|lb|lbs|%|px|gb|mb|kb|hz|khz|mhz|w|v|a|deg|c|f)"
    r"(?:\b|(?=\s|$|[.,;:)\]}%]))",
    re.IGNORECASE,
)

_MD_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
_BULLET_RE = re.compile(r"^\s*(?:[-*+\u2022]|\d+[.)]|\(?\d+\))\s+(.+?)\s*$")

_HEADING_KEYWORDS: tuple[str, ...] = (
    "constraint",
    "risk",
    "failure",
    "edge case",
    "limitation",
    "assumption",
    "tradeoff",
    "hazard",
)

_CONDITIONAL_KEYWORDS: tuple[str, ...] = (
    "fdm",
    "carbon",
    "aluminum",
    "hybrid",
    "sqlite",
    "cloud",
    "truss",
    "plate",
    "steel",
    "plastic",
    "gpu",
    "wasm",
    "offline",
    "sync",
)

_CONDITIONAL_RE = re.compile(
    r"\b(?:" + "|".join(_CONDITIONAL_KEYWORDS) + r")\w*",
    re.IGNORECASE,
)

_SCHEMA_INSTRUCTION = (
    "Return ONLY a single strict JSON object with no prose and no code fences. "
    "Required shape: "
    '{"design_for_parameters": [{"kind": "1A-U" or "1A-C", "name": string, '
    '"description": string, "attached_1b_attr": string, "quote": string}], '
    '"proposals": [{"mechanism": string, "raw_span": string, "hard_values": {}, '
    '"soft_values": {}, "schema_gaps": [], "depends_on": [], '
    '"applicability": "universal", "sizing": {}}]}. '
    'Use kind "1A-C" only for conditional constraints tied to a stated hard attribute; '
    'otherwise use "1A-U". Extract atomic, self-contained design proposals. '
    "Do not mention provenance, model identity, or Chairman headers."
)


def _normalize_max_k(max_k: Any) -> int:
    try:
        return max(1, int(max_k))
    except (TypeError, ValueError):
        return 1


def _coerce_float(value: Any, default: float) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _str_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple, set)):
        return []
    result: list[str] = []
    for entry in raw:
        if entry is None:
            continue
        text = str(entry).strip()
        if text:
            result.append(text)
    return result


def _item_provenance(item: dict[str, Any]) -> dict[str, Any]:
    source = item if isinstance(item, dict) else {}
    run_id = str(source.get("run_id") or "")
    candidate_id = str(source.get("candidate_id") or "")

    parent_ids: list[tuple[str, str]] = []
    raw_parents = source.get("parent_ids")
    if isinstance(raw_parents, (list, tuple)):
        for entry in raw_parents:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                parent_ids.append((str(entry[0]), str(entry[1])))
    if not parent_ids:
        parent_ids = [(run_id, candidate_id)]

    verified_raw = source.get("verified", True)
    verified = True if verified_raw is None else bool(verified_raw)

    return {
        "run_id": run_id,
        "candidate_id": candidate_id,
        "parent_ids": parent_ids,
        "source_kind": str(source.get("source_kind") or "fuzzy"),
        "model_id": str(source.get("model_id") or ""),
        "stratum": str(source.get("stratum") or "mid"),
        "temperature": _coerce_float(source.get("temperature"), 0.7),
        "verified": verified,
        "verifier_tier": str(source.get("verifier_tier") or "V2"),
        "score": _coerce_float(source.get("score"), 0.0),
        "prompt_revision": str(source.get("prompt_revision") or ""),
        "schema_gaps": _str_list(source.get("schema_gaps")),
    }


def _split_axes(
    item: dict[str, Any],
    hard_axes: list[str],
    soft_axes: list[str],
) -> tuple[dict[str, str], dict[str, Any]]:
    axes = item.get("axes")
    if not isinstance(axes, dict) or not axes:
        decision_vector = item.get("decision_vector")
        if isinstance(decision_vector, dict):
            axes = decision_vector
    if not isinstance(axes, dict):
        axes = {}

    hard_set = {str(axis) for axis in hard_axes}

    hard_values: dict[str, str] = {}
    soft_values: dict[str, Any] = {}
    for key, value in axes.items():
        key_text = str(key)
        if key_text in hard_set:
            if value is None:
                continue
            hard_values[key_text] = value if isinstance(value, str) else str(value)
        else:
            soft_values[key_text] = value
    return hard_values, soft_values


def _extract_title(span: str) -> str:
    for line in str(span or "").splitlines():
        candidate = line.strip().strip("#*").strip()
        candidate = re.sub(r"\s+", " ", candidate)
        if candidate:
            return candidate[:120].strip()
    return ""


def _first_sentence(text: str) -> str:
    clean = re.sub(r"\s+", " ", str(text or "").strip())
    if not clean:
        return ""
    match = re.search(r"(?<=[.!?])\s+", clean)
    if match:
        clean = clean[: match.start()]
    return clean.strip()


def _mechanism_for_span(span: str) -> str:
    text = str(span or "")
    stripped = text.strip()
    if not stripped:
        return ""
    title = _extract_title(stripped)
    lead = extract_deterministic_lead(stripped, max_sentences=2, max_chars=260)
    sentence = _first_sentence(lead).lstrip("#*").strip()
    if title and sentence:
        title_low = title.lower()
        sentence_low = sentence.lower()
        if title_low in sentence_low:
            return sentence
        if sentence_low in title_low:
            return title
        return f"{title} \u2014 {sentence}"
    if title:
        return title
    if sentence:
        return sentence
    return stripped.splitlines()[0].strip()[:120]


def _split_spans(raw_text: str, max_k: int) -> list[str]:
    text = str(raw_text or "")
    if not text.strip():
        return [text]
    matches = list(_SECTION_SPLIT_RE.finditer(text))
    if len(matches) < 2:
        return [text]

    starts = [match.start() for match in matches]
    preamble = text[: starts[0]].strip()
    spans: list[str] = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(text)
        chunk = text[start:end].strip()
        if chunk:
            if not spans and preamble:
                chunk = f"{preamble}\n\n{chunk}"
            spans.append(chunk)
    if not spans:
        return [text]
    return spans[:max_k]


def _extract_sizing(span: str) -> dict[str, str]:
    sizing: dict[str, str] = {}
    seen: set[tuple[str, str]] = set()
    for match in _SIZING_RE.finditer(str(span or "")):
        value = match.group(1)
        unit = match.group(2).lower()
        pair = (unit, value)
        if pair in seen:
            continue
        seen.add(pair)
        if len(sizing) >= 6:
            break
        sizing[f"{unit}_{len(sizing) + 1}"] = value
    return sizing


def _heading_text(line: str) -> str | None:
    raw = str(line or "")
    stripped = raw.strip()
    if not stripped:
        return None
    md = _MD_HEADING_RE.match(raw)
    if md:
        text = md.group(1).strip().strip("*#").strip()
        return text or None
    if stripped.endswith(":"):
        text = stripped.rstrip(":").strip().strip("*#").strip()
        if text and len(text) <= 120:
            return text
        return None
    if stripped.startswith("**") and stripped.endswith("**") and len(stripped) > 4:
        text = stripped.strip("*").strip()
        return text or None
    if _BULLET_RE.match(raw) is None and len(stripped) <= 120:
        if not stripped.endswith((".", "!", "?")):
            text = stripped.strip("*#").strip()
            if text and any(keyword in text.lower() for keyword in _HEADING_KEYWORDS):
                return text
    return None


def _split_label(text: str) -> tuple[str, str]:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return "", ""
    if ":" in clean:
        head, tail = clean.split(":", 1)
        head = head.strip().strip("*#").strip()
        tail = tail.strip()
        if head and tail and len(head) <= 80:
            return head, tail
    dash = re.match(r"^(.{1,60}?)\s+[\u2014\u2013-]\s+(.+)$", clean)
    if dash:
        head = dash.group(1).strip().strip("*#").strip()
        tail = dash.group(2).strip()
        if head and tail:
            return head, tail
    words = clean.split()
    name = " ".join(words[:8])[:80].strip()
    return name, clean


def _harvest_1a(raw_text: str, hard_values: dict[str, str]) -> list[dict[str, Any]]:
    params: list[dict[str, Any]] = []
    seen: set[str] = set()
    in_section = False

    first_hard = ""
    if hard_values:
        key0, value0 = next(iter(hard_values.items()))
        first_hard = f"{key0}={value0}"

    for line in str(raw_text or "").splitlines():
        if len(params) >= 8:
            break
        heading = _heading_text(line)
        if heading is not None:
            heading_low = heading.lower()
            in_section = any(keyword in heading_low for keyword in _HEADING_KEYWORDS)
            continue
        if not in_section:
            continue
        bullet = _BULLET_RE.match(line)
        if not bullet:
            continue
        text = re.sub(r"\s+", " ", bullet.group(1)).strip()
        if not text:
            continue
        name, description = _split_label(text)
        key = canonical_slug(text) or canonical_slug(name) or text.lower()
        if not key or key in seen:
            continue
        seen.add(key)
        if len(params) >= 8:
            break

        kind = "1A-U"
        attached = ""
        if hard_values and _CONDITIONAL_RE.search(text):
            kind = "1A-C"
            attached = first_hard

        params.append(
            {
                "kind": kind,
                "name": name,
                "description": description,
                "attached_1b_attr": attached,
                "quote": text[:400],
            }
        )
    return params


def extract_proposals_heuristic(
    item: dict[str, Any],
    hard_axes: list[str] | None = None,
    soft_axes: list[str] | None = None,
    max_k: int = 5,
) -> tuple[list[AtomicProposal], list[dict[str, Any]]]:
    source = item if isinstance(item, dict) else {}
    max_k = _normalize_max_k(max_k)
    hard_axis_list = [str(axis) for axis in (hard_axes or [])]
    soft_axis_list = [str(axis) for axis in (soft_axes or [])]

    provenance = _item_provenance(source)
    raw_text = str(source.get("raw_text") or "")
    hard_values, soft_values = _split_axes(source, hard_axis_list, soft_axis_list)

    spans = _split_spans(raw_text, max_k)
    proposals: list[AtomicProposal] = []
    for idx, span in enumerate(spans):
        mechanism = _mechanism_for_span(span)
        sizing = _extract_sizing(span)
        proposals.append(
            AtomicProposal(
                proposal_id=f"{provenance['run_id']}::{provenance['candidate_id']}::p{idx + 1}",
                run_id=provenance["run_id"],
                candidate_id=provenance["candidate_id"],
                parent_ids=list(provenance["parent_ids"]),
                source_kind=provenance["source_kind"],
                model_id=provenance["model_id"],
                stratum=provenance["stratum"],
                temperature=provenance["temperature"],
                mechanism=mechanism,
                raw_span=span,
                hard_values=dict(hard_values),
                soft_values=dict(soft_values),
                schema_gaps=list(provenance["schema_gaps"]),
                depends_on=[],
                applicability="universal",
                sizing=sizing,
                verifier_tier=provenance["verifier_tier"],
                verified=provenance["verified"],
                score=provenance["score"],
                prompt_revision=provenance["prompt_revision"],
            )
        )

    params_1a = _harvest_1a(raw_text, hard_values)
    return proposals[:max_k], params_1a


def build_atomic_extraction_messages(
    prompt_text: str,
    candidate_text: str,
    hard_axes: list[str],
    soft_axes: list[str],
    max_k: int = 5,
) -> list[dict[str, str]]:
    max_k_norm = _normalize_max_k(max_k)
    hard_text = ", ".join(str(axis) for axis in (hard_axes or [])) or "(none)"
    soft_text = ", ".join(str(axis) for axis in (soft_axes or [])) or "(none)"

    base_prompt = str(prompt_text or "").strip()
    instruction = f"{_SCHEMA_INSTRUCTION} Return at most {max_k_norm} proposals."
    system_content = f"{base_prompt}\n\n{instruction}" if base_prompt else instruction

    blind_candidate = str(normalize_blind_text(str(candidate_text or "")) or "").strip()
    user_content = (
        f"Hard axes: {hard_text}\n"
        f"Soft axes: {soft_text}\n"
        f"Maximum proposals: {max_k_norm}\n"
        "Candidate text (source-blind):\n"
        "<<<\n"
        f"{blind_candidate}\n"
        ">>>\n"
        "Return the JSON object only."
    )
    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


def _find_proposal_payload(raw_response: str) -> dict[str, Any] | None:
    text = raw_response if isinstance(raw_response, str) else str(raw_response or "")
    decoder = json.JSONDecoder()
    index = 0
    length = len(text)
    while index < length:
        start = text.find("{", index)
        if start < 0:
            return None
        try:
            obj, _end = decoder.raw_decode(text, start)
        except ValueError:
            index = start + 1
            continue
        if isinstance(obj, dict):
            proposals = obj.get("proposals")
            if isinstance(proposals, list) and proposals:
                return obj
        index = start + 1
    return None


def _proposal_from_payload(
    entry: dict[str, Any],
    provenance: dict[str, Any],
    index: int,
) -> AtomicProposal | None:
    raw_span = entry.get("raw_span")
    raw_span_text = str(raw_span) if raw_span is not None else ""
    mechanism = str(entry.get("mechanism") or "").strip()
    if not mechanism:
        mechanism = _mechanism_for_span(raw_span_text)
    if not mechanism and not raw_span_text.strip():
        return None

    hard_values: dict[str, str] = {}
    raw_hard = entry.get("hard_values")
    if isinstance(raw_hard, dict):
        for key, value in raw_hard.items():
            if value is None:
                continue
            hard_values[str(key)] = value if isinstance(value, str) else str(value)

    raw_soft = entry.get("soft_values")
    soft_values = dict(raw_soft) if isinstance(raw_soft, dict) else {}

    raw_sizing = entry.get("sizing")
    sizing = dict(raw_sizing) if isinstance(raw_sizing, dict) else {}

    applicability = str(entry.get("applicability") or "universal").strip() or "universal"

    return AtomicProposal(
        proposal_id=f"{provenance['run_id']}::{provenance['candidate_id']}::p{index + 1}",
        run_id=provenance["run_id"],
        candidate_id=provenance["candidate_id"],
        parent_ids=list(provenance["parent_ids"]),
        source_kind=provenance["source_kind"],
        model_id=provenance["model_id"],
        stratum=provenance["stratum"],
        temperature=provenance["temperature"],
        mechanism=mechanism,
        raw_span=raw_span_text,
        hard_values=hard_values,
        soft_values=soft_values,
        schema_gaps=_str_list(entry.get("schema_gaps")),
        depends_on=_str_list(entry.get("depends_on")),
        applicability=applicability,
        sizing=sizing,
        verifier_tier=provenance["verifier_tier"],
        verified=provenance["verified"],
        score=provenance["score"],
        prompt_revision=provenance["prompt_revision"],
    )


def _parse_1a_items(raw_items: Any) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    if not isinstance(raw_items, list):
        return result
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        description = str(entry.get("description") or "").strip()
        quote = str(entry.get("quote") or "").strip()
        if not (name or description or quote):
            continue
        kind_raw = str(entry.get("kind") or "").strip().upper().replace("_", "-")
        kind = "1A-C" if kind_raw in ("1A-C", "1AC") else "1A-U"
        result.append(
            {
                "kind": kind,
                "name": name or description[:80],
                "description": description or name,
                "attached_1b_attr": str(entry.get("attached_1b_attr") or "").strip(),
                "quote": quote or description or name,
            }
        )
    return result


def parse_atomic_extraction(
    raw_response: str,
    item: dict[str, Any],
    hard_axes: list[str] | None = None,
    soft_axes: list[str] | None = None,
    max_k: int = 5,
) -> tuple[list[AtomicProposal], list[dict[str, Any]]]:
    source = item if isinstance(item, dict) else {}
    max_k = _normalize_max_k(max_k)
    hard_axis_list = [str(axis) for axis in (hard_axes or [])]
    soft_axis_list = [str(axis) for axis in (soft_axes or [])]

    text = raw_response if isinstance(raw_response, str) else str(raw_response or "")
    payload = _find_proposal_payload(text)
    if payload is None:
        return extract_proposals_heuristic(source, hard_axis_list, soft_axis_list, max_k)

    provenance = _item_provenance(source)
    proposals: list[AtomicProposal] = []
    raw_proposals = payload.get("proposals")
    if isinstance(raw_proposals, list):
        for entry in raw_proposals:
            if not isinstance(entry, dict):
                continue
            proposal = _proposal_from_payload(entry, provenance, len(proposals))
            if proposal is None:
                continue
            proposals.append(proposal)
            if len(proposals) >= max_k:
                break

    if not proposals:
        return extract_proposals_heuristic(source, hard_axis_list, soft_axis_list, max_k)

    params_1a = _parse_1a_items(payload.get("design_for_parameters"))
    return proposals, params_1a


def _normalize_constraint_token(value: Any) -> str:
    text = str(value if value is not None else "").strip().lower()
    return re.sub(r"\s+", " ", text).strip()


def _normalize_hard_constraints(raw: Any) -> tuple[str, ...]:
    parts: list[str] = []
    if raw is None:
        return ()
    if isinstance(raw, dict):
        for key, value in raw.items():
            key_text = _normalize_constraint_token(key)
            if isinstance(value, (list, tuple, set)):
                tokens = sorted(
                    {
                        token
                        for token in (_normalize_constraint_token(entry) for entry in value)
                        if token
                    }
                )
                value_text = ",".join(tokens)
            else:
                value_text = _normalize_constraint_token(value)
            if key_text and value_text:
                parts.append(f"{key_text}={value_text}")
            elif key_text:
                parts.append(key_text)
            elif value_text:
                parts.append(value_text)
    elif isinstance(raw, (list, tuple, set)):
        for entry in raw:
            if isinstance(entry, dict):
                parts.extend(_normalize_hard_constraints(entry))
            else:
                token = _normalize_constraint_token(entry)
                if token:
                    parts.append(token)
    elif isinstance(raw, str):
        for chunk in re.split(r"[;,\n]+", raw):
            token = _normalize_constraint_token(chunk)
            if token:
                parts.append(token)
    else:
        token = _normalize_constraint_token(raw)
        if token:
            parts.append(token)
    return tuple(sorted(set(parts)))


def _unique_ordered(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def check_multi_run_compatibility(
    runs_meta: list[dict[str, Any]],
    allow_mismatch: bool = False,
) -> list[str]:
    if not runs_meta or len(runs_meta) < 2:
        return []

    sha_groups: dict[str, list[str]] = {}
    constraint_groups: dict[tuple[str, ...], list[str]] = {}

    for position, meta in enumerate(runs_meta):
        if not isinstance(meta, dict):
            continue
        run_label = str(meta.get("run_id") or f"run[{position}]")
        sha = str(meta.get("prompt_sha256") or "").strip()
        if sha:
            sha_groups.setdefault(sha, []).append(run_label)
        constraints = _normalize_hard_constraints(meta.get("hard_constraints"))
        if constraints:
            constraint_groups.setdefault(constraints, []).append(run_label)

    warnings: list[str] = []
    if len(sha_groups) > 1:
        detail = "; ".join(
            f"{sha} (runs: {', '.join(_unique_ordered(labels))})"
            for sha, labels in sha_groups.items()
        )
        warnings.append("prompt_sha256 mismatch across runs: " + detail)
    if len(constraint_groups) > 1:
        detail = "; ".join(
            f"[{', '.join(tokens)}] (runs: {', '.join(_unique_ordered(labels))})"
            for tokens, labels in constraint_groups.items()
        )
        warnings.append("hard_constraints mismatch across runs: " + detail)

    if not warnings:
        return []
    if not allow_mismatch:
        raise ValueError("; ".join(warnings))
    return warnings


def select_blind_h_tail_member(
    spark: SparkCluster,
    seed: int = 20261227,
) -> dict[str, Any]:
    members = list(getattr(spark, "members", None) or [])
    if not members:
        raise ValueError(
            "select_blind_h_tail_member requires a SparkCluster with at least one member"
        )
    verified_members = [
        member for member in members if isinstance(member, dict) and member.get("verified")
    ]
    pool = verified_members if verified_members else members
    rng = random.Random(f"{seed}:{getattr(spark, 'spark_id', '')}")
    return rng.choice(pool)

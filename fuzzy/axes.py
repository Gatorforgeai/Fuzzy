import json
import random
import re
from dataclasses import dataclass, field


@dataclass
class AxisSpec:
    name: str
    kind: str  # 'hard' or 'soft'
    description: str
    allowed_values: list[str] = field(default_factory=list)


@dataclass
class AxisSchema:
    axes: list[AxisSpec] = field(default_factory=list)
    frozen: bool = True

    @property
    def hard_axes(self) -> list[str]:
        return [a.name for a in self.axes if a.kind == "hard"]

    @property
    def soft_axes(self) -> list[str]:
        return [a.name for a in self.axes if a.kind == "soft"]


@dataclass
class ExtractionResult:
    decision_vector: dict[str, str] = field(default_factory=dict)
    quotes: dict[str, str] = field(default_factory=dict)
    ungrounded_axes: list[str] = field(default_factory=list)
    schema_gaps: list[str] = field(default_factory=list)


def _strip_markdown_fences(text: str) -> str:
    """Remove optional markdown code fences from LLM output."""
    text = text.strip()
    # Try to extract from ```json ... ``` or ``` ... ```
    pattern = r"^```(?:json)?\s*\n?(.*?)```\s*$"
    match = re.match(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text


def _extract_json_fragment(raw: str):
    """
    Extract the first valid JSON object or array from raw text
    using json.JSONDecoder().raw_decode() scanning from each '{' or '['.
    Returns the parsed Python object. Raises ValueError if none found.
    """
    cleaned = _strip_markdown_fences(raw)
    decoder = json.JSONDecoder()
    for i, ch in enumerate(cleaned):
        if ch in ('{', '['):
            try:
                obj, _ = decoder.raw_decode(cleaned, i)
                return obj
            except (json.JSONDecodeError, ValueError):
                continue
    # Last resort: try parsing the whole cleaned string
    try:
        return json.loads(cleaned)
    except (json.JSONDecodeError, ValueError):
        pass
    raise ValueError("No valid JSON object or array found in response.")


def _normalize_text(text: str) -> str:
    """
    Normalize text for verbatim-quote grounding: lowercase, replace any
    non-alphanumeric character sequence (markdown emphasis, punctuation,
    decorators) with single spaces, then collapse and strip whitespace.
    Alphanumeric detection is Unicode-aware (str.isalnum()), not limited
    to ASCII letters/digits.
    """
    text = text.lower()
    # Replace any non-alphanumeric character (Unicode-aware) with a space.
    text = "".join(ch if ch.isalnum() else " " for ch in text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _normalize_whitespace(text: str) -> str:
    """Collapse all whitespace runs into single spaces and strip."""
    return re.sub(r"\s+", " ", text).strip()


def _normalize_for_substring(quote: str, candidate_text: str) -> bool:
    """
    Check if quote appears as a substring in candidate_text after
    normalizing case, whitespace, and punctuation/markdown decorators.
    Requires the normalized quote to contain at least one alphanumeric
    character (Unicode-aware via str.isalnum()).
    """
    norm_quote = _normalize_text(quote)
    norm_candidate = _normalize_text(candidate_text)
    if not norm_quote:
        return False
    if not any(ch.isalnum() for ch in norm_quote):
        return False
    return norm_quote in norm_candidate


def _temperature_stratum(temperature) -> str:
    """Map a temperature value to a stratum: low, mid, high, tail."""
    if not isinstance(temperature, (int, float)) or isinstance(temperature, bool):
        return "tail"
    if temperature <= 0.3:
        return "low"
    elif temperature <= 0.7:
        return "mid"
    elif temperature <= 1.0:
        return "high"
    else:
        return "tail"


def select_stratified_schema_samples(
    candidates: list[dict], max_samples: int = 9
) -> list[dict]:
    """
    Deterministically select up to max_samples candidates spread across
    models and temperature strata via round-robin over model_id
    (preserving first-seen order) and cycling through strata
    ("low", "mid", "high", "tail"). Raises ValueError if max_samples < 1.
    Returns [] if candidates is empty.
    """
    if max_samples < 1:
        raise ValueError("max_samples must be >= 1")
    if not candidates:
        return []

    STRATA = ["low", "mid", "high", "tail"]

    model_order: list[str] = []
    model_buckets: dict[str, dict[str, list[dict]]] = {}
    for c in candidates:
        if not isinstance(c, dict):
            continue
        model_id = c.get("model_id", "unknown")
        if model_id not in model_buckets:
            model_buckets[model_id] = {s: [] for s in STRATA}
            model_order.append(model_id)
        stratum = _temperature_stratum(c.get("temperature"))
        model_buckets[model_id][stratum].append(c)

    if not model_order:
        return []

    stratum_ptrs: dict[str, int] = {m: 0 for m in model_order}
    item_ptrs: dict[str, dict[str, int]] = {
        m: {s: 0 for s in STRATA} for m in model_order
    }
    selected: list[dict] = []

    while len(selected) < max_samples:
        progress = False
        for model in model_order:
            if len(selected) >= max_samples:
                break
            for attempt in range(len(STRATA)):
                s_idx = (stratum_ptrs[model] + attempt) % len(STRATA)
                stratum = STRATA[s_idx]
                bucket = model_buckets[model][stratum]
                if item_ptrs[model][stratum] < len(bucket):
                    selected.append(bucket[item_ptrs[model][stratum]])
                    item_ptrs[model][stratum] += 1
                    stratum_ptrs[model] = (s_idx + 1) % len(STRATA)
                    progress = True
                    break
        if not progress:
            break

    return selected


def build_schema_induction_messages(
    sample_texts: list[str], max_axes: int = 12
) -> list[dict[str, str]]:
    """
    Build chat messages for inducing a decision-axis schema from stratified
    sample texts. Returns a list of message dicts with 'role' and 'content'.
    Both the system and user messages explicitly identify the role as a
    "fixed frontier judge" and enforce returning 4 to {max_axes} decision
    axes (hard upper bound max_axes). Clamps max_axes to [4, 12].
    """
    if max_axes < 4:
        max_axes = 4
    if max_axes > 12:
        max_axes = 12

    sample_block = ""
    for idx, text in enumerate(sample_texts):
        sample_block += f"--- SAMPLE {idx + 1} ---\n{text}\n\n"

    system_content = (
        "You are a fixed frontier judge and decision-axis analyst. Given a set "
        "of candidate responses, induce a schema of 4 to "
        f"{max_axes} decision axes that differentiate them. "
        "As a fixed frontier judge, you MUST return between 4 and "
        f"{max_axes} axes (the hard upper bound is {max_axes} axes), no more "
        "and no fewer than 4. "
        "Each axis must be tagged as either 'hard' (architecturally incompatible, "
        "mutually exclusive design choices) or 'soft' (tunable parameters). "
        "Respond with a JSON object containing a single key 'axes' whose value "
        "is an array of axis objects. Each axis object must have: "
        "'name' (string), 'kind' ('hard' or 'soft'), "
        "'description' (string explaining the axis), and "
        "'allowed_values' (array of string options)."
    )

    user_content = (
        f"As a fixed frontier judge, analyze the following {len(sample_texts)} "
        f"candidate samples and produce a schema of 4 to {max_axes} decision axes "
        f"(hard upper bound: {max_axes} axes). "
        f"You MUST return at least 4 axes and at most {max_axes} axes.\n\n"
        f"{sample_block}"
        "Return your response as a JSON object with an 'axes' key."
    )

    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


def parse_axis_schema(raw_response: str) -> AxisSchema:
    """
    Parse a raw LLM response into an AxisSchema (frozen=True).
    Accepts {"axes": [...]} or raw [...] JSON (with optional markdown fences),
    scanning with json.JSONDecoder().raw_decode().
    Accepts kind or type key normalized to lowercase in ('hard','soft'),
    allowed_values or values key, deduplicates names case-insensitively.
    Raises ValueError if 0 valid axes remain or JSON is unparseable.
    """
    data = _extract_json_fragment(raw_response)

    # Extract axes list from the data structure
    axes_list = None
    if isinstance(data, list):
        axes_list = data
    elif isinstance(data, dict):
        if "axes" in data and isinstance(data["axes"], list):
            axes_list = data["axes"]
        else:
            raise ValueError("Could not find 'axes' array in parsed JSON.")
    else:
        raise ValueError("Parsed JSON is neither an object nor an array.")

    seen_names: set[str] = set()
    valid_axes: list[AxisSpec] = []

    for item in axes_list:
        if not isinstance(item, dict):
            continue

        name = item.get("name", "")
        if not isinstance(name, str) or not name.strip():
            continue

        name_lower = name.strip().lower()
        if name_lower in seen_names:
            continue

        # Accept 'kind' or 'type' key
        kind_raw = item.get("kind", item.get("type", ""))
        if not isinstance(kind_raw, str):
            continue
        kind = kind_raw.strip().lower()
        if kind not in ("hard", "soft"):
            continue

        description = item.get("description", "")
        if not isinstance(description, str):
            description = str(description) if description is not None else ""

        # Accept 'allowed_values' or 'values' key
        allowed_values = item.get("allowed_values", item.get("values", []))
        if not isinstance(allowed_values, list):
            allowed_values = []
        allowed_values = [str(v) for v in allowed_values]

        seen_names.add(name_lower)
        valid_axes.append(AxisSpec(
            name=name.strip(),
            kind=kind,
            description=description.strip(),
            allowed_values=allowed_values,
        ))

    if len(valid_axes) == 0:
        raise ValueError("Schema induction produced 0 valid axes.")

    return AxisSchema(axes=valid_axes, frozen=True)


def build_extraction_messages(
    schema: AxisSchema, candidate_text: str
) -> list[dict[str, str]]:
    """
    Build chat messages for extracting axis values from a single candidate.
    Instructs strict frozen-schema extraction with verbatim quotes.
    Returns a list of message dicts with 'role' and 'content'.
    """
    axis_desc = ""
    for ax in schema.axes:
        vals = ", ".join(ax.allowed_values) if ax.allowed_values else "open"
        axis_desc += f"- {ax.name} ({ax.kind}): {ax.description} [allowed: {vals}]\n"

    system_content = (
        "You are a strict evidence extractor. Given a candidate response and a "
        "frozen schema of decision axes, extract the value for each axis. "
        "For each axis, you MUST provide: "
        "1) 'value': the extracted value (one of the allowed values, or 'unstated' "
        "if the candidate does not address this axis). "
        "2) 'quote': the EXACT verbatim substring from the candidate text that "
        "supports your value. If value is 'unstated', set quote to empty string. "
        "The quote MUST be an exact substring of the candidate text. "
        "Do NOT paraphrase or hallucinate quotes. "
        "Only extract values for axes present in the frozen schema. "
        "Any extra keys not corresponding to a schema axis will be logged as "
        "schema gaps and ignored. "
        "Respond with a JSON object where keys are axis names and values are "
        "objects with 'value' and 'quote' fields."
    )

    user_content = (
        f"CANDIDATE TEXT:\n{candidate_text}\n\n"
        f"DECISION AXES:\n{axis_desc}\n"
        "For each axis, extract the value and provide the exact verbatim quote. "
        "Respond with JSON."
    )

    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


def _is_wrapper_extraction(data: dict) -> bool:
    """
    Determine if data["extraction"] is a wrapper dict or an axis literally
    named 'extraction'. Treat as wrapper ONLY if it does NOT have a 'value'
    key, or if its keys are not value/quote fields.
    """
    if "extraction" not in data:
        return False
    inner = data["extraction"]
    if not isinstance(inner, dict):
        return False
    keys_lower = {k.lower() for k in inner.keys()}
    # If the inner dict has 'value' key, it is an axis value object, not a wrapper
    if "value" in keys_lower:
        return False
    # If it has both 'value' and 'quote' shape keys, treat as data not wrapper
    if "quote" in keys_lower:
        return False
    return True


def _is_split_extraction(data: dict) -> bool:
    """
    Determine if data is a split {"values": {...}, "quotes": {...}} shape.
    Treat as split ONLY if "values" is a dict and does not look like a single
    axis entry (i.e., no 'value'/'quote' keys inside it).
    """
    if not isinstance(data, dict):
        return False
    if "values" not in data or not isinstance(data["values"], dict):
        return False
    inner = data["values"]
    keys_lower = {k.lower() for k in inner.keys()}
    if "value" in keys_lower or "quote" in keys_lower:
        return False
    return True


def _normalize_axis_key(key: str) -> str:
    """Normalize an axis key for case-insensitive matching."""
    return key.strip().lower()


# FUZZY-DEF-02: Reserved keys that must never be reported as schema gaps,
# even when they appear as top-level keys in malformed flat extraction JSON.
_RESERVED_GAP_KEYS = {
    "value", "quote", "values", "quotes", "extraction", "schema_gaps"
}


def parse_and_ground_extraction(
    raw_response: str,
    schema: AxisSchema,
    candidate_text: str,
) -> ExtractionResult:
    """
    Parse an LLM extraction response and enforce verbatim grounding.
    Accepts direct dict {axis_name: {value, quote}}, wrapped
    {"extraction": ...} shapes (guarding against an axis literally named
    "extraction"), and split {"values": {...}, "quotes": {...}} shapes.

    For each axis in the schema:
    - If value is missing/empty/'unstated' (case-insensitive): mark as
      'unstated', quote='', not ungrounded.
    - If value is non-unstated: check quote is non-empty and is a normalized
      substring of candidate_text. If grounded, accept. If ungrounded,
      downgrade to 'unstated' and add to ungrounded_axes.

    Any returned axis key NOT present in the frozen schema (case-insensitive)
    is NEVER added to decision_vector; instead its key name is recorded in
    schema_gaps (deduplicated, preserving order). Reserved structural keys
    (value, quote, values, quotes, extraction, schema_gaps) are never
    reported as schema gaps.

    If JSON is unparseable, returns all axes as 'unstated' with all in
    ungrounded_axes.
    """
    result = ExtractionResult()

    # Initialize all axes to unstated
    for ax in schema.axes:
        result.decision_vector[ax.name] = "unstated"
        result.quotes[ax.name] = ""

    # Build case-insensitive lookup: normalized axis name -> original name
    axis_lookup: dict[str, str] = {}
    for ax in schema.axes:
        axis_lookup[_normalize_axis_key(ax.name)] = ax.name

    try:
        data = _extract_json_fragment(raw_response)
    except (ValueError, json.JSONDecodeError):
        # Unparseable: all axes ungrounded
        for ax in schema.axes:
            result.decision_vector[ax.name] = "unstated"
            result.quotes[ax.name] = ""
            result.ungrounded_axes.append(ax.name)
        return result

    # Unwrap wrapper if needed
    if isinstance(data, dict) and _is_wrapper_extraction(data):
        data = data["extraction"]

    # Handle split {"values": {...}, "quotes": {...}} shape
    if isinstance(data, dict) and _is_split_extraction(data):
        values_map = data["values"]
        quotes_map = data.get("quotes", {})
        if not isinstance(quotes_map, dict):
            quotes_map = {}
        combined: dict[str, dict] = {}
        all_keys = list(values_map.keys())
        for k in quotes_map.keys():
            if k not in all_keys:
                all_keys.append(k)
        for k in all_keys:
            v = values_map.get(k, "")
            q = quotes_map.get(k, "")
            combined[k] = {"value": v, "quote": q}
        data = combined

    if not isinstance(data, dict):
        # Not a dict we can work with: all ungrounded
        for ax in schema.axes:
            result.ungrounded_axes.append(ax.name)
        return result

    # Track schema gaps: data keys not matching any schema axis, excluding
    # reserved structural keys (FUZZY-DEF-02).
    seen_gaps: set[str] = set()
    for data_key in data.keys():
        if not isinstance(data_key, str):
            continue
        norm_key = _normalize_axis_key(data_key)
        if norm_key in _RESERVED_GAP_KEYS:
            continue
        if norm_key not in axis_lookup:
            if norm_key not in seen_gaps:
                seen_gaps.add(norm_key)
                result.schema_gaps.append(data_key.strip())

    # Process each axis in the schema
    for ax in schema.axes:
        ax_key_norm = _normalize_axis_key(ax.name)

        # Find matching key in data (case-insensitive)
        matched_key = None
        for data_key in data.keys():
            if _normalize_axis_key(data_key) == ax_key_norm:
                matched_key = data_key
                break

        if matched_key is None:
            # Axis not found in response: legitimate unstated
            result.decision_vector[ax.name] = "unstated"
            result.quotes[ax.name] = ""
            continue

        entry = data[matched_key]

        if not isinstance(entry, dict):
            # Treat non-dict as unstated
            result.decision_vector[ax.name] = "unstated"
            result.quotes[ax.name] = ""
            continue

        raw_value = entry.get("value", "")
        raw_quote = entry.get("quote", "")

        if not isinstance(raw_value, str):
            raw_value = str(raw_value) if raw_value is not None else ""
        if not isinstance(raw_quote, str):
            raw_quote = str(raw_quote) if raw_quote is not None else ""

        value_stripped = raw_value.strip()
        quote_stripped = raw_quote.strip()

        # Check if value is effectively unstated
        if not value_stripped or value_stripped.lower() == "unstated":
            result.decision_vector[ax.name] = "unstated"
            result.quotes[ax.name] = ""
            continue

        # Non-unstated value: enforce verbatim grounding
        if not quote_stripped:
            # No quote provided: ungrounded
            result.decision_vector[ax.name] = "unstated"
            result.quotes[ax.name] = ""
            result.ungrounded_axes.append(ax.name)
            continue

        if _normalize_for_substring(quote_stripped, candidate_text):
            # Grounded: accept
            result.decision_vector[ax.name] = value_stripped
            result.quotes[ax.name] = quote_stripped
        else:
            # Ungrounded quote: downgrade
            result.decision_vector[ax.name] = "unstated"
            result.quotes[ax.name] = ""
            result.ungrounded_axes.append(ax.name)

    return result


def sample_support_audit(
    extractions: list[dict], fraction: float = 0.10, seed: int = 20261225
) -> list[dict]:
    """
    Collect all grounded non-unstated (candidate_id, axis, value, quote)
    entries across `extractions` (each item having candidate_id,
    decision_vector, quotes), deterministically sample
    `max(1, round(len(entries) * fraction))` items (or [] if no grounded
    entries exist) using `random.Random(seed)`.
    Raises ValueError if fraction <= 0.0 or fraction > 1.0.
    """
    if fraction <= 0.0 or fraction > 1.0:
        raise ValueError("fraction must be in (0.0, 1.0]")

    entries: list[dict] = []
    for item in extractions:
        if not isinstance(item, dict):
            continue
        candidate_id = item.get("candidate_id")
        dv = item.get("decision_vector", {})
        quotes = item.get("quotes", {})
        if not isinstance(dv, dict):
            dv = {}
        if not isinstance(quotes, dict):
            quotes = {}
        for axis, value in dv.items():
            if not isinstance(value, str):
                continue
            if not value.strip():
                continue
            if value.strip().lower() == "unstated":
                continue
            quote = quotes.get(axis, "")
            if not isinstance(quote, str) or not quote.strip():
                continue
            entries.append({
                "candidate_id": candidate_id,
                "axis": axis,
                "value": value,
                "quote": quote,
            })

    if not entries:
        return []

    n = max(1, round(len(entries) * fraction))
    if n > len(entries):
        n = len(entries)

    rng = random.Random(seed)
    chosen_indices = rng.sample(range(len(entries)), n)
    chosen_indices.sort()
    return [entries[i] for i in chosen_indices]

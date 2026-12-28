import re
import json
from dataclasses import dataclass, field
from collections import defaultdict


@dataclass
class LintReport:
    status: str
    hard_constraints: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)


@dataclass
class ScoutSummary:
    shared_missing_constraints: list[dict] = field(default_factory=list)
    model_count: int = 0


_CONSTRAINT_WORDS = [
    "must", "shall", "never", "always", "do not", "don't",
    "require", "required", "requires", "limit", "maximum",
    "minimum", "at most", "at least", "within",
]

_IMPATIVE_STARTS = [
    "output only", "use ", "return ", "respond in", "only ", "no ",
]

_CONSTRAINT_SENTINELS = [
    "none", "n/a", "nothing", "no missing constraints", "no issues found",
]


def _extract_line_content(stripped_line: str) -> str:
    """Strip leading bullet/number markers for matching purposes only."""
    text = stripped_line
    # Strip numbered markers like "1.", "1)", "1 -"
    text = re.sub(r"^\d+[\.\)\-]\s*", "", text)
    # Strip bullet markers like "-", "*", "+", "> "
    text = re.sub(r"^[-\*\+>]\s*", "", text)
    return text.strip()


def _is_question(line: str) -> bool:
    return line.rstrip().endswith("?")


def _has_word_cue(content: str) -> bool:
    lower = content.lower()
    for w in _CONSTRAINT_WORDS:
        pattern = r"\b" + re.escape(w) + r"\b"
        if re.search(pattern, lower):
            return True
    return False


def _has_numeric_constraint(content: str) -> bool:
    if re.search(r"<=|>=", content):
        return True
    return False


def _has_imperative_start(content: str) -> bool:
    lower = content.lower()
    for start in _IMPATIVE_STARTS:
        if lower.startswith(start):
            return True
    return False


def _check_contradictions(prompt_text: str) -> list[str]:
    blockers: list[str] = []
    lines = prompt_text.splitlines()

    # (a) same-token conflict: accumulate across the entire prompt text
    _check_same_token_conflict(prompt_text, blockers)

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        # (b) explicit numeric min > max on the same line
        _check_numeric_conflict(line, blockers)

    return blockers


def _check_same_token_conflict(text: str, blockers: list[str]) -> None:
    lower = text.lower()

    # Positive pattern: must/shall/always/require + use/include
    pos_pattern = r"\b(?:must|shall|always|require(?:d|s)?)\s+(?:use|include)\b"
    neg_pattern = r"\b(?:never|do\s+not|don't|must\s+not|shall\s+not)\s+(?:use|include)\b"
    no_pattern = r"\bno\s+"

    # Extract tokens after "use/include" (positive)
    pos_tokens = set()
    for m in re.finditer(pos_pattern, lower):
        after = lower[m.end():]
        token = _extract_object_token(after)
        if token:
            pos_tokens.add(token)

    # Extract tokens after negative patterns
    neg_tokens = set()
    for m in re.finditer(neg_pattern, lower):
        after = lower[m.end():]
        token = _extract_object_token(after)
        if token:
            neg_tokens.add(token)

    # Extract tokens after "no "
    for m in re.finditer(no_pattern, lower):
        after = lower[m.end():]
        # Exclude "no more/less/fewer"
        if re.match(r"(?:more|less|fewer)\b", after):
            continue
        token = _extract_object_token(after)
        if token:
            neg_tokens.add(token)

    conflicts = pos_tokens & neg_tokens
    for c in sorted(conflicts):
        blockers.append(
            "Contradiction: line requires and forbids same element " + repr(c)
        )


def _extract_object_token(after: str) -> str:
    """Extract the object token after a use/include keyword, skipping determiners."""
    after = after.strip()
    # Skip optional determiners case-insensitively
    det_pattern = r"(?:(?:a|an|the|any|all)\s+)*"
    after = re.sub(det_pattern, "", after, count=1, flags=re.IGNORECASE)
    # Strip leading whitespace and punctuation before matching the token
    after = after.lstrip('.,;:!?"\'() ')
    # Get the first word-like token
    m = re.match(r"([a-zA-Z_][a-zA-Z0-9_\-]*)", after)
    if m:
        token = m.group(1)
        # Strip trailing punctuation
        token = token.rstrip('.,;:!?()[]"\'')
        if token:
            return token.lower()
    return ""


def _check_numeric_conflict(line: str, blockers: list[str]) -> None:
    min_pattern = (
        r"(?:>=|\b(?:min(?:imum)?|at\s+least)\b)\s*(?:of\s+|[:=]\s*)?"
        r"(-?\d+(?:\.\d+)?)"
    )
    max_pattern = (
        r"(?:<=|\b(?:max(?:imum)?|at\s+most)\b)\s*(?:of\s+|[:=]\s*)?"
        r"(-?\d+(?:\.\d+)?)"
    )

    min_matches = re.findall(min_pattern, line, re.IGNORECASE)
    max_matches = re.findall(max_pattern, line, re.IGNORECASE)

    for min_val in min_matches:
        for max_val in max_matches:
            try:
                mv = float(min_val)
                xv = float(max_val)
            except ValueError:
                continue
            if mv > xv:
                blockers.append(
                    "Contradiction: minimum (" + min_val + ") > maximum (" + max_val + ")"
                )


def lint_prompt(prompt_text: str) -> LintReport:
    # Check empty/whitespace
    if not prompt_text or not prompt_text.strip():
        return LintReport(
            status="BLOCK",
            hard_constraints=[],
            warnings=["GIGO: prompt is empty"],
            blockers=["Prompt is empty"],
        )

    warnings: list[str] = []
    hard_constraints: list[str] = []

    # Check very short prompt
    word_count = len(prompt_text.split())
    char_count = len(prompt_text.strip())
    if word_count < 5 or char_count < 25:
        warnings.append("GIGO: prompt is very short (< 5 words or < 25 chars)")

    # Extract hard constraints from lines
    lines = prompt_text.splitlines()
    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            continue

        # Skip questions
        if _is_question(stripped):
            continue

        content = _extract_line_content(stripped)
        if not content:
            continue

        # Check for word boundary cues
        found = False
        if _has_word_cue(content):
            found = True
        if _has_numeric_constraint(content):
            found = True
        if _has_imperative_start(content):
            found = True

        if found:
            hard_constraints.append(raw_line)

    # Contradiction check
    contradiction_blockers = _check_contradictions(prompt_text)

    blockers = []
    blockers.extend(contradiction_blockers)

    # Determine status
    if blockers:
        status = "BLOCK"
    elif warnings:
        status = "WARN"
    else:
        status = "PASS"

    return LintReport(
        status=status,
        hard_constraints=hard_constraints,
        warnings=warnings,
        blockers=blockers,
    )


def build_scout_messages(prompt_text: str) -> list[dict[str, str]]:
    system_msg = (
        "You are a constraint auditor. Given a user prompt, identify "
        "consequential missing constraints that could significantly affect "
        "the quality or correctness of the output. Focus on constraints "
        "that a model would need clarified to produce the best result. "
        'Respond in JSON format: {"missing_constraints": ["constraint1", '
        '"constraint2", ...]}. List only missing consequential constraints. '
        "If none are missing, return an empty list."
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": prompt_text},
    ]


def aggregate_scout_results(
    scout_outputs: list[dict], min_models: int = 2
) -> ScoutSummary:
    if min_models < 1:
        raise ValueError("min_models must be >= 1")

    # Collect per-model missing constraints
    model_constraints: dict[str, set[str]] = {}

    for entry in scout_outputs:
        model_id = str(entry.get("model_id") or "unknown")
        constraints: list[str] = []

        mc = entry.get("missing_constraints")
        if isinstance(mc, list) and len(mc) > 0 and all(isinstance(x, str) for x in mc):
            # Normalize: strip whitespace and drop blank entries
            constraints = [x.strip() for x in mc if x.strip()]
        else:
            raw_text = entry.get("raw_text", "")
            if not isinstance(raw_text, str):
                raw_text = str(raw_text) if raw_text else ""
            constraints = _parse_raw_text(raw_text)

        if model_id not in model_constraints:
            model_constraints[model_id] = set()
        model_constraints[model_id].update(constraints)

    # Count how many models raised each constraint
    constraint_models: dict[str, list[str]] = defaultdict(list)
    for model_id, constraints in model_constraints.items():
        for c in constraints:
            constraint_models[c].append(model_id)

    # Filter by min_models and build result
    shared: list[dict] = []
    for item, models in constraint_models.items():
        if len(models) >= min_models:
            shared.append({
                "item": item,
                "models": sorted(models),
                "count": len(models),
            })

    # Sort by (-count, item)
    shared.sort(key=lambda x: (-x["count"], x["item"]))

    return ScoutSummary(
        shared_missing_constraints=shared,
        model_count=len(model_constraints),
    )


def _parse_raw_text(raw_text: str) -> list[str]:
    if not raw_text or not raw_text.strip():
        return []

    text = raw_text.strip()

    # Search for optional markdown fence (unanchored)
    fence_match = re.search(
        r"```(?:\s*json)?\s*\n?(.*?)\n?\s*```",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if fence_match:
        text = fence_match.group(1).strip()

    # Try JSON parse
    result = _try_parse_json(text)
    if result is not None:
        return result

    # Extract bullet/numbered lines ONLY (no prose fallback)
    return _extract_bullet_lines(text)


def _try_parse_json(text: str) -> list[str] | None:
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None

    # Case: dict with 'missing_constraints' list of strings
    if isinstance(data, dict):
        mc = data.get("missing_constraints")
        if isinstance(mc, list) and all(isinstance(x, str) for x in mc):
            return [x.strip() for x in mc if x.strip()]
        return None

    # Case: list of strings
    if isinstance(data, list) and all(isinstance(x, str) for x in data):
        return [x.strip() for x in data if x.strip()]

    return None


def _extract_bullet_lines(text: str) -> list[str]:
    results: list[str] = []
    lines = text.splitlines()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        # Only accept lines starting with bullet/number markers
        # Allow optional whitespace between marker and content
        is_bullet = bool(re.match(r"^[-\*\+>]\s*", stripped))
        is_numbered = bool(re.match(r"^\d+[\.\)\-]\s*", stripped))

        if not is_bullet and not is_numbered:
            # Drop non-bullet lines (NO fallback to plain prose)
            continue

        # Extract the content after the marker
        content = re.sub(r"^[-\*\+>]\s*", "", stripped)
        content = re.sub(r"^\d+[\.\)\-]\s*", "", content)
        content = content.strip()

        if not content:
            continue

        # Drop lines/bullets ending in ':'
        if content.endswith(":"):
            continue

        # Check sentinel phrases - strip punctuation from both ends
        lower_content = content.lower().strip(".,;:!?()[]\"' ")
        if lower_content in _CONSTRAINT_SENTINELS:
            continue

        results.append(content)

    return results

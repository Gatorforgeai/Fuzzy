"""Fuzzy verifier module (FUZZY-F04-VERIFIER).

Tier-1 deterministic domain verifiers and Tier-2 blind cross-model
rubric critic prompt builder / JSON parser.
Python 3.12 stdlib only. ASCII. Headless.
"""

import ast
import json
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class VerificationResult:
    """Result of a verification pass."""

    tier: str
    passed: bool
    score: float
    issues: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)


def verify_deterministic(
    profile: str,
    raw_text: str,
    hard_constraints: list[str] | None = None,
) -> VerificationResult:
    """Run Tier-1 deterministic domain checks."""

    if not raw_text or not raw_text.strip():
        return VerificationResult(
            tier="deterministic",
            passed=False,
            score=0.0,
            issues=["Empty candidate text"],
            details={},
        )

    issues: list[str] = []
    details: dict[str, Any] = {}

    details["hard_constraints_count"] = len(hard_constraints or [])

    if profile == "software":
        _check_software(raw_text, issues, details)
    elif profile == "mechanical":
        _check_mechanical(raw_text, issues, details)
    elif profile == "recipe":
        _check_recipe(raw_text, issues, details)
    else:
        # general fallback: non-empty text passes
        pass

    passed = len(issues) == 0
    score = 1.0 if passed else 0.0

    return VerificationResult(
        tier="deterministic",
        passed=passed,
        score=score,
        issues=issues,
        details=details,
    )


def _check_software(text: str, issues: list[str], details: dict) -> None:
    """Check fenced Python blocks for syntax validity."""
    block_pattern = re.compile(
        r"```(?:python|py|python3)\s*\r?\n([\s\S]*?)```",
        re.IGNORECASE,
    )
    blocks = block_pattern.findall(text)
    details["python_block_count"] = len(blocks)

    if not blocks:
        return

    for idx, block in enumerate(blocks):
        if not block.strip():
            issues.append(f"Empty Python block at index {idx}")
            continue
        try:
            ast.parse(block)
        except (SyntaxError, ValueError) as exc:
            issues.append(f"Syntax error in block {idx}: {exc}")


def _check_mechanical(text: str, issues: list[str], details: dict) -> None:
    """Flag only negative dimensions in mechanical profiles."""

    # Pattern 1: Standalone negative mm values
    neg_standalone = re.compile(r"(?<![\d.])-\d+(?:\.\d+)?\s*mm\b")

    # Pattern 2: Multi-factor dimensions where at least one factor has
    # a leading negative sign. Must contain an 'x'/'X' separator AND at
    # least one negative factor to avoid flagging positive expressions
    # like '10 x 20 x 30'.
    #
    # Sub-pattern A: leading negative factor
    #   e.g.  -5 x 10 x 20
    neg_leading = re.compile(
        r"(?<![\d.])-\d+(?:\.\d+)?(?:\s*[xX]\s*[+-]?\d+(?:\.\d+)?){1,}"
    )

    # Sub-pattern B: subsequent (non-leading) negative factor
    #   e.g.  10 x -5 x 20  or  10 x 20 x -5
    neg_subsequent = re.compile(
        r"[+-]?\d+(?:\.\d+)?(?:\s*[xX]\s*[+-]?\d+(?:\.\d+)?)*"
        r"\s*[xX]\s*-\d+(?:\.\d+)?"
        r"(?:\s*[xX]\s*[+-]?\d+(?:\.\d+)?)*"
    )

    seen: set[str] = set()
    ordered: list[str] = []
    for pattern in (neg_standalone, neg_leading, neg_subsequent):
        for match in pattern.finditer(text):
            span = match.group(0)
            if span not in seen:
                seen.add(span)
                ordered.append(span)

    all_neg = ordered
    if all_neg:
        for neg in all_neg:
            issues.append(f"Negative dimension detected: {neg}")

    details["negative_dims_found"] = len(all_neg)


def _check_recipe(text: str, issues: list[str], details: dict) -> None:
    """Flag extreme temperatures and times in recipe profiles.

    Temperature bounds allow legitimate kitchen temperatures including
    room temperature, refrigerated, and freezer storage:
      - Fahrenheit: flag only when val > 600 or val < -10
      - Celsius:    flag only when val > 315 or val < -25
    """

    # Temperature pattern: capture numeric value and unit label
    # (?<![\d.]) prevents range false positives like '180-200 C'
    temp_pattern = re.compile(
        r"(?<![\d.])"
        r"([+-]?\d+(?:\.\d+)?)"
        r"\s*"
        r"(?:\u00b0\s*|deg(?:rees?)?\s+)?"
        r"(F|Fahrenheit|C|Celsius)\b",
        re.IGNORECASE,
    )

    time_pattern = re.compile(
        r"(?<![\d.])"
        r"([+-]?\d+(?:\.\d+)?)"
        r"\s*"
        r"(hours?|hrs?|minutes?|mins?)\b",
        re.IGNORECASE,
    )

    temp_extremes = []
    for m in temp_pattern.finditer(text):
        val = float(m.group(1))
        unit = m.group(2).lower()

        if unit.startswith("f") or unit.startswith("fahrenheit"):
            if val > 600 or val < -10:
                temp_extremes.append(
                    f"Extreme temperature: {m.group(1)} {m.group(2)}"
                )
        elif unit.startswith("c") or unit.startswith("celsius"):
            if val > 315 or val < -25:
                temp_extremes.append(
                    f"Extreme temperature: {m.group(1)} {m.group(2)}"
                )

    time_extremes = []
    for m in time_pattern.finditer(text):
        val = float(m.group(1))
        unit = m.group(2).lower()

        if unit.startswith("h"):
            if val > 48 or val <= 0:
                time_extremes.append(
                    f"Extreme time: {m.group(1)} {m.group(2)}"
                )
        else:
            if val > 2880 or val <= 0:
                time_extremes.append(
                    f"Extreme time: {m.group(1)} {m.group(2)}"
                )

    issues.extend(temp_extremes)
    issues.extend(time_extremes)
    details["temp_extremes"] = len(temp_extremes)
    details["time_extremes"] = len(time_extremes)


def build_blind_critic_messages(
    prompt: str,
    candidate_text: str,
    hard_constraints: list[str] | None = None,
) -> list[dict[str, str]]:
    """Build Tier-2 blind cross-model rubric critic prompt messages.

    Strips generation metadata from candidate text and constructs
    instruction messages for a blind critic.
    """
    cleaned = candidate_text

    # --- Strip JSON-style metadata: "key": numeric_value ---
    _json_meta_keys = [
        "model_id",
        "model_name",
        "temperature",
        "sampling_temperature",
        "popularity",
    ]
    for key in _json_meta_keys:
        pattern = (
            r'"'
            + re.escape(key)
            + r'"\s*:\s*'
            r'[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?'
            r'(?=[ \t]*(?:$|[,}\]]))'
        )
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE | re.MULTILINE)

    # --- Strip unquoted metadata: key: val (general, up to newline/delimiter) ---
    _unquoted_meta_keys = [
        "model_id",
        "model_name",
        "sampling_temperature",
        "sampling temperature",
        "popularity",
    ]
    for key in _unquoted_meta_keys:
        pattern = (
            r"\b"
            + re.escape(key)
            + r"\s*:\s*[^\n,}\]]+"
        )
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)

    # --- Strip bare 'temperature: X' only when X is a pure unitless
    #     float <= 2.0 at EOL/comma/brace (avoids domain values like
    #     'Temperature: 0 C', 'Temperature: 180 C', '350 F') ---
    bare_temp_pattern = (
        r"\btemperature\s*:\s*"
        r"([+-]?\d+(?:\.\d+)?)"
        r"(?=[ \t]*(?:$|[,}\]]))"
    )

    def _strip_unitless_temp(m: re.Match) -> str:
        val = float(m.group(1))
        if val <= 2.0:
            return ""
        return m.group(0)

    cleaned = re.sub(
        bare_temp_pattern, _strip_unitless_temp, cleaned,
        flags=re.IGNORECASE | re.MULTILINE,
    )

    # Build constraint annotations
    constraint_note = ""
    if hard_constraints:
        constraint_note = (
            "\nHard constraints to verify:\n"
            + "\n".join(f"  - {c}" for c in hard_constraints)
        )

    # Build the system / user messages
    system_msg = (
        "You are a blind rubric critic. Evaluate the candidate text "
        "against the original prompt. Return ONLY a JSON object with "
        'keys: {"passed": bool, "score": float_0_to_1, '
        '"issues": [str], "summary": str}.'
    )

    user_content = (
        f"Original prompt:\n{prompt}\n\n"
        f"Candidate text:\n{cleaned}"
        f"{constraint_note}"
    )

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_content},
    ]

    return messages


def parse_blind_critic_response(raw_response: str) -> VerificationResult:
    """Parse a blind critic response and return a VerificationResult."""
    text = raw_response.strip()

    # Strip optional markdown fences
    fence_pattern = re.compile(r"```(?:json)?\s*\n([\s\S]*?)```")
    fenced = fence_pattern.search(text)
    if fenced:
        text = fenced.group(1).strip()

    # Scan all '{' positions and try to decode valid JSON dicts
    decoder = json.JSONDecoder()
    pos = 0
    while pos < len(text):
        idx = text.find("{", pos)
        if idx == -1:
            break

        try:
            obj, _end_idx = decoder.raw_decode(text, idx)
        except (json.JSONDecodeError, ValueError, OverflowError):
            pos = idx + 1
            continue

        if not isinstance(obj, dict):
            pos = idx + 1
            continue

        # Check for required keys
        if "passed" not in obj or "score" not in obj:
            pos = idx + 1
            continue

        passed_val = obj["passed"]
        score_val = obj["score"]

        if not isinstance(passed_val, bool):
            pos = idx + 1
            continue

        if isinstance(score_val, bool) or not isinstance(score_val, (int, float)):
            pos = idx + 1
            continue

        # Validate score is finite (reject NaN/Inf/OverflowError without math import)
        try:
            score_float = float(score_val)
        except (OverflowError, ValueError, TypeError):
            pos = idx + 1
            continue
        if score_float != score_float:  # NaN check
            pos = idx + 1
            continue
        if score_float == float("inf") or score_float == float("-inf"):
            pos = idx + 1
            continue

        # Clamp score to [0.0, 1.0]
        clamped = max(0.0, min(1.0, score_float))

        issues_val = obj.get("issues", [])
        if not isinstance(issues_val, list):
            issues_val = []
        issues_list = [str(i) for i in issues_val]

        # Gather extra keys into details (including summary if present)
        detail_keys = {
            "passed", "score", "issues"
        }
        details: dict[str, Any] = {}
        for k, v in obj.items():
            if k not in detail_keys:
                details[k] = v

        return VerificationResult(
            tier="blind_critic",
            passed=passed_val,
            score=clamped,
            issues=issues_list,
            details=details,
        )

    # Failed to find valid JSON
    return VerificationResult(
        tier="blind_critic",
        passed=False,
        score=0.0,
        issues=["Unparseable critic JSON"],
        details={},
    )

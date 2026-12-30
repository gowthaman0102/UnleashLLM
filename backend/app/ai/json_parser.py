"""Safe JSON parsing helpers for LLM structured outputs."""

from __future__ import annotations

import json
import re
from typing import Any

from app.ai.exceptions import LLMResponseFormatError

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(
    r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$",
    re.DOTALL | re.IGNORECASE,
)


def _reject_non_finite(constant: str) -> Any:
    raise ValueError(f"Non-finite JSON constant is not allowed: {constant}")


def extract_json_text(raw_text: str) -> str:
    """Normalize raw model output by removing reasoning blocks and markdown fences."""
    if not isinstance(raw_text, str):
        raise LLMResponseFormatError("Model output was not a text string.")
    cleaned = _THINK_BLOCK_RE.sub("", raw_text).strip()
    fence_match = _CODE_FENCE_RE.match(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    if not cleaned:
        raise LLMResponseFormatError("Model output was empty.")
    if not cleaned.startswith("{"):
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            cleaned = cleaned[first_brace : last_brace + 1]
    return cleaned


def parse_llm_json(raw_text: str, *, max_bytes: int = 2_000_000) -> dict[str, Any]:
    """Safely parse a JSON object from LLM text output."""
    if isinstance(raw_text, str) and len(raw_text.encode("utf-8")) > max_bytes:
        raise LLMResponseFormatError("Model JSON response exceeded size limit.")
    candidate = extract_json_text(raw_text)
    try:
        parsed = json.loads(candidate, parse_constant=_reject_non_finite)
    except (json.JSONDecodeError, ValueError) as exc:
        raise LLMResponseFormatError(f"Malformed JSON from model: {exc}") from exc
    if not isinstance(parsed, dict):
        raise LLMResponseFormatError("Model JSON root must be an object.")
    return parsed

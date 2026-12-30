"""Strict Pydantic schemas for AI-assisted commitment-to-evidence matching."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

MatchStatusLiteral = Literal[
    "supports",
    "partial_support",
    "contradicts",
    "insufficient_evidence",
    "unrelated",
]


class RawMatchAssessment(BaseModel):
    """Single AI-proposed relationship between a commitment and an evidence item."""

    evidence_id: UUID
    match_status: MatchStatusLiteral
    explanation: str = Field(min_length=1, max_length=2000)
    mismatch_reasons: list[str] = Field(default_factory=list)

    @field_validator("explanation")
    @classmethod
    def clean_explanation(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Match explanation must not be blank.")
        return cleaned[:2000]

    @field_validator("mismatch_reasons", mode="before")
    @classmethod
    def clean_reasons(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        text = str(value).strip()
        return [text] if text else []


class RawMatchingResponse(BaseModel):
    """Structured JSON envelope returned by the LLM for commitment matching."""

    matches: list[RawMatchAssessment] = Field(default_factory=list)

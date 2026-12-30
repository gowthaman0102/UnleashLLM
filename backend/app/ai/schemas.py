"""Strict Pydantic schemas for Stage 4 commitment extraction and validation."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import math
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class RawSourceReference(BaseModel):
    """Unverified source reference emitted by the LLM."""

    block_ref: str = Field(min_length=1, max_length=100)
    page_number: int = Field(ge=1)
    source_section: str | None = Field(default=None, max_length=50)
    source_section_index: int | None = Field(default=None, ge=1)
    quote: str = Field(min_length=1)

    @field_validator("block_ref", "quote")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Source reference field must not be blank.")
        return cleaned


class RawExtractedCommitment(BaseModel):
    """Single commitment candidate returned by the LLM prior to verification."""

    statement: str = Field(min_length=1, max_length=4000)
    normalized_description: str | None = Field(default=None, max_length=4000)
    commitment_type: Literal["explicit", "conditional", "ambiguous"] = "explicit"
    category: str = Field(default="other_environmental", min_length=1, max_length=100)
    responsible_organization: str | None = Field(default=None, max_length=255)
    responsible_department: str | None = Field(default=None, max_length=255)
    target_value: Decimal | None = None
    target_unit: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=255)
    deadline: str | None = Field(default=None, max_length=255)
    frequency: str | None = Field(default=None, max_length=100)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    ambiguous_or_missing: list[str] = Field(default_factory=list)
    source_references: list[RawSourceReference] = Field(min_length=1)

    @field_validator("statement")
    @classmethod
    def validate_statement(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Commitment statement must not be blank.")
        return cleaned

    @field_validator(
        "normalized_description",
        "responsible_organization",
        "responsible_department",
        "target_unit",
        "location",
        "deadline",
        "frequency",
        mode="before",
    )
    @classmethod
    def clean_optional_strings(cls, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        if not text or text.lower() in {"null", "none", "n/a", "unknown", "not stated"}:
            return None
        return text

    @field_validator("target_value", mode="before")
    @classmethod
    def coerce_target_value(cls, value: object) -> Decimal | None:
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("target_value must be finite.")
        if isinstance(value, str):
            cleaned = value.strip().replace(",", "")
            if not cleaned or cleaned.lower() in {"null", "none", "n/a", "unknown"}:
                return None
            value = cleaned
        try:
            decimal_value = Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("target_value must be numeric.") from exc
        if not decimal_value.is_finite():
            raise ValueError("target_value must be finite.")
        return decimal_value

    @field_validator("confidence", mode="before")
    @classmethod
    def validate_confidence(cls, value: object) -> float:
        if value is None:
            return 0.5
        if isinstance(value, bool):
            raise ValueError("confidence must be numeric.")
        num = float(value)
        if not math.isfinite(num):
            raise ValueError("confidence must be finite.")
        return max(0.0, min(1.0, num))

    @field_validator("ambiguous_or_missing", mode="before")
    @classmethod
    def clean_notes(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return [str(value).strip()] if str(value).strip() else []


class RawCommitmentExtractionResponse(BaseModel):
    """Structured JSON envelope returned by the LLM for a document chunk."""

    commitments: list[RawExtractedCommitment] = Field(default_factory=list)


class VerifiedSourceReference(BaseModel):
    """Source reference verified against real DocumentPage records."""

    document_id: UUID
    extraction_run_id: UUID
    document_page_id: UUID
    page_number: int
    source_section: str | None = None
    source_section_index: int | None = None
    source_section_ref: str
    quote: str
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)


class ValidationResult(BaseModel):
    """Deterministic validation result for a single extracted candidate."""

    is_valid: bool
    flags: list[str] = Field(default_factory=list)
    rejection_reasons: list[str] = Field(default_factory=list)


class ValidatedCommitmentCandidate(BaseModel):
    """Validated and normalized commitment candidate ready for persistence."""

    statement: str
    normalized_description: str | None = None
    commitment_type: Literal["explicit", "conditional", "ambiguous"]
    category: str
    responsible_entity: str | None = None
    responsible_department: str | None = None
    target_quantity: Decimal | None = None
    unit: str | None = None
    original_deadline: date | None = None
    deadline_text: str | None = None
    frequency: str | None = None
    location: str | None = None
    required_activity: str | None = None
    expected_outcome: str | None = None
    confidence: Decimal
    ambiguous_or_missing: list[str] = Field(default_factory=list)
    validation_flags: list[str] = Field(default_factory=list)
    source_references: list[VerifiedSourceReference] = Field(min_length=1)
    source_page: int
    source_quote: str
    source_section_ref: str
    source_char_start: int
    source_char_end: int
    document_page_id: UUID
    review_status: str = "pending_review"
    model_name: str
    prompt_version: str
    schema_version: str
    extraction_timestamp: datetime


class ChunkProcessingResult(BaseModel):
    """Execution summary for one bounded chunk."""

    chunk_index: int
    chunk_id: str
    status: Literal["completed", "failed"]
    page_ids: list[UUID] = Field(default_factory=list)
    candidate_count: int = 0
    error_code: str | None = None
    error_message: str | None = None


class ExtractionEngineResult(BaseModel):
    """Aggregate result returned by the commitment extraction orchestrator."""

    status: Literal["completed", "partial_completed", "failed"]
    document_id: UUID
    document_extraction_run_id: UUID | None = None
    model_name: str
    prompt_version: str
    schema_version: str
    chunk_count: int
    processed_chunks: int
    failed_chunks: int
    rejected_candidates_count: int = 0
    deduplicated_count: int = 0
    chunk_statuses: list[ChunkProcessingResult] = Field(default_factory=list)
    candidates: list[ValidatedCommitmentCandidate] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    public_error: str | None = None

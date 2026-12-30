"""Strict Pydantic schemas for Stage 5.2 evidence extraction and validation."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import math
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.ai.schemas import (
    ChunkProcessingResult,
    RawSourceReference,
    VerifiedSourceReference,
)

EvidenceTypeLiteral = Literal[
    "monitoring_report",
    "inspection_record",
    "lab_analysis",
    "activity_log",
    "audit_certificate",
    "financial_or_procurement",
    "amendment_notice",
    "other_evidence",
]

EvidenceTierLiteral = Literal[
    "activity_reported",
    "evidence_submitted",
    "outcome_verified",
]


class RawExtractedEvidence(BaseModel):
    """Single evidence candidate emitted by the LLM prior to deterministic verification."""

    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    reported_activity: str | None = Field(default=None, max_length=4000)
    evidence_type: EvidenceTypeLiteral = "monitoring_report"
    evidence_tier: EvidenceTierLiteral = "evidence_submitted"
    category: str = Field(default="other_environmental", min_length=1, max_length=100)
    responsible_organization: str | None = Field(default=None, max_length=255)
    measured_value: Decimal | None = None
    unit: str | None = Field(default=None, max_length=100)
    evidence_date: str | None = Field(default=None, max_length=100)
    reporting_period_start: str | None = Field(default=None, max_length=100)
    reporting_period_end: str | None = Field(default=None, max_length=100)
    reporting_period_label: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=255)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    ambiguous_or_missing: list[str] = Field(default_factory=list)
    source_references: list[RawSourceReference] = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Evidence title must not be blank.")
        return cleaned[:255]

    @field_validator(
        "description",
        "reported_activity",
        "responsible_organization",
        "unit",
        "evidence_date",
        "reporting_period_start",
        "reporting_period_end",
        "reporting_period_label",
        "location",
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

    @field_validator("measured_value", mode="before")
    @classmethod
    def coerce_measured_value(cls, value: object) -> Decimal | None:
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("measured_value must be finite.")
        if isinstance(value, str):
            cleaned = value.strip().replace(",", "")
            if not cleaned or cleaned.lower() in {"null", "none", "n/a", "unknown"}:
                return None
            value = cleaned
        try:
            decimal_value = Decimal(str(value))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("measured_value must be numeric.") from exc
        if not decimal_value.is_finite():
            raise ValueError("measured_value must be finite.")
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


class RawEvidenceExtractionResponse(BaseModel):
    """Structured JSON envelope returned by the LLM for an evidence chunk."""

    evidence_items: list[RawExtractedEvidence] = Field(default_factory=list)


class ValidatedEvidenceCandidate(BaseModel):
    """Validated and deterministically normalized evidence candidate ready for persistence."""

    title: str
    description: str | None = None
    reported_activity: str | None = None
    evidence_type: EvidenceTypeLiteral
    evidence_tier: EvidenceTierLiteral
    category: str
    responsible_entity: str | None = None
    measured_value: Decimal | None = None
    unit: str | None = None
    evidence_date: date | None = None
    reporting_period_start: date | None = None
    reporting_period_end: date | None = None
    reporting_period_label: str | None = None
    location: str | None = None
    confidence: Decimal
    ambiguous_or_missing: list[str] = Field(default_factory=list)
    validation_flags: list[str] = Field(default_factory=list)
    source_references: list[VerifiedSourceReference] = Field(min_length=1)
    source_page: int
    source_reference: str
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


class EvidenceExtractionEngineResult(BaseModel):
    """Aggregate result returned by the evidence extraction orchestrator."""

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
    candidates: list[ValidatedEvidenceCandidate] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    public_error: str | None = None

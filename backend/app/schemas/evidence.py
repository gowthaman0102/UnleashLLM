"""Evidence extraction, classification, assessment, and review API schemas."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.commitment import ReviewRecordResponse, SourcePageExcerptResponse


class EvidenceReviewStatus(str, Enum):
    """Supported human review states for evidence records."""

    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_CORRECTION = "needs_correction"


class EvidenceTier(str, Enum):
    """Distinction between self-reported actions, submitted evidence, and verified outcomes."""

    ACTIVITY_REPORTED = "activity_reported"
    EVIDENCE_SUBMITTED = "evidence_submitted"
    OUTCOME_VERIFIED = "outcome_verified"


class AssessmentLevel(str, Enum):
    """Levels for EvidenceAssessment records."""

    ACTIVITY = "activity"
    OUTPUT = "output"
    OUTCOME = "outcome"
    LONG_TERM_IMPACT = "long_term_impact"


class EvidenceExtractionRunResponse(BaseModel):
    """Public representation of an AI evidence extraction run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    document_extraction_run_id: UUID | None
    status: str
    trigger_type: str
    model_name: str
    prompt_version: str
    schema_version: str
    chunk_count: int
    processed_chunks: int
    failed_chunks: int
    candidate_count: int
    rejected_candidates_count: int
    deduplicated_count: int
    chunk_statuses: list[dict[str, object]]
    started_at: datetime
    completed_at: datetime | None
    error: str | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_run(cls, run: object) -> "EvidenceExtractionRunResponse":
        internal_error = getattr(run, "error", None)
        public_error = getattr(run, "public_error", None)
        error_code = getattr(run, "error_code", None)
        return cls(
            id=run.id,
            document_id=run.document_id,
            document_extraction_run_id=run.document_extraction_run_id,
            status=run.status,
            trigger_type=run.trigger_type,
            model_name=run.model_name,
            prompt_version=run.prompt_version,
            schema_version=run.schema_version,
            chunk_count=run.chunk_count,
            processed_chunks=run.processed_chunks,
            failed_chunks=run.failed_chunks,
            candidate_count=run.candidate_count,
            rejected_candidates_count=run.rejected_candidates_count,
            deduplicated_count=run.deduplicated_count,
            chunk_statuses=list(getattr(run, "chunk_statuses", []) or []),
            started_at=run.started_at,
            completed_at=run.completed_at,
            error=(
                public_error
                if public_error
                else ("Evidence extraction failed." if internal_error else None)
            ),
            error_code=(
                error_code
                if error_code
                else ("EXTRACTION_FAILED" if internal_error else None)
            ),
            created_at=run.created_at,
            updated_at=run.updated_at,
        )


class EvidenceAssessmentResponse(BaseModel):
    """Granular activity/output/outcome/impact assessment record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    evidence_id: UUID
    commitment_id: UUID | None = None
    assessment_level: str
    status: str
    what_it_supports: str | None
    what_it_does_not_establish: str | None
    limitations: str | None
    confidence: Decimal | None
    review_recommendation: str | None
    source_citations: list[dict[str, object]]
    review_status: str
    reviewed_at: datetime | None = None
    reviewer_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class EvidenceAssessmentCreate(BaseModel):
    """Create a structured activity/output/outcome/impact assessment for an evidence item."""

    commitment_id: UUID | None = None
    assessment_level: AssessmentLevel
    status: str = Field(min_length=1, max_length=50)
    what_it_supports: str | None = Field(default=None, max_length=4000)
    what_it_does_not_establish: str | None = Field(default=None, max_length=4000)
    limitations: str | None = Field(default=None, max_length=4000)
    confidence: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1"))
    review_recommendation: str | None = Field(default=None, max_length=2000)


class EvidenceResponse(BaseModel):
    """Public evidence summary/list response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    commitment_id: UUID | None
    source_document_id: UUID | None
    source_document_filename: str | None = None
    evidence_extraction_run_id: UUID | None
    document_extraction_run_id: UUID | None
    document_page_id: UUID | None
    evidence_type: str
    evidence_tier: str
    category: str | None
    title: str
    description: str | None
    reported_activity: str | None
    measured_value: Decimal | None
    unit: str | None
    evidence_date: date | None
    reporting_period_start: date | None
    reporting_period_end: date | None
    reporting_period_label: str | None
    responsible_entity: str | None
    location: str | None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    spatial_precision: str | None = None
    source_page: int | None
    source_reference: str | None
    source_quote: str | None
    source_section_ref: str | None
    source_char_start: int | None
    source_char_end: int | None
    source_references: list[dict[str, object]]
    ambiguous_or_missing: list[str]
    validation_flags: list[str]
    confidence: Decimal | None
    model_name: str | None
    prompt_version: str | None
    schema_version: str | None
    extraction_timestamp: datetime | None
    is_active: bool
    review_status: str
    human_edited: bool
    reviewed_at: datetime | None
    reviewer_notes: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_evidence(cls, evidence: object) -> "EvidenceResponse":
        doc = getattr(evidence, "source_document", None)
        filename = getattr(doc, "filename", None) if doc is not None else None
        return cls(
            id=evidence.id,
            project_id=evidence.project_id,
            commitment_id=evidence.commitment_id,
            source_document_id=evidence.source_document_id,
            source_document_filename=filename,
            evidence_extraction_run_id=evidence.evidence_extraction_run_id,
            document_extraction_run_id=evidence.document_extraction_run_id,
            document_page_id=evidence.document_page_id,
            evidence_type=evidence.evidence_type,
            evidence_tier=evidence.evidence_tier,
            category=evidence.category,
            title=evidence.title,
            description=evidence.description,
            reported_activity=evidence.reported_activity,
            measured_value=evidence.measured_value,
            unit=evidence.unit,
            evidence_date=evidence.evidence_date,
            reporting_period_start=evidence.reporting_period_start,
            reporting_period_end=evidence.reporting_period_end,
            reporting_period_label=evidence.reporting_period_label,
            responsible_entity=evidence.responsible_entity,
            location=evidence.location,
            latitude=getattr(evidence, "latitude", None),
            longitude=getattr(evidence, "longitude", None),
            spatial_precision=getattr(evidence, "spatial_precision", None),
            source_page=evidence.source_page,
            source_reference=evidence.source_reference,
            source_quote=evidence.source_quote,
            source_section_ref=evidence.source_section_ref,
            source_char_start=evidence.source_char_start,
            source_char_end=evidence.source_char_end,
            source_references=list(getattr(evidence, "source_references", []) or []),
            ambiguous_or_missing=list(
                getattr(evidence, "ambiguous_or_missing", []) or []
            ),
            validation_flags=list(getattr(evidence, "validation_flags", []) or []),
            confidence=evidence.confidence,
            model_name=evidence.model_name,
            prompt_version=evidence.prompt_version,
            schema_version=evidence.schema_version,
            extraction_timestamp=evidence.extraction_timestamp,
            is_active=evidence.is_active,
            review_status=evidence.review_status,
            human_edited=evidence.human_edited,
            reviewed_at=evidence.reviewed_at,
            reviewer_notes=evidence.reviewer_notes,
            created_at=evidence.created_at,
            updated_at=evidence.updated_at,
        )


class EvidenceDetailResponse(EvidenceResponse):
    """Full evidence detail including immutable AI snapshot, assessments, reviews, and source pages."""

    ai_extraction_snapshot: dict[str, object] | None = None
    assessments: list[EvidenceAssessmentResponse] = Field(default_factory=list)
    reviews: list[ReviewRecordResponse] = Field(default_factory=list)
    source_pages: list[SourcePageExcerptResponse] = Field(default_factory=list)


class EvidenceUpdate(BaseModel):
    """Human edit payload for correcting extracted evidence attributes."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    reported_activity: str | None = Field(default=None, max_length=4000)
    evidence_type: str | None = Field(default=None, max_length=50)
    evidence_tier: EvidenceTier | None = None
    category: str | None = Field(default=None, max_length=100)
    responsible_entity: str | None = Field(default=None, max_length=255)
    measured_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit: str | None = Field(default=None, max_length=50)
    evidence_date: date | None = None
    reporting_period_start: date | None = None
    reporting_period_end: date | None = None
    reporting_period_label: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=255)
    reviewer_notes: str | None = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def reject_blank_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title must not be blank.")
        return cleaned

    @field_validator(
        "description",
        "reported_activity",
        "evidence_type",
        "category",
        "responsible_entity",
        "unit",
        "reporting_period_label",
        "location",
        "reviewer_notes",
        mode="before",
    )
    @classmethod
    def clean_optional_text(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_period(self) -> "EvidenceUpdate":
        if (
            self.reporting_period_start is not None
            and self.reporting_period_end is not None
            and self.reporting_period_end < self.reporting_period_start
        ):
            raise ValueError(
                "reporting_period_end must be on or after reporting_period_start."
            )
        return self


class EvidenceReviewRequest(BaseModel):
    """Human review decision submission for evidence or assessment records."""

    decision: Literal["approved", "rejected", "needs_correction"]
    comments: str | None = Field(default=None, max_length=2000)

    @field_validator("comments", mode="before")
    @classmethod
    def strip_comments(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

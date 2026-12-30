"""Commitment extraction, provenance, and human review API schemas."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CommitmentReviewStatus(str, Enum):
    """Supported human review states for extracted commitments."""

    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_CORRECTION = "needs_correction"


class CommitmentType(str, Enum):
    """Distinction between explicit, conditional, and ambiguous commitments."""

    EXPLICIT = "explicit"
    CONDITIONAL = "conditional"
    AMBIGUOUS = "ambiguous"


class CommitmentSourceReferenceResponse(BaseModel):
    """Verified source provenance reference."""

    document_id: UUID
    extraction_run_id: UUID
    document_page_id: UUID
    page_number: int
    source_section: str | None = None
    source_section_index: int | None = None
    source_section_ref: str
    quote: str
    char_start: int
    char_end: int


class ChunkStatusResponse(BaseModel):
    """Sanitized status of an individual document chunk."""

    chunk_index: int
    chunk_id: str
    status: str
    page_ids: list[UUID] = Field(default_factory=list)
    candidate_count: int = 0
    error_code: str | None = None
    error_message: str | None = None


class CommitmentExtractionRunResponse(BaseModel):
    """Public representation of an AI commitment extraction run."""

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
    def from_run(cls, run: object) -> "CommitmentExtractionRunResponse":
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
                else ("Commitment extraction failed." if internal_error else None)
            ),
            error_code=(
                error_code
                if error_code
                else ("EXTRACTION_FAILED" if internal_error else None)
            ),
            created_at=run.created_at,
            updated_at=run.updated_at,
        )


class CommitmentResponse(BaseModel):
    """Commitment list/summary response preserving provenance and review state."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    document_id: UUID | None
    document_filename: str | None = None
    commitment_extraction_run_id: UUID | None
    document_extraction_run_id: UUID | None
    document_page_id: UUID | None
    statement: str
    normalized_description: str | None
    commitment_type: str | None
    category: str | None
    responsible_entity: str | None
    responsible_department: str | None
    target_quantity: Decimal | None
    unit: str | None
    original_deadline: date | None
    deadline_text: str | None
    frequency: str | None
    location: str | None
    required_activity: str | None
    expected_outcome: str | None
    source_page: int | None
    source_quote: str | None
    source_section_ref: str | None
    source_char_start: int | None
    source_char_end: int | None
    source_references: list[dict[str, object]]
    ambiguous_or_missing: list[str]
    validation_flags: list[str]
    confidence: Decimal | None
    ai_raw_statement: str | None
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
    def from_commitment(cls, commitment: object) -> "CommitmentResponse":
        doc = getattr(commitment, "document", None)
        filename = getattr(doc, "filename", None) if doc is not None else None
        return cls(
            id=commitment.id,
            project_id=commitment.project_id,
            document_id=commitment.document_id,
            document_filename=filename,
            commitment_extraction_run_id=commitment.commitment_extraction_run_id,
            document_extraction_run_id=commitment.document_extraction_run_id,
            document_page_id=commitment.document_page_id,
            statement=commitment.statement,
            normalized_description=commitment.normalized_description,
            commitment_type=commitment.commitment_type,
            category=commitment.category,
            responsible_entity=commitment.responsible_entity,
            responsible_department=commitment.responsible_department,
            target_quantity=commitment.target_quantity,
            unit=commitment.unit,
            original_deadline=commitment.original_deadline,
            deadline_text=commitment.deadline_text,
            frequency=commitment.frequency,
            location=commitment.location,
            required_activity=commitment.required_activity,
            expected_outcome=commitment.expected_outcome,
            source_page=commitment.source_page,
            source_quote=commitment.source_quote,
            source_section_ref=commitment.source_section_ref,
            source_char_start=commitment.source_char_start,
            source_char_end=commitment.source_char_end,
            source_references=list(getattr(commitment, "source_references", []) or []),
            ambiguous_or_missing=list(
                getattr(commitment, "ambiguous_or_missing", []) or []
            ),
            validation_flags=list(getattr(commitment, "validation_flags", []) or []),
            confidence=commitment.confidence,
            ai_raw_statement=commitment.ai_raw_statement,
            model_name=commitment.model_name,
            prompt_version=commitment.prompt_version,
            schema_version=commitment.schema_version,
            extraction_timestamp=commitment.extraction_timestamp,
            is_active=commitment.is_active,
            review_status=commitment.review_status,
            human_edited=commitment.human_edited,
            reviewed_at=commitment.reviewed_at,
            reviewer_notes=commitment.reviewer_notes,
            created_at=commitment.created_at,
            updated_at=commitment.updated_at,
        )


class ReviewRecordResponse(BaseModel):
    """Human review decision log item."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    decision: str
    status: str
    comments: str | None
    created_at: datetime


class SourcePageExcerptResponse(BaseModel):
    """Extracted document page text for source inspection."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    extraction_run_id: UUID | None
    page_number: int
    source_section: str | None
    source_section_index: int | None
    source_section_ref: str
    extracted_text: str
    extraction_warning: str | None


class CommitmentDetailResponse(CommitmentResponse):
    """Full commitment detail including immutable AI snapshot, reviews, and source pages."""

    ai_extraction_snapshot: dict[str, object] | None = None
    reviews: list[ReviewRecordResponse] = Field(default_factory=list)
    source_pages: list[SourcePageExcerptResponse] = Field(default_factory=list)


class CommitmentUpdate(BaseModel):
    """Human edit payload for correcting extracted commitment fields."""

    statement: str | None = Field(default=None, min_length=1, max_length=4000)
    normalized_description: str | None = Field(default=None, max_length=4000)
    commitment_type: CommitmentType | None = None
    category: str | None = Field(default=None, max_length=100)
    responsible_entity: str | None = Field(default=None, max_length=255)
    responsible_department: str | None = Field(default=None, max_length=255)
    target_quantity: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit: str | None = Field(default=None, max_length=50)
    original_deadline: date | None = None
    deadline_text: str | None = Field(default=None, max_length=255)
    frequency: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=255)
    required_activity: str | None = Field(default=None, max_length=4000)
    expected_outcome: str | None = Field(default=None, max_length=4000)
    reviewer_notes: str | None = Field(default=None, max_length=2000)

    @field_validator("statement")
    @classmethod
    def reject_blank_statement(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("statement must not be blank.")
        return cleaned

    @field_validator(
        "normalized_description",
        "category",
        "responsible_entity",
        "responsible_department",
        "unit",
        "deadline_text",
        "frequency",
        "location",
        "required_activity",
        "expected_outcome",
        "reviewer_notes",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None


class CommitmentReviewRequest(BaseModel):
    """Human review decision submission."""

    decision: Literal["approved", "rejected", "needs_correction"]
    comments: str | None = Field(default=None, max_length=2000)

    @field_validator("comments", mode="before")
    @classmethod
    def strip_comments(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None


class ProjectCommitmentSummaryResponse(BaseModel):
    """Backend-derived overview counts for project commitments and AI runs."""

    project_id: UUID
    total_candidates: int
    pending_review: int
    approved: int
    rejected: int
    needs_correction: int
    failed_extraction_jobs: int
    processing_extraction_jobs: int
    completed_extraction_jobs: int
    total_extraction_jobs: int
    categories: dict[str, int]

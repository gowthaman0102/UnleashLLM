"""Evidence, evidence extraction run, and evidence sufficiency assessment models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.commitment import Commitment
    from app.models.document import Document, DocumentExtractionRun, DocumentPage
    from app.models.project import Project


class EvidenceExtractionRun(UUIDMixin, TimestampMixin, Base):
    """Execution record and chunk diagnostics for AI evidence extraction."""

    __tablename__ = "evidence_extraction_runs"
    __table_args__ = (
        Index(
            "uq_evidence_extraction_one_processing",
            "document_id",
            unique=True,
            postgresql_where=text("status = 'processing'"),
        ),
        Index("ix_evidence_extraction_runs_document_id", "document_id"),
        Index("ix_evidence_extraction_runs_status", "status"),
        CheckConstraint(
            "status IN ('processing','completed','partial_completed','failed')",
            name="ck_evidence_extraction_run_status",
        ),
        CheckConstraint(
            "trigger_type IN ('manual','retry','reextract')",
            name="ck_evidence_extraction_trigger_type",
        ),
    )

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    document_extraction_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_extraction_runs.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(50), nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_chunks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_chunks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    candidate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_candidates_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    deduplicated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_statuses: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    public_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    worker_instance_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    document: Mapped["Document"] = relationship(
        back_populates="evidence_extraction_runs"
    )
    document_extraction_run: Mapped["DocumentExtractionRun | None"] = relationship()
    evidence_items: Mapped[list["Evidence"]] = relationship(
        back_populates="evidence_extraction_run",
        foreign_keys="Evidence.evidence_extraction_run_id",
    )


class Evidence(UUIDMixin, TimestampMixin, Base):
    """Structured evidence item extracted from a source document or submitted for a project."""

    __tablename__ = "evidence"
    __table_args__ = (
        Index("ix_evidence_source_document_id", "source_document_id"),
        Index("ix_evidence_review_status", "review_status"),
        Index("ix_evidence_category", "category"),
        Index("ix_evidence_project_active", "project_id", "is_active"),
        Index(
            "ix_evidence_project_active_tier",
            "project_id",
            "is_active",
            "evidence_tier",
        ),
        Index("ix_evidence_lat_lon", "latitude", "longitude"),
        CheckConstraint(
            "review_status IN ('pending_review','approved','rejected','needs_correction')",
            name="ck_evidence_review_status",
        ),
        CheckConstraint(
            "evidence_tier IN ('activity_reported','evidence_submitted','outcome_verified')",
            name="ck_evidence_tier",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_evidence_latitude_range",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_evidence_longitude_range",
        ),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_evidence_coordinate_pair",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    commitment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("commitments.id", ondelete="SET NULL"), nullable=True
    )
    source_document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    evidence_extraction_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("evidence_extraction_runs.id", ondelete="SET NULL"), nullable=True
    )
    document_extraction_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_extraction_runs.id", ondelete="SET NULL"), nullable=True
    )
    document_page_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_pages.id", ondelete="SET NULL"), nullable=True
    )
    evidence_type: Mapped[str] = mapped_column(String(50), nullable=False)
    evidence_tier: Mapped[str] = mapped_column(
        String(50), default="evidence_submitted", nullable=False
    )
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reported_activity: Mapped[str | None] = mapped_column(Text, nullable=True)
    measured_value: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reporting_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    reporting_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    reporting_period_label: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    responsible_entity: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_section_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_references: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    ambiguous_or_missing: Mapped[list[str]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    validation_flags: Mapped[list[str]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    evidence_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    spatial_precision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    ai_extraction_snapshot: Mapped[dict[str, object] | None] = mapped_column(
        JSONB, nullable=True
    )
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    schema_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    extraction_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    superseded_by_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("evidence_extraction_runs.id", ondelete="SET NULL"), nullable=True
    )
    review_status: Mapped[str] = mapped_column(
        String(50), default="pending_review", nullable=False
    )
    human_edited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="evidence")
    commitment: Mapped["Commitment | None"] = relationship(back_populates="evidence")
    source_document: Mapped["Document | None"] = relationship(back_populates="evidence")
    evidence_extraction_run: Mapped["EvidenceExtractionRun | None"] = relationship(
        back_populates="evidence_items",
        foreign_keys=[evidence_extraction_run_id],
    )
    document_page: Mapped["DocumentPage | None"] = relationship()
    assessments: Mapped[list["EvidenceAssessment"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan"
    )


class EvidenceAssessment(UUIDMixin, TimestampMixin, Base):
    """Separate activity, output, outcome, and impact evidence assessment."""

    __tablename__ = "evidence_assessments"
    __table_args__ = (
        CheckConstraint(
            "assessment_level IN ('activity','output','outcome','long_term_impact')",
            name="ck_evidence_assessment_level",
        ),
        CheckConstraint(
            "review_status IN ('pending_review','approved','rejected','needs_correction')",
            name="ck_evidence_assessment_review_status",
        ),
    )

    evidence_id: Mapped[UUID] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False
    )
    commitment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("commitments.id", ondelete="SET NULL"), nullable=True
    )
    assessment_level: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    what_it_supports: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_it_does_not_establish: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    review_recommendation: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_citations: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    review_status: Mapped[str] = mapped_column(
        String(50), default="pending_review", nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    evidence: Mapped["Evidence"] = relationship(back_populates="assessments")

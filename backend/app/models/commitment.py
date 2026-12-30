"""Environmental commitment and AI extraction run models."""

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
    from app.models.document import Document, DocumentExtractionRun, DocumentPage
    from app.models.evidence import Evidence
    from app.models.finding import Finding
    from app.models.project import Project


class CommitmentExtractionRun(UUIDMixin, TimestampMixin, Base):
    """Execution record and chunk diagnostics for AI commitment extraction."""

    __tablename__ = "commitment_extraction_runs"
    __table_args__ = (
        Index(
            "uq_commitment_extraction_one_processing",
            "document_id",
            unique=True,
            postgresql_where=text("status = 'processing'"),
        ),
        Index("ix_commitment_extraction_runs_document_id", "document_id"),
        Index("ix_commitment_extraction_runs_status", "status"),
        CheckConstraint(
            "status IN ('processing','completed','partial_completed','failed')",
            name="ck_commitment_extraction_run_status",
        ),
        CheckConstraint(
            "trigger_type IN ('manual','retry','reextract')",
            name="ck_commitment_extraction_trigger_type",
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
        back_populates="commitment_extraction_runs"
    )
    document_extraction_run: Mapped["DocumentExtractionRun | None"] = relationship()
    commitments: Mapped[list["Commitment"]] = relationship(
        back_populates="commitment_extraction_run",
        foreign_keys="Commitment.commitment_extraction_run_id",
    )


class Commitment(UUIDMixin, TimestampMixin, Base):
    """Structured environmental commitment extracted from a source document."""

    __tablename__ = "commitments"
    __table_args__ = (
        Index("ix_commitments_document_id", "document_id"),
        Index("ix_commitments_review_status", "review_status"),
        Index("ix_commitments_category", "category"),
        Index("ix_commitments_run_id", "commitment_extraction_run_id"),
        Index("ix_commitments_project_active", "project_id", "is_active"),
        Index(
            "ix_commitments_project_active_category",
            "project_id",
            "is_active",
            "category",
        ),
        CheckConstraint(
            "review_status IN ('pending_review','approved','rejected','needs_correction')",
            name="ck_commitments_review_status",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    commitment_extraction_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("commitment_extraction_runs.id", ondelete="SET NULL"), nullable=True
    )
    document_extraction_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_extraction_runs.id", ondelete="SET NULL"), nullable=True
    )
    document_page_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_pages.id", ondelete="SET NULL"), nullable=True
    )
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    commitment_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    responsible_entity: Mapped[str | None] = mapped_column(String(255), nullable=True)
    responsible_department: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    target_quantity: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    original_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    deadline_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(100), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    required_activity: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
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
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    ai_raw_statement: Mapped[str | None] = mapped_column(Text, nullable=True)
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
        ForeignKey("commitment_extraction_runs.id", ondelete="SET NULL"), nullable=True
    )
    review_status: Mapped[str] = mapped_column(
        String(50), default="pending_review", nullable=False
    )
    human_edited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="commitments")
    document: Mapped["Document | None"] = relationship(back_populates="commitments")
    commitment_extraction_run: Mapped["CommitmentExtractionRun | None"] = relationship(
        back_populates="commitments",
        foreign_keys=[commitment_extraction_run_id],
    )
    document_page: Mapped["DocumentPage | None"] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="commitment")
    findings: Mapped[list["Finding"]] = relationship(back_populates="commitment")

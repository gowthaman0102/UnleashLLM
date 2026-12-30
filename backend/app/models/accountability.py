"""Accountability analysis runs and M:N commitment-to-evidence matching models."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
    from app.models.evidence import Evidence
    from app.models.project import Project


class AccountabilityAnalysisRun(UUIDMixin, TimestampMixin, Base):
    """Execution record for commitment-to-evidence matching and promise drift analysis."""

    __tablename__ = "accountability_analysis_runs"
    __table_args__ = (
        Index(
            "uq_accountability_analysis_one_processing",
            "project_id",
            unique=True,
            postgresql_where=text("status = 'processing'"),
        ),
        Index("ix_accountability_analysis_runs_project_id", "project_id"),
        Index("ix_accountability_analysis_runs_status", "status"),
        CheckConstraint(
            "status IN ('processing','completed','partial_completed','failed')",
            name="ck_accountability_analysis_run_status",
        ),
        CheckConstraint(
            "trigger_type IN ('manual','retry','reassessment')",
            name="ck_accountability_analysis_trigger_type",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    trigger_type: Mapped[str] = mapped_column(
        String(50), default="manual", nullable=False
    )
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(50), nullable=False)
    commitments_analyzed: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    evidence_analyzed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    matches_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    findings_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reassessment_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    project: Mapped["Project"] = relationship()


class CommitmentEvidenceMatch(UUIDMixin, TimestampMixin, Base):
    """M:N traceability link between an approved commitment and an active evidence item."""

    __tablename__ = "commitment_evidence_matches"
    __table_args__ = (
        Index("ix_commitment_evidence_matches_project_id", "project_id"),
        Index("ix_commitment_evidence_matches_commitment_id", "commitment_id"),
        Index("ix_commitment_evidence_matches_evidence_id", "evidence_id"),
        Index("ix_commitment_evidence_matches_review_status", "review_status"),
        Index(
            "uq_active_commitment_evidence_pair",
            "commitment_id",
            "evidence_id",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
        ),
        CheckConstraint(
            "match_status IN ('supports','partial_support','contradicts','insufficient_evidence','unrelated')",
            name="ck_commitment_evidence_match_status",
        ),
        CheckConstraint(
            "review_status IN ('pending_review','approved','rejected','needs_correction')",
            name="ck_commitment_evidence_match_review_status",
        ),
        CheckConstraint(
            "created_by_mode IN ('ai_assisted','manual')",
            name="ck_commitment_evidence_match_mode",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    commitment_id: Mapped[UUID] = mapped_column(
        ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False
    )
    evidence_id: Mapped[UUID] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False
    )
    analysis_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("accountability_analysis_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    match_status: Mapped[str] = mapped_column(String(50), nullable=False)
    match_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    matched_dimensions: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    mismatch_reasons: Mapped[list[str]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_citations: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    ai_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    schema_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_by_mode: Mapped[str] = mapped_column(
        String(30), default="ai_assisted", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    superseded_by_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("accountability_analysis_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_status: Mapped[str] = mapped_column(
        String(50), default="pending_review", nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    project: Mapped["Project"] = relationship()
    commitment: Mapped["Commitment"] = relationship()
    evidence: Mapped["Evidence"] = relationship()
    analysis_run: Mapped["AccountabilityAnalysisRun | None"] = relationship(
        foreign_keys=[analysis_run_id]
    )

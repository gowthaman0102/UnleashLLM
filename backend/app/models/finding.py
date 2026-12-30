"""Drift / finding comparison model preserving original promises and verified findings."""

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
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.accountability import (
        AccountabilityAnalysisRun,
        CommitmentEvidenceMatch,
    )
    from app.models.amendment import CommitmentAmendment
    from app.models.commitment import Commitment
    from app.models.evidence import Evidence
    from app.models.project import Project


class Finding(UUIDMixin, TimestampMixin, Base):
    """Promise drift, missing report, quantity shortfall, contradiction, or amendment finding."""

    __tablename__ = "findings"
    __table_args__ = (
        Index("ix_findings_project_id", "project_id"),
        Index("ix_findings_commitment_id", "commitment_id"),
        Index("ix_findings_evidence_id", "evidence_id"),
        Index("ix_findings_review_status", "review_status"),
        Index("ix_findings_discrepancy_status", "discrepancy_status"),
        Index(
            "ix_findings_project_active_status",
            "project_id",
            "is_active",
            "discrepancy_status",
        ),
        CheckConstraint(
            "review_status IN ('pending_review','approved','rejected','needs_correction')",
            name="ck_findings_review_status",
        ),
        CheckConstraint(
            "discrepancy_status IN ('no_discrepancy','potential_discrepancy','confirmed_discrepancy','dismissed')",
            name="ck_findings_discrepancy_status",
        ),
        CheckConstraint(
            "finding_type IN ('missed_deadline','delayed_implementation','missing_periodic_report','quantity_shortfall','contradictory_evidence','incomplete_evidence','unauthorized_amendment','amendment_variance','no_evidence_submitted')",
            name="ck_findings_type",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    commitment_id: Mapped[UUID] = mapped_column(
        ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False
    )
    evidence_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="SET NULL"), nullable=True
    )
    match_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("commitment_evidence_matches.id", ondelete="SET NULL"), nullable=True
    )
    analysis_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("accountability_analysis_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    amendment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("commitment_amendments.id", ondelete="SET NULL"), nullable=True
    )
    finding_type: Mapped[str] = mapped_column(String(50), nullable=False)
    classification: Mapped[str] = mapped_column(String(50), nullable=False)
    discrepancy_status: Mapped[str] = mapped_column(
        String(50), default="potential_discrepancy", nullable=False
    )
    original_statement: Mapped[str] = mapped_column(Text, nullable=False)
    later_statement: Mapped[str] = mapped_column(Text, nullable=False)
    difference: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    expected_value: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    reported_value: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    expected_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reported_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    expected_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    reported_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    deterministic_metrics: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    missing_or_contradictory_details: Mapped[list[str]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    source_citations: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    ai_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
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

    project: Mapped["Project"] = relationship(back_populates="findings")
    commitment: Mapped["Commitment"] = relationship(back_populates="findings")
    evidence: Mapped["Evidence | None"] = relationship()
    match: Mapped["CommitmentEvidenceMatch | None"] = relationship()
    analysis_run: Mapped["AccountabilityAnalysisRun | None"] = relationship(
        foreign_keys=[analysis_run_id]
    )
    amendment: Mapped["CommitmentAmendment | None"] = relationship()

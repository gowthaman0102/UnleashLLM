"""Persistent stakeholder accountability report model and immutable snapshots."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.project import Project


REPORT_TYPES = (
    "project_accountability",
    "environmental_commitments",
    "evidence_verification",
    "promise_drift_discrepancy",
    "environmental_analytics",
    "geospatial_project",
    "comprehensive_project",
    "portfolio_accountability",
)

REPORT_LANGUAGES = ("en", "ta")

REPORT_STATUSES = ("processing", "completed", "failed")


class Report(UUIDMixin, TimestampMixin, Base):
    """Generated environmental accountability report with snapshot and export metadata."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            "report_type IN ('project_accountability', 'environmental_commitments', 'evidence_verification', 'promise_drift_discrepancy', 'environmental_analytics', 'geospatial_project', 'comprehensive_project', 'portfolio_accountability')",
            name="ck_reports_report_type",
        ),
        CheckConstraint(
            "language IN ('en', 'ta')",
            name="ck_reports_language",
        ),
        CheckConstraint(
            "status IN ('processing', 'completed', 'failed')",
            name="ck_reports_status",
        ),
        CheckConstraint(
            "version >= 1",
            name="ck_reports_version_positive",
        ),
        CheckConstraint(
            "(report_type = 'portfolio_accountability' AND project_id IS NULL) OR (report_type <> 'portfolio_accountability' AND project_id IS NOT NULL)",
            name="ck_reports_project_scope",
        ),
        CheckConstraint(
            "reporting_period_start IS NULL OR reporting_period_end IS NULL OR reporting_period_end >= reporting_period_start",
            name="ck_reports_reporting_period_order",
        ),
        Index("ix_reports_project_id", "project_id"),
        Index("ix_reports_report_type", "report_type"),
        Index("ix_reports_status", "status"),
        Index("ix_reports_language", "language"),
        Index("ix_reports_created_at", "created_at"),
        Index("ix_reports_parent_report_id", "parent_report_id"),
    )

    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True
    )
    parent_report_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="processing"
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    reporting_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    reporting_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    include_ai_summary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    ai_summary_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ai_model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    executive_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    pdf_renderer_engine: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pdf_stored_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pdf_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    pdf_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pdf_page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    csv_stored_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    csv_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    csv_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)

    json_stored_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    json_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    json_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)

    report_snapshot: Mapped[dict[str, object] | None] = mapped_column(
        JSONB, nullable=True
    )
    source_summary: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    worker_instance_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    public_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    project: Mapped["Project | None"] = relationship(back_populates="reports")
    parent_report: Mapped["Report | None"] = relationship(remote_side="Report.id")

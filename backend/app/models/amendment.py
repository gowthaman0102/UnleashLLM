"""Commitment amendment model tracking formal modifications vs unverified changes."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.commitment import Commitment
    from app.models.document import Document
    from app.models.project import Project


class CommitmentAmendment(UUIDMixin, TimestampMixin, Base):
    """Proposed or authorized modification to an approved environmental commitment."""

    __tablename__ = "commitment_amendments"
    __table_args__ = (
        Index("ix_commitment_amendments_project_id", "project_id"),
        Index("ix_commitment_amendments_commitment_id", "commitment_id"),
        Index("ix_commitment_amendments_review_status", "review_status"),
        CheckConstraint(
            "review_status IN ('pending_review','approved','rejected','needs_correction')",
            name="ck_commitment_amendment_review_status",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    commitment_id: Mapped[UUID] = mapped_column(
        ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False
    )
    source_document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    amendment_title: Mapped[str] = mapped_column(String(255), nullable=False)
    amendment_summary: Mapped[str] = mapped_column(Text, nullable=False)
    amendment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    new_target_quantity: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    new_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    new_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    new_frequency: Mapped[str | None] = mapped_column(String(100), nullable=True)
    authorization_reference: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_section_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(50), default="pending_review", nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    project: Mapped["Project"] = relationship()
    commitment: Mapped["Commitment"] = relationship()
    source_document: Mapped["Document | None"] = relationship()

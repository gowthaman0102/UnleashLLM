"""Evidence and evidence sufficiency assessment models."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Date, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.commitment import Commitment
    from app.models.document import Document
    from app.models.project import Project


class Evidence(UUIDMixin, TimestampMixin, Base):
    """Evidence item linked to a commitment or project."""

    __tablename__ = "evidence"

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    commitment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("commitments.id", ondelete="SET NULL"), nullable=True
    )
    source_document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    evidence_type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    evidence_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(50), default="pending_review", nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="evidence")
    commitment: Mapped["Commitment | None"] = relationship(back_populates="evidence")
    source_document: Mapped["Document | None"] = relationship(back_populates="evidence")
    assessments: Mapped[list["EvidenceAssessment"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan"
    )


class EvidenceAssessment(UUIDMixin, TimestampMixin, Base):
    """Separate activity, output, outcome, and impact evidence assessment."""

    __tablename__ = "evidence_assessments"

    evidence_id: Mapped[UUID] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False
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

    evidence: Mapped["Evidence"] = relationship(back_populates="assessments")

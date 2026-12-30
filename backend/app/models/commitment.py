"""Environmental commitment model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Date, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.evidence import Evidence
    from app.models.finding import Finding
    from app.models.project import Project


class Commitment(UUIDMixin, TimestampMixin, Base):
    """Structured environmental commitment extracted from a source document."""

    __tablename__ = "commitments"

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    responsible_entity: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    target_quantity: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    original_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(100), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    required_activity: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_page: Mapped[int | None] = mapped_column(nullable=True)
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(50), default="pending_review", nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="commitments")
    document: Mapped["Document | None"] = relationship(back_populates="commitments")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="commitment")
    findings: Mapped[list["Finding"]] = relationship(back_populates="commitment")

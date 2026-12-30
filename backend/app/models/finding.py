"""Promise drift finding model."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.commitment import Commitment
    from app.models.project import Project


class Finding(UUIDMixin, TimestampMixin, Base):
    """Detected difference between a commitment and later reporting."""

    __tablename__ = "findings"

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    commitment_id: Mapped[UUID] = mapped_column(
        ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False
    )
    finding_type: Mapped[str] = mapped_column(String(50), nullable=False)
    classification: Mapped[str] = mapped_column(String(50), nullable=False)
    original_statement: Mapped[str] = mapped_column(Text, nullable=False)
    later_statement: Mapped[str] = mapped_column(Text, nullable=False)
    difference: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    source_citations: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, default=list, nullable=False
    )
    review_status: Mapped[str] = mapped_column(
        String(50), default="pending_review", nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="findings")
    commitment: Mapped["Commitment"] = relationship(back_populates="findings")

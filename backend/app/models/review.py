"""Human review decision model."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.user import User


class Review(UUIDMixin, TimestampMixin, Base):
    """Human review decision for an AI-generated or extracted record."""

    __tablename__ = "reviews"

    reviewable_type: Mapped[str] = mapped_column(String(50), nullable=False)
    reviewable_id: Mapped[UUID] = mapped_column(nullable=False)
    reviewer_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decision: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="completed", nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)

    reviewer: Mapped["User | None"] = relationship(back_populates="reviews")

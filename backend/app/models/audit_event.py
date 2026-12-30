"""Immutable audit event model."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.user import User


class AuditEvent(UUIDMixin, TimestampMixin, Base):
    """Audit trail entry for important application changes."""

    __tablename__ = "audit_events"

    actor_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(nullable=False)
    changes: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )

    actor: Mapped["User | None"] = relationship(back_populates="audit_events")

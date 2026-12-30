"""Reusable SQLAlchemy model types."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, UUID as SQLUUID
from sqlalchemy.orm import Mapped, mapped_column


class UUIDMixin:
    """Provide a UUID primary key."""

    id: Mapped[UUID] = mapped_column(
        SQLUUID(as_uuid=True), primary_key=True, default=uuid4
    )


class TimestampMixin:
    """Provide UTC creation and update timestamps."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

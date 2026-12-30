"""User and role model."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.audit_event import AuditEvent
    from app.models.document import Document
    from app.models.project import Project
    from app.models.review import Review


class User(UUIDMixin, TimestampMixin, Base):
    """Application user with role-based access metadata."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="viewer", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    projects: Mapped[list["Project"]] = relationship(back_populates="created_by")
    documents: Mapped[list["Document"]] = relationship(back_populates="created_by")
    reviews: Mapped[list["Review"]] = relationship(back_populates="reviewer")
    audit_events: Mapped[list["AuditEvent"]] = relationship(back_populates="actor")

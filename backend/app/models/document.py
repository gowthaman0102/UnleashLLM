"""Document and document page models."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from datetime import date, datetime
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.commitment import Commitment, CommitmentExtractionRun
    from app.models.evidence import Evidence, EvidenceExtractionRun
    from app.models.project import Project
    from app.models.user import User


class Document(UUIDMixin, TimestampMixin, Base):
    """Uploaded source document associated with a project."""

    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_project_role", "project_id", "document_role"),
        CheckConstraint(
            "document_role IN ('commitment_source','evidence_report','amendment','general')",
            name="ck_documents_role",
        ),
        CheckConstraint(
            "reporting_period_end IS NULL OR reporting_period_start IS NULL OR reporting_period_end >= reporting_period_start",
            name="ck_documents_reporting_period",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    document_role: Mapped[str] = mapped_column(
        String(50), default="commitment_source", nullable=False
    )
    document_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reporting_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    reporting_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="uploaded", nullable=False)
    extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    public_extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    project: Mapped["Project"] = relationship(back_populates="documents")
    created_by: Mapped["User | None"] = relationship(back_populates="documents")
    pages: Mapped[list["DocumentPage"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    commitments: Mapped[list["Commitment"]] = relationship(back_populates="document")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="source_document")
    extraction_runs: Mapped[list["DocumentExtractionRun"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    commitment_extraction_runs: Mapped[list["CommitmentExtractionRun"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    evidence_extraction_runs: Mapped[list["EvidenceExtractionRun"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentExtractionRun(UUIDMixin, TimestampMixin, Base):
    """One extraction attempt and its provenance."""

    __tablename__ = "document_extraction_runs"
    __table_args__ = (
        Index(
            "uq_document_extraction_one_processing",
            "document_id",
            unique=True,
            postgresql_where=text("status = 'processing'"),
        ),
    )

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(50), nullable=False)
    method_version: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    public_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    trigger_type: Mapped[str] = mapped_column(String(50), nullable=False)
    worker_token: Mapped[str | None] = mapped_column(String(64), nullable=True)

    document: Mapped["Document"] = relationship(back_populates="extraction_runs")
    pages: Mapped[list["DocumentPage"]] = relationship(back_populates="extraction_run")


class DocumentPage(UUIDMixin, TimestampMixin, Base):
    """Page-level source text for citation and preview."""

    __tablename__ = "document_pages"

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(50), nullable=False)
    extraction_warning: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_extraction_runs.id", ondelete="CASCADE"), nullable=True
    )
    source_section: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_section_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extraction_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    extraction_method_version: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )

    document: Mapped["Document"] = relationship(back_populates="pages")
    extraction_run: Mapped["DocumentExtractionRun | None"] = relationship(
        back_populates="pages"
    )

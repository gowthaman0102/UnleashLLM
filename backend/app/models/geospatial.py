"""Geospatial monitoring sites and spatial verification models."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.commitment import Commitment
    from app.models.document import Document
    from app.models.evidence import Evidence
    from app.models.project import Project


GEOSPATIAL_SITE_TYPES = (
    "project_boundary",
    "monitoring_station",
    "plantation_plot",
    "discharge_point",
    "waste_facility",
    "community_receptor",
    "reference_site",
)

GEOSPATIAL_COORDINATE_SOURCES = (
    "manual_entry",
    "document_extracted",
    "project_centroid",
    "field_gps",
)

GEOSPATIAL_PRECISION_LABELS = (
    "exact_gps",
    "approximate",
    "district_centroid",
)

GEOSPATIAL_VERIFICATION_STATUSES = (
    "pending_verification",
    "verified",
    "disputed",
)


class GeospatialSite(UUIDMixin, TimestampMixin, Base):
    """Named project/evidence geospatial monitoring location with provenance and verification."""

    __tablename__ = "geospatial_sites"
    __table_args__ = (
        CheckConstraint(
            "latitude >= -90 AND latitude <= 90",
            name="ck_geospatial_sites_latitude_range",
        ),
        CheckConstraint(
            "longitude >= -180 AND longitude <= 180",
            name="ck_geospatial_sites_longitude_range",
        ),
        CheckConstraint(
            "buffer_radius_km IS NULL OR (buffer_radius_km >= 0 AND buffer_radius_km <= 500)",
            name="ck_geospatial_sites_buffer_radius_range",
        ),
        CheckConstraint(
            "site_type IN ('project_boundary', 'monitoring_station', 'plantation_plot', 'discharge_point', 'waste_facility', 'community_receptor', 'reference_site')",
            name="ck_geospatial_sites_site_type",
        ),
        CheckConstraint(
            "coordinate_source IN ('manual_entry', 'document_extracted', 'project_centroid', 'field_gps')",
            name="ck_geospatial_sites_coordinate_source",
        ),
        CheckConstraint(
            "precision_label IN ('exact_gps', 'approximate', 'district_centroid')",
            name="ck_geospatial_sites_precision_label",
        ),
        CheckConstraint(
            "verification_status IN ('pending_verification', 'verified', 'disputed')",
            name="ck_geospatial_sites_verification_status",
        ),
        Index("ix_geospatial_sites_project_id", "project_id"),
        Index("ix_geospatial_sites_verification_status", "verification_status"),
        Index("ix_geospatial_sites_lat_lon", "latitude", "longitude"),
        Index("ix_geospatial_sites_commitment_id", "commitment_id"),
        Index("ix_geospatial_sites_evidence_id", "evidence_id"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    commitment_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("commitments.id", ondelete="SET NULL"), nullable=True
    )
    evidence_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="SET NULL"), nullable=True
    )
    source_document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    site_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="monitoring_station"
    )
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    buffer_radius_km: Mapped[Decimal | None] = mapped_column(
        Numeric(8, 3), nullable=True
    )
    coordinate_source: Mapped[str] = mapped_column(
        String(64), nullable=False, default="manual_entry"
    )
    precision_label: Mapped[str] = mapped_column(
        String(32), nullable=False, default="approximate"
    )
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending_verification"
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="geospatial_sites")
    commitment: Mapped["Commitment | None"] = relationship()
    evidence: Mapped["Evidence | None"] = relationship()
    source_document: Mapped["Document | None"] = relationship()

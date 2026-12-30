"""Phase 6 advanced analytics indexes, coordinate constraints, and geospatial_sites table.

Revision ID: 20261230_0010
Revises: 20261230_0009
Create Date: 2026-12-30 22:50:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261230_0010"
down_revision = "20261230_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "geospatial_sites",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("commitment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("evidence_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "site_type",
            sa.String(length=64),
            nullable=False,
            server_default="monitoring_station",
        ),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column(
            "buffer_radius_km", sa.Numeric(precision=8, scale=3), nullable=True
        ),
        sa.Column(
            "coordinate_source",
            sa.String(length=64),
            nullable=False,
            server_default="manual_entry",
        ),
        sa.Column(
            "precision_label",
            sa.String(length=32),
            nullable=False,
            server_default="approximate",
        ),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_reference", sa.String(length=255), nullable=True),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending_verification",
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["commitment_id"],
            ["commitments.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_document_id"],
            ["documents.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "latitude >= -90 AND latitude <= 90",
            name="ck_geospatial_sites_latitude_range",
        ),
        sa.CheckConstraint(
            "longitude >= -180 AND longitude <= 180",
            name="ck_geospatial_sites_longitude_range",
        ),
        sa.CheckConstraint(
            "buffer_radius_km IS NULL OR (buffer_radius_km >= 0 AND buffer_radius_km <= 500)",
            name="ck_geospatial_sites_buffer_radius_range",
        ),
        sa.CheckConstraint(
            "site_type IN ('project_boundary', 'monitoring_station', 'plantation_plot', 'discharge_point', 'waste_facility', 'community_receptor', 'reference_site')",
            name="ck_geospatial_sites_site_type",
        ),
        sa.CheckConstraint(
            "coordinate_source IN ('manual_entry', 'document_extracted', 'project_centroid', 'field_gps')",
            name="ck_geospatial_sites_coordinate_source",
        ),
        sa.CheckConstraint(
            "precision_label IN ('exact_gps', 'approximate', 'district_centroid')",
            name="ck_geospatial_sites_precision_label",
        ),
        sa.CheckConstraint(
            "verification_status IN ('pending_verification', 'verified', 'disputed')",
            name="ck_geospatial_sites_verification_status",
        ),
    )
    op.create_index(
        "ix_geospatial_sites_project_id", "geospatial_sites", ["project_id"]
    )
    op.create_index(
        "ix_geospatial_sites_verification_status",
        "geospatial_sites",
        ["verification_status"],
    )
    op.create_index(
        "ix_geospatial_sites_lat_lon",
        "geospatial_sites",
        ["latitude", "longitude"],
    )
    op.create_index(
        "ix_geospatial_sites_commitment_id", "geospatial_sites", ["commitment_id"]
    )
    op.create_index(
        "ix_geospatial_sites_evidence_id", "geospatial_sites", ["evidence_id"]
    )

    op.add_column(
        "evidence",
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("spatial_precision", sa.String(length=32), nullable=True),
    )
    op.create_check_constraint(
        "ck_evidence_latitude_range",
        "evidence",
        "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
    )
    op.create_check_constraint(
        "ck_evidence_longitude_range",
        "evidence",
        "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
    )
    op.create_check_constraint(
        "ck_evidence_coordinate_pair",
        "evidence",
        "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
    )
    op.create_index(
        "ix_evidence_lat_lon", "evidence", ["latitude", "longitude"]
    )
    op.create_index(
        "ix_evidence_project_active_tier",
        "evidence",
        ["project_id", "is_active", "evidence_tier"],
    )

    op.create_check_constraint(
        "ck_projects_latitude_range",
        "projects",
        "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
    )
    op.create_check_constraint(
        "ck_projects_longitude_range",
        "projects",
        "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
    )
    op.create_check_constraint(
        "ck_projects_coordinate_pair",
        "projects",
        "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
    )
    op.create_index("ix_projects_state_status", "projects", ["state", "status"])
    op.create_index("ix_projects_lat_lon", "projects", ["latitude", "longitude"])

    op.create_index(
        "ix_commitments_project_active_category",
        "commitments",
        ["project_id", "is_active", "category"],
    )
    op.create_index(
        "ix_findings_project_active_status",
        "findings",
        ["project_id", "is_active", "discrepancy_status"],
    )


def downgrade() -> None:
    op.drop_index("ix_findings_project_active_status", table_name="findings")
    op.drop_index("ix_commitments_project_active_category", table_name="commitments")

    op.drop_index("ix_projects_lat_lon", table_name="projects")
    op.drop_index("ix_projects_state_status", table_name="projects")
    op.drop_constraint("ck_projects_coordinate_pair", "projects", type_="check")
    op.drop_constraint("ck_projects_longitude_range", "projects", type_="check")
    op.drop_constraint("ck_projects_latitude_range", "projects", type_="check")

    op.drop_index("ix_evidence_project_active_tier", table_name="evidence")
    op.drop_index("ix_evidence_lat_lon", table_name="evidence")
    op.drop_constraint("ck_evidence_coordinate_pair", "evidence", type_="check")
    op.drop_constraint("ck_evidence_longitude_range", "evidence", type_="check")
    op.drop_constraint("ck_evidence_latitude_range", "evidence", type_="check")
    op.drop_column("evidence", "spatial_precision")
    op.drop_column("evidence", "longitude")
    op.drop_column("evidence", "latitude")

    op.drop_index("ix_geospatial_sites_evidence_id", table_name="geospatial_sites")
    op.drop_index("ix_geospatial_sites_commitment_id", table_name="geospatial_sites")
    op.drop_index("ix_geospatial_sites_lat_lon", table_name="geospatial_sites")
    op.drop_index(
        "ix_geospatial_sites_verification_status", table_name="geospatial_sites"
    )
    op.drop_index("ix_geospatial_sites_project_id", table_name="geospatial_sites")
    op.drop_table("geospatial_sites")

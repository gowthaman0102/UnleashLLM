"""Phase 7 stakeholder accountability reports table and provenance indexes.

Revision ID: 20261230_0011
Revises: 20261230_0010
Create Date: 2026-12-30 23:18:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261230_0011"
down_revision = "20261230_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("parent_report_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("report_type", sa.String(length=64), nullable=False),
        sa.Column(
            "language", sa.String(length=8), nullable=False, server_default="en"
        ),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="processing",
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("reporting_period_start", sa.Date(), nullable=True),
        sa.Column("reporting_period_end", sa.Date(), nullable=True),
        sa.Column(
            "include_ai_summary",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("ai_summary_status", sa.String(length=32), nullable=True),
        sa.Column("ai_model_name", sa.String(length=100), nullable=True),
        sa.Column("executive_summary", sa.Text(), nullable=True),
        sa.Column("pdf_renderer_engine", sa.String(length=32), nullable=True),
        sa.Column("pdf_stored_filename", sa.String(length=255), nullable=True),
        sa.Column("pdf_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("pdf_sha256", sa.String(length=64), nullable=True),
        sa.Column("pdf_page_count", sa.Integer(), nullable=True),
        sa.Column("csv_stored_filename", sa.String(length=255), nullable=True),
        sa.Column("csv_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("csv_sha256", sa.String(length=64), nullable=True),
        sa.Column("json_stored_filename", sa.String(length=255), nullable=True),
        sa.Column("json_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("json_sha256", sa.String(length=64), nullable=True),
        sa.Column(
            "report_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "source_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("worker_instance_id", sa.String(length=64), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("public_error", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            ["project_id"], ["projects.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["parent_report_id"], ["reports.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "report_type IN ('project_accountability', 'environmental_commitments', 'evidence_verification', 'promise_drift_discrepancy', 'environmental_analytics', 'geospatial_project', 'comprehensive_project', 'portfolio_accountability')",
            name="ck_reports_report_type",
        ),
        sa.CheckConstraint("language IN ('en', 'ta')", name="ck_reports_language"),
        sa.CheckConstraint(
            "status IN ('processing', 'completed', 'failed')",
            name="ck_reports_status",
        ),
        sa.CheckConstraint("version >= 1", name="ck_reports_version_positive"),
        sa.CheckConstraint(
            "(report_type = 'portfolio_accountability' AND project_id IS NULL) OR (report_type <> 'portfolio_accountability' AND project_id IS NOT NULL)",
            name="ck_reports_project_scope",
        ),
        sa.CheckConstraint(
            "reporting_period_start IS NULL OR reporting_period_end IS NULL OR reporting_period_end >= reporting_period_start",
            name="ck_reports_reporting_period_order",
        ),
    )
    op.create_index("ix_reports_project_id", "reports", ["project_id"])
    op.create_index("ix_reports_report_type", "reports", ["report_type"])
    op.create_index("ix_reports_status", "reports", ["status"])
    op.create_index("ix_reports_language", "reports", ["language"])
    op.create_index("ix_reports_created_at", "reports", ["created_at"])
    op.create_index("ix_reports_parent_report_id", "reports", ["parent_report_id"])


def downgrade() -> None:
    op.drop_index("ix_reports_parent_report_id", table_name="reports")
    op.drop_index("ix_reports_created_at", table_name="reports")
    op.drop_index("ix_reports_language", table_name="reports")
    op.drop_index("ix_reports_status", table_name="reports")
    op.drop_index("ix_reports_report_type", table_name="reports")
    op.drop_index("ix_reports_project_id", table_name="reports")
    op.drop_table("reports")

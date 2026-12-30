"""add phase 5 evidence extraction runs and evidence provenance columns

Revision ID: 20261230_0008
Revises: 20261230_0007
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261230_0008"
down_revision = "20261230_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evidence_extraction_runs",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_extraction_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("document_extraction_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("trigger_type", sa.String(50), nullable=False),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.String(50), nullable=False),
        sa.Column("schema_version", sa.String(50), nullable=False),
        sa.Column(
            "chunk_count", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "processed_chunks",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "failed_chunks", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "candidate_count", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "rejected_candidates_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "deduplicated_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "chunk_statuses",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(50), nullable=True),
        sa.Column("public_error", sa.Text(), nullable=True),
        sa.Column("worker_instance_id", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('processing','completed','partial_completed','failed')",
            name="ck_evidence_extraction_run_status",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('manual','retry','reextract')",
            name="ck_evidence_extraction_trigger_type",
        ),
    )
    op.create_index(
        "uq_evidence_extraction_one_processing",
        "evidence_extraction_runs",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status = 'processing'"),
    )
    op.create_index(
        "ix_evidence_extraction_runs_document_id",
        "evidence_extraction_runs",
        ["document_id"],
    )
    op.create_index(
        "ix_evidence_extraction_runs_status",
        "evidence_extraction_runs",
        ["status"],
    )

    op.add_column(
        "evidence",
        sa.Column(
            "evidence_extraction_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("evidence_extraction_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "document_extraction_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("document_extraction_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "document_page_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("document_pages.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "evidence_tier",
            sa.String(50),
            nullable=False,
            server_default="evidence_submitted",
        ),
    )
    op.add_column(
        "evidence",
        sa.Column("category", sa.String(100), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("reported_activity", sa.Text(), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("measured_value", sa.Numeric(20, 6), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("unit", sa.String(50), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("reporting_period_start", sa.Date(), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("reporting_period_end", sa.Date(), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("reporting_period_label", sa.String(100), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column("responsible_entity", sa.String(255), nullable=True),
    )
    op.add_column("evidence", sa.Column("source_quote", sa.Text(), nullable=True))
    op.add_column(
        "evidence", sa.Column("source_section_ref", sa.String(100), nullable=True)
    )
    op.add_column(
        "evidence", sa.Column("source_char_start", sa.Integer(), nullable=True)
    )
    op.add_column("evidence", sa.Column("source_char_end", sa.Integer(), nullable=True))
    op.add_column(
        "evidence",
        sa.Column(
            "source_references",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "ambiguous_or_missing",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "validation_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "ai_extraction_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column("evidence", sa.Column("model_name", sa.String(100), nullable=True))
    op.add_column("evidence", sa.Column("prompt_version", sa.String(50), nullable=True))
    op.add_column("evidence", sa.Column("schema_version", sa.String(50), nullable=True))
    op.add_column(
        "evidence",
        sa.Column("extraction_timestamp", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "superseded_by_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("evidence_extraction_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "evidence",
        sa.Column(
            "human_edited",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "evidence",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("evidence", sa.Column("reviewer_notes", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_evidence_review_status",
        "evidence",
        "review_status IN ('pending_review','approved','rejected','needs_correction')",
    )
    op.create_check_constraint(
        "ck_evidence_tier",
        "evidence",
        "evidence_tier IN ('activity_reported','evidence_submitted','outcome_verified')",
    )
    op.create_index(
        "ix_evidence_source_document_id", "evidence", ["source_document_id"]
    )
    op.create_index("ix_evidence_review_status", "evidence", ["review_status"])
    op.create_index("ix_evidence_category", "evidence", ["category"])
    op.create_index(
        "ix_evidence_project_active", "evidence", ["project_id", "is_active"]
    )

    op.add_column(
        "evidence_assessments",
        sa.Column(
            "commitment_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("commitments.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "evidence_assessments",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "evidence_assessments",
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "ck_evidence_assessment_level",
        "evidence_assessments",
        "assessment_level IN ('activity','output','outcome','long_term_impact')",
    )
    op.create_check_constraint(
        "ck_evidence_assessment_review_status",
        "evidence_assessments",
        "review_status IN ('pending_review','approved','rejected','needs_correction')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_evidence_assessment_review_status", "evidence_assessments", type_="check"
    )
    op.drop_constraint(
        "ck_evidence_assessment_level", "evidence_assessments", type_="check"
    )
    op.drop_column("evidence_assessments", "reviewer_notes")
    op.drop_column("evidence_assessments", "reviewed_at")
    op.drop_column("evidence_assessments", "commitment_id")

    op.drop_index("ix_evidence_project_active", table_name="evidence")
    op.drop_index("ix_evidence_category", table_name="evidence")
    op.drop_index("ix_evidence_review_status", table_name="evidence")
    op.drop_index("ix_evidence_source_document_id", table_name="evidence")
    op.drop_constraint("ck_evidence_tier", "evidence", type_="check")
    op.drop_constraint("ck_evidence_review_status", "evidence", type_="check")
    for column in (
        "reviewer_notes",
        "reviewed_at",
        "human_edited",
        "superseded_by_run_id",
        "is_active",
        "extraction_timestamp",
        "schema_version",
        "prompt_version",
        "model_name",
        "ai_extraction_snapshot",
        "validation_flags",
        "ambiguous_or_missing",
        "source_references",
        "source_char_end",
        "source_char_start",
        "source_section_ref",
        "source_quote",
        "responsible_entity",
        "reporting_period_label",
        "reporting_period_end",
        "reporting_period_start",
        "unit",
        "measured_value",
        "reported_activity",
        "category",
        "evidence_tier",
        "document_page_id",
        "document_extraction_run_id",
        "evidence_extraction_run_id",
    ):
        op.drop_column("evidence", column)

    op.drop_index(
        "ix_evidence_extraction_runs_status", table_name="evidence_extraction_runs"
    )
    op.drop_index(
        "ix_evidence_extraction_runs_document_id",
        table_name="evidence_extraction_runs",
    )
    op.drop_index(
        "uq_evidence_extraction_one_processing", table_name="evidence_extraction_runs"
    )
    op.drop_table("evidence_extraction_runs")

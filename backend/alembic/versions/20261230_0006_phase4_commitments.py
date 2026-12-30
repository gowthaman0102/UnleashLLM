"""add phase 4 commitment extraction runs and provenance/review columns

Revision ID: 20261230_0006
Revises: 20261230_0005
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261230_0006"
down_revision = "20261230_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "commitment_extraction_runs",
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
            name="ck_commitment_extraction_run_status",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('manual','retry','reextract')",
            name="ck_commitment_extraction_trigger_type",
        ),
    )
    op.create_index(
        "uq_commitment_extraction_one_processing",
        "commitment_extraction_runs",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status = 'processing'"),
    )
    op.create_index(
        "ix_commitment_extraction_runs_document_id",
        "commitment_extraction_runs",
        ["document_id"],
    )
    op.create_index(
        "ix_commitment_extraction_runs_status",
        "commitment_extraction_runs",
        ["status"],
    )

    op.add_column(
        "commitments",
        sa.Column(
            "commitment_extraction_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("commitment_extraction_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "document_extraction_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("document_extraction_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "document_page_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("document_pages.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "commitments",
        sa.Column("normalized_description", sa.Text(), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("commitment_type", sa.String(50), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("responsible_department", sa.String(255), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("deadline_text", sa.String(255), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("source_section_ref", sa.String(100), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("source_char_start", sa.Integer(), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("source_char_end", sa.Integer(), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "source_references",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "ambiguous_or_missing",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "validation_flags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "commitments",
        sa.Column("ai_raw_statement", sa.Text(), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "ai_extraction_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column(
        "commitments",
        sa.Column("model_name", sa.String(100), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("prompt_version", sa.String(50), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("schema_version", sa.String(50), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("extraction_timestamp", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "superseded_by_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("commitment_extraction_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "commitments",
        sa.Column(
            "human_edited",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "commitments",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "commitments",
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "ck_commitments_review_status",
        "commitments",
        "review_status IN ('pending_review','approved','rejected','needs_correction')",
    )
    op.create_index("ix_commitments_document_id", "commitments", ["document_id"])
    op.create_index("ix_commitments_review_status", "commitments", ["review_status"])
    op.create_index("ix_commitments_category", "commitments", ["category"])
    op.create_index(
        "ix_commitments_run_id", "commitments", ["commitment_extraction_run_id"]
    )
    op.create_index(
        "ix_commitments_project_active", "commitments", ["project_id", "is_active"]
    )


def downgrade() -> None:
    op.drop_index("ix_commitments_project_active", table_name="commitments")
    op.drop_index("ix_commitments_run_id", table_name="commitments")
    op.drop_index("ix_commitments_category", table_name="commitments")
    op.drop_index("ix_commitments_review_status", table_name="commitments")
    op.drop_index("ix_commitments_document_id", table_name="commitments")
    op.drop_constraint("ck_commitments_review_status", "commitments", type_="check")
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
        "ai_raw_statement",
        "validation_flags",
        "ambiguous_or_missing",
        "source_references",
        "source_char_end",
        "source_char_start",
        "source_section_ref",
        "deadline_text",
        "responsible_department",
        "commitment_type",
        "normalized_description",
        "document_page_id",
        "document_extraction_run_id",
        "commitment_extraction_run_id",
    ):
        op.drop_column("commitments", column)

    op.drop_index(
        "ix_commitment_extraction_runs_status",
        table_name="commitment_extraction_runs",
    )
    op.drop_index(
        "ix_commitment_extraction_runs_document_id",
        table_name="commitment_extraction_runs",
    )
    op.drop_index(
        "uq_commitment_extraction_one_processing",
        table_name="commitment_extraction_runs",
    )
    op.drop_table("commitment_extraction_runs")

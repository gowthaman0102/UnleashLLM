"""add extraction run concurrency constraints

Revision ID: 20261230_0003
Revises: 20261230_0002
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_0003"
down_revision = "20261230_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_document_extraction_one_processing",
        "document_extraction_runs",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status = 'processing'"),
    )
    op.create_check_constraint(
        "ck_document_extraction_run_status",
        "document_extraction_runs",
        "status IN ('processing','processed','processed_with_warning','failed')",
    )
    op.create_check_constraint(
        "ck_document_extraction_trigger_type",
        "document_extraction_runs",
        "trigger_type IN ('manual','explicit_reextract')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_document_extraction_trigger_type", "document_extraction_runs", type_="check"
    )
    op.drop_constraint(
        "ck_document_extraction_run_status", "document_extraction_runs", type_="check"
    )
    op.drop_index(
        "uq_document_extraction_one_processing", table_name="document_extraction_runs"
    )

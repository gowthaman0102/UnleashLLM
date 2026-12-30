"""add phase 5 document role and evidence metadata fields

Revision ID: 20261230_0007
Revises: 20261230_0006
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_0007"
down_revision = "20261230_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column(
            "document_role",
            sa.String(50),
            nullable=False,
            server_default="commitment_source",
        ),
    )
    op.add_column("documents", sa.Column("document_date", sa.Date(), nullable=True))
    op.add_column(
        "documents", sa.Column("reporting_period_start", sa.Date(), nullable=True)
    )
    op.add_column(
        "documents", sa.Column("reporting_period_end", sa.Date(), nullable=True)
    )
    op.add_column("documents", sa.Column("description", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_documents_role",
        "documents",
        "document_role IN ('commitment_source','evidence_report','amendment','general')",
    )
    op.create_check_constraint(
        "ck_documents_reporting_period",
        "documents",
        "reporting_period_end IS NULL OR reporting_period_start IS NULL "
        "OR reporting_period_end >= reporting_period_start",
    )
    op.create_index(
        "ix_documents_project_role", "documents", ["project_id", "document_role"]
    )


def downgrade() -> None:
    op.drop_index("ix_documents_project_role", table_name="documents")
    op.drop_constraint("ck_documents_reporting_period", "documents", type_="check")
    op.drop_constraint("ck_documents_role", "documents", type_="check")
    for column in (
        "description",
        "reporting_period_end",
        "reporting_period_start",
        "document_date",
        "document_role",
    ):
        op.drop_column("documents", column)

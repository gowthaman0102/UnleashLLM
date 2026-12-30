"""add public extraction error fields and worker token

Revision ID: 20261230_0005
Revises: 20261230_0004
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_0005"
down_revision = "20261230_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("document_extraction_runs", sa.Column("error_code", sa.String(50)))
    op.add_column("document_extraction_runs", sa.Column("public_error", sa.Text()))
    op.add_column("document_extraction_runs", sa.Column("worker_token", sa.String(64)))
    op.add_column("documents", sa.Column("extraction_error_code", sa.String(50)))
    op.add_column("documents", sa.Column("public_extraction_error", sa.Text()))


def downgrade() -> None:
    op.drop_column("documents", "public_extraction_error")
    op.drop_column("documents", "extraction_error_code")
    op.drop_column("document_extraction_runs", "worker_token")
    op.drop_column("document_extraction_runs", "public_error")
    op.drop_column("document_extraction_runs", "error_code")

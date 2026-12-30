"""allow extraction run history page rows

Revision ID: 20261230_0004
Revises: 20261230_0003
"""

from alembic import op

revision = "20261230_0004"
down_revision = "20261230_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_document_page", "document_pages", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint(
        "uq_document_page", "document_pages", ["document_id", "page_number"]
    )

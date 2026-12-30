"""allow extraction run history page rows

Revision ID: 20261230_0004
Revises: 20261230_0003
"""

from alembic import op
from alembic.util import CommandError
from sqlalchemy import inspect, text

revision = "20261230_0004"
down_revision = "20261230_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    constraints = inspect(bind).get_unique_constraints("document_pages")
    if any(item["name"] == "uq_document_page" for item in constraints):
        op.drop_constraint("uq_document_page", "document_pages", type_="unique")


def downgrade() -> None:
    bind = op.get_bind()
    duplicates = bind.execute(
        text(
            "SELECT document_id, page_number FROM document_pages "
            "GROUP BY document_id, page_number HAVING COUNT(*) > 1 LIMIT 1"
        )
    ).fetchone()
    if duplicates:
        raise CommandError(
            "Cannot downgrade 20261230_0004: re-extraction history "
            "contains duplicate document/page rows. Preserve history or "
            "use an explicit archive migration."
        )
    constraints = inspect(bind).get_unique_constraints("document_pages")
    if not any(item["name"] == "uq_document_page" for item in constraints):
        op.create_unique_constraint(
            "uq_document_page", "document_pages", ["document_id", "page_number"]
        )

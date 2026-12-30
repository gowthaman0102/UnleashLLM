"""add extraction runs and page provenance

Revision ID: 20261230_0002
Revises: 20261230_0001
"""

from alembic import op
import sqlalchemy as sa

revision = "20261230_0002"
down_revision = "20261230_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_extraction_runs",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("extraction_method", sa.String(50), nullable=False),
        sa.Column("method_version", sa.String(50), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.Text()),
        sa.Column("trigger_type", sa.String(50), nullable=False),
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
    )
    op.create_index(
        "ix_document_extraction_runs_document_id",
        "document_extraction_runs",
        ["document_id"],
    )
    op.create_index(
        "ix_document_extraction_runs_status", "document_extraction_runs", ["status"]
    )
    op.add_column(
        "document_pages",
        sa.Column(
            "extraction_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("document_extraction_runs.id", ondelete="CASCADE"),
        ),
    )
    op.add_column("document_pages", sa.Column("source_section", sa.String(50)))
    op.add_column("document_pages", sa.Column("source_section_index", sa.Integer()))
    op.add_column(
        "document_pages", sa.Column("extraction_timestamp", sa.DateTime(timezone=True))
    )
    op.add_column(
        "document_pages", sa.Column("extraction_method_version", sa.String(50))
    )
    op.create_index(
        "ix_document_pages_extraction_run_id", "document_pages", ["extraction_run_id"]
    )
    op.create_index(
        "ix_document_pages_document_page",
        "document_pages",
        ["document_id", "page_number"],
    )
    op.create_unique_constraint(
        "uq_document_pages_run_page_section",
        "document_pages",
        ["extraction_run_id", "page_number", "source_section", "source_section_index"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_document_pages_run_page_section", "document_pages", type_="unique"
    )
    op.drop_index("ix_document_pages_document_page", table_name="document_pages")
    op.drop_index("ix_document_pages_extraction_run_id", table_name="document_pages")
    op.drop_column("document_pages", "extraction_method_version")
    op.drop_column("document_pages", "extraction_timestamp")
    op.drop_column("document_pages", "source_section_index")
    op.drop_column("document_pages", "source_section")
    op.drop_column("document_pages", "extraction_run_id")
    op.drop_index(
        "ix_document_extraction_runs_status", table_name="document_extraction_runs"
    )
    op.drop_index(
        "ix_document_extraction_runs_document_id", table_name="document_extraction_runs"
    )
    op.drop_table("document_extraction_runs")

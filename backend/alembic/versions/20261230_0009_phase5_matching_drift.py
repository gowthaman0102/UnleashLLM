"""add phase 5 matching, drift findings extensions, analysis runs, and commitment amendments

Revision ID: 20261230_0009
Revises: 20261230_0008
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261230_0009"
down_revision = "20261230_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "accountability_analysis_runs",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column(
            "trigger_type",
            sa.String(50),
            nullable=False,
            server_default=sa.text("'manual'"),
        ),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.String(50), nullable=False),
        sa.Column("schema_version", sa.String(50), nullable=False),
        sa.Column(
            "commitments_analyzed",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "evidence_analyzed",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "matches_created", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "findings_created",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("reassessment_reason", sa.Text(), nullable=True),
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
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('processing','completed','partial_completed','failed')",
            name="ck_accountability_analysis_run_status",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('manual','retry','reassessment')",
            name="ck_accountability_analysis_trigger_type",
        ),
    )
    op.create_index(
        "ix_accountability_analysis_runs_project_id",
        "accountability_analysis_runs",
        ["project_id"],
    )
    op.create_index(
        "ix_accountability_analysis_runs_status",
        "accountability_analysis_runs",
        ["status"],
    )
    op.create_index(
        "uq_accountability_analysis_one_processing",
        "accountability_analysis_runs",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("status = 'processing'"),
    )

    op.create_table(
        "commitment_evidence_matches",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "commitment_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("commitments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "evidence_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("evidence.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "analysis_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("accountability_analysis_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("match_status", sa.String(50), nullable=False),
        sa.Column("match_score", sa.Numeric(5, 4), nullable=True),
        sa.Column(
            "matched_dimensions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "mismatch_reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column(
            "source_citations",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "ai_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("model_name", sa.String(100), nullable=True),
        sa.Column("prompt_version", sa.String(50), nullable=True),
        sa.Column("schema_version", sa.String(50), nullable=True),
        sa.Column(
            "created_by_mode",
            sa.String(30),
            nullable=False,
            server_default=sa.text("'ai_assisted'"),
        ),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column(
            "superseded_by_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("accountability_analysis_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "review_status",
            sa.String(50),
            nullable=False,
            server_default=sa.text("'pending_review'"),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "match_status IN ('supports','partial_support','contradicts','insufficient_evidence','unrelated')",
            name="ck_commitment_evidence_match_status",
        ),
        sa.CheckConstraint(
            "review_status IN ('pending_review','approved','rejected','needs_correction')",
            name="ck_commitment_evidence_match_review_status",
        ),
        sa.CheckConstraint(
            "created_by_mode IN ('ai_assisted','manual')",
            name="ck_commitment_evidence_match_mode",
        ),
    )
    op.create_index(
        "ix_commitment_evidence_matches_project_id",
        "commitment_evidence_matches",
        ["project_id"],
    )
    op.create_index(
        "ix_commitment_evidence_matches_commitment_id",
        "commitment_evidence_matches",
        ["commitment_id"],
    )
    op.create_index(
        "ix_commitment_evidence_matches_evidence_id",
        "commitment_evidence_matches",
        ["evidence_id"],
    )
    op.create_index(
        "ix_commitment_evidence_matches_review_status",
        "commitment_evidence_matches",
        ["review_status"],
    )
    op.create_index(
        "uq_active_commitment_evidence_pair",
        "commitment_evidence_matches",
        ["commitment_id", "evidence_id"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
    )

    op.create_table(
        "commitment_amendments",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "commitment_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("commitments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_document_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("amendment_title", sa.String(255), nullable=False),
        sa.Column("amendment_summary", sa.Text(), nullable=False),
        sa.Column("amendment_date", sa.Date(), nullable=True),
        sa.Column("new_target_quantity", sa.Numeric(20, 6), nullable=True),
        sa.Column("new_unit", sa.String(50), nullable=True),
        sa.Column("new_deadline", sa.Date(), nullable=True),
        sa.Column("new_frequency", sa.String(100), nullable=True),
        sa.Column("authorization_reference", sa.String(255), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_quote", sa.Text(), nullable=True),
        sa.Column("source_section_ref", sa.String(100), nullable=True),
        sa.Column(
            "is_authorized",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "review_status",
            sa.String(50),
            nullable=False,
            server_default=sa.text("'pending_review'"),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "review_status IN ('pending_review','approved','rejected','needs_correction')",
            name="ck_commitment_amendment_review_status",
        ),
    )
    op.create_index(
        "ix_commitment_amendments_project_id",
        "commitment_amendments",
        ["project_id"],
    )
    op.create_index(
        "ix_commitment_amendments_commitment_id",
        "commitment_amendments",
        ["commitment_id"],
    )
    op.create_index(
        "ix_commitment_amendments_review_status",
        "commitment_amendments",
        ["review_status"],
    )

    op.add_column(
        "findings",
        sa.Column(
            "evidence_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("evidence.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "findings",
        sa.Column(
            "match_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("commitment_evidence_matches.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "findings",
        sa.Column(
            "analysis_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("accountability_analysis_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "findings",
        sa.Column(
            "amendment_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("commitment_amendments.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "findings",
        sa.Column(
            "discrepancy_status",
            sa.String(50),
            nullable=False,
            server_default=sa.text("'potential_discrepancy'"),
        ),
    )
    op.add_column(
        "findings",
        sa.Column("expected_value", sa.Numeric(20, 6), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("reported_value", sa.Numeric(20, 6), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("expected_unit", sa.String(50), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("reported_unit", sa.String(50), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("expected_deadline", sa.Date(), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("reported_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column(
            "deterministic_metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "findings",
        sa.Column(
            "missing_or_contradictory_details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "findings",
        sa.Column(
            "ai_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
    )
    op.add_column(
        "findings",
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
    )
    op.add_column(
        "findings",
        sa.Column(
            "superseded_by_run_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("accountability_analysis_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "findings",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "findings",
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
    )
    op.create_index("ix_findings_commitment_id", "findings", ["commitment_id"])
    op.create_index("ix_findings_evidence_id", "findings", ["evidence_id"])
    op.create_index("ix_findings_review_status", "findings", ["review_status"])
    op.create_index(
        "ix_findings_discrepancy_status", "findings", ["discrepancy_status"]
    )
    op.create_check_constraint(
        "ck_findings_review_status",
        "findings",
        "review_status IN ('pending_review','approved','rejected','needs_correction')",
    )
    op.create_check_constraint(
        "ck_findings_discrepancy_status",
        "findings",
        "discrepancy_status IN ('no_discrepancy','potential_discrepancy','confirmed_discrepancy','dismissed')",
    )
    op.create_check_constraint(
        "ck_findings_type",
        "findings",
        "finding_type IN ('missed_deadline','delayed_implementation','missing_periodic_report','quantity_shortfall','contradictory_evidence','incomplete_evidence','unauthorized_amendment','amendment_variance','no_evidence_submitted')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_findings_type", "findings", type_="check")
    op.drop_constraint("ck_findings_discrepancy_status", "findings", type_="check")
    op.drop_constraint("ck_findings_review_status", "findings", type_="check")
    op.drop_index("ix_findings_discrepancy_status", table_name="findings")
    op.drop_index("ix_findings_review_status", table_name="findings")
    op.drop_index("ix_findings_evidence_id", table_name="findings")
    op.drop_index("ix_findings_commitment_id", table_name="findings")
    for col in (
        "reviewer_notes",
        "reviewed_at",
        "superseded_by_run_id",
        "is_active",
        "ai_snapshot",
        "missing_or_contradictory_details",
        "deterministic_metrics",
        "reported_date",
        "expected_deadline",
        "reported_unit",
        "expected_unit",
        "reported_value",
        "expected_value",
        "discrepancy_status",
        "amendment_id",
        "analysis_run_id",
        "match_id",
        "evidence_id",
    ):
        op.drop_column("findings", col)

    op.drop_index(
        "ix_commitment_amendments_review_status", table_name="commitment_amendments"
    )
    op.drop_index(
        "ix_commitment_amendments_commitment_id", table_name="commitment_amendments"
    )
    op.drop_index(
        "ix_commitment_amendments_project_id", table_name="commitment_amendments"
    )
    op.drop_table("commitment_amendments")

    op.drop_index(
        "uq_active_commitment_evidence_pair",
        table_name="commitment_evidence_matches",
    )
    op.drop_index(
        "ix_commitment_evidence_matches_review_status",
        table_name="commitment_evidence_matches",
    )
    op.drop_index(
        "ix_commitment_evidence_matches_evidence_id",
        table_name="commitment_evidence_matches",
    )
    op.drop_index(
        "ix_commitment_evidence_matches_commitment_id",
        table_name="commitment_evidence_matches",
    )
    op.drop_index(
        "ix_commitment_evidence_matches_project_id",
        table_name="commitment_evidence_matches",
    )
    op.drop_table("commitment_evidence_matches")

    op.drop_index(
        "uq_accountability_analysis_one_processing",
        table_name="accountability_analysis_runs",
    )
    op.drop_index(
        "ix_accountability_analysis_runs_status",
        table_name="accountability_analysis_runs",
    )
    op.drop_index(
        "ix_accountability_analysis_runs_project_id",
        table_name="accountability_analysis_runs",
    )
    op.drop_table("accountability_analysis_runs")

"""Pydantic schemas for Stage 5.3 matching, Stage 5.4 drift & amendments, Stage 5.5 review, and Stage 5.6 dashboard."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

ReviewDecision = Literal["approved", "rejected", "needs_correction"]
MatchStatus = Literal[
    "supports",
    "partial_support",
    "contradicts",
    "insufficient_evidence",
    "unrelated",
]
DiscrepancyStatus = Literal[
    "no_discrepancy",
    "potential_discrepancy",
    "confirmed_discrepancy",
    "dismissed",
]
AccountabilityIndicatorStatus = Literal[
    "no_evidence_submitted",
    "evidence_submitted_unreviewed",
    "evidence_verified",
    "potential_discrepancy_identified",
    "discrepancy_confirmed",
]


class AnalyzeAccountabilityRequest(BaseModel):
    """Trigger AI-assisted matching and deterministic drift analysis for a project."""

    reassess: bool = False
    reassessment_reason: str | None = Field(default=None, max_length=1000)
    as_of_date: date | None = None


class AccountabilityAnalysisRunResponse(BaseModel):
    """Status and counters for a project accountability analysis run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    status: str
    trigger_type: str
    model_name: str
    prompt_version: str
    schema_version: str
    commitments_analyzed: int
    evidence_analyzed: int
    matches_created: int
    findings_created: int
    reassessment_reason: str | None = None
    started_at: datetime
    completed_at: datetime | None = None
    error: str | None = None
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_run(cls, run: object) -> "AccountabilityAnalysisRunResponse":
        internal_error = getattr(run, "error", None)
        public_error = getattr(run, "public_error", None)
        error_code = getattr(run, "error_code", None)
        return cls(
            id=run.id,
            project_id=run.project_id,
            status=run.status,
            trigger_type=run.trigger_type,
            model_name=run.model_name,
            prompt_version=run.prompt_version,
            schema_version=run.schema_version,
            commitments_analyzed=run.commitments_analyzed,
            evidence_analyzed=run.evidence_analyzed,
            matches_created=run.matches_created,
            findings_created=run.findings_created,
            reassessment_reason=run.reassessment_reason,
            started_at=run.started_at,
            completed_at=run.completed_at,
            error=(
                public_error
                if public_error
                else ("Accountability analysis failed." if internal_error else None)
            ),
            error_code=(
                error_code
                if error_code
                else ("ANALYSIS_FAILED" if internal_error else None)
            ),
            created_at=run.created_at,
            updated_at=run.updated_at,
        )


class MatchCreateRequest(BaseModel):
    """Manual reviewer link between an approved commitment and an evidence record."""

    evidence_id: UUID
    match_status: MatchStatus = "supports"
    explanation: str | None = Field(default=None, max_length=2000)
    mismatch_reasons: list[str] = Field(default_factory=list)


class MatchReviewRequest(BaseModel):
    """Human review decision for a commitment-evidence match."""

    decision: ReviewDecision
    match_status: MatchStatus | None = None
    comments: str | None = Field(default=None, max_length=2000)

    @field_validator("comments", mode="before")
    @classmethod
    def clean_comments(cls, value: object) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None


class CommitmentEvidenceMatchResponse(BaseModel):
    """M:N commitment-to-evidence link enriched with source evidence and commitment summary."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    commitment_id: UUID
    evidence_id: UUID
    analysis_run_id: UUID | None = None
    match_status: str
    match_score: Decimal | None = None
    matched_dimensions: dict[str, object]
    mismatch_reasons: list[str]
    explanation: str | None = None
    source_citations: list[dict[str, object]]
    created_by_mode: str
    is_active: bool
    review_status: str
    reviewed_at: datetime | None = None
    reviewer_notes: str | None = None
    commitment_statement: str | None = None
    commitment_category: str | None = None
    commitment_target_quantity: Decimal | None = None
    commitment_unit: str | None = None
    commitment_deadline: date | None = None
    evidence_title: str | None = None
    evidence_tier: str | None = None
    evidence_measured_value: Decimal | None = None
    evidence_unit: str | None = None
    evidence_date: date | None = None
    evidence_document_id: UUID | None = None
    evidence_document_filename: str | None = None
    evidence_source_section_ref: str | None = None
    evidence_source_quote: str | None = None
    created_at: datetime
    updated_at: datetime


class CommitmentAmendmentCreate(BaseModel):
    """Submit a formal or proposed modification to an approved commitment."""

    amendment_title: str = Field(min_length=1, max_length=255)
    amendment_summary: str = Field(min_length=1, max_length=4000)
    source_document_id: UUID | None = None
    amendment_date: date | None = None
    new_target_quantity: Decimal | None = Field(default=None, ge=Decimal("0"))
    new_unit: str | None = Field(default=None, max_length=50)
    new_deadline: date | None = None
    new_frequency: str | None = Field(default=None, max_length=100)
    authorization_reference: str | None = Field(default=None, max_length=255)
    source_page: int | None = Field(default=None, ge=1)
    source_quote: str | None = Field(default=None, max_length=2000)
    source_section_ref: str | None = Field(default=None, max_length=100)


class CommitmentAmendmentReviewRequest(BaseModel):
    """Human review decision verifying or rejecting a commitment amendment."""

    decision: ReviewDecision
    is_authorized: bool = False
    comments: str | None = Field(default=None, max_length=2000)


class CommitmentAmendmentResponse(BaseModel):
    """Public representation of a commitment amendment proposal."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    commitment_id: UUID
    source_document_id: UUID | None = None
    amendment_title: str
    amendment_summary: str
    amendment_date: date | None = None
    new_target_quantity: Decimal | None = None
    new_unit: str | None = None
    new_deadline: date | None = None
    new_frequency: str | None = None
    authorization_reference: str | None = None
    source_page: int | None = None
    source_quote: str | None = None
    source_section_ref: str | None = None
    is_authorized: bool
    review_status: str
    reviewed_at: datetime | None = None
    reviewer_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class FindingReviewRequest(BaseModel):
    """Human review decision confirming, dismissing, or correcting a drift finding."""

    decision: ReviewDecision
    discrepancy_status: DiscrepancyStatus | None = None
    explanation: str | None = Field(default=None, max_length=4000)
    comments: str | None = Field(default=None, max_length=2000)


class FindingResponse(BaseModel):
    """Promise drift, missing report, quantity shortfall, contradiction, or amendment finding."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    commitment_id: UUID
    evidence_id: UUID | None = None
    match_id: UUID | None = None
    analysis_run_id: UUID | None = None
    amendment_id: UUID | None = None
    finding_type: str
    classification: str
    discrepancy_status: str
    original_statement: str
    later_statement: str
    difference: str
    explanation: str
    expected_value: Decimal | None = None
    reported_value: Decimal | None = None
    expected_unit: str | None = None
    reported_unit: str | None = None
    expected_deadline: date | None = None
    reported_date: date | None = None
    deterministic_metrics: dict[str, object]
    missing_or_contradictory_details: list[str]
    confidence: Decimal | None = None
    source_citations: list[dict[str, object]]
    is_active: bool
    review_status: str
    reviewed_at: datetime | None = None
    reviewer_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class CommitmentAccountabilityRow(BaseModel):
    """Per-commitment accountability status distinguishing evidence, review, and verified drift."""

    commitment_id: UUID
    statement: str
    category: str | None = None
    responsible_entity: str | None = None
    target_quantity: Decimal | None = None
    unit: str | None = None
    original_deadline: date | None = None
    effective_target_quantity: Decimal | None = None
    effective_unit: str | None = None
    effective_deadline: date | None = None
    frequency: str | None = None
    document_id: UUID | None = None
    document_filename: str | None = None
    source_section_ref: str | None = None
    indicator_status: AccountabilityIndicatorStatus
    indicator_label: str
    matched_evidence_count: int
    verified_evidence_count: int
    unreviewed_evidence_count: int
    pending_match_reviews: int
    potential_findings_count: int
    confirmed_findings_count: int
    missed_periodic_reports_count: int
    authorized_amendments_count: int
    unverified_amendments_count: int


class AccountabilityTimelineEvent(BaseModel):
    """Chronological accountability trace event linking commitments, evidence, and human reviews."""

    event_type: str
    timestamp: datetime
    title: str
    summary: str
    status: str | None = None
    document_id: UUID | None = None
    document_filename: str | None = None
    commitment_id: UUID | None = None
    evidence_id: UUID | None = None
    finding_id: UUID | None = None
    amendment_id: UUID | None = None


class ProjectAccountabilityDashboardResponse(BaseModel):
    """Project-level Stage 5.6 accountability overview, 5-state breakdown, and audit timeline."""

    project_id: UUID
    approved_commitments: int
    pending_commitments: int
    evidence_total: int
    evidence_verified: int
    evidence_unverified: int
    commitments_awaiting_evidence: int
    matched_commitments: int
    pending_human_reviews: int
    potential_discrepancies: int
    confirmed_discrepancies: int
    missed_reporting_periods_total: int
    amendments_pending: int
    reassessment_needed: bool
    reassessment_reason: str | None = None
    latest_analysis_run: AccountabilityAnalysisRunResponse | None = None
    indicator_breakdown: dict[str, int]
    matrix: list[CommitmentAccountabilityRow]
    timeline: list[AccountabilityTimelineEvent]


class GlobalAccountabilitySummaryResponse(BaseModel):
    """Cross-project accountability summary for the main /dashboard view."""

    projects_count: int
    approved_commitments: int
    pending_commitments: int
    evidence_total: int
    evidence_verified: int
    commitments_awaiting_evidence: int
    pending_human_reviews: int
    potential_discrepancies: int
    confirmed_discrepancies: int
    recent_events: list[AccountabilityTimelineEvent]

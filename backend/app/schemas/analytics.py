"""Pydantic schemas for Phase 6 portfolio and project advanced analytics."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

PeriodGranularity = Literal["month", "quarter"]
AttentionLevel = Literal["low", "moderate", "elevated", "critical_review"]


class AnalyticsFiltersApplied(BaseModel):
    """Echoed query parameters applied to an analytics query."""

    project_id: UUID | None = None
    status: str | None = None
    state: str | None = None
    category: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    granularity: PeriodGranularity = "month"


class ProjectFilterOption(BaseModel):
    """Minimal project option for analytics filter controls."""

    id: UUID
    name: str
    state: str | None = None
    status: str


class AnalyticsFacets(BaseModel):
    """Available filter values present in persisted data."""

    available_states: list[str] = Field(default_factory=list)
    available_categories: list[str] = Field(default_factory=list)
    available_statuses: list[str] = Field(default_factory=list)
    projects: list[ProjectFilterOption] = Field(default_factory=list)


class PortfolioAnalyticsSummary(BaseModel):
    """Deterministic portfolio-wide accountability, evidence, and spatial coverage counts."""

    projects_count: int
    filtered_projects_count: int
    mapped_projects_count: int
    unmapped_projects_count: int
    documents_total: int
    approved_commitments: int
    pending_commitments: int
    evidence_total: int
    evidence_verified: int
    evidence_unverified: int
    commitments_awaiting_evidence: int
    pending_human_reviews: int
    potential_discrepancies: int
    confirmed_discrepancies: int
    missed_reporting_periods_total: int
    geospatial_sites_total: int
    geospatial_sites_verified: int
    evidence_coverage_pct: float


class CategoryAnalyticsRow(BaseModel):
    """Accountability breakdown for a commitment environmental category."""

    category: str
    commitments_count: int
    awaiting_evidence_count: int
    evidence_verified_count: int
    potential_discrepancies_count: int
    confirmed_discrepancies_count: int
    coverage_pct: float


class EvidenceTierAnalyticsRow(BaseModel):
    """Verification distribution across evidence strength tiers."""

    tier: str
    total: int
    approved: int
    pending_review: int
    rejected_or_correction: int


class FindingClassificationRow(BaseModel):
    """Discrepancy resolution counts grouped by finding type."""

    finding_type: str
    total: int
    potential_discrepancy: int
    confirmed_discrepancy: int
    dismissed: int
    no_discrepancy: int


class ReportingTrendPoint(BaseModel):
    """Time-bucketed reporting, evidence, discrepancy, and review volume."""

    period: str
    documents_uploaded: int
    evidence_reported: int
    findings_flagged: int
    human_reviews_completed: int


class ProjectAnalyticsComparisonRow(BaseModel):
    """Cross-project accountability and spatial readiness comparison row."""

    project_id: UUID
    project_name: str
    project_type: str
    state: str | None = None
    status: str
    has_coordinates: bool
    geospatial_sites_count: int
    approved_commitments: int
    evidence_verified: int
    awaiting_evidence: int
    pending_human_reviews: int
    potential_discrepancies: int
    confirmed_discrepancies: int
    evidence_coverage_pct: float
    dominant_indicator: str
    attention_level: AttentionLevel


class PortfolioAnalyticsResponse(BaseModel):
    """Complete deterministic analytics response for /analytics and /dashboard."""

    generated_at: datetime
    filters: AnalyticsFiltersApplied
    facets: AnalyticsFacets
    summary: PortfolioAnalyticsSummary
    indicator_breakdown: dict[str, int]
    category_breakdown: list[CategoryAnalyticsRow]
    evidence_tier_breakdown: list[EvidenceTierAnalyticsRow]
    finding_classification_breakdown: list[FindingClassificationRow]
    reporting_trends: list[ReportingTrendPoint]
    project_comparisons: list[ProjectAnalyticsComparisonRow]
    disclaimer: str

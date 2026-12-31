"""Deterministic analytics aggregation service for Phase 6."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.accountability import CommitmentEvidenceMatch
from app.models.commitment import Commitment
from app.models.document import Document
from app.models.evidence import Evidence
from app.models.finding import Finding
from app.models.geospatial import GeospatialSite
from app.models.project import Project
from app.schemas.analytics import (
    AnalyticsFacets,
    AnalyticsFiltersApplied,
    AttentionLevel,
    CategoryAnalyticsRow,
    EvidenceTierAnalyticsRow,
    FindingClassificationRow,
    PeriodGranularity,
    PortfolioAnalyticsResponse,
    PortfolioAnalyticsSummary,
    ProjectAnalyticsComparisonRow,
    ProjectFilterOption,
    ReportingTrendPoint,
)

INDICATOR_KEYS = (
    "no_evidence_submitted",
    "evidence_submitted_unreviewed",
    "evidence_verified",
    "potential_discrepancy_identified",
    "discrepancy_confirmed",
)

INDICATOR_PRIORITY = {
    "discrepancy_confirmed": 5,
    "potential_discrepancy_identified": 4,
    "evidence_submitted_unreviewed": 3,
    "no_evidence_submitted": 2,
    "evidence_verified": 1,
}

ANALYTICS_DISCLAIMER = (
    "Analytics metrics aggregate persisted commitments, evidence items, findings, and "
    "human-review records deterministically. Potential discrepancies and attention levels "
    "indicate review workload or reporting gaps and never constitute an automatic determination "
    "of legal non-compliance or environmental violation."
)


@dataclass
class ProjectAnalyticsSnapshot:
    """Intermediate per-project rollup reused across analytics and geospatial services."""

    project: Project
    documents_count: int
    approved_commitments: int
    pending_commitments: int
    evidence_total: int
    evidence_verified: int
    evidence_unverified: int
    commitments_awaiting_evidence: int
    pending_human_reviews: int
    potential_discrepancies: int
    confirmed_discrepancies: int
    missed_reporting_periods: int
    geospatial_sites_total: int
    geospatial_sites_verified: int
    evidence_coverage_pct: float
    dominant_indicator: str
    attention_level: AttentionLevel
    indicator_counts: dict[str, int]


def _empty_indicator_counts() -> dict[str, int]:
    return {key: 0 for key in INDICATOR_KEYS}


def _classify_commitment_indicator(
    commitment: Commitment,
    linked_evidence: list[Evidence],
    active_matches: list[CommitmentEvidenceMatch],
    active_findings: list[Finding],
) -> tuple[str, int, int, int]:
    """Return (indicator_status, potential_count, confirmed_count, missed_periods)."""
    confirmed_count = sum(
        1 for f in active_findings if f.discrepancy_status == "confirmed_discrepancy"
    )
    potential_count = sum(
        1 for f in active_findings if f.discrepancy_status == "potential_discrepancy"
    )
    missed_periods = sum(
        int((f.deterministic_metrics or {}).get("missing_period_count", 1))
        for f in active_findings
        if f.finding_type == "missing_periodic_report"
        and f.discrepancy_status in ("potential_discrepancy", "confirmed_discrepancy")
    )

    if confirmed_count > 0:
        return (
            "discrepancy_confirmed",
            potential_count,
            confirmed_count,
            missed_periods,
        )
    if potential_count > 0:
        return (
            "potential_discrepancy_identified",
            potential_count,
            confirmed_count,
            missed_periods,
        )

    non_rejected_evidence = [
        e for e in linked_evidence if e.review_status != "rejected"
    ]
    verified_evidence = [
        e for e in non_rejected_evidence if e.review_status == "approved"
    ]
    verified_matches = [
        m
        for m in active_matches
        if m.review_status == "approved"
        and m.match_status in ("supports", "partial_support")
    ]
    pending_matches = [
        m
        for m in active_matches
        if m.review_status in ("pending_review", "needs_correction")
    ]

    if (
        verified_evidence
        and not pending_matches
        and (verified_matches or not active_matches)
    ):
        return (
            "evidence_verified",
            potential_count,
            confirmed_count,
            missed_periods,
        )

    if non_rejected_evidence or active_matches:
        return (
            "evidence_submitted_unreviewed",
            potential_count,
            confirmed_count,
            missed_periods,
        )

    return (
        "no_evidence_submitted",
        potential_count,
        confirmed_count,
        missed_periods,
    )


def _format_period_bucket(
    dt_or_date: date | datetime | None, granularity: PeriodGranularity
) -> str | None:
    if dt_or_date is None:
        return None
    d = dt_or_date.date() if isinstance(dt_or_date, datetime) else dt_or_date
    if granularity == "quarter":
        quarter = ((d.month - 1) // 3) + 1
        return f"{d.year}-Q{quarter}"
    return f"{d.year:04d}-{d.month:02d}"


def _resolve_attention_level(
    *,
    confirmed_discrepancies: int,
    potential_discrepancies: int,
    pending_human_reviews: int,
    awaiting_evidence: int,
) -> AttentionLevel:
    if confirmed_discrepancies > 0:
        return "critical_review"
    if potential_discrepancies > 0 or pending_human_reviews >= 3:
        return "elevated"
    if pending_human_reviews > 0 or awaiting_evidence > 0:
        return "moderate"
    return "low"


def _in_date_window(
    value: date | datetime | None, date_from: date | None, date_to: date | None
) -> bool:
    if date_from is None and date_to is None:
        return True
    if value is None:
        return False
    d = value.date() if isinstance(value, datetime) else value
    if date_from is not None and d < date_from:
        return False
    if date_to is not None and d > date_to:
        return False
    return True


def compute_portfolio_snapshots(
    db: Session,
    projects: list[Project],
    *,
    category: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[
    dict[UUID, ProjectAnalyticsSnapshot],
    list[Document],
    list[Commitment],
    list[Evidence],
    list[CommitmentEvidenceMatch],
    list[Finding],
    list[GeospatialSite],
    dict[UUID, str],
]:
    """Batch-load accountability and spatial metrics for given projects in O(1) queries."""
    if not projects:
        return {}, [], [], [], [], [], [], {}

    project_ids = [p.id for p in projects]

    docs = list(
        db.scalars(select(Document).where(Document.project_id.in_(project_ids))).all()
    )
    commitments_all = list(
        db.scalars(
            select(Commitment).where(
                Commitment.project_id.in_(project_ids),
                Commitment.is_active.is_(True),
            )
        ).all()
    )
    evidence_all = list(
        db.scalars(
            select(Evidence).where(
                Evidence.project_id.in_(project_ids),
                Evidence.is_active.is_(True),
            )
        ).all()
    )
    matches_all = list(
        db.scalars(
            select(CommitmentEvidenceMatch).where(
                CommitmentEvidenceMatch.project_id.in_(project_ids),
                CommitmentEvidenceMatch.is_active.is_(True),
            )
        ).all()
    )
    findings_all = list(
        db.scalars(
            select(Finding).where(
                Finding.project_id.in_(project_ids),
                Finding.is_active.is_(True),
            )
        ).all()
    )
    sites_all = list(
        db.scalars(
            select(GeospatialSite).where(GeospatialSite.project_id.in_(project_ids))
        ).all()
    )

    if category:
        normalized_category = category.strip().lower()
        filtered_commitments = [
            c
            for c in commitments_all
            if (c.category or "uncategorized").strip().lower() == normalized_category
        ]
        matching_commitment_ids = {c.id for c in filtered_commitments}
        filtered_evidence = [
            e
            for e in evidence_all
            if (e.category or "").strip().lower() == normalized_category
            or (e.commitment_id in matching_commitment_ids)
        ]
        filtered_matches = [
            m for m in matches_all if m.commitment_id in matching_commitment_ids
        ]
        filtered_findings = [
            f for f in findings_all if f.commitment_id in matching_commitment_ids
        ]
    else:
        filtered_commitments = commitments_all
        filtered_evidence = evidence_all
        filtered_matches = matches_all
        filtered_findings = findings_all

    docs_scoped = [
        d
        for d in docs
        if _in_date_window(d.document_date or d.created_at, date_from, date_to)
    ]
    evidence_scoped = [
        e
        for e in filtered_evidence
        if _in_date_window(
            e.evidence_date or e.reporting_period_end or e.created_at,
            date_from,
            date_to,
        )
    ]
    findings_scoped = [
        f
        for f in filtered_findings
        if _in_date_window(f.reported_date or f.created_at, date_from, date_to)
    ]
    scoped_ev_ids = {e.id for e in evidence_scoped}
    matches_scoped = [
        m
        for m in filtered_matches
        if (date_from is None and date_to is None) or m.evidence_id in scoped_ev_ids
    ]

    docs_by_proj: dict[UUID, list[Document]] = defaultdict(list)
    for d in docs_scoped:
        docs_by_proj[d.project_id].append(d)

    comms_by_proj: dict[UUID, list[Commitment]] = defaultdict(list)
    for c in filtered_commitments:
        comms_by_proj[c.project_id].append(c)

    ev_by_proj: dict[UUID, list[Evidence]] = defaultdict(list)
    ev_by_id: dict[UUID, Evidence] = {}
    for e in evidence_scoped:
        ev_by_proj[e.project_id].append(e)
        ev_by_id[e.id] = e

    matches_by_comm: dict[UUID, list[CommitmentEvidenceMatch]] = defaultdict(list)
    matches_by_proj: dict[UUID, list[CommitmentEvidenceMatch]] = defaultdict(list)
    for m in matches_scoped:
        matches_by_comm[m.commitment_id].append(m)
        matches_by_proj[m.project_id].append(m)

    findings_by_comm: dict[UUID, list[Finding]] = defaultdict(list)
    findings_by_proj: dict[UUID, list[Finding]] = defaultdict(list)
    for f in findings_scoped:
        findings_by_comm[f.commitment_id].append(f)
        findings_by_proj[f.project_id].append(f)

    sites_by_proj: dict[UUID, list[GeospatialSite]] = defaultdict(list)
    for s in sites_all:
        sites_by_proj[s.project_id].append(s)

    snapshots: dict[UUID, ProjectAnalyticsSnapshot] = {}
    commitment_indicators: dict[UUID, str] = {}

    for project in projects:
        pid = project.id
        proj_comms = comms_by_proj[pid]
        approved_comms = [c for c in proj_comms if c.review_status == "approved"]
        pending_comms = [
            c
            for c in proj_comms
            if c.review_status in ("pending_review", "needs_correction")
        ]
        proj_evs = ev_by_proj[pid]
        proj_matches = matches_by_proj[pid]
        proj_findings = findings_by_proj[pid]
        proj_sites = sites_by_proj[pid]

        indicator_counts = _empty_indicator_counts()
        covered_commitments = 0
        awaiting_count = 0
        total_potential = 0
        total_confirmed = 0
        total_missed_periods = 0

        ev_by_direct_comm: dict[UUID, list[Evidence]] = defaultdict(list)
        for ev in proj_evs:
            if ev.commitment_id is not None:
                ev_by_direct_comm[ev.commitment_id].append(ev)

        for comm in approved_comms:
            c_matches = matches_by_comm[comm.id]
            matched_ev_map: dict[UUID, Evidence] = {
                e.id: e for e in ev_by_direct_comm.get(comm.id, [])
            }
            for m in c_matches:
                if m.evidence_id in ev_by_id:
                    matched_ev_map[m.evidence_id] = ev_by_id[m.evidence_id]
            c_findings = findings_by_comm[comm.id]

            ind, p_cnt, c_cnt, missed_cnt = _classify_commitment_indicator(
                comm, list(matched_ev_map.values()), c_matches, c_findings
            )
            commitment_indicators[comm.id] = ind
            indicator_counts[ind] += 1
            if ind != "no_evidence_submitted":
                covered_commitments += 1
            else:
                awaiting_count += 1
            total_potential += p_cnt
            total_confirmed += c_cnt
            total_missed_periods += missed_cnt

        evidence_verified = sum(1 for e in proj_evs if e.review_status == "approved")
        evidence_unverified = sum(
            1
            for e in proj_evs
            if e.review_status in ("pending_review", "needs_correction")
        )
        pending_reviews = (
            len(pending_comms)
            + evidence_unverified
            + sum(
                1
                for m in proj_matches
                if m.review_status in ("pending_review", "needs_correction")
            )
            + sum(
                1
                for f in proj_findings
                if f.review_status in ("pending_review", "needs_correction")
            )
        )
        coverage_pct = (
            round((covered_commitments / len(approved_comms)) * 100.0, 1)
            if approved_comms
            else 0.0
        )

        non_zero_indicators = [
            (INDICATOR_PRIORITY[k], k) for k, v in indicator_counts.items() if v > 0
        ]
        dominant = (
            max(non_zero_indicators)[1]
            if non_zero_indicators
            else "no_evidence_submitted"
        )
        attention = _resolve_attention_level(
            confirmed_discrepancies=total_confirmed,
            potential_discrepancies=total_potential,
            pending_human_reviews=pending_reviews,
            awaiting_evidence=awaiting_count,
        )

        snapshots[pid] = ProjectAnalyticsSnapshot(
            project=project,
            documents_count=len(docs_by_proj[pid]),
            approved_commitments=len(approved_comms),
            pending_commitments=len(pending_comms),
            evidence_total=len(proj_evs),
            evidence_verified=evidence_verified,
            evidence_unverified=evidence_unverified,
            commitments_awaiting_evidence=awaiting_count,
            pending_human_reviews=pending_reviews,
            potential_discrepancies=total_potential,
            confirmed_discrepancies=total_confirmed,
            missed_reporting_periods=total_missed_periods,
            geospatial_sites_total=len(proj_sites),
            geospatial_sites_verified=sum(
                1 for s in proj_sites if s.verification_status == "verified"
            ),
            evidence_coverage_pct=coverage_pct,
            dominant_indicator=dominant,
            attention_level=attention,
            indicator_counts=indicator_counts,
        )

    return (
        snapshots,
        docs_scoped,
        filtered_commitments,
        evidence_scoped,
        matches_scoped,
        findings_scoped,
        sites_all,
        commitment_indicators,
    )


def get_portfolio_analytics(
    db: Session,
    *,
    project_id: UUID | None = None,
    status_filter: str | None = None,
    state: str | None = None,
    category: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    granularity: PeriodGranularity = "month",
    allowed_project_ids: list[UUID] | None = None,
) -> PortfolioAnalyticsResponse:
    """Compute deterministic portfolio or project analytics across authorized PostgreSQL data."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from must be on or before date_to.",
        )

    if allowed_project_ids is not None and not allowed_project_ids:
        all_projects = []
    else:
        proj_stmt = select(Project).order_by(Project.created_at.desc())
        if allowed_project_ids is not None:
            proj_stmt = proj_stmt.where(Project.id.in_(allowed_project_ids))
        all_projects = list(db.scalars(proj_stmt).all())

    if project_id is not None and all(p.id != project_id for p in all_projects):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )

    if allowed_project_ids is not None and not allowed_project_ids:
        all_categories: list[str] = []
    else:
        cat_stmt = select(Commitment.category).where(
            Commitment.is_active.is_(True),
            Commitment.category.is_not(None),
        )
        if allowed_project_ids is not None:
            cat_stmt = cat_stmt.where(Commitment.project_id.in_(allowed_project_ids))
        all_categories = sorted(
            {cat.strip() for cat in db.scalars(cat_stmt).all() if cat and cat.strip()}
        )
    facets = AnalyticsFacets(
        available_states=sorted(
            {p.state.strip() for p in all_projects if p.state and p.state.strip()}
        ),
        available_categories=all_categories,
        available_statuses=sorted({p.status for p in all_projects if p.status}),
        projects=[
            ProjectFilterOption(
                id=p.id,
                name=p.name,
                state=p.state,
                status=p.status,
            )
            for p in sorted(all_projects, key=lambda item: item.name.lower())
        ],
    )

    filtered_projects = all_projects
    if project_id is not None:
        filtered_projects = [p for p in filtered_projects if p.id == project_id]
    if status_filter:
        normalized_status = status_filter.strip().lower()
        filtered_projects = [
            p for p in filtered_projects if p.status.lower() == normalized_status
        ]
    if state:
        normalized_state = state.strip().lower()
        filtered_projects = [
            p
            for p in filtered_projects
            if (p.state or "").strip().lower() == normalized_state
        ]

    (
        snapshots,
        docs_scoped,
        filtered_commitments,
        evidence_scoped,
        _matches_scoped,
        findings_scoped,
        sites_all,
        commitment_indicators,
    ) = compute_portfolio_snapshots(
        db,
        filtered_projects,
        category=category,
        date_from=date_from,
        date_to=date_to,
    )

    indicator_totals = _empty_indicator_counts()
    for snap in snapshots.values():
        for k, v in snap.indicator_counts.items():
            indicator_totals[k] += v

    total_approved = sum(s.approved_commitments for s in snapshots.values())
    total_covered = total_approved - sum(
        s.commitments_awaiting_evidence for s in snapshots.values()
    )
    overall_coverage = (
        round((total_covered / total_approved) * 100.0, 1) if total_approved else 0.0
    )

    mapped_projects = sum(
        1
        for p in filtered_projects
        if p.latitude is not None and p.longitude is not None
    )
    summary = PortfolioAnalyticsSummary(
        projects_count=len(all_projects),
        filtered_projects_count=len(filtered_projects),
        mapped_projects_count=mapped_projects,
        unmapped_projects_count=len(filtered_projects) - mapped_projects,
        documents_total=len(docs_scoped),
        approved_commitments=total_approved,
        pending_commitments=sum(s.pending_commitments for s in snapshots.values()),
        evidence_total=len(evidence_scoped),
        evidence_verified=sum(s.evidence_verified for s in snapshots.values()),
        evidence_unverified=sum(s.evidence_unverified for s in snapshots.values()),
        commitments_awaiting_evidence=sum(
            s.commitments_awaiting_evidence for s in snapshots.values()
        ),
        pending_human_reviews=sum(s.pending_human_reviews for s in snapshots.values()),
        potential_discrepancies=sum(
            s.potential_discrepancies for s in snapshots.values()
        ),
        confirmed_discrepancies=sum(
            s.confirmed_discrepancies for s in snapshots.values()
        ),
        missed_reporting_periods_total=sum(
            s.missed_reporting_periods for s in snapshots.values()
        ),
        geospatial_sites_total=len(sites_all),
        geospatial_sites_verified=sum(
            1 for s in sites_all if s.verification_status == "verified"
        ),
        evidence_coverage_pct=overall_coverage,
    )

    # Category breakdown across approved commitments
    cat_buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {
            "total": 0,
            "awaiting": 0,
            "verified": 0,
            "potential": 0,
            "confirmed": 0,
        }
    )
    for comm in filtered_commitments:
        if comm.review_status != "approved":
            continue
        cat_label = (comm.category or "uncategorized").strip() or "uncategorized"
        ind = commitment_indicators.get(comm.id, "no_evidence_submitted")
        b = cat_buckets[cat_label]
        b["total"] += 1
        if ind == "no_evidence_submitted":
            b["awaiting"] += 1
        elif ind == "evidence_verified":
            b["verified"] += 1
        elif ind == "potential_discrepancy_identified":
            b["potential"] += 1
        elif ind == "discrepancy_confirmed":
            b["confirmed"] += 1

    category_rows = [
        CategoryAnalyticsRow(
            category=cat_name,
            commitments_count=vals["total"],
            awaiting_evidence_count=vals["awaiting"],
            evidence_verified_count=vals["verified"],
            potential_discrepancies_count=vals["potential"],
            confirmed_discrepancies_count=vals["confirmed"],
            coverage_pct=(
                round(((vals["total"] - vals["awaiting"]) / vals["total"]) * 100.0, 1)
                if vals["total"]
                else 0.0
            ),
        )
        for cat_name, vals in sorted(
            cat_buckets.items(), key=lambda pair: (-pair[1]["total"], pair[0])
        )
    ]

    # Evidence tier funnel breakdown
    tier_buckets: dict[str, dict[str, int]] = {
        tier: {"total": 0, "approved": 0, "pending": 0, "rejected": 0}
        for tier in ("activity_reported", "evidence_submitted", "outcome_verified")
    }
    for ev in evidence_scoped:
        tier = (
            ev.evidence_tier
            if ev.evidence_tier in tier_buckets
            else "evidence_submitted"
        )
        tb = tier_buckets[tier]
        tb["total"] += 1
        if ev.review_status == "approved":
            tb["approved"] += 1
        elif ev.review_status in ("rejected", "needs_correction"):
            tb["rejected"] += 1
        else:
            tb["pending"] += 1

    evidence_tier_rows = [
        EvidenceTierAnalyticsRow(
            tier=tier,
            total=vals["total"],
            approved=vals["approved"],
            pending_review=vals["pending"],
            rejected_or_correction=vals["rejected"],
        )
        for tier, vals in tier_buckets.items()
    ]

    # Finding classification breakdown
    finding_buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {
            "total": 0,
            "potential": 0,
            "confirmed": 0,
            "dismissed": 0,
            "none": 0,
        }
    )
    for f in findings_scoped:
        fb = finding_buckets[f.finding_type]
        fb["total"] += 1
        if f.discrepancy_status == "confirmed_discrepancy":
            fb["confirmed"] += 1
        elif f.discrepancy_status == "potential_discrepancy":
            fb["potential"] += 1
        elif f.discrepancy_status == "dismissed":
            fb["dismissed"] += 1
        else:
            fb["none"] += 1

    finding_rows = [
        FindingClassificationRow(
            finding_type=ftype,
            total=vals["total"],
            potential_discrepancy=vals["potential"],
            confirmed_discrepancy=vals["confirmed"],
            dismissed=vals["dismissed"],
            no_discrepancy=vals["none"],
        )
        for ftype, vals in sorted(
            finding_buckets.items(), key=lambda pair: (-pair[1]["total"], pair[0])
        )
    ]

    # Reporting trends timeline
    trend_buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {"docs": 0, "evidence": 0, "findings": 0, "reviews": 0}
    )
    for doc in docs_scoped:
        bucket = _format_period_bucket(doc.document_date or doc.created_at, granularity)
        if bucket:
            trend_buckets[bucket]["docs"] += 1
    for ev in evidence_scoped:
        bucket = _format_period_bucket(
            ev.evidence_date or ev.reporting_period_end or ev.created_at, granularity
        )
        if bucket:
            trend_buckets[bucket]["evidence"] += 1
        if ev.reviewed_at:
            rev_bucket = _format_period_bucket(ev.reviewed_at, granularity)
            if rev_bucket:
                trend_buckets[rev_bucket]["reviews"] += 1
    for f in findings_scoped:
        bucket = _format_period_bucket(f.reported_date or f.created_at, granularity)
        if bucket:
            trend_buckets[bucket]["findings"] += 1
        if f.reviewed_at:
            rev_bucket = _format_period_bucket(f.reviewed_at, granularity)
            if rev_bucket:
                trend_buckets[rev_bucket]["reviews"] += 1

    reporting_trends = [
        ReportingTrendPoint(
            period=period,
            documents_uploaded=vals["docs"],
            evidence_reported=vals["evidence"],
            findings_flagged=vals["findings"],
            human_reviews_completed=vals["reviews"],
        )
        for period, vals in sorted(trend_buckets.items())
    ]

    project_comparisons = [
        ProjectAnalyticsComparisonRow(
            project_id=snap.project.id,
            project_name=snap.project.name,
            project_type=snap.project.project_type,
            state=snap.project.state,
            status=snap.project.status,
            has_coordinates=(
                snap.project.latitude is not None and snap.project.longitude is not None
            ),
            geospatial_sites_count=snap.geospatial_sites_total,
            approved_commitments=snap.approved_commitments,
            evidence_verified=snap.evidence_verified,
            awaiting_evidence=snap.commitments_awaiting_evidence,
            pending_human_reviews=snap.pending_human_reviews,
            potential_discrepancies=snap.potential_discrepancies,
            confirmed_discrepancies=snap.confirmed_discrepancies,
            evidence_coverage_pct=snap.evidence_coverage_pct,
            dominant_indicator=snap.dominant_indicator,
            attention_level=snap.attention_level,
        )
        for snap in sorted(
            snapshots.values(),
            key=lambda item: (
                -item.confirmed_discrepancies,
                -item.potential_discrepancies,
                -item.pending_human_reviews,
                item.project.name.lower(),
            ),
        )
    ]

    return PortfolioAnalyticsResponse(
        generated_at=datetime.now(UTC),
        filters=AnalyticsFiltersApplied(
            project_id=project_id,
            status=status_filter,
            state=state,
            category=category,
            date_from=date_from,
            date_to=date_to,
            granularity=granularity,
        ),
        facets=facets,
        summary=summary,
        indicator_breakdown=indicator_totals,
        category_breakdown=category_rows,
        evidence_tier_breakdown=evidence_tier_rows,
        finding_classification_breakdown=finding_rows,
        reporting_trends=reporting_trends,
        project_comparisons=project_comparisons,
        disclaimer=ANALYTICS_DISCLAIMER,
    )

"""Stage 5.6 project and global accountability dashboard metrics, 5-state indicators, and timeline."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.accountability import (
    AccountabilityAnalysisRun,
    CommitmentEvidenceMatch,
)
from app.models.amendment import CommitmentAmendment
from app.models.commitment import Commitment
from app.models.document import Document
from app.models.evidence import Evidence
from app.models.finding import Finding
from app.models.project import Project
from app.schemas.accountability import (
    AccountabilityAnalysisRunResponse,
    AccountabilityTimelineEvent,
    CommitmentAccountabilityRow,
    GlobalAccountabilitySummaryResponse,
    ProjectAccountabilityDashboardResponse,
)
from app.services.commitment_chunking import format_source_section_ref
from app.services.project_service import get_project

INDICATOR_LABELS: dict[str, str] = {
    "no_evidence_submitted": "No evidence submitted",
    "evidence_submitted_unreviewed": "Evidence submitted (pending human review)",
    "evidence_verified": "Evidence verified",
    "potential_discrepancy_identified": "Potential discrepancy identified (needs review)",
    "discrepancy_confirmed": "Discrepancy confirmed by human reviewer",
}


def build_project_accountability_dashboard(
    db: Session, project_id: UUID
) -> ProjectAccountabilityDashboardResponse:
    """Compute real-time Stage 5.6 accountability metrics, 5-state commitment matrix, and timeline."""
    get_project(db, project_id)

    commitments = list(
        db.execute(
            select(Commitment)
            .options(selectinload(Commitment.document))
            .where(
                Commitment.project_id == project_id,
                Commitment.is_active.is_(True),
            )
            .order_by(Commitment.created_at.asc())
        )
        .scalars()
        .all()
    )
    approved_commitments = [c for c in commitments if c.review_status == "approved"]
    pending_commitments = sum(
        1 for c in commitments if c.review_status == "pending_review"
    )

    evidence_items = list(
        db.execute(
            select(Evidence)
            .options(selectinload(Evidence.source_document))
            .where(
                Evidence.project_id == project_id,
                Evidence.is_active.is_(True),
                Evidence.review_status != "rejected",
            )
            .order_by(Evidence.created_at.desc())
        )
        .scalars()
        .all()
    )
    verified_ev = [e for e in evidence_items if e.review_status == "approved"]
    unverified_ev = [e for e in evidence_items if e.review_status != "approved"]

    matches = list(
        db.execute(
            select(CommitmentEvidenceMatch)
            .where(
                CommitmentEvidenceMatch.project_id == project_id,
                CommitmentEvidenceMatch.is_active.is_(True),
                CommitmentEvidenceMatch.match_status != "unrelated",
                CommitmentEvidenceMatch.review_status != "rejected",
            )
            .order_by(CommitmentEvidenceMatch.created_at.desc())
        )
        .scalars()
        .all()
    )
    findings = list(
        db.execute(
            select(Finding)
            .where(
                Finding.project_id == project_id,
                Finding.is_active.is_(True),
                Finding.review_status != "rejected",
            )
            .order_by(Finding.created_at.desc())
        )
        .scalars()
        .all()
    )
    amendments = list(
        db.execute(
            select(CommitmentAmendment)
            .where(CommitmentAmendment.project_id == project_id)
            .order_by(CommitmentAmendment.created_at.desc())
        )
        .scalars()
        .all()
    )
    latest_run = db.execute(
        select(AccountabilityAnalysisRun)
        .where(AccountabilityAnalysisRun.project_id == project_id)
        .order_by(AccountabilityAnalysisRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    latest_completed_run = db.execute(
        select(AccountabilityAnalysisRun)
        .where(
            AccountabilityAnalysisRun.project_id == project_id,
            AccountabilityAnalysisRun.status.in_(["completed", "partial_completed"]),
        )
        .order_by(AccountabilityAnalysisRun.completed_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    ev_by_id = {e.id: e for e in evidence_items}
    matches_by_cid: dict[UUID, list[CommitmentEvidenceMatch]] = {}
    for m in matches:
        if m.evidence_id in ev_by_id:
            matches_by_cid.setdefault(m.commitment_id, []).append(m)

    findings_by_cid: dict[UUID, list[Finding]] = {}
    for f in findings:
        findings_by_cid.setdefault(f.commitment_id, []).append(f)

    amendments_by_cid: dict[UUID, list[CommitmentAmendment]] = {}
    for a in amendments:
        amendments_by_cid.setdefault(a.commitment_id, []).append(a)

    indicator_breakdown: dict[str, int] = {k: 0 for k in INDICATOR_LABELS}
    matrix: list[CommitmentAccountabilityRow] = []
    commitments_awaiting = 0
    matched_commitments = 0
    missed_periods_total = 0

    for comm in approved_commitments:
        comm_matches = matches_by_cid.get(comm.id, [])
        comm_findings = findings_by_cid.get(comm.id, [])
        comm_ams = amendments_by_cid.get(comm.id, [])
        auth_ams = [
            a for a in comm_ams if a.review_status == "approved" and a.is_authorized
        ]
        auth_ams.sort(
            key=lambda a: (a.amendment_date or a.created_at.date(), a.created_at),
            reverse=True,
        )
        active_auth = auth_ams[0] if auth_ams else None
        unverified_ams = [
            a
            for a in comm_ams
            if a.review_status != "rejected"
            and not (a.review_status == "approved" and a.is_authorized)
        ]

        linked_ev = [
            ev_by_id[m.evidence_id] for m in comm_matches if m.evidence_id in ev_by_id
        ]
        verified_ev_count = sum(
            1
            for m, ev in ((m, ev_by_id[m.evidence_id]) for m in comm_matches)
            if ev.review_status == "approved" and m.review_status == "approved"
        )
        unreviewed_ev_count = sum(
            1 for ev in linked_ev if ev.review_status != "approved"
        )
        pending_match_revs = sum(
            1 for m in comm_matches if m.review_status != "approved"
        )

        confirmed_f = [
            f
            for f in comm_findings
            if f.discrepancy_status == "confirmed_discrepancy"
            and f.review_status == "approved"
        ]
        potential_f = [
            f for f in comm_findings if f.discrepancy_status == "potential_discrepancy"
        ]
        missed_periods_for_comm = sum(
            int((f.deterministic_metrics or {}).get("missing_period_count", 1))
            for f in comm_findings
            if f.finding_type == "missing_periodic_report"
            and f.discrepancy_status != "dismissed"
        )
        missed_periods_total += missed_periods_for_comm

        if comm_matches:
            matched_commitments += 1
        else:
            commitments_awaiting += 1

        if confirmed_f:
            indicator = "discrepancy_confirmed"
        elif potential_f:
            indicator = "potential_discrepancy_identified"
        elif not comm_matches:
            indicator = "no_evidence_submitted"
        elif (
            verified_ev_count > 0
            and pending_match_revs == 0
            and unreviewed_ev_count == 0
        ):
            indicator = "evidence_verified"
        else:
            indicator = "evidence_submitted_unreviewed"

        indicator_breakdown[indicator] += 1

        doc = comm.document
        matrix.append(
            CommitmentAccountabilityRow(
                commitment_id=comm.id,
                statement=comm.statement,
                category=comm.category,
                responsible_entity=comm.responsible_entity,
                target_quantity=comm.target_quantity,
                unit=comm.unit,
                original_deadline=comm.original_deadline,
                effective_target_quantity=(
                    active_auth.new_target_quantity
                    if active_auth and active_auth.new_target_quantity is not None
                    else comm.target_quantity
                ),
                effective_unit=(
                    active_auth.new_unit
                    if active_auth and active_auth.new_unit is not None
                    else comm.unit
                ),
                effective_deadline=(
                    active_auth.new_deadline
                    if active_auth and active_auth.new_deadline is not None
                    else comm.original_deadline
                ),
                frequency=comm.frequency,
                document_id=comm.document_id,
                document_filename=doc.filename if doc is not None else None,
                source_section_ref=comm.source_section_ref
                or (
                    format_source_section_ref(comm.source_page, None, None)
                    if comm.source_page
                    else None
                ),
                indicator_status=indicator,
                indicator_label=INDICATOR_LABELS[indicator],
                matched_evidence_count=len(comm_matches),
                verified_evidence_count=verified_ev_count,
                unreviewed_evidence_count=unreviewed_ev_count,
                pending_match_reviews=pending_match_revs,
                potential_findings_count=len(potential_f),
                confirmed_findings_count=len(confirmed_f),
                missed_periodic_reports_count=missed_periods_for_comm,
                authorized_amendments_count=len(auth_ams),
                unverified_amendments_count=len(unverified_ams),
            )
        )

    pending_human_reviews = (
        len(unverified_ev)
        + sum(1 for m in matches if m.review_status == "pending_review")
        + sum(1 for f in findings if f.review_status == "pending_review")
        + sum(1 for a in amendments if a.review_status == "pending_review")
    )
    potential_discrepancies = sum(
        1 for f in findings if f.discrepancy_status == "potential_discrepancy"
    )
    confirmed_discrepancies = sum(
        1
        for f in findings
        if f.discrepancy_status == "confirmed_discrepancy"
        and f.review_status == "approved"
    )
    amendments_pending = sum(
        1 for a in amendments if a.review_status == "pending_review"
    )

    # Check if new evidence, approved commitments, or amendments occurred after last completed analysis run
    reassessment_needed = False
    reassessment_reason: str | None = None
    if approved_commitments and evidence_items:
        if latest_completed_run is None or latest_completed_run.completed_at is None:
            reassessment_needed = True
            reassessment_reason = "Approved commitments and extracted evidence have not yet been analyzed together."
        else:
            cutoff = (
                latest_completed_run.started_at or latest_completed_run.completed_at
            )
            newer_evidence = any(e.updated_at > cutoff for e in evidence_items)
            newer_commitments = any(
                (c.reviewed_at or c.updated_at) > cutoff for c in approved_commitments
            )
            newer_amendments = any(a.updated_at > cutoff for a in amendments)
            if newer_evidence or newer_commitments or newer_amendments:
                reassessment_needed = True
                reassessment_reason = "New or updated evidence, commitments, or amendments arrived after the latest analysis run."

    # Build chronological accountability timeline linking commitments, evidence, findings, amendments & reviews
    timeline: list[AccountabilityTimelineEvent] = []
    docs_map = {
        d.id: d.filename
        for d in db.execute(select(Document).where(Document.project_id == project_id))
        .scalars()
        .all()
    }
    for c in approved_commitments:
        timeline.append(
            AccountabilityTimelineEvent(
                event_type="commitment_approved",
                timestamp=c.reviewed_at or c.updated_at,
                title="Commitment approved",
                summary=c.statement[:200],
                status=c.review_status,
                document_id=c.document_id,
                document_filename=docs_map.get(c.document_id)
                if c.document_id
                else None,
                commitment_id=c.id,
            )
        )
    for ev in evidence_items:
        timeline.append(
            AccountabilityTimelineEvent(
                event_type="evidence_reviewed"
                if ev.reviewed_at
                else "evidence_extracted",
                timestamp=ev.reviewed_at or ev.created_at,
                title=(
                    f"Evidence {ev.review_status.replace('_', ' ')}"
                    if ev.reviewed_at
                    else "Evidence extracted"
                ),
                summary=f"{ev.title} ({ev.evidence_tier.replace('_', ' ')})",
                status=ev.review_status,
                document_id=ev.source_document_id,
                document_filename=(
                    docs_map.get(ev.source_document_id)
                    if ev.source_document_id
                    else None
                ),
                evidence_id=ev.id,
            )
        )
    for f in findings:
        timeline.append(
            AccountabilityTimelineEvent(
                event_type="finding_reviewed" if f.reviewed_at else "finding_detected",
                timestamp=f.reviewed_at or f.created_at,
                title=(
                    f"{f.finding_type.replace('_', ' ')} ({f.discrepancy_status.replace('_', ' ')})"
                ),
                summary=f.difference[:200],
                status=f.review_status,
                commitment_id=f.commitment_id,
                evidence_id=f.evidence_id,
                finding_id=f.id,
            )
        )
    for am in amendments:
        timeline.append(
            AccountabilityTimelineEvent(
                event_type="amendment_reviewed"
                if am.reviewed_at
                else "amendment_created",
                timestamp=am.reviewed_at or am.created_at,
                title=f"Amendment: {am.amendment_title}",
                summary=am.amendment_summary[:200],
                status=am.review_status,
                document_id=am.source_document_id,
                document_filename=(
                    docs_map.get(am.source_document_id)
                    if am.source_document_id
                    else None
                ),
                commitment_id=am.commitment_id,
                amendment_id=am.id,
            )
        )
    timeline.sort(key=lambda e: e.timestamp, reverse=True)

    return ProjectAccountabilityDashboardResponse(
        project_id=project_id,
        approved_commitments=len(approved_commitments),
        pending_commitments=pending_commitments,
        evidence_total=len(evidence_items),
        evidence_verified=len(verified_ev),
        evidence_unverified=len(unverified_ev),
        commitments_awaiting_evidence=commitments_awaiting,
        matched_commitments=matched_commitments,
        pending_human_reviews=pending_human_reviews,
        potential_discrepancies=potential_discrepancies,
        confirmed_discrepancies=confirmed_discrepancies,
        missed_reporting_periods_total=missed_periods_total,
        amendments_pending=amendments_pending,
        reassessment_needed=reassessment_needed,
        reassessment_reason=reassessment_reason,
        latest_analysis_run=(
            AccountabilityAnalysisRunResponse.from_run(latest_run)
            if latest_run is not None
            else None
        ),
        indicator_breakdown=indicator_breakdown,
        matrix=matrix,
        timeline=timeline[:50],
    )


def build_global_accountability_summary(
    db: Session,
    *,
    allowed_project_ids: list[UUID] | None = None,
) -> GlobalAccountabilitySummaryResponse:
    """Aggregate real accountability counters across authorized projects."""
    stmt = select(Project.id)
    if allowed_project_ids is not None:
        if not allowed_project_ids:
            projects: list[UUID] = []
        else:
            stmt = stmt.where(Project.id.in_(allowed_project_ids))
            projects = list(db.execute(stmt).scalars().all())
    else:
        projects = list(db.execute(stmt).scalars().all())
    approved_total = 0
    pending_commitments = 0
    evidence_total = 0
    evidence_verified = 0
    awaiting_total = 0
    pending_reviews_total = 0
    potential_total = 0
    confirmed_total = 0
    all_events: list[AccountabilityTimelineEvent] = []

    for pid in projects:
        dash = build_project_accountability_dashboard(db, pid)
        approved_total += dash.approved_commitments
        pending_commitments += dash.pending_commitments
        evidence_total += dash.evidence_total
        evidence_verified += dash.evidence_verified
        awaiting_total += dash.commitments_awaiting_evidence
        pending_reviews_total += dash.pending_human_reviews
        potential_total += dash.potential_discrepancies
        confirmed_total += dash.confirmed_discrepancies
        all_events.extend(dash.timeline)

    all_events.sort(key=lambda e: e.timestamp, reverse=True)
    return GlobalAccountabilitySummaryResponse(
        projects_count=len(projects),
        approved_commitments=approved_total,
        pending_commitments=pending_commitments,
        evidence_total=evidence_total,
        evidence_verified=evidence_verified,
        commitments_awaiting_evidence=awaiting_total,
        pending_human_reviews=pending_reviews_total,
        potential_discrepancies=potential_total,
        confirmed_discrepancies=confirmed_total,
        recent_events=all_events[:15],
    )

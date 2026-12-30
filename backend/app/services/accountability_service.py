"""Queries and human review workflows for matches and drift findings (Stages 5.3, 5.4, 5.5)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.accountability import (
    AccountabilityAnalysisRun,
    CommitmentEvidenceMatch,
)
from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment
from app.models.evidence import Evidence
from app.models.finding import Finding
from app.models.review import Review
from app.schemas.accountability import (
    CommitmentEvidenceMatchResponse,
    FindingResponse,
    FindingReviewRequest,
    MatchCreateRequest,
    MatchReviewRequest,
)
from app.schemas.commitment import CommitmentResponse
from app.services.commitment_matching_service import compute_deterministic_match_signals
from app.services.project_service import get_project


def _to_match_response(
    match: CommitmentEvidenceMatch,
) -> CommitmentEvidenceMatchResponse:
    c = match.commitment
    e = match.evidence
    doc = e.source_document if e is not None else None
    return CommitmentEvidenceMatchResponse(
        id=match.id,
        project_id=match.project_id,
        commitment_id=match.commitment_id,
        evidence_id=match.evidence_id,
        analysis_run_id=match.analysis_run_id,
        match_status=match.match_status,
        match_score=match.match_score,
        matched_dimensions=dict(match.matched_dimensions or {}),
        mismatch_reasons=list(match.mismatch_reasons or []),
        explanation=match.explanation,
        source_citations=list(match.source_citations or []),
        created_by_mode=match.created_by_mode,
        is_active=match.is_active,
        review_status=match.review_status,
        reviewed_at=match.reviewed_at,
        reviewer_notes=match.reviewer_notes,
        commitment_statement=c.statement if c is not None else None,
        commitment_category=c.category if c is not None else None,
        commitment_target_quantity=c.target_quantity if c is not None else None,
        commitment_unit=c.unit if c is not None else None,
        commitment_deadline=c.original_deadline if c is not None else None,
        evidence_title=e.title if e is not None else None,
        evidence_tier=e.evidence_tier if e is not None else None,
        evidence_measured_value=e.measured_value if e is not None else None,
        evidence_unit=e.unit if e is not None else None,
        evidence_date=e.evidence_date if e is not None else None,
        evidence_document_id=e.source_document_id if e is not None else None,
        evidence_document_filename=doc.filename if doc is not None else None,
        evidence_source_section_ref=e.source_section_ref if e is not None else None,
        evidence_source_quote=e.source_quote if e is not None else None,
        created_at=match.created_at,
        updated_at=match.updated_at,
    )


def list_analysis_runs(
    db: Session, project_id: UUID
) -> list[AccountabilityAnalysisRun]:
    get_project(db, project_id)
    return list(
        db.execute(
            select(AccountabilityAnalysisRun)
            .where(AccountabilityAnalysisRun.project_id == project_id)
            .order_by(AccountabilityAnalysisRun.created_at.desc())
        )
        .scalars()
        .all()
    )


def get_analysis_run(
    db: Session, project_id: UUID, run_id: UUID
) -> AccountabilityAnalysisRun:
    get_project(db, project_id)
    run = db.get(AccountabilityAnalysisRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(
            status_code=404, detail="Accountability analysis run not found."
        )
    return run


def list_project_matches(
    db: Session,
    project_id: UUID,
    *,
    commitment_id: UUID | None = None,
    evidence_id: UUID | None = None,
    match_status: str | None = None,
    review_status: str | None = None,
    include_superseded: bool = False,
) -> list[CommitmentEvidenceMatchResponse]:
    get_project(db, project_id)
    stmt = (
        select(CommitmentEvidenceMatch)
        .options(
            selectinload(CommitmentEvidenceMatch.commitment),
            selectinload(CommitmentEvidenceMatch.evidence).selectinload(
                Evidence.source_document
            ),
        )
        .where(CommitmentEvidenceMatch.project_id == project_id)
        .order_by(CommitmentEvidenceMatch.created_at.desc())
    )
    if not include_superseded:
        stmt = stmt.where(CommitmentEvidenceMatch.is_active.is_(True))
    if commitment_id is not None:
        stmt = stmt.where(CommitmentEvidenceMatch.commitment_id == commitment_id)
    if evidence_id is not None:
        stmt = stmt.where(CommitmentEvidenceMatch.evidence_id == evidence_id)
    if match_status:
        stmt = stmt.where(CommitmentEvidenceMatch.match_status == match_status)
    if review_status:
        stmt = stmt.where(CommitmentEvidenceMatch.review_status == review_status)
    rows = list(db.execute(stmt).scalars().all())
    return [_to_match_response(row) for row in rows]


def list_commitment_matches(
    db: Session, commitment_id: UUID
) -> list[CommitmentEvidenceMatchResponse]:
    commitment = db.get(Commitment, commitment_id)
    if commitment is None:
        raise HTTPException(status_code=404, detail="Commitment not found.")
    return list_project_matches(db, commitment.project_id, commitment_id=commitment_id)


def create_manual_match(
    db: Session, commitment_id: UUID, data: MatchCreateRequest
) -> CommitmentEvidenceMatchResponse:
    commitment = db.get(Commitment, commitment_id)
    if commitment is None or not commitment.is_active:
        raise HTTPException(status_code=404, detail="Commitment not found.")
    if commitment.review_status != "approved":
        raise HTTPException(
            status_code=422,
            detail="Only approved commitments can be linked to evidence.",
        )

    evidence = db.execute(
        select(Evidence)
        .options(selectinload(Evidence.source_document))
        .where(Evidence.id == data.evidence_id)
    ).scalar_one_or_none()
    if (
        evidence is None
        or not evidence.is_active
        or evidence.project_id != commitment.project_id
    ):
        raise HTTPException(
            status_code=404, detail="Evidence item not found in project."
        )

    existing = db.execute(
        select(CommitmentEvidenceMatch).where(
            CommitmentEvidenceMatch.commitment_id == commitment_id,
            CommitmentEvidenceMatch.evidence_id == evidence.id,
            CommitmentEvidenceMatch.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="An active match already exists between this commitment and evidence item.",
        )

    signals = compute_deterministic_match_signals(commitment, evidence)
    now = datetime.now(UTC)
    match = CommitmentEvidenceMatch(
        project_id=commitment.project_id,
        commitment_id=commitment.id,
        evidence_id=evidence.id,
        match_status=data.match_status,
        match_score=signals.score,
        matched_dimensions=signals.matched_dimensions,
        mismatch_reasons=list(
            dict.fromkeys([*signals.mismatch_reasons, *data.mismatch_reasons])
        ),
        explanation=data.explanation
        or "Manually linked by human reviewer for verification.",
        source_citations=list(evidence.source_references or []),
        created_by_mode="manual",
        is_active=True,
        review_status="approved",
        reviewed_at=now,
    )
    db.add(match)
    db.flush()
    db.add(
        AuditEvent(
            action="commitment_evidence_match.manual_created",
            entity_type="commitment_evidence_match",
            entity_id=match.id,
            changes={
                "commitment_id": str(commitment.id),
                "evidence_id": str(evidence.id),
                "match_status": match.match_status,
            },
        )
    )
    db.commit()
    loaded = db.execute(
        select(CommitmentEvidenceMatch)
        .options(
            selectinload(CommitmentEvidenceMatch.commitment),
            selectinload(CommitmentEvidenceMatch.evidence).selectinload(
                Evidence.source_document
            ),
        )
        .where(CommitmentEvidenceMatch.id == match.id)
    ).scalar_one()
    return _to_match_response(loaded)


def review_match(
    db: Session,
    match_id: UUID,
    data: MatchReviewRequest,
    *,
    reviewer_id: UUID | None = None,
) -> CommitmentEvidenceMatchResponse:
    match = db.execute(
        select(CommitmentEvidenceMatch)
        .options(
            selectinload(CommitmentEvidenceMatch.commitment),
            selectinload(CommitmentEvidenceMatch.evidence).selectinload(
                Evidence.source_document
            ),
        )
        .where(CommitmentEvidenceMatch.id == match_id)
    ).scalar_one_or_none()
    if match is None:
        raise HTTPException(
            status_code=404, detail="Commitment-evidence match not found."
        )

    previous_status = match.review_status
    previous_match_status = match.match_status
    now = datetime.now(UTC)
    match.review_status = data.decision
    match.reviewed_at = now
    if data.match_status is not None:
        match.match_status = data.match_status
    if data.comments is not None:
        match.reviewer_notes = data.comments

    db.add(
        Review(
            reviewable_type="commitment_evidence_match",
            reviewable_id=match.id,
            reviewer_id=reviewer_id,
            decision=data.decision,
            status="completed",
            comments=data.comments,
        )
    )
    db.add(
        AuditEvent(
            actor_id=reviewer_id,
            action=f"commitment_evidence_match.review.{data.decision}",
            entity_type="commitment_evidence_match",
            entity_id=match.id,
            changes={
                "previous_status": previous_status,
                "new_status": data.decision,
                "previous_match_status": previous_match_status,
                "new_match_status": match.match_status,
                "comments": data.comments,
            },
        )
    )
    db.commit()
    db.refresh(match)
    return _to_match_response(match)


def list_unmatched_commitments(
    db: Session, project_id: UUID
) -> list[CommitmentResponse]:
    get_project(db, project_id)
    approved = list(
        db.execute(
            select(Commitment)
            .options(selectinload(Commitment.document))
            .where(
                Commitment.project_id == project_id,
                Commitment.is_active.is_(True),
                Commitment.review_status == "approved",
            )
            .order_by(Commitment.created_at.asc())
        )
        .scalars()
        .all()
    )
    matched_cids = set(
        db.execute(
            select(CommitmentEvidenceMatch.commitment_id)
            .join(Evidence, CommitmentEvidenceMatch.evidence_id == Evidence.id)
            .where(
                CommitmentEvidenceMatch.project_id == project_id,
                CommitmentEvidenceMatch.is_active.is_(True),
                CommitmentEvidenceMatch.match_status != "unrelated",
                CommitmentEvidenceMatch.review_status != "rejected",
                Evidence.is_active.is_(True),
                Evidence.review_status != "rejected",
            )
        )
        .scalars()
        .all()
    )
    return [
        CommitmentResponse.from_commitment(c)
        for c in approved
        if c.id not in matched_cids
    ]


def list_project_findings(
    db: Session,
    project_id: UUID,
    *,
    finding_type: str | None = None,
    discrepancy_status: str | None = None,
    review_status: str | None = None,
    commitment_id: UUID | None = None,
    include_superseded: bool = False,
) -> list[FindingResponse]:
    get_project(db, project_id)
    stmt = (
        select(Finding)
        .where(Finding.project_id == project_id)
        .order_by(Finding.created_at.desc())
    )
    if not include_superseded:
        stmt = stmt.where(Finding.is_active.is_(True))
    if finding_type:
        stmt = stmt.where(Finding.finding_type == finding_type)
    if discrepancy_status:
        stmt = stmt.where(Finding.discrepancy_status == discrepancy_status)
    if review_status:
        stmt = stmt.where(Finding.review_status == review_status)
    if commitment_id is not None:
        stmt = stmt.where(Finding.commitment_id == commitment_id)
    rows = list(db.execute(stmt).scalars().all())
    return [FindingResponse.model_validate(row) for row in rows]


def review_finding(
    db: Session,
    finding_id: UUID,
    data: FindingReviewRequest,
    *,
    reviewer_id: UUID | None = None,
) -> FindingResponse:
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found.")
    if (
        data.decision != "approved"
        and data.discrepancy_status == "confirmed_discrepancy"
    ):
        raise HTTPException(
            status_code=422,
            detail="Only approved findings can be marked confirmed_discrepancy.",
        )

    previous_status = finding.review_status
    previous_disc = finding.discrepancy_status
    now = datetime.now(UTC)

    finding.review_status = data.decision
    finding.reviewed_at = now
    if data.explanation is not None:
        finding.explanation = data.explanation
    if data.comments is not None:
        finding.reviewer_notes = data.comments

    if data.discrepancy_status is not None:
        finding.discrepancy_status = data.discrepancy_status
    elif data.decision == "approved":
        finding.discrepancy_status = (
            "no_discrepancy"
            if finding.finding_type == "amendment_variance"
            else "confirmed_discrepancy"
        )
    elif data.decision == "rejected":
        finding.discrepancy_status = "dismissed"
    else:
        finding.discrepancy_status = "potential_discrepancy"

    db.add(
        Review(
            reviewable_type="finding",
            reviewable_id=finding.id,
            reviewer_id=reviewer_id,
            decision=data.decision,
            status="completed",
            comments=data.comments,
        )
    )
    db.add(
        AuditEvent(
            actor_id=reviewer_id,
            action=f"finding.review.{data.decision}",
            entity_type="finding",
            entity_id=finding.id,
            changes={
                "previous_review_status": previous_status,
                "new_review_status": data.decision,
                "previous_discrepancy_status": previous_disc,
                "new_discrepancy_status": finding.discrepancy_status,
                "comments": data.comments,
            },
        )
    )
    db.commit()
    db.refresh(finding)
    return FindingResponse.model_validate(finding)

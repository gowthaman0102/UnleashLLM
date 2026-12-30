"""Commitment amendment management preserving original commitments and formal authorization."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.amendment import CommitmentAmendment
from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment
from app.models.document import Document
from app.models.review import Review
from app.schemas.accountability import (
    CommitmentAmendmentCreate,
    CommitmentAmendmentReviewRequest,
)
from app.services.commitment_validation import normalize_unit
from app.services.project_service import get_project


def list_project_amendments(
    db: Session, project_id: UUID, *, commitment_id: UUID | None = None
) -> list[CommitmentAmendment]:
    get_project(db, project_id)
    stmt = (
        select(CommitmentAmendment)
        .where(CommitmentAmendment.project_id == project_id)
        .order_by(CommitmentAmendment.created_at.desc())
    )
    if commitment_id is not None:
        stmt = stmt.where(CommitmentAmendment.commitment_id == commitment_id)
    return list(db.execute(stmt).scalars().all())


def create_amendment(
    db: Session, commitment_id: UUID, data: CommitmentAmendmentCreate
) -> CommitmentAmendment:
    commitment = db.get(Commitment, commitment_id)
    if commitment is None or not commitment.is_active:
        raise HTTPException(status_code=404, detail="Commitment not found.")
    if data.source_document_id is not None:
        doc = db.get(Document, data.source_document_id)
        if doc is None or doc.project_id != commitment.project_id:
            raise HTTPException(
                status_code=404,
                detail="Referenced amendment document not found in project.",
            )

    normalized_unit = None
    if data.new_unit is not None:
        normalized_unit, _ = normalize_unit(data.new_unit)

    amendment = CommitmentAmendment(
        project_id=commitment.project_id,
        commitment_id=commitment.id,
        source_document_id=data.source_document_id,
        amendment_title=data.amendment_title.strip(),
        amendment_summary=data.amendment_summary.strip(),
        amendment_date=data.amendment_date,
        new_target_quantity=data.new_target_quantity,
        new_unit=normalized_unit,
        new_deadline=data.new_deadline,
        new_frequency=data.new_frequency,
        authorization_reference=data.authorization_reference,
        source_page=data.source_page,
        source_quote=data.source_quote,
        source_section_ref=data.source_section_ref,
        # Never automatically treat newly submitted amendment proposals as formally authorized!
        is_authorized=False,
        review_status="pending_review",
    )
    db.add(amendment)
    db.flush()
    db.add(
        AuditEvent(
            action="commitment_amendment.created",
            entity_type="commitment_amendment",
            entity_id=amendment.id,
            changes={
                "commitment_id": str(commitment.id),
                "amendment_title": amendment.amendment_title,
                "is_authorized": False,
            },
        )
    )
    db.commit()
    db.refresh(amendment)
    return amendment


def review_amendment(
    db: Session,
    amendment_id: UUID,
    data: CommitmentAmendmentReviewRequest,
    *,
    reviewer_id: UUID | None = None,
) -> CommitmentAmendment:
    amendment = db.get(CommitmentAmendment, amendment_id)
    if amendment is None:
        raise HTTPException(status_code=404, detail="Commitment amendment not found.")

    previous_status = amendment.review_status
    previous_auth = amendment.is_authorized
    now = datetime.now(UTC)

    # An unapproved or rejected amendment cannot be marked formally authorized.
    effective_authorized = (
        bool(data.is_authorized) if data.decision == "approved" else False
    )
    amendment.review_status = data.decision
    amendment.is_authorized = effective_authorized
    amendment.reviewed_at = now
    if data.comments is not None:
        amendment.reviewer_notes = data.comments

    db.add(
        Review(
            reviewable_type="commitment_amendment",
            reviewable_id=amendment.id,
            reviewer_id=reviewer_id,
            decision=data.decision,
            status="completed",
            comments=data.comments,
        )
    )
    db.add(
        AuditEvent(
            actor_id=reviewer_id,
            action=f"commitment_amendment.review.{data.decision}",
            entity_type="commitment_amendment",
            entity_id=amendment.id,
            changes={
                "previous_status": previous_status,
                "new_status": data.decision,
                "previous_authorized": previous_auth,
                "new_authorized": effective_authorized,
                "comments": data.comments,
            },
        )
    )
    db.commit()
    db.refresh(amendment)
    return amendment

"""Database queries, human edits, assessments, and review transitions for evidence."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment
from app.models.document import DocumentPage
from app.models.evidence import (
    Evidence,
    EvidenceAssessment,
    EvidenceExtractionRun,
)
from app.models.review import Review
from app.schemas.commitment import ReviewRecordResponse, SourcePageExcerptResponse
from app.schemas.evidence import (
    EvidenceAssessmentCreate,
    EvidenceAssessmentResponse,
    EvidenceDetailResponse,
    EvidenceReviewRequest,
    EvidenceReviewStatus,
    EvidenceTier,
    EvidenceUpdate,
)
from app.services.commitment_chunking import format_source_section_ref
from app.services.commitment_validation import normalize_category, normalize_unit
from app.services.document_service import get_document
from app.services.project_service import get_project


def list_evidence_extraction_runs(
    db: Session, document_id: UUID
) -> list[EvidenceExtractionRun]:
    get_document(db, document_id)
    return list(
        db.execute(
            select(EvidenceExtractionRun)
            .where(EvidenceExtractionRun.document_id == document_id)
            .order_by(EvidenceExtractionRun.created_at.desc())
        )
        .scalars()
        .all()
    )


def get_evidence_extraction_run(
    db: Session, document_id: UUID, run_id: UUID
) -> EvidenceExtractionRun:
    get_document(db, document_id)
    run = db.get(EvidenceExtractionRun, run_id)
    if run is None or run.document_id != document_id:
        raise HTTPException(
            status_code=404, detail="Evidence extraction run not found."
        )
    return run


def list_document_evidence(
    db: Session,
    document_id: UUID,
    *,
    include_superseded: bool = False,
    review_status: EvidenceReviewStatus | None = None,
    category: str | None = None,
) -> list[Evidence]:
    get_document(db, document_id)
    stmt = (
        select(Evidence)
        .options(selectinload(Evidence.source_document))
        .where(Evidence.source_document_id == document_id)
        .order_by(Evidence.source_page.asc(), Evidence.created_at.asc())
    )
    if not include_superseded:
        stmt = stmt.where(Evidence.is_active.is_(True))
    if review_status is not None:
        stmt = stmt.where(Evidence.review_status == review_status.value)
    if category:
        stmt = stmt.where(Evidence.category == category.strip())
    return list(db.execute(stmt).scalars().all())


def list_project_evidence(
    db: Session,
    project_id: UUID,
    *,
    search: str | None = None,
    category: str | None = None,
    review_status: EvidenceReviewStatus | None = None,
    evidence_tier: EvidenceTier | None = None,
    reporting_period_start: date | None = None,
    reporting_period_end: date | None = None,
    document_id: UUID | None = None,
    include_superseded: bool = False,
) -> list[Evidence]:
    get_project(db, project_id)
    stmt = (
        select(Evidence)
        .options(selectinload(Evidence.source_document))
        .where(Evidence.project_id == project_id)
        .order_by(Evidence.created_at.desc())
    )
    if not include_superseded:
        stmt = stmt.where(Evidence.is_active.is_(True))
    if document_id is not None:
        stmt = stmt.where(Evidence.source_document_id == document_id)
    if review_status is not None:
        stmt = stmt.where(Evidence.review_status == review_status.value)
    if evidence_tier is not None:
        stmt = stmt.where(Evidence.evidence_tier == evidence_tier.value)
    if category:
        stmt = stmt.where(Evidence.category == category.strip())
    if reporting_period_start is not None:
        stmt = stmt.where(
            or_(
                Evidence.reporting_period_end >= reporting_period_start,
                Evidence.evidence_date >= reporting_period_start,
            )
        )
    if reporting_period_end is not None:
        stmt = stmt.where(
            or_(
                Evidence.reporting_period_start <= reporting_period_end,
                Evidence.evidence_date <= reporting_period_end,
            )
        )
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Evidence.title.ilike(pattern),
                Evidence.description.ilike(pattern),
                Evidence.reported_activity.ilike(pattern),
                Evidence.responsible_entity.ilike(pattern),
                Evidence.location.ilike(pattern),
                Evidence.source_quote.ilike(pattern),
            )
        )
    return list(db.execute(stmt).scalars().all())


def _get_evidence_or_404(db: Session, evidence_id: UUID) -> Evidence:
    item = (
        db.execute(
            select(Evidence)
            .options(
                selectinload(Evidence.source_document),
                selectinload(Evidence.assessments),
            )
            .where(Evidence.id == evidence_id)
        )
        .scalars()
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    return item


def build_evidence_detail_response(
    db: Session, item: Evidence
) -> EvidenceDetailResponse:
    reviews = list(
        db.execute(
            select(Review)
            .where(
                Review.reviewable_type == "evidence",
                Review.reviewable_id == item.id,
            )
            .order_by(Review.created_at.desc())
        )
        .scalars()
        .all()
    )

    page_ids: list[UUID] = []
    if item.document_page_id is not None:
        page_ids.append(item.document_page_id)
    for ref in item.source_references or []:
        raw_page_id = ref.get("document_page_id") if isinstance(ref, dict) else None
        if raw_page_id:
            try:
                parsed_id = UUID(str(raw_page_id))
                if parsed_id not in page_ids:
                    page_ids.append(parsed_id)
            except ValueError:
                continue

    pages: list[DocumentPage] = []
    if page_ids:
        pages = list(
            db.execute(
                select(DocumentPage)
                .where(DocumentPage.id.in_(page_ids))
                .order_by(
                    DocumentPage.page_number.asc(),
                    DocumentPage.source_section_index.asc(),
                )
            )
            .scalars()
            .all()
        )

    base_data = EvidenceDetailResponse.from_evidence(item).model_dump()
    base_data["ai_extraction_snapshot"] = item.ai_extraction_snapshot
    base_data["assessments"] = [
        EvidenceAssessmentResponse.model_validate(a)
        for a in sorted(item.assessments, key=lambda x: x.created_at, reverse=True)
    ]
    base_data["reviews"] = [ReviewRecordResponse.model_validate(r) for r in reviews]
    base_data["source_pages"] = [
        SourcePageExcerptResponse(
            id=page.id,
            document_id=page.document_id,
            extraction_run_id=page.extraction_run_id,
            page_number=page.page_number,
            source_section=page.source_section,
            source_section_index=page.source_section_index,
            source_section_ref=format_source_section_ref(
                page.page_number, page.source_section, page.source_section_index
            ),
            extracted_text=page.extracted_text,
            extraction_warning=page.extraction_warning,
        )
        for page in pages
    ]
    return EvidenceDetailResponse(**base_data)


def get_evidence_detail(db: Session, evidence_id: UUID) -> EvidenceDetailResponse:
    return build_evidence_detail_response(db, _get_evidence_or_404(db, evidence_id))


def update_evidence(
    db: Session, evidence_id: UUID, data: EvidenceUpdate
) -> EvidenceDetailResponse:
    item = _get_evidence_or_404(db, evidence_id)
    values = data.model_dump(exclude_unset=True)
    if not values:
        return build_evidence_detail_response(db, item)

    if "evidence_tier" in values and values["evidence_tier"] is not None:
        values["evidence_tier"] = values["evidence_tier"].value
    if "category" in values and values["category"] is not None:
        values["category"] = normalize_category(values["category"])
    if "unit" in values and values["unit"] is not None:
        normalized_unit, _ = normalize_unit(values["unit"])
        values["unit"] = normalized_unit

    effective_start = values.get("reporting_period_start", item.reporting_period_start)
    effective_end = values.get("reporting_period_end", item.reporting_period_end)
    if (
        effective_start is not None
        and effective_end is not None
        and effective_end < effective_start
    ):
        raise HTTPException(
            status_code=422,
            detail="reporting_period_end must be on or after reporting_period_start.",
        )

    changes: dict[str, dict[str, object]] = {}
    for field, new_value in values.items():
        old_value = getattr(item, field)
        if old_value != new_value:
            changes[field] = {
                "before": (
                    old_value.isoformat()
                    if hasattr(old_value, "isoformat")
                    else str(old_value)
                    if old_value is not None
                    else None
                ),
                "after": (
                    new_value.isoformat()
                    if hasattr(new_value, "isoformat")
                    else str(new_value)
                    if new_value is not None
                    else None
                ),
            }
            setattr(item, field, new_value)

    if changes:
        item.human_edited = True
        db.add(
            AuditEvent(
                action="evidence.edited",
                entity_type="evidence",
                entity_id=item.id,
                changes=changes,
            )
        )
        db.commit()
        db.refresh(item)
    return build_evidence_detail_response(db, item)


def create_evidence_assessment(
    db: Session, evidence_id: UUID, data: EvidenceAssessmentCreate
) -> EvidenceAssessmentResponse:
    item = _get_evidence_or_404(db, evidence_id)
    if data.commitment_id is not None:
        commitment = db.get(Commitment, data.commitment_id)
        if commitment is None or commitment.project_id != item.project_id:
            raise HTTPException(
                status_code=404, detail="Referenced commitment not found in project."
            )

    assessment = EvidenceAssessment(
        evidence_id=item.id,
        commitment_id=data.commitment_id,
        assessment_level=data.assessment_level.value,
        status=data.status.strip(),
        what_it_supports=data.what_it_supports,
        what_it_does_not_establish=data.what_it_does_not_establish,
        limitations=data.limitations,
        confidence=data.confidence,
        review_recommendation=data.review_recommendation,
        source_citations=list(item.source_references or []),
        review_status="pending_review",
    )
    db.add(assessment)
    db.flush()
    db.add(
        AuditEvent(
            action="evidence_assessment.created",
            entity_type="evidence_assessment",
            entity_id=assessment.id,
            changes={
                "evidence_id": str(item.id),
                "assessment_level": assessment.assessment_level,
                "status": assessment.status,
            },
        )
    )
    db.commit()
    db.refresh(assessment)
    return EvidenceAssessmentResponse.model_validate(assessment)


def review_evidence(
    db: Session,
    evidence_id: UUID,
    data: EvidenceReviewRequest,
    *,
    reviewer_id: UUID | None = None,
) -> EvidenceDetailResponse:
    item = _get_evidence_or_404(db, evidence_id)
    previous_status = item.review_status
    now = datetime.now(UTC)
    item.review_status = data.decision
    item.reviewed_at = now
    if data.comments is not None:
        item.reviewer_notes = data.comments

    db.add(
        Review(
            reviewable_type="evidence",
            reviewable_id=item.id,
            reviewer_id=reviewer_id,
            decision=data.decision,
            status="completed",
            comments=data.comments,
        )
    )
    db.add(
        AuditEvent(
            actor_id=reviewer_id,
            action=f"evidence.review.{data.decision}",
            entity_type="evidence",
            entity_id=item.id,
            changes={
                "previous_status": previous_status,
                "new_status": data.decision,
                "comments": data.comments,
            },
        )
    )
    db.commit()
    db.refresh(item)
    return build_evidence_detail_response(db, item)


def review_evidence_assessment(
    db: Session,
    assessment_id: UUID,
    data: EvidenceReviewRequest,
    *,
    reviewer_id: UUID | None = None,
) -> EvidenceAssessmentResponse:
    assessment = db.get(EvidenceAssessment, assessment_id)
    if assessment is None:
        raise HTTPException(status_code=404, detail="Evidence assessment not found.")
    previous_status = assessment.review_status
    now = datetime.now(UTC)
    assessment.review_status = data.decision
    assessment.reviewed_at = now
    if data.comments is not None:
        assessment.reviewer_notes = data.comments

    db.add(
        Review(
            reviewable_type="evidence_assessment",
            reviewable_id=assessment.id,
            reviewer_id=reviewer_id,
            decision=data.decision,
            status="completed",
            comments=data.comments,
        )
    )
    db.add(
        AuditEvent(
            actor_id=reviewer_id,
            action=f"evidence_assessment.review.{data.decision}",
            entity_type="evidence_assessment",
            entity_id=assessment.id,
            changes={
                "previous_status": previous_status,
                "new_status": data.decision,
                "comments": data.comments,
            },
        )
    )
    db.commit()
    db.refresh(assessment)
    return EvidenceAssessmentResponse.model_validate(assessment)

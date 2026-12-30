"""Database queries, human edits, and review transitions for commitments."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment, CommitmentExtractionRun
from app.models.document import Document, DocumentPage
from app.models.project import Project
from app.models.review import Review
from app.schemas.commitment import (
    CommitmentDetailResponse,
    CommitmentReviewRequest,
    CommitmentReviewStatus,
    CommitmentUpdate,
    ProjectCommitmentSummaryResponse,
    ReviewRecordResponse,
    SourcePageExcerptResponse,
)
from app.services.commitment_chunking import format_source_section_ref
from app.services.commitment_validation import normalize_category, normalize_unit
from app.services.document_service import get_document
from app.services.project_service import get_project


def list_commitment_extraction_runs(
    db: Session, document_id: UUID
) -> list[CommitmentExtractionRun]:
    """List AI commitment extraction runs for a document newest first."""
    get_document(db, document_id)
    return list(
        db.execute(
            select(CommitmentExtractionRun)
            .where(CommitmentExtractionRun.document_id == document_id)
            .order_by(CommitmentExtractionRun.created_at.desc())
        )
        .scalars()
        .all()
    )


def get_commitment_extraction_run(
    db: Session, document_id: UUID, run_id: UUID
) -> CommitmentExtractionRun:
    """Fetch a single AI commitment extraction run belonging to document_id."""
    get_document(db, document_id)
    run = db.get(CommitmentExtractionRun, run_id)
    if run is None or run.document_id != document_id:
        raise HTTPException(
            status_code=404, detail="Commitment extraction run not found."
        )
    return run


def list_document_commitments(
    db: Session,
    document_id: UUID,
    *,
    include_superseded: bool = False,
    review_status: CommitmentReviewStatus | None = None,
    category: str | None = None,
    run_id: UUID | None = None,
) -> list[Commitment]:
    """List extracted commitments for a document."""
    get_document(db, document_id)
    stmt = (
        select(Commitment)
        .options(selectinload(Commitment.document))
        .where(Commitment.document_id == document_id)
        .order_by(Commitment.source_page.asc(), Commitment.created_at.asc())
    )
    if not include_superseded and run_id is None:
        stmt = stmt.where(Commitment.is_active.is_(True))
    if run_id is not None:
        stmt = stmt.where(Commitment.commitment_extraction_run_id == run_id)
    if review_status is not None:
        stmt = stmt.where(Commitment.review_status == review_status.value)
    if category:
        stmt = stmt.where(Commitment.category == category.strip())
    return list(db.execute(stmt).scalars().all())


def list_project_commitments(
    db: Session,
    project_id: UUID,
    *,
    search: str | None = None,
    category: str | None = None,
    review_status: CommitmentReviewStatus | None = None,
    responsible_entity: str | None = None,
    location: str | None = None,
    deadline_before: date | None = None,
    deadline_after: date | None = None,
    document_id: UUID | None = None,
    include_superseded: bool = False,
) -> list[Commitment]:
    """List and filter commitments across a project."""
    get_project(db, project_id)
    stmt = (
        select(Commitment)
        .options(selectinload(Commitment.document))
        .where(Commitment.project_id == project_id)
        .order_by(Commitment.created_at.desc())
    )
    if not include_superseded:
        stmt = stmt.where(Commitment.is_active.is_(True))
    if document_id is not None:
        stmt = stmt.where(Commitment.document_id == document_id)
    if review_status is not None:
        stmt = stmt.where(Commitment.review_status == review_status.value)
    if category:
        stmt = stmt.where(Commitment.category == category.strip())
    if responsible_entity:
        pattern = f"%{responsible_entity.strip()}%"
        stmt = stmt.where(
            or_(
                Commitment.responsible_entity.ilike(pattern),
                Commitment.responsible_department.ilike(pattern),
            )
        )
    if location:
        stmt = stmt.where(Commitment.location.ilike(f"%{location.strip()}%"))
    if deadline_before is not None:
        stmt = stmt.where(Commitment.original_deadline <= deadline_before)
    if deadline_after is not None:
        stmt = stmt.where(Commitment.original_deadline >= deadline_after)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Commitment.statement.ilike(pattern),
                Commitment.normalized_description.ilike(pattern),
                Commitment.responsible_entity.ilike(pattern),
                Commitment.location.ilike(pattern),
                Commitment.source_quote.ilike(pattern),
                Commitment.deadline_text.ilike(pattern),
            )
        )
    return list(db.execute(stmt).scalars().all())


def get_project_commitment_summary(
    db: Session, project_id: UUID
) -> ProjectCommitmentSummaryResponse:
    """Compute real database metrics for a project's commitments and AI extraction jobs."""
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    active_commitments = list(
        db.execute(
            select(Commitment).where(
                Commitment.project_id == project_id,
                Commitment.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )

    counts = {
        "pending_review": 0,
        "approved": 0,
        "rejected": 0,
        "needs_correction": 0,
    }
    categories: dict[str, int] = {}
    for item in active_commitments:
        if item.review_status in counts:
            counts[item.review_status] += 1
        cat = item.category or "other_environmental"
        categories[cat] = categories.get(cat, 0) + 1

    runs = list(
        db.execute(
            select(CommitmentExtractionRun)
            .join(Document, CommitmentExtractionRun.document_id == Document.id)
            .where(Document.project_id == project_id)
        )
        .scalars()
        .all()
    )
    failed_jobs = sum(1 for r in runs if r.status == "failed")
    processing_jobs = sum(1 for r in runs if r.status == "processing")
    completed_jobs = sum(
        1 for r in runs if r.status in {"completed", "partial_completed"}
    )

    return ProjectCommitmentSummaryResponse(
        project_id=project_id,
        total_candidates=len(active_commitments),
        pending_review=counts["pending_review"],
        approved=counts["approved"],
        rejected=counts["rejected"],
        needs_correction=counts["needs_correction"],
        failed_extraction_jobs=failed_jobs,
        processing_extraction_jobs=processing_jobs,
        completed_extraction_jobs=completed_jobs,
        total_extraction_jobs=len(runs),
        categories=categories,
    )


def _get_commitment_or_404(db: Session, commitment_id: UUID) -> Commitment:
    commitment = (
        db.execute(
            select(Commitment)
            .options(selectinload(Commitment.document))
            .where(Commitment.id == commitment_id)
        )
        .scalars()
        .first()
    )
    if commitment is None:
        raise HTTPException(status_code=404, detail="Commitment not found.")
    return commitment


def build_commitment_detail_response(
    db: Session, commitment: Commitment
) -> CommitmentDetailResponse:
    """Assemble full commitment detail with immutable AI snapshot, review history, and source pages."""
    reviews = list(
        db.execute(
            select(Review)
            .where(
                Review.reviewable_type == "commitment",
                Review.reviewable_id == commitment.id,
            )
            .order_by(Review.created_at.desc())
        )
        .scalars()
        .all()
    )

    page_ids: list[UUID] = []
    if commitment.document_page_id is not None:
        page_ids.append(commitment.document_page_id)
    for ref in commitment.source_references or []:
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

    base_data = CommitmentDetailResponse.from_commitment(commitment).model_dump()
    base_data["ai_extraction_snapshot"] = commitment.ai_extraction_snapshot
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
    return CommitmentDetailResponse(**base_data)


def get_commitment_detail(db: Session, commitment_id: UUID) -> CommitmentDetailResponse:
    """Retrieve commitment details, AI baseline, review history, and source excerpts."""
    commitment = _get_commitment_or_404(db, commitment_id)
    return build_commitment_detail_response(db, commitment)


def update_commitment(
    db: Session, commitment_id: UUID, data: CommitmentUpdate
) -> CommitmentDetailResponse:
    """Apply human field edits without overwriting the immutable AI extraction snapshot."""
    commitment = _get_commitment_or_404(db, commitment_id)
    values = data.model_dump(exclude_unset=True)
    if not values:
        return build_commitment_detail_response(db, commitment)

    if "commitment_type" in values and values["commitment_type"] is not None:
        values["commitment_type"] = values["commitment_type"].value
    if "category" in values and values["category"] is not None:
        values["category"] = normalize_category(values["category"])
    if "unit" in values and values["unit"] is not None:
        normalized_unit, _ = normalize_unit(values["unit"])
        values["unit"] = normalized_unit

    changes: dict[str, dict[str, object]] = {}
    for field, new_value in values.items():
        old_value = getattr(commitment, field)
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
            setattr(commitment, field, new_value)

    if changes:
        commitment.human_edited = True
        db.add(
            AuditEvent(
                action="commitment.edited",
                entity_type="commitment",
                entity_id=commitment.id,
                changes=changes,
            )
        )
        db.commit()
        db.refresh(commitment)

    return build_commitment_detail_response(db, commitment)


def review_commitment(
    db: Session,
    commitment_id: UUID,
    data: CommitmentReviewRequest,
    *,
    reviewer_id: UUID | None = None,
) -> CommitmentDetailResponse:
    """Record a human review decision and audit trail entry for a commitment."""
    commitment = _get_commitment_or_404(db, commitment_id)
    previous_status = commitment.review_status
    now = datetime.now(UTC)

    commitment.review_status = data.decision
    commitment.reviewed_at = now
    if data.comments is not None:
        commitment.reviewer_notes = data.comments

    db.add(
        Review(
            reviewable_type="commitment",
            reviewable_id=commitment.id,
            reviewer_id=reviewer_id,
            decision=data.decision,
            status="completed",
            comments=data.comments,
        )
    )
    db.add(
        AuditEvent(
            actor_id=reviewer_id,
            action=f"commitment.review.{data.decision}",
            entity_type="commitment",
            entity_id=commitment.id,
            changes={
                "previous_status": previous_status,
                "new_status": data.decision,
                "comments": data.comments,
            },
        )
    )
    db.commit()
    db.refresh(commitment)
    return build_commitment_detail_response(db, commitment)

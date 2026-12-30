"""Document upload, evidence metadata, and integrity-lock operations."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.accountability import CommitmentEvidenceMatch
from app.models.amendment import CommitmentAmendment
from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment, CommitmentExtractionRun
from app.models.document import Document, DocumentExtractionRun
from app.models.evidence import Evidence, EvidenceAssessment, EvidenceExtractionRun
from app.models.finding import Finding
from app.models.project import Project
from app.models.review import Review
from app.schemas.document import DocumentMetadataUpdate, DocumentRole
from app.services.storage_service import (
    remove_stored_file,
    save_upload,
    validate_upload,
)

_ALLOWED_ROLES = {role.value for role in DocumentRole}


def _validate_role_and_period(
    *,
    document_role: str,
    reporting_period_start: date | None,
    reporting_period_end: date | None,
) -> str:
    cleaned_role = document_role.strip()
    if cleaned_role not in _ALLOWED_ROLES:
        raise HTTPException(status_code=422, detail="Invalid document role.")
    if (
        reporting_period_start is not None
        and reporting_period_end is not None
        and reporting_period_end < reporting_period_start
    ):
        raise HTTPException(
            status_code=422,
            detail="reporting_period_end must be on or after reporting_period_start.",
        )
    return cleaned_role


def upload_document(
    db: Session,
    project_id: UUID,
    file: UploadFile,
    content: bytes,
    *,
    document_role: str = DocumentRole.COMMITMENT_SOURCE.value,
    document_date: date | None = None,
    reporting_period_start: date | None = None,
    reporting_period_end: date | None = None,
    description: str | None = None,
    created_by_id: UUID | None = None,
) -> Document:
    """Validate, store, and persist an uploaded document with role/evidence metadata."""
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    validated_role = _validate_role_and_period(
        document_role=document_role,
        reporting_period_start=reporting_period_start,
        reporting_period_end=reporting_period_end,
    )
    cleaned_description = description.strip() if description else None
    extension, original_name = validate_upload(file, content)
    path, stored_name, digest = save_upload(content, extension)
    document = Document(
        project_id=project_id,
        filename=original_name,
        stored_filename=stored_name,
        mime_type=file.content_type or "",
        size_bytes=len(content),
        sha256=digest,
        storage_path=str(path),
        document_role=validated_role,
        document_date=document_date,
        reporting_period_start=reporting_period_start,
        reporting_period_end=reporting_period_end,
        description=cleaned_description or None,
        status="uploaded",
        created_by_id=created_by_id,
    )
    try:
        db.add(document)
        db.commit()
        db.refresh(document)
        return document
    except Exception:
        db.rollback()
        remove_stored_file(Path(path))
        raise


def list_documents(
    db: Session,
    project_id: UUID,
    *,
    document_role: DocumentRole | None = None,
) -> list[Document]:
    """List project documents with optional role filtering."""
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    stmt = (
        select(Document)
        .where(Document.project_id == project_id)
        .order_by(Document.created_at.desc())
    )
    if document_role is not None:
        stmt = stmt.where(Document.document_role == document_role.value)
    return list(db.execute(stmt).scalars().all())


def get_document(db: Session, document_id: UUID) -> Document:
    """Return a document or raise 404."""
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


def get_document_lock_reasons(db: Session, document_ids: list[UUID]) -> dict[UUID, str]:
    """Identify documents protected from mutation/deletion due to active runs or verification records."""
    if not document_ids:
        return {}
    reasons: dict[UUID, str] = {}

    processing_text = set(
        db.execute(
            select(DocumentExtractionRun.document_id).where(
                DocumentExtractionRun.document_id.in_(document_ids),
                DocumentExtractionRun.status == "processing",
            )
        )
        .scalars()
        .all()
    )
    processing_ai = set(
        db.execute(
            select(CommitmentExtractionRun.document_id).where(
                CommitmentExtractionRun.document_id.in_(document_ids),
                CommitmentExtractionRun.status == "processing",
            )
        )
        .scalars()
        .all()
    )
    processing_ev = set(
        db.execute(
            select(EvidenceExtractionRun.document_id).where(
                EvidenceExtractionRun.document_id.in_(document_ids),
                EvidenceExtractionRun.status == "processing",
            )
        )
        .scalars()
        .all()
    )
    for doc_id in processing_text | processing_ai | processing_ev:
        reasons[doc_id] = "Document has an extraction job currently in progress."

    # Verified/reviewed commitments or commitment reviews referencing document
    commitment_rows = db.execute(
        select(
            Commitment.id,
            Commitment.document_id,
            Commitment.review_status,
            Commitment.reviewed_at,
        ).where(Commitment.document_id.in_(document_ids))
    ).all()
    commitment_to_doc: dict[UUID, UUID] = {}
    for cid, doc_id, review_status, reviewed_at in commitment_rows:
        if doc_id is None:
            continue
        commitment_to_doc[cid] = doc_id
        if review_status != "pending_review" or reviewed_at is not None:
            reasons.setdefault(
                doc_id,
                "Document is referenced by verified or reviewed commitment records.",
            )

    if commitment_to_doc:
        reviewed_cids = set(
            db.execute(
                select(Review.reviewable_id).where(
                    Review.reviewable_type == "commitment",
                    Review.reviewable_id.in_(list(commitment_to_doc.keys())),
                )
            )
            .scalars()
            .all()
        )
        for cid in reviewed_cids:
            doc_id = commitment_to_doc.get(cid)
            if doc_id is not None:
                reasons.setdefault(
                    doc_id,
                    "Document is referenced by commitment review history.",
                )

    # Verified/reviewed evidence, edited evidence, or assessments referencing source_document_id
    evidence_rows = db.execute(
        select(
            Evidence.id,
            Evidence.source_document_id,
            Evidence.review_status,
            Evidence.reviewed_at,
            Evidence.human_edited,
        ).where(Evidence.source_document_id.in_(document_ids))
    ).all()
    evidence_to_doc: dict[UUID, UUID] = {}
    for eid, doc_id, review_status, reviewed_at, human_edited in evidence_rows:
        if doc_id is None:
            continue
        evidence_to_doc[eid] = doc_id
        if review_status != "pending_review" or reviewed_at is not None or human_edited:
            reasons.setdefault(
                doc_id,
                "Document is referenced by verified or reviewed evidence records.",
            )

    if evidence_to_doc:
        assessed_eids = set(
            db.execute(
                select(EvidenceAssessment.evidence_id).where(
                    EvidenceAssessment.evidence_id.in_(list(evidence_to_doc.keys()))
                )
            )
            .scalars()
            .all()
        )
        reviewed_eids = set(
            db.execute(
                select(Review.reviewable_id).where(
                    Review.reviewable_type == "evidence",
                    Review.reviewable_id.in_(list(evidence_to_doc.keys())),
                )
            )
            .scalars()
            .all()
        )
        for eid in assessed_eids | reviewed_eids:
            doc_id = evidence_to_doc.get(eid)
            if doc_id is not None:
                reasons.setdefault(
                    doc_id,
                    "Document is referenced by evidence verification or assessment records.",
                )

        matched_eids = set(
            db.execute(
                select(CommitmentEvidenceMatch.evidence_id).where(
                    CommitmentEvidenceMatch.evidence_id.in_(
                        list(evidence_to_doc.keys())
                    ),
                    CommitmentEvidenceMatch.is_active.is_(True),
                )
            )
            .scalars()
            .all()
        )
        for eid in matched_eids:
            doc_id = evidence_to_doc.get(eid)
            if doc_id is not None:
                reasons.setdefault(
                    doc_id,
                    "Document is referenced by commitment-evidence matching records.",
                )

        finding_eids = set(
            db.execute(
                select(Finding.evidence_id).where(
                    Finding.evidence_id.in_(list(evidence_to_doc.keys())),
                    Finding.is_active.is_(True),
                )
            )
            .scalars()
            .all()
        )
        for eid in finding_eids:
            if eid is None:
                continue
            doc_id = evidence_to_doc.get(eid)
            if doc_id is not None:
                reasons.setdefault(
                    doc_id,
                    "Document is referenced by promise drift finding records.",
                )

    amendment_doc_ids = set(
        db.execute(
            select(CommitmentAmendment.source_document_id).where(
                CommitmentAmendment.source_document_id.in_(document_ids),
            )
        )
        .scalars()
        .all()
    )
    for doc_id in amendment_doc_ids:
        if doc_id is not None:
            reasons.setdefault(
                doc_id,
                "Document is referenced by commitment amendment records.",
            )

    return reasons


def get_document_lock_reason(db: Session, document_id: UUID) -> str | None:
    """Return lock reason if document is referenced by active processing or verification records."""
    return get_document_lock_reasons(db, [document_id]).get(document_id)


def update_document_metadata(
    db: Session, document_id: UUID, data: DocumentMetadataUpdate
) -> Document:
    """Update document role and reporting-period metadata unless protected by verification records."""
    document = get_document(db, document_id)
    lock_reason = get_document_lock_reason(db, document_id)
    if lock_reason is not None:
        raise HTTPException(status_code=409, detail=lock_reason)

    values = data.model_dump(exclude_unset=True)
    if not values:
        return document

    if "document_role" in values and values["document_role"] is not None:
        values["document_role"] = values["document_role"].value

    effective_start = values.get(
        "reporting_period_start", document.reporting_period_start
    )
    effective_end = values.get("reporting_period_end", document.reporting_period_end)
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
        old_value = getattr(document, field)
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
            setattr(document, field, new_value)

    if changes:
        db.add(
            AuditEvent(
                action="document.metadata_updated",
                entity_type="document",
                entity_id=document.id,
                changes=changes,
            )
        )
        db.commit()
        db.refresh(document)

    return document


def delete_document(db: Session, document_id: UUID) -> None:
    """Delete an unlocked document and clean up its stored file safely after commit."""
    document = get_document(db, document_id)
    lock_reason = get_document_lock_reason(db, document_id)
    if lock_reason is not None:
        raise HTTPException(status_code=409, detail=lock_reason)

    storage_path = Path(document.storage_path)
    doc_snapshot = {
        "filename": document.filename,
        "document_role": document.document_role,
        "sha256": document.sha256,
    }
    db.add(
        AuditEvent(
            action="document.deleted",
            entity_type="document",
            entity_id=document.id,
            changes=doc_snapshot,
        )
    )
    db.delete(document)
    db.commit()
    remove_stored_file(storage_path)

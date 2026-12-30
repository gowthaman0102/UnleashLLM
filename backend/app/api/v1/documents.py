"""Document upload and metadata API routes."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.document import (
    DocumentMetadataUpdate,
    DocumentPageResponse,
    DocumentResponse,
    DocumentRole,
    ExtractionRunResponse,
)
from app.services.document_service import (
    delete_document,
    get_document,
    get_document_lock_reason,
    get_document_lock_reasons,
    list_documents,
    update_document_metadata,
    upload_document,
)
from app.services.extraction_service import extract_document
from app.models.document import DocumentExtractionRun, DocumentPage

router = APIRouter(tags=["documents"])


@router.post(
    "/projects/{project_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload(
    project_id: UUID,
    file: UploadFile = File(...),
    document_role: str = Form(default=DocumentRole.COMMITMENT_SOURCE.value),
    document_date: date | None = Form(default=None),
    reporting_period_start: date | None = Form(default=None),
    reporting_period_end: date | None = Form(default=None),
    description: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Upload and persist document metadata."""
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    return DocumentResponse.from_document(
        upload_document(
            db,
            project_id,
            file,
            content,
            document_role=document_role,
            document_date=document_date,
            reporting_period_start=reporting_period_start,
            reporting_period_end=reporting_period_end,
            description=description,
        )
    )


@router.get(
    "/projects/{project_id}/documents",
    response_model=list[DocumentResponse],
)
def list_project_documents(
    project_id: UUID,
    document_role: DocumentRole | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    """List project documents with optional role filter and lock metadata."""
    docs = list_documents(db, project_id, document_role=document_role)
    locks = get_document_lock_reasons(db, [doc.id for doc in docs])
    return [
        DocumentResponse.from_document(
            document,
            is_locked=document.id in locks,
            lock_reason=locks.get(document.id),
        )
        for document in docs
    ]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def retrieve_document(
    document_id: UUID,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Retrieve document metadata."""
    doc = get_document(db, document_id)
    lock_reason = get_document_lock_reason(db, document_id)
    return DocumentResponse.from_document(
        doc, is_locked=lock_reason is not None, lock_reason=lock_reason
    )


@router.patch("/documents/{document_id}/metadata", response_model=DocumentResponse)
def patch_document_metadata(
    document_id: UUID,
    data: DocumentMetadataUpdate,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Update document role or reporting-period metadata unless locked by verification records."""
    doc = update_document_metadata(db, document_id, data)
    return DocumentResponse.from_document(doc)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_document(
    document_id: UUID,
    db: Session = Depends(get_db),
) -> Response:
    """Delete an unlocked document."""
    delete_document(db, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/documents/{document_id}/extract", response_model=ExtractionRunResponse)
def extract(
    document_id: UUID,
    reextract: bool = Query(False),
    db: Session = Depends(get_db),
) -> ExtractionRunResponse:
    run = extract_document(
        db, document_id, "explicit_reextract" if reextract else "manual"
    )
    return ExtractionRunResponse.from_run(run)


@router.get("/documents/{document_id}/pages", response_model=list[DocumentPageResponse])
def document_pages(
    document_id: UUID, db: Session = Depends(get_db)
) -> list[DocumentPageResponse]:
    get_document(db, document_id)
    rows = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == document_id)
        .order_by(DocumentPage.created_at.asc())
        .all()
    )
    return [DocumentPageResponse.model_validate(row) for row in rows]


@router.get(
    "/documents/{document_id}/extraction-runs",
    response_model=list[ExtractionRunResponse],
)
def extraction_runs(
    document_id: UUID, db: Session = Depends(get_db)
) -> list[ExtractionRunResponse]:
    get_document(db, document_id)
    rows = (
        db.query(DocumentExtractionRun)
        .filter(DocumentExtractionRun.document_id == document_id)
        .order_by(DocumentExtractionRun.created_at.desc())
        .all()
    )
    return [ExtractionRunResponse.from_run(row) for row in rows]


@router.get(
    "/documents/{document_id}/extraction-runs/{run_id}/pages",
    response_model=list[DocumentPageResponse],
)
def extraction_run_pages(
    document_id: UUID, run_id: UUID, db: Session = Depends(get_db)
) -> list[DocumentPageResponse]:
    get_document(db, document_id)
    run = db.get(DocumentExtractionRun, run_id)
    if run is None or run.document_id != document_id:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Extraction run not found.")
    rows = (
        db.query(DocumentPage)
        .filter(DocumentPage.extraction_run_id == run_id)
        .order_by(
            DocumentPage.page_number.asc(), DocumentPage.source_section_index.asc()
        )
        .all()
    )
    return [DocumentPageResponse.model_validate(row) for row in rows]

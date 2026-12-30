"""Document upload and metadata API routes."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    authorize_document_action,
    authorize_project_action,
    get_current_auth,
)
from app.core.config import settings
from app.db.session import get_db
from app.models.document import DocumentExtractionRun, DocumentPage
from app.schemas.document import (
    DocumentMetadataUpdate,
    DocumentPageResponse,
    DocumentResponse,
    DocumentRole,
    ExtractionRunResponse,
)
from app.services.document_service import (
    delete_document,
    get_document_lock_reason,
    get_document_lock_reasons,
    list_documents,
    update_document_metadata,
    upload_document,
)
from app.services.extraction_service import extract_document
from app.services.storage_service import resolve_stored_upload_path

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
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Upload and persist document metadata for an authorized project."""
    authorize_project_action(db, auth, project_id, "documents:write")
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
            created_by_id=auth.user.id,
        )
    )


@router.get(
    "/projects/{project_id}/documents",
    response_model=list[DocumentResponse],
)
def list_project_documents(
    project_id: UUID,
    document_role: DocumentRole | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    """List authorized project documents with optional role filter and lock metadata."""
    authorize_project_action(db, auth, project_id, "documents:read")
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
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Retrieve authorized document metadata."""
    doc, _ = authorize_document_action(db, auth, document_id, "documents:read")
    lock_reason = get_document_lock_reason(db, document_id)
    return DocumentResponse.from_document(
        doc, is_locked=lock_reason is not None, lock_reason=lock_reason
    )


@router.get("/documents/{document_id}/download")
def download_document(
    document_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download the stored document file after verifying project-level permission."""
    doc, _ = authorize_document_action(db, auth, document_id, "documents:download")
    path, media_type = resolve_stored_upload_path(doc.stored_filename, doc.mime_type)
    safe_name = doc.filename.replace('"', "").replace("\r", "").replace("\n", "")
    return FileResponse(
        path=path,
        media_type=media_type,
        filename=safe_name or doc.stored_filename,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name or doc.stored_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.patch("/documents/{document_id}/metadata", response_model=DocumentResponse)
def patch_document_metadata(
    document_id: UUID,
    data: DocumentMetadataUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Update document role or reporting-period metadata unless locked by verification records."""
    authorize_document_action(db, auth, document_id, "documents:write")
    doc = update_document_metadata(db, document_id, data)
    return DocumentResponse.from_document(doc)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_document(
    document_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Delete an unlocked document."""
    authorize_document_action(db, auth, document_id, "documents:delete")
    delete_document(db, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/documents/{document_id}/extract", response_model=ExtractionRunResponse)
def extract(
    document_id: UUID,
    reextract: bool = Query(False),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ExtractionRunResponse:
    authorize_document_action(db, auth, document_id, "documents:extract")
    run = extract_document(
        db, document_id, "explicit_reextract" if reextract else "manual"
    )
    return ExtractionRunResponse.from_run(run)


@router.get("/documents/{document_id}/pages", response_model=list[DocumentPageResponse])
def document_pages(
    document_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[DocumentPageResponse]:
    authorize_document_action(db, auth, document_id, "documents:read")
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
    document_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ExtractionRunResponse]:
    authorize_document_action(db, auth, document_id, "documents:read")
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
    document_id: UUID,
    run_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[DocumentPageResponse]:
    authorize_document_action(db, auth, document_id, "documents:read")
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

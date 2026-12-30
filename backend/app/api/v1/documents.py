"""Document upload and metadata API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.document import (
    DocumentPageResponse,
    DocumentResponse,
    ExtractionRunResponse,
)
from app.services.document_service import get_document, list_documents, upload_document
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
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Upload and persist document metadata."""
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    return DocumentResponse.model_validate(
        upload_document(db, project_id, file, content)
    )


@router.get(
    "/projects/{project_id}/documents",
    response_model=list[DocumentResponse],
)
def list_project_documents(
    project_id: UUID,
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    """List project documents."""
    return [
        DocumentResponse.model_validate(document)
        for document in list_documents(db, project_id)
    ]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def retrieve_document(
    document_id: UUID,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Retrieve document metadata."""
    return DocumentResponse.model_validate(get_document(db, document_id))


@router.post("/documents/{document_id}/extract", response_model=ExtractionRunResponse)
def extract(
    document_id: UUID,
    reextract: bool = Query(False),
    db: Session = Depends(get_db),
) -> ExtractionRunResponse:
    run = extract_document(
        db, document_id, "explicit_reextract" if reextract else "manual"
    )
    return ExtractionRunResponse.model_validate(run)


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
    return [ExtractionRunResponse.model_validate(row) for row in rows]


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

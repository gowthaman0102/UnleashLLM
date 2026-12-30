"""Document upload and metadata API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.document import DocumentResponse
from app.services.document_service import get_document, list_documents, upload_document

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

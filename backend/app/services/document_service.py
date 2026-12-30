"""Document upload metadata operations."""

from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.project import Project
from app.services.storage_service import (
    remove_stored_file,
    save_upload,
    validate_upload,
)


def upload_document(
    db: Session,
    project_id: UUID,
    file: UploadFile,
    content: bytes,
) -> Document:
    """Validate, store, and persist an uploaded document."""
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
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
        status="uploaded",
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


def list_documents(db: Session, project_id: UUID) -> list[Document]:
    """List project documents."""
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return list(
        db.query(Document)
        .filter(Document.project_id == project_id)
        .order_by(Document.created_at.desc())
        .all()
    )


def get_document(db: Session, document_id: UUID) -> Document:
    """Return a document or raise 404."""
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document

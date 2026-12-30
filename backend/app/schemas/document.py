"""Document API schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    """Public document metadata response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    status: str
    extraction_error: str | None
    extraction_error_code: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_document(cls, document: object) -> "DocumentResponse":
        internal_error = getattr(document, "extraction_error", None)
        public_error = getattr(document, "public_extraction_error", None)
        error_code = getattr(document, "extraction_error_code", None)
        return cls(
            id=document.id,
            project_id=document.project_id,
            filename=document.filename,
            mime_type=document.mime_type,
            size_bytes=document.size_bytes,
            sha256=document.sha256,
            status=document.status,
            extraction_error=public_error
            if public_error
            else ("Extraction failed." if internal_error else None),
            extraction_error_code=error_code
            if error_code
            else ("EXTRACTION_FAILED" if internal_error else None),
            created_at=document.created_at,
            updated_at=document.updated_at,
        )


class DocumentPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    document_id: UUID
    extraction_run_id: UUID | None
    page_number: int
    extracted_text: str
    extraction_method: str
    extraction_warning: str | None
    source_section: str | None
    source_section_index: int | None
    extraction_timestamp: datetime | None
    extraction_method_version: str | None
    created_at: datetime


class ExtractionRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    document_id: UUID
    status: str
    extraction_method: str
    method_version: str
    started_at: datetime
    completed_at: datetime | None
    error: str | None
    error_code: str | None
    trigger_type: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_run(cls, run: object) -> "ExtractionRunResponse":
        internal_error = getattr(run, "error", None)
        public_error = getattr(run, "public_error", None)
        error_code = getattr(run, "error_code", None)
        return cls(
            id=run.id,
            document_id=run.document_id,
            status=run.status,
            extraction_method=run.extraction_method,
            method_version=run.method_version,
            started_at=run.started_at,
            completed_at=run.completed_at,
            error=public_error
            if public_error
            else ("Extraction failed." if internal_error else None),
            error_code=error_code
            if error_code
            else ("EXTRACTION_FAILED" if internal_error else None),
            trigger_type=run.trigger_type,
            created_at=run.created_at,
            updated_at=run.updated_at,
        )

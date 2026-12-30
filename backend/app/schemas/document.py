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
    created_at: datetime
    updated_at: datetime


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
    trigger_type: str
    created_at: datetime
    updated_at: datetime

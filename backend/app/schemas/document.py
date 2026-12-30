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

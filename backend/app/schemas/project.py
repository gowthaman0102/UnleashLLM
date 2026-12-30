"""Project API schemas."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProjectStatus(str, Enum):
    """Supported project lifecycle statuses."""

    ACTIVE = "active"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ProjectBase(BaseModel):
    """Shared project fields."""

    name: str = Field(min_length=1, max_length=255)
    project_type: str = Field(min_length=1, max_length=100)
    proponent: str = Field(min_length=1, max_length=255)
    location: str = Field(min_length=1, max_length=255)
    state: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    description: str | None = None
    status: ProjectStatus = ProjectStatus.ACTIVE

    @field_validator("name", "project_type", "proponent", "location")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Reject blank required text and trim surrounding whitespace."""
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, value: Decimal | None) -> Decimal | None:
        """Validate latitude range."""
        if value is not None and not Decimal("-90") <= value <= Decimal("90"):
            raise ValueError("latitude must be between -90 and 90")
        return value

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, value: Decimal | None) -> Decimal | None:
        """Validate longitude range."""
        if value is not None and not Decimal("-180") <= value <= Decimal("180"):
            raise ValueError("longitude must be between -180 and 180")
        return value


class ProjectCreate(ProjectBase):
    """Project creation request."""


class ProjectUpdate(BaseModel):
    """Partial project update request."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    project_type: str | None = Field(default=None, min_length=1, max_length=100)
    proponent: str | None = Field(default=None, min_length=1, max_length=255)
    location: str | None = Field(default=None, min_length=1, max_length=255)
    state: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    description: str | None = None
    status: ProjectStatus | None = None

    @field_validator("name", "project_type", "proponent", "location")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        """Trim optional required text and reject blank values."""
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, value: Decimal | None) -> Decimal | None:
        """Validate latitude range."""
        if value is not None and not Decimal("-90") <= value <= Decimal("90"):
            raise ValueError("latitude must be between -90 and 90")
        return value

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, value: Decimal | None) -> Decimal | None:
        """Validate longitude range."""
        if value is not None and not Decimal("-180") <= value <= Decimal("180"):
            raise ValueError("longitude must be between -180 and 180")
        return value


class ProjectResponse(ProjectBase):
    """Project response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_by_id: UUID | None
    created_at: datetime
    updated_at: datetime

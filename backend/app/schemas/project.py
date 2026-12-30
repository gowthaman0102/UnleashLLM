"""Project API schemas."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
import math
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _ensure_valid_coordinate(
    value: Decimal | None, *, minimum: Decimal, maximum: Decimal, name: str
) -> Decimal | None:
    if value is None:
        return None
    if not math.isfinite(float(value)):
        raise ValueError(f"{name} must be finite")
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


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
        """Validate latitude range and finiteness."""
        return _ensure_valid_coordinate(
            value, minimum=Decimal("-90"), maximum=Decimal("90"), name="latitude"
        )

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, value: Decimal | None) -> Decimal | None:
        """Validate longitude range and finiteness."""
        return _ensure_valid_coordinate(
            value, minimum=Decimal("-180"), maximum=Decimal("180"), name="longitude"
        )

    @model_validator(mode="after")
    def validate_coordinate_pair(self) -> "ProjectBase":
        """Require latitude and longitude to be both provided or both omitted."""
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError(
                "latitude and longitude must both be provided together or omitted together"
            )
        return self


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
        """Validate latitude range and finiteness."""
        return _ensure_valid_coordinate(
            value, minimum=Decimal("-90"), maximum=Decimal("90"), name="latitude"
        )

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, value: Decimal | None) -> Decimal | None:
        """Validate longitude range and finiteness."""
        return _ensure_valid_coordinate(
            value, minimum=Decimal("-180"), maximum=Decimal("180"), name="longitude"
        )


class ProjectResponse(ProjectBase):
    """Project response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_by_id: UUID | None
    created_at: datetime
    updated_at: datetime

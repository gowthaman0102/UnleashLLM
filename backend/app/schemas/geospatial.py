"""Pydantic schemas for Phase 6 geospatial sites, validation, and GeoJSON intelligence."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import math
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

GeospatialSiteType = Literal[
    "project_boundary",
    "monitoring_station",
    "plantation_plot",
    "discharge_point",
    "waste_facility",
    "community_receptor",
    "reference_site",
]
CoordinateSource = Literal[
    "manual_entry",
    "document_extracted",
    "project_centroid",
    "field_gps",
]
PrecisionLabel = Literal["exact_gps", "approximate", "district_centroid"]
SiteVerificationStatus = Literal["pending_verification", "verified", "disputed"]


def _validate_finite_range(
    value: Decimal | None,
    *,
    minimum: Decimal,
    maximum: Decimal,
    field_name: str,
) -> Decimal | None:
    if value is None:
        return None
    if not math.isfinite(float(value)):
        raise ValueError(f"{field_name} must be a finite number")
    if not minimum <= value <= maximum:
        raise ValueError(f"{field_name} must be between {minimum} and {maximum}")
    return value


class GeospatialSiteCreate(BaseModel):
    """Create a project or evidence-linked geospatial site."""

    name: str = Field(min_length=1, max_length=255)
    site_type: GeospatialSiteType = "monitoring_station"
    latitude: Decimal
    longitude: Decimal
    buffer_radius_km: Decimal | None = None
    coordinate_source: CoordinateSource = "manual_entry"
    precision_label: PrecisionLabel = "approximate"
    commitment_id: UUID | None = None
    evidence_id: UUID | None = None
    source_document_id: UUID | None = None
    source_page: int | None = Field(default=None, ge=1)
    source_reference: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("site name must not be blank")
        return trimmed

    @field_validator("latitude")
    @classmethod
    def validate_lat(cls, value: Decimal) -> Decimal:
        validated = _validate_finite_range(
            value, minimum=Decimal("-90"), maximum=Decimal("90"), field_name="latitude"
        )
        assert validated is not None
        return validated

    @field_validator("longitude")
    @classmethod
    def validate_lon(cls, value: Decimal) -> Decimal:
        validated = _validate_finite_range(
            value,
            minimum=Decimal("-180"),
            maximum=Decimal("180"),
            field_name="longitude",
        )
        assert validated is not None
        return validated

    @field_validator("buffer_radius_km")
    @classmethod
    def validate_buffer(cls, value: Decimal | None) -> Decimal | None:
        return _validate_finite_range(
            value,
            minimum=Decimal("0"),
            maximum=Decimal("500"),
            field_name="buffer_radius_km",
        )


class GeospatialSiteUpdate(BaseModel):
    """Partial update for a geospatial site."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    site_type: GeospatialSiteType | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    buffer_radius_km: Decimal | None = None
    coordinate_source: CoordinateSource | None = None
    precision_label: PrecisionLabel | None = None
    commitment_id: UUID | None = None
    evidence_id: UUID | None = None
    source_document_id: UUID | None = None
    source_page: int | None = Field(default=None, ge=1)
    source_reference: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("name")
    @classmethod
    def strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("site name must not be blank")
        return trimmed

    @field_validator("latitude")
    @classmethod
    def validate_lat(cls, value: Decimal | None) -> Decimal | None:
        return _validate_finite_range(
            value, minimum=Decimal("-90"), maximum=Decimal("90"), field_name="latitude"
        )

    @field_validator("longitude")
    @classmethod
    def validate_lon(cls, value: Decimal | None) -> Decimal | None:
        return _validate_finite_range(
            value,
            minimum=Decimal("-180"),
            maximum=Decimal("180"),
            field_name="longitude",
        )

    @field_validator("buffer_radius_km")
    @classmethod
    def validate_buffer(cls, value: Decimal | None) -> Decimal | None:
        return _validate_finite_range(
            value,
            minimum=Decimal("0"),
            maximum=Decimal("500"),
            field_name="buffer_radius_km",
        )


class GeospatialSiteReviewRequest(BaseModel):
    """Human verification or dispute decision on a geospatial location."""

    decision: SiteVerificationStatus
    reviewer_notes: str | None = Field(default=None, max_length=2000)


class EvidenceCoordinatesUpdate(BaseModel):
    """Attach or clear validated coordinates on an existing evidence record."""

    latitude: Decimal | None = None
    longitude: Decimal | None = None
    spatial_precision: PrecisionLabel | None = None

    @field_validator("latitude")
    @classmethod
    def validate_lat(cls, value: Decimal | None) -> Decimal | None:
        return _validate_finite_range(
            value, minimum=Decimal("-90"), maximum=Decimal("90"), field_name="latitude"
        )

    @field_validator("longitude")
    @classmethod
    def validate_lon(cls, value: Decimal | None) -> Decimal | None:
        return _validate_finite_range(
            value,
            minimum=Decimal("-180"),
            maximum=Decimal("180"),
            field_name="longitude",
        )

    @model_validator(mode="after")
    def validate_pair(self) -> "EvidenceCoordinatesUpdate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError(
                "latitude and longitude must both be provided together or both omitted"
            )
        return self


class GeospatialSiteResponse(BaseModel):
    """Persisted geospatial site enriched with deterministic distance alignment."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    commitment_id: UUID | None = None
    evidence_id: UUID | None = None
    source_document_id: UUID | None = None
    source_document_filename: str | None = None
    name: str
    site_type: str
    latitude: Decimal
    longitude: Decimal
    buffer_radius_km: Decimal | None = None
    coordinate_source: str
    precision_label: str
    source_page: int | None = None
    source_reference: str | None = None
    verification_status: str
    reviewed_at: datetime | None = None
    reviewer_notes: str | None = None
    notes: str | None = None
    distance_from_project_km: float | None = None
    spatial_alignment_status: str
    created_at: datetime
    updated_at: datetime


class SatelliteIntegrationStatus(BaseModel):
    """Explicit unavailability status for remote-sensing and satellite pipelines."""

    available: bool = False
    status: Literal["unavailable"] = "unavailable"
    provider: str | None = None
    message: str


class RegionalSpatialSummary(BaseModel):
    """State-level aggregation of mapped coverage and accountability metrics."""

    state: str
    projects_count: int
    mapped_projects_count: int
    unmapped_projects_count: int
    geospatial_sites_count: int
    approved_commitments: int
    evidence_verified: int
    potential_discrepancies: int
    confirmed_discrepancies: int


class SpatialReviewAlert(BaseModel):
    """Informational spatial review alert (never an automatic compliance verdict)."""

    alert_type: Literal[
        "outside_buffer",
        "evidence_outside_buffer",
        "unverified_site",
        "missing_project_coordinates",
    ]
    severity: Literal["info", "advisory"]
    project_id: UUID
    project_name: str
    entity_type: str
    entity_id: UUID
    entity_name: str
    distance_km: float | None = None
    threshold_km: float | None = None
    message: str


class UnmappedProjectSummary(BaseModel):
    """Project lacking anchor coordinates in PostgreSQL."""

    id: UUID
    name: str
    location: str
    state: str | None = None
    district: str | None = None
    status: str


class GeoJSONPointGeometry(BaseModel):
    """RFC 7946 GeoJSON Point geometry."""

    type: Literal["Point"] = "Point"
    coordinates: list[float]


class GeoJSONFeature(BaseModel):
    """RFC 7946 GeoJSON Feature representing a project, monitoring site, or evidence point."""

    type: Literal["Feature"] = "Feature"
    id: str
    geometry: GeoJSONPointGeometry
    properties: dict[str, object]


class GeoJSONFeatureCollection(BaseModel):
    """RFC 7946 GeoJSON FeatureCollection."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    bbox: list[float] | None = None
    features: list[GeoJSONFeature] = Field(default_factory=list)


class GeospatialMapSummary(BaseModel):
    """Aggregate spatial coverage metrics."""

    total_projects: int
    filtered_projects: int
    mapped_projects: int
    unmapped_projects: int
    geospatial_sites_total: int
    verified_sites: int
    disputed_sites: int
    geo_tagged_evidence_total: int
    outside_buffer_alerts: int
    states_represented: int


class GeospatialMapResponse(BaseModel):
    """Complete geospatial intelligence payload returned by GET /geospatial/map."""

    generated_at: datetime
    summary: GeospatialMapSummary
    geojson: GeoJSONFeatureCollection
    regional_breakdown: list[RegionalSpatialSummary]
    unmapped_projects_list: list[UnmappedProjectSummary]
    spatial_alerts: list[SpatialReviewAlert]
    satellite_integration: SatelliteIntegrationStatus
    disclaimer: str

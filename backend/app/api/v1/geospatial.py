"""Phase 6 geospatial intelligence and spatial verification API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    authorize_evidence_action,
    authorize_geospatial_site_action,
    authorize_project_action,
    get_accessible_project_ids,
    get_current_auth,
    require_permission,
)
from app.db.session import get_db
from app.schemas.evidence import EvidenceResponse
from app.schemas.geospatial import (
    EvidenceCoordinatesUpdate,
    GeospatialMapResponse,
    GeospatialSiteCreate,
    GeospatialSiteResponse,
    GeospatialSiteReviewRequest,
    GeospatialSiteUpdate,
)
from app.services.geospatial_service import (
    create_geospatial_site,
    delete_geospatial_site,
    get_geospatial_map,
    list_project_sites,
    review_geospatial_site,
    update_evidence_coordinates,
    update_geospatial_site,
)

router = APIRouter(tags=["geospatial"])


@router.get("/geospatial/map", response_model=GeospatialMapResponse)
def retrieve_geospatial_map(
    project_id: UUID | None = Query(default=None),
    state: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    indicator_status: str | None = Query(default=None),
    site_type: str | None = Query(default=None),
    bbox: str | None = Query(default=None),
    near_lat: float | None = Query(default=None),
    near_lon: float | None = Query(default=None),
    radius_km: float | None = Query(default=None),
    auth: AuthContext = Depends(require_permission("geospatial:read")),
    db: Session = Depends(get_db),
) -> GeospatialMapResponse:
    """Return RFC 7946 GeoJSON map features, spatial alerts, and satellite status for accessible projects."""
    if project_id is not None:
        authorize_project_action(db, auth, project_id, "geospatial:read")
    allowed_ids = get_accessible_project_ids(db, auth)
    return get_geospatial_map(
        db,
        project_id=project_id,
        state=state,
        status_filter=status_filter,
        indicator_status=indicator_status,
        site_type=site_type,
        raw_bbox=bbox,
        near_lat=near_lat,
        near_lon=near_lon,
        radius_km=radius_km,
        allowed_project_ids=allowed_ids,
    )


@router.get(
    "/projects/{project_id}/sites",
    response_model=list[GeospatialSiteResponse],
)
def list_sites_for_project(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[GeospatialSiteResponse]:
    """List persisted geospatial sites and anchor distance metrics for an authorized project."""
    authorize_project_action(db, auth, project_id, "geospatial:read")
    return list_project_sites(db, project_id)


@router.post(
    "/projects/{project_id}/sites",
    response_model=GeospatialSiteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_site_for_project(
    project_id: UUID,
    data: GeospatialSiteCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> GeospatialSiteResponse:
    """Create a validated geospatial site for an authorized project."""
    authorize_project_action(db, auth, project_id, "geospatial:write")
    return create_geospatial_site(db, project_id, data)


@router.patch(
    "/geospatial/sites/{site_id}",
    response_model=GeospatialSiteResponse,
)
def update_site(
    site_id: UUID,
    data: GeospatialSiteUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> GeospatialSiteResponse:
    """Partially update an authorized geospatial site."""
    authorize_geospatial_site_action(db, auth, site_id, "geospatial:write")
    return update_geospatial_site(db, site_id, data)


@router.post(
    "/geospatial/sites/{site_id}/review",
    response_model=GeospatialSiteResponse,
)
def review_site(
    site_id: UUID,
    request: GeospatialSiteReviewRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> GeospatialSiteResponse:
    """Record human verification or dispute decision on a geospatial site."""
    authorize_geospatial_site_action(db, auth, site_id, "geospatial:review")
    return review_geospatial_site(db, site_id, request)


@router.delete(
    "/geospatial/sites/{site_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_site(
    site_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Delete an authorized geospatial site."""
    authorize_geospatial_site_action(db, auth, site_id, "geospatial:write")
    delete_geospatial_site(db, site_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch(
    "/evidence/{evidence_id}/coordinates",
    response_model=EvidenceResponse,
)
def patch_evidence_coordinates(
    evidence_id: UUID,
    data: EvidenceCoordinatesUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> EvidenceResponse:
    """Attach or clear validated WGS84 coordinates on an authorized evidence record."""
    authorize_evidence_action(db, auth, evidence_id, "evidence:write")
    return update_evidence_coordinates(db, evidence_id, data)

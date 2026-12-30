"""Deterministic geospatial intelligence, spatial provenance, and GeoJSON map service."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
import math
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment
from app.models.document import Document
from app.models.evidence import Evidence
from app.models.geospatial import GeospatialSite
from app.models.project import Project
from app.schemas.evidence import EvidenceResponse
from app.schemas.geospatial import (
    EvidenceCoordinatesUpdate,
    GeoJSONFeature,
    GeoJSONFeatureCollection,
    GeoJSONPointGeometry,
    GeospatialMapResponse,
    GeospatialMapSummary,
    GeospatialSiteCreate,
    GeospatialSiteResponse,
    GeospatialSiteReviewRequest,
    GeospatialSiteUpdate,
    RegionalSpatialSummary,
    SatelliteIntegrationStatus,
    SpatialReviewAlert,
    UnmappedProjectSummary,
)
from app.services.analytics_service import compute_portfolio_snapshots

EARTH_RADIUS_KM = 6371.0088
DEFAULT_ADVISORY_BUFFER_KM = 25.0

GEOSPATIAL_DISCLAIMER = (
    "Spatial positions and distances are calculated deterministically from PostgreSQL "
    "project, site, and evidence coordinates. Proximity alerts are advisory indicators "
    "requiring human review and never represent automated environmental verdicts."
)

SATELLITE_STATUS = SatelliteIntegrationStatus(
    available=False,
    status="unavailable",
    provider=None,
    message=(
        "Satellite imagery and remote-sensing verification (Sentinel-2 / NDVI / land-cover "
        "change detection) are unavailable in this release because no remote-sensing pipeline "
        "is connected. Map views render project and evidence coordinates from PostgreSQL only."
    ),
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute exact WGS84 mean-radius great-circle distance in kilometers."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * (
        math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(EARTH_RADIUS_KM * c, 3)


def compute_spatial_alignment(
    project: Project,
    lat: float,
    lon: float,
    buffer_radius_km: float | None = None,
) -> tuple[float | None, str]:
    """Compute distance from project anchor and deterministic buffer alignment label."""
    if project.latitude is None or project.longitude is None:
        return None, "no_project_anchor"
    distance = haversine_km(float(project.latitude), float(project.longitude), lat, lon)
    threshold = (
        float(buffer_radius_km)
        if buffer_radius_km is not None
        else DEFAULT_ADVISORY_BUFFER_KM
    )
    if distance <= threshold:
        return distance, "within_buffer"
    return distance, "outside_advisory_buffer"


def parse_bbox(raw_bbox: str) -> tuple[float, float, float, float]:
    """Validate and parse min_lon,min_lat,max_lon,max_lat WGS84 bounding box."""
    parts = [part.strip() for part in raw_bbox.split(",")]
    if len(parts) != 4:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="bbox must have 4 comma-separated numbers: min_lon,min_lat,max_lon,max_lat.",
        )
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="bbox coordinates must be numeric.",
        ) from exc

    for val in (min_lon, min_lat, max_lon, max_lat):
        if not math.isfinite(val):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="bbox coordinates must be finite numbers.",
            )
    if not (-180.0 <= min_lon <= 180.0 and -180.0 <= max_lon <= 180.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="bbox longitudes must be between -180 and 180.",
        )
    if not (-90.0 <= min_lat <= 90.0 and -90.0 <= max_lat <= 90.0):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="bbox latitudes must be between -90 and 90.",
        )
    if min_lon > max_lon or min_lat > max_lat:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="bbox minimum coordinates must not exceed maximum coordinates.",
        )
    return min_lon, min_lat, max_lon, max_lat


def _point_matches_spatial_filters(
    lat: float,
    lon: float,
    bbox: tuple[float, float, float, float] | None,
    near_lat: float | None,
    near_lon: float | None,
    radius_km: float | None,
) -> bool:
    if bbox is not None:
        min_lon, min_lat, max_lon, max_lat = bbox
        if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
            return False
    if near_lat is not None and near_lon is not None and radius_km is not None:
        if haversine_km(near_lat, near_lon, lat, lon) > radius_km:
            return False
    return True


def _serialize_site(site: GeospatialSite, project: Project) -> GeospatialSiteResponse:
    dist_km, alignment = compute_spatial_alignment(
        project,
        float(site.latitude),
        float(site.longitude),
        float(site.buffer_radius_km) if site.buffer_radius_km is not None else None,
    )
    doc = getattr(site, "source_document", None)
    doc_name = getattr(doc, "filename", None) if doc is not None else None
    return GeospatialSiteResponse(
        id=site.id,
        project_id=site.project_id,
        commitment_id=site.commitment_id,
        evidence_id=site.evidence_id,
        source_document_id=site.source_document_id,
        source_document_filename=doc_name,
        name=site.name,
        site_type=site.site_type,
        latitude=site.latitude,
        longitude=site.longitude,
        buffer_radius_km=site.buffer_radius_km,
        coordinate_source=site.coordinate_source,
        precision_label=site.precision_label,
        source_page=site.source_page,
        source_reference=site.source_reference,
        verification_status=site.verification_status,
        reviewed_at=site.reviewed_at,
        reviewer_notes=site.reviewer_notes,
        notes=site.notes,
        distance_from_project_km=dist_km,
        spatial_alignment_status=alignment,
        created_at=site.created_at,
        updated_at=site.updated_at,
    )


def _validate_site_foreign_keys(
    db: Session,
    *,
    project_id: UUID,
    commitment_id: UUID | None,
    evidence_id: UUID | None,
    source_document_id: UUID | None,
) -> None:
    if commitment_id is not None:
        commitment = db.get(Commitment, commitment_id)
        if commitment is None or commitment.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Referenced commitment does not exist in this project.",
            )
    if evidence_id is not None:
        evidence = db.get(Evidence, evidence_id)
        if evidence is None or evidence.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Referenced evidence item does not exist in this project.",
            )
    if source_document_id is not None:
        document = db.get(Document, source_document_id)
        if document is None or document.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Referenced document does not exist in this project.",
            )


def list_project_sites(db: Session, project_id: UUID) -> list[GeospatialSiteResponse]:
    """List persisted geospatial sites for a project with computed alignment distances."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )
    sites = list(
        db.scalars(
            select(GeospatialSite)
            .options(selectinload(GeospatialSite.source_document))
            .where(GeospatialSite.project_id == project_id)
            .order_by(GeospatialSite.created_at.desc())
        ).all()
    )
    return [_serialize_site(site, project) for site in sites]


def create_geospatial_site(
    db: Session, project_id: UUID, data: GeospatialSiteCreate
) -> GeospatialSiteResponse:
    """Create a geospatial monitoring site linked to a project and optional provenance records."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )
    _validate_site_foreign_keys(
        db,
        project_id=project_id,
        commitment_id=data.commitment_id,
        evidence_id=data.evidence_id,
        source_document_id=data.source_document_id,
    )

    site = GeospatialSite(
        project_id=project_id,
        commitment_id=data.commitment_id,
        evidence_id=data.evidence_id,
        source_document_id=data.source_document_id,
        name=data.name,
        site_type=data.site_type,
        latitude=data.latitude,
        longitude=data.longitude,
        buffer_radius_km=data.buffer_radius_km,
        coordinate_source=data.coordinate_source,
        precision_label=data.precision_label,
        source_page=data.source_page,
        source_reference=data.source_reference,
        verification_status="pending_verification",
        notes=data.notes,
        metadata_json={},
    )
    db.add(site)
    db.flush()
    db.add(
        AuditEvent(
            action="geospatial_site_created",
            entity_type="geospatial_site",
            entity_id=site.id,
            changes={
                "project_id": str(project_id),
                "name": site.name,
                "site_type": site.site_type,
                "latitude": str(site.latitude),
                "longitude": str(site.longitude),
            },
        )
    )
    db.commit()
    site = db.scalar(
        select(GeospatialSite)
        .options(selectinload(GeospatialSite.source_document))
        .where(GeospatialSite.id == site.id)
    )
    assert site is not None
    return _serialize_site(site, project)


def update_geospatial_site(
    db: Session, site_id: UUID, data: GeospatialSiteUpdate
) -> GeospatialSiteResponse:
    """Apply a partial update to an existing geospatial site."""
    site = db.scalar(
        select(GeospatialSite)
        .options(selectinload(GeospatialSite.source_document))
        .where(GeospatialSite.id == site_id)
    )
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Geospatial site not found."
        )
    values = data.model_dump(exclude_unset=True)
    _validate_site_foreign_keys(
        db,
        project_id=site.project_id,
        commitment_id=values.get("commitment_id"),
        evidence_id=values.get("evidence_id"),
        source_document_id=values.get("source_document_id"),
    )
    for field, val in values.items():
        setattr(site, field, val)

    db.add(
        AuditEvent(
            action="geospatial_site_updated",
            entity_type="geospatial_site",
            entity_id=site.id,
            changes={k: str(v) if v is not None else None for k, v in values.items()},
        )
    )
    db.commit()
    site = db.scalar(
        select(GeospatialSite)
        .options(selectinload(GeospatialSite.source_document))
        .where(GeospatialSite.id == site.id)
    )
    assert site is not None
    project = db.get(Project, site.project_id)
    assert project is not None
    return _serialize_site(site, project)


def review_geospatial_site(
    db: Session, site_id: UUID, request: GeospatialSiteReviewRequest
) -> GeospatialSiteResponse:
    """Record a human verification or dispute decision on a geospatial site."""
    site = db.scalar(
        select(GeospatialSite)
        .options(selectinload(GeospatialSite.source_document))
        .where(GeospatialSite.id == site_id)
    )
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Geospatial site not found."
        )
    previous = site.verification_status
    site.verification_status = request.decision
    site.reviewed_at = datetime.now(UTC)
    site.reviewer_notes = request.reviewer_notes
    db.add(
        AuditEvent(
            action="geospatial_site_reviewed",
            entity_type="geospatial_site",
            entity_id=site.id,
            changes={
                "previous_status": previous,
                "new_status": request.decision,
                "reviewer_notes": request.reviewer_notes,
            },
        )
    )
    db.commit()
    site = db.scalar(
        select(GeospatialSite)
        .options(selectinload(GeospatialSite.source_document))
        .where(GeospatialSite.id == site.id)
    )
    assert site is not None
    project = db.get(Project, site.project_id)
    assert project is not None
    return _serialize_site(site, project)


def delete_geospatial_site(db: Session, site_id: UUID) -> None:
    """Delete a geospatial site and record audit provenance."""
    site = db.get(GeospatialSite, site_id)
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Geospatial site not found."
        )
    db.add(
        AuditEvent(
            action="geospatial_site_deleted",
            entity_type="geospatial_site",
            entity_id=site.id,
            changes={"project_id": str(site.project_id), "name": site.name},
        )
    )
    db.delete(site)
    db.commit()


def update_evidence_coordinates(
    db: Session, evidence_id: UUID, data: EvidenceCoordinatesUpdate
) -> EvidenceResponse:
    """Attach or clear WGS84 coordinates on an evidence record."""
    evidence = db.scalar(
        select(Evidence)
        .options(selectinload(Evidence.source_document))
        .where(Evidence.id == evidence_id)
    )
    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found."
        )
    evidence.latitude = data.latitude
    evidence.longitude = data.longitude
    evidence.spatial_precision = (
        data.spatial_precision if data.latitude is not None else None
    )
    db.add(
        AuditEvent(
            action="evidence_coordinates_updated",
            entity_type="evidence",
            entity_id=evidence.id,
            changes={
                "latitude": str(data.latitude) if data.latitude is not None else None,
                "longitude": str(data.longitude)
                if data.longitude is not None
                else None,
                "spatial_precision": evidence.spatial_precision,
            },
        )
    )
    db.commit()
    db.refresh(evidence)
    return EvidenceResponse.from_evidence(evidence)


def get_geospatial_map(
    db: Session,
    *,
    project_id: UUID | None = None,
    state: str | None = None,
    status_filter: str | None = None,
    indicator_status: str | None = None,
    site_type: str | None = None,
    raw_bbox: str | None = None,
    near_lat: float | None = None,
    near_lon: float | None = None,
    radius_km: float | None = None,
    allowed_project_ids: list[UUID] | None = None,
) -> GeospatialMapResponse:
    """Build RFC 7946 GeoJSON map features, spatial alerts, and regional summaries."""
    bbox = parse_bbox(raw_bbox) if raw_bbox else None

    if (near_lat is None) != (near_lon is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="near_lat and near_lon must both be provided together.",
        )
    if near_lat is not None and near_lon is not None:
        if not (math.isfinite(near_lat) and -90.0 <= near_lat <= 90.0):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="near_lat must be between -90 and 90.",
            )
        if not (math.isfinite(near_lon) and -180.0 <= near_lon <= 180.0):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="near_lon must be between -180 and 180.",
            )
        if radius_km is None or not (
            math.isfinite(radius_km) and 0.0 < radius_km <= 20000.0
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="radius_km must be between 0 and 20000 when using proximity filtering.",
            )
    elif radius_km is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="near_lat and near_lon are required when radius_km is supplied.",
        )

    if allowed_project_ids is not None and not allowed_project_ids:
        all_projects = []
    else:
        proj_stmt = select(Project).order_by(Project.created_at.desc())
        if allowed_project_ids is not None:
            proj_stmt = proj_stmt.where(Project.id.in_(allowed_project_ids))
        all_projects = list(db.scalars(proj_stmt).all())
    if project_id is not None and all(p.id != project_id for p in all_projects):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    filtered_projects = all_projects
    if project_id is not None:
        filtered_projects = [p for p in filtered_projects if p.id == project_id]
    if state:
        norm_state = state.strip().lower()
        filtered_projects = [
            p
            for p in filtered_projects
            if (p.state or "").strip().lower() == norm_state
        ]
    if status_filter:
        norm_status = status_filter.strip().lower()
        filtered_projects = [
            p for p in filtered_projects if p.status.lower() == norm_status
        ]

    snapshots, _, _, evidence_all, _, _, sites_all, _ = compute_portfolio_snapshots(
        db, filtered_projects
    )

    if indicator_status:
        filtered_projects = [
            p
            for p in filtered_projects
            if snapshots[p.id].dominant_indicator == indicator_status
        ]

    filtered_project_map = {p.id: p for p in filtered_projects}
    features: list[GeoJSONFeature] = []
    all_lons: list[float] = []
    all_lats: list[float] = []
    unmapped_projects_list: list[UnmappedProjectSummary] = []
    spatial_alerts: list[SpatialReviewAlert] = []
    regional_map: dict[str, dict[str, int]] = defaultdict(
        lambda: {
            "projects": 0,
            "mapped": 0,
            "unmapped": 0,
            "sites": 0,
            "approved_commitments": 0,
            "evidence_verified": 0,
            "potential": 0,
            "confirmed": 0,
        }
    )

    mapped_project_count = 0
    for proj in filtered_projects:
        snap = snapshots[proj.id]
        state_key = (proj.state or "").strip() or "Unspecified"
        reg = regional_map[state_key]
        reg["projects"] += 1
        reg["sites"] += snap.geospatial_sites_total
        reg["approved_commitments"] += snap.approved_commitments
        reg["evidence_verified"] += snap.evidence_verified
        reg["potential"] += snap.potential_discrepancies
        reg["confirmed"] += snap.confirmed_discrepancies

        if proj.latitude is not None and proj.longitude is not None:
            mapped_project_count += 1
            reg["mapped"] += 1
            lat_f = float(proj.latitude)
            lon_f = float(proj.longitude)
            if _point_matches_spatial_filters(
                lat_f, lon_f, bbox, near_lat, near_lon, radius_km
            ):
                all_lons.append(lon_f)
                all_lats.append(lat_f)
                features.append(
                    GeoJSONFeature(
                        id=f"project-{proj.id}",
                        geometry=GeoJSONPointGeometry(coordinates=[lon_f, lat_f]),
                        properties={
                            "feature_kind": "project_anchor",
                            "project_id": str(proj.id),
                            "name": proj.name,
                            "project_type": proj.project_type,
                            "proponent": proj.proponent,
                            "location": proj.location,
                            "state": proj.state,
                            "district": proj.district,
                            "status": proj.status,
                            "indicator_status": snap.dominant_indicator,
                            "attention_level": snap.attention_level,
                            "approved_commitments": snap.approved_commitments,
                            "evidence_verified": snap.evidence_verified,
                            "potential_discrepancies": snap.potential_discrepancies,
                            "confirmed_discrepancies": snap.confirmed_discrepancies,
                            "geospatial_sites_count": snap.geospatial_sites_total,
                            "evidence_coverage_pct": snap.evidence_coverage_pct,
                        },
                    )
                )
        else:
            reg["unmapped"] += 1
            unmapped_projects_list.append(
                UnmappedProjectSummary(
                    id=proj.id,
                    name=proj.name,
                    location=proj.location,
                    state=proj.state,
                    district=proj.district,
                    status=proj.status,
                )
            )
            spatial_alerts.append(
                SpatialReviewAlert(
                    alert_type="missing_project_coordinates",
                    severity="info",
                    project_id=proj.id,
                    project_name=proj.name,
                    entity_type="project",
                    entity_id=proj.id,
                    entity_name=proj.name,
                    message=(
                        f"Project '{proj.name}' has location '{proj.location}' without WGS84 coordinates."
                    ),
                )
            )

    doc_names_by_id: dict[UUID, str] = {}
    doc_ids = {
        s.source_document_id for s in sites_all if s.source_document_id is not None
    } | {e.source_document_id for e in evidence_all if e.source_document_id is not None}
    if doc_ids:
        for d in db.scalars(select(Document).where(Document.id.in_(doc_ids))).all():
            doc_names_by_id[d.id] = d.filename

    outside_buffer_alerts = 0
    verified_sites = 0
    disputed_sites = 0
    included_sites = 0

    for site in sites_all:
        if site.project_id not in filtered_project_map:
            continue
        if site_type and site.site_type != site_type:
            continue
        included_sites += 1
        if site.verification_status == "verified":
            verified_sites += 1
        elif site.verification_status == "disputed":
            disputed_sites += 1

        proj = filtered_project_map[site.project_id]
        lat_f = float(site.latitude)
        lon_f = float(site.longitude)
        dist_km, alignment = compute_spatial_alignment(
            proj,
            lat_f,
            lon_f,
            float(site.buffer_radius_km) if site.buffer_radius_km is not None else None,
        )
        threshold = (
            float(site.buffer_radius_km)
            if site.buffer_radius_km is not None
            else DEFAULT_ADVISORY_BUFFER_KM
        )
        if alignment == "outside_advisory_buffer":
            outside_buffer_alerts += 1
            spatial_alerts.append(
                SpatialReviewAlert(
                    alert_type="outside_buffer",
                    severity="advisory",
                    project_id=proj.id,
                    project_name=proj.name,
                    entity_type="geospatial_site",
                    entity_id=site.id,
                    entity_name=site.name,
                    distance_km=dist_km,
                    threshold_km=threshold,
                    message=(
                        f"Site '{site.name}' is {dist_km} km from project centroid "
                        f"(advisory threshold {threshold} km); verify coordinate provenance."
                    ),
                )
            )
        elif site.verification_status == "pending_verification":
            spatial_alerts.append(
                SpatialReviewAlert(
                    alert_type="unverified_site",
                    severity="info",
                    project_id=proj.id,
                    project_name=proj.name,
                    entity_type="geospatial_site",
                    entity_id=site.id,
                    entity_name=site.name,
                    distance_km=dist_km,
                    message=f"Geospatial site '{site.name}' awaits human location verification.",
                )
            )

        if _point_matches_spatial_filters(
            lat_f, lon_f, bbox, near_lat, near_lon, radius_km
        ):
            all_lons.append(lon_f)
            all_lats.append(lat_f)
            features.append(
                GeoJSONFeature(
                    id=f"site-{site.id}",
                    geometry=GeoJSONPointGeometry(coordinates=[lon_f, lat_f]),
                    properties={
                        "feature_kind": "geospatial_site",
                        "site_id": str(site.id),
                        "project_id": str(proj.id),
                        "project_name": proj.name,
                        "name": site.name,
                        "site_type": site.site_type,
                        "verification_status": site.verification_status,
                        "precision_label": site.precision_label,
                        "coordinate_source": site.coordinate_source,
                        "buffer_radius_km": float(site.buffer_radius_km)
                        if site.buffer_radius_km is not None
                        else None,
                        "distance_from_project_km": dist_km,
                        "spatial_alignment_status": alignment,
                        "commitment_id": str(site.commitment_id)
                        if site.commitment_id
                        else None,
                        "evidence_id": str(site.evidence_id)
                        if site.evidence_id
                        else None,
                        "source_document_id": str(site.source_document_id)
                        if site.source_document_id
                        else None,
                        "source_document_filename": doc_names_by_id.get(
                            site.source_document_id
                        )
                        if site.source_document_id
                        else None,
                        "source_page": site.source_page,
                        "source_reference": site.source_reference,
                        "indicator_status": snapshots[proj.id].dominant_indicator,
                    },
                )
            )

    geo_tagged_evidence_count = 0
    for ev in evidence_all:
        if ev.project_id not in filtered_project_map:
            continue
        if ev.latitude is None or ev.longitude is None:
            continue
        geo_tagged_evidence_count += 1
        proj = filtered_project_map[ev.project_id]
        lat_f = float(ev.latitude)
        lon_f = float(ev.longitude)
        dist_km, alignment = compute_spatial_alignment(proj, lat_f, lon_f)
        if alignment == "outside_advisory_buffer":
            outside_buffer_alerts += 1
            spatial_alerts.append(
                SpatialReviewAlert(
                    alert_type="evidence_outside_buffer",
                    severity="advisory",
                    project_id=proj.id,
                    project_name=proj.name,
                    entity_type="evidence",
                    entity_id=ev.id,
                    entity_name=ev.title,
                    distance_km=dist_km,
                    threshold_km=DEFAULT_ADVISORY_BUFFER_KM,
                    message=(
                        f"Evidence '{ev.title}' is geo-tagged {dist_km} km from project centroid "
                        f"(advisory threshold {DEFAULT_ADVISORY_BUFFER_KM} km)."
                    ),
                )
            )
        if _point_matches_spatial_filters(
            lat_f, lon_f, bbox, near_lat, near_lon, radius_km
        ):
            all_lons.append(lon_f)
            all_lats.append(lat_f)
            features.append(
                GeoJSONFeature(
                    id=f"evidence-{ev.id}",
                    geometry=GeoJSONPointGeometry(coordinates=[lon_f, lat_f]),
                    properties={
                        "feature_kind": "evidence_point",
                        "evidence_id": str(ev.id),
                        "project_id": str(proj.id),
                        "project_name": proj.name,
                        "name": ev.title,
                        "evidence_tier": ev.evidence_tier,
                        "review_status": ev.review_status,
                        "spatial_precision": ev.spatial_precision or "approximate",
                        "distance_from_project_km": dist_km,
                        "spatial_alignment_status": alignment,
                        "source_document_id": str(ev.source_document_id)
                        if ev.source_document_id
                        else None,
                        "source_document_filename": doc_names_by_id.get(
                            ev.source_document_id
                        )
                        if ev.source_document_id
                        else None,
                        "source_page": ev.source_page,
                        "indicator_status": snapshots[proj.id].dominant_indicator,
                    },
                )
            )

    bbox_out = (
        [min(all_lons), min(all_lats), max(all_lons), max(all_lats)]
        if features
        else None
    )

    regional_rows = [
        RegionalSpatialSummary(
            state=st,
            projects_count=vals["projects"],
            mapped_projects_count=vals["mapped"],
            unmapped_projects_count=vals["unmapped"],
            geospatial_sites_count=vals["sites"],
            approved_commitments=vals["approved_commitments"],
            evidence_verified=vals["evidence_verified"],
            potential_discrepancies=vals["potential"],
            confirmed_discrepancies=vals["confirmed"],
        )
        for st, vals in sorted(
            regional_map.items(),
            key=lambda pair: (-pair[1]["projects"], pair[0]),
        )
    ]

    spatial_alerts.sort(
        key=lambda a: (0 if a.severity == "advisory" else 1, -(a.distance_km or 0.0))
    )

    return GeospatialMapResponse(
        generated_at=datetime.now(UTC),
        summary=GeospatialMapSummary(
            total_projects=len(all_projects),
            filtered_projects=len(filtered_projects),
            mapped_projects=mapped_project_count,
            unmapped_projects=len(unmapped_projects_list),
            geospatial_sites_total=included_sites,
            verified_sites=verified_sites,
            disputed_sites=disputed_sites,
            geo_tagged_evidence_total=geo_tagged_evidence_count,
            outside_buffer_alerts=outside_buffer_alerts,
            states_represented=len([st for st in regional_map if st != "Unspecified"]),
        ),
        geojson=GeoJSONFeatureCollection(bbox=bbox_out, features=features),
        regional_breakdown=regional_rows,
        unmapped_projects_list=unmapped_projects_list,
        spatial_alerts=spatial_alerts[:100],
        satellite_integration=SATELLITE_STATUS,
        disclaimer=GEOSPATIAL_DISCLAIMER,
    )

"""Unit and PostgreSQL integration tests for Phase 6 geospatial intelligence."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment
from app.models.evidence import Evidence
from app.schemas.geospatial import EvidenceCoordinatesUpdate, GeospatialSiteCreate
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.services.document_service import upload_document
from app.services.geospatial_service import haversine_km, parse_bbox
from app.services.project_service import create_project, delete_project, update_project
from tests.auth_helpers import create_test_auth_user
from tests.test_extraction import upload_file


def test_geospatial_math_and_coordinate_validation() -> None:
    # Distance between (0, 0) and (0, 1) on equator is ~111.195 km
    dist = haversine_km(0.0, 0.0, 0.0, 1.0)
    assert 111.0 < dist < 111.5
    assert haversine_km(11.6643, 78.1460, 11.6643, 78.1460) == 0.0

    # Paired coordinates enforced
    for kwargs in (
        {"latitude": Decimal("11.5")},
        {"longitude": Decimal("78.1")},
        {"latitude": Decimal("NaN"), "longitude": Decimal("78.1")},
    ):
        try:
            ProjectCreate(
                name="Bad coord project",
                project_type="Energy",
                proponent="Test",
                location="Test",
                **kwargs,
            )
        except ValidationError:
            pass
        else:
            raise AssertionError(f"Expected validation failure for {kwargs}")

    # Evidence coordinates update rejects half pairs & out-of-range longitude
    try:
        EvidenceCoordinatesUpdate(latitude=Decimal("10.0"))
    except ValidationError:
        pass
    else:
        raise AssertionError("Half pair must be rejected")

    try:
        GeospatialSiteCreate(
            name="Bad Lon Site",
            latitude=Decimal("12.0"),
            longitude=Decimal("190.0"),
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("Longitude 190 must be rejected")

    # parse_bbox checks format and ordering
    bbox = parse_bbox("77.0,10.0,79.5,12.5")
    assert bbox == (77.0, 10.0, 79.5, 12.5)
    try:
        parse_bbox("79.5,12.5,77.0,10.0")
    except HTTPException as exc:
        assert exc.status_code == 422
    else:
        raise AssertionError("Inverted bbox should fail with 422")


def test_geospatial_sites_evidence_tagging_and_geojson_map(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))

    created_projects: list[UUID] = []
    auth_user = None
    try:
        with SessionLocal() as db:
            p1 = create_project(
                db,
                ProjectCreate(
                    name=f"Geo Plant Alpha {uuid4().hex[:6]}",
                    project_type="Industrial",
                    proponent="Alpha Eco",
                    location="Salem Zone",
                    state="Tamil Nadu",
                    district="Salem",
                    latitude=Decimal("11.664300"),
                    longitude=Decimal("78.146000"),
                ),
            )
            p2 = create_project(
                db,
                ProjectCreate(
                    name=f"Geo Plant Beta Unmapped {uuid4().hex[:6]}",
                    project_type="Mining",
                    proponent="Beta Corp",
                    location="Vellore Zone",
                    state="Tamil Nadu",
                    district="Vellore",
                ),
            )
            created_projects.extend([p1.id, p2.id])

            # Partial update removing only latitude should fail 422 and keep p1 intact
            try:
                update_project(db, p1.id, ProjectUpdate(latitude=None))
            except HTTPException as exc:
                assert exc.status_code == 422
            else:
                raise AssertionError("Half-clearing project latitude must fail")

            doc = upload_document(
                db,
                p1.id,
                upload_file("site_doc.txt", b"ETP monitoring point GPS.", "text/plain"),
                b"ETP monitoring point GPS.",
                document_role="evidence_report",
            )
            comm = Commitment(
                project_id=p1.id,
                document_id=doc.id,
                statement="Maintain ETP zero liquid discharge.",
                category="water_pollution_prevention",
                review_status="approved",
                is_active=True,
            )
            other_comm = Commitment(
                project_id=p2.id,
                statement="Other project promise.",
                category="water_conservation",
                review_status="approved",
                is_active=True,
            )
            ev = Evidence(
                project_id=p1.id,
                commitment_id=None,
                source_document_id=doc.id,
                evidence_type="monitoring_report",
                evidence_tier="evidence_submitted",
                category="water_pollution_prevention",
                title="ETP Discharge Lab Log",
                evidence_date=date(2026, 4, 2),
                review_status="approved",
                is_active=True,
            )
            db.add_all([comm, other_comm, ev])
            db.commit()

            auth_user = create_test_auth_user(
                db, role="administrator", project_ids=created_projects
            )
            with TestClient(app, headers=auth_user.headers) as client:
                # 1. Cross-project commitment reference is rejected (422)
                cross_res = client.post(
                    f"/api/v1/projects/{p1.id}/sites",
                    json={
                        "name": "Cross project site",
                        "site_type": "monitoring_station",
                        "latitude": 11.67,
                        "longitude": 78.15,
                        "commitment_id": str(other_comm.id),
                    },
                )
                assert cross_res.status_code == 422

                # 2. Create near-buffer site & out-of-buffer site (~150 km away)
                near_res = client.post(
                    f"/api/v1/projects/{p1.id}/sites",
                    json={
                        "name": "ETP Discharge Point 1",
                        "site_type": "discharge_point",
                        "latitude": 11.672000,
                        "longitude": 78.150000,
                        "buffer_radius_km": 10,
                        "coordinate_source": "document_extracted",
                        "precision_label": "exact_gps",
                        "commitment_id": str(comm.id),
                        "evidence_id": str(ev.id),
                        "source_document_id": str(doc.id),
                        "source_page": 1,
                        "source_reference": "Annex A Table 2",
                    },
                )
                assert near_res.status_code == 201
                near_site = near_res.json()
                assert near_site["spatial_alignment_status"] == "within_buffer"
                assert near_site["distance_from_project_km"] < 5.0
                assert near_site["source_document_filename"] == "site_doc.txt"

                far_res = client.post(
                    f"/api/v1/projects/{p1.id}/sites",
                    json={
                        "name": "Distant Offset Plantation",
                        "site_type": "plantation_plot",
                        "latitude": 12.971600,
                        "longitude": 77.594600,
                        "buffer_radius_km": 20,
                        "coordinate_source": "manual_entry",
                        "precision_label": "approximate",
                    },
                )
                assert far_res.status_code == 201
                far_site = far_res.json()
                assert far_site["spatial_alignment_status"] == "outside_advisory_buffer"
                assert far_site["distance_from_project_km"] > 100.0

                # 3. Human review updates site verification + writes audit event
                rev_res = client.post(
                    f"/api/v1/geospatial/sites/{near_site['id']}/review",
                    json={
                        "decision": "verified",
                        "reviewer_notes": "Confirmed GPS against site inspection map.",
                    },
                )
                assert rev_res.status_code == 200
                assert rev_res.json()["verification_status"] == "verified"

                audit_count = (
                    db.query(AuditEvent)
                    .filter(
                        AuditEvent.entity_type == "geospatial_site",
                        AuditEvent.entity_id == UUID(near_site["id"]),
                    )
                    .count()
                )
                assert audit_count >= 2

                # 4. Tag evidence item with coordinates
                ev_patch = client.patch(
                    f"/api/v1/evidence/{ev.id}/coordinates",
                    json={
                        "latitude": 11.671000,
                        "longitude": 78.151000,
                        "spatial_precision": "exact_gps",
                    },
                )
                assert ev_patch.status_code == 200
                assert Decimal(str(ev_patch.json()["latitude"])) == Decimal("11.671000")
                assert ev_patch.json()["spatial_precision"] == "exact_gps"

                # 5. Fetch GeoJSON map scoped to p1 + check bbox, alerts & satellite disclosure
                map_res = client.get(f"/api/v1/geospatial/map?project_id={p1.id}")
                assert map_res.status_code == 200
                map_data = map_res.json()
                assert map_data["geojson"]["type"] == "FeatureCollection"
                feature_kinds = {
                    f["properties"]["feature_kind"]
                    for f in map_data["geojson"]["features"]
                }
                assert {"project_anchor", "geospatial_site", "evidence_point"}.issubset(
                    feature_kinds
                )
                assert map_data["summary"]["outside_buffer_alerts"] == 1
                assert map_data["satellite_integration"]["available"] is False
                assert map_data["satellite_integration"]["status"] == "unavailable"

                # 6. Proximity filter finds near site and excludes far site
                prox_res = client.get(
                    f"/api/v1/geospatial/map?project_id={p1.id}&near_lat=11.6643&near_lon=78.1460&radius_km=15"
                )
                assert prox_res.status_code == 200
                returned_ids = {f["id"] for f in prox_res.json()["geojson"]["features"]}
                assert f"site-{near_site['id']}" in returned_ids
                assert f"site-{far_site['id']}" not in returned_ids

                # 7. Unmapped project p2 appears in unmapped_projects_list
                unmapped_res = client.get(f"/api/v1/geospatial/map?project_id={p2.id}")
                assert unmapped_res.status_code == 200
                assert unmapped_res.json()["unmapped_projects_list"][0]["id"] == str(
                    p2.id
                )

                # 8. Delete distant site works cleanly
                del_res = client.delete(f"/api/v1/geospatial/sites/{far_site['id']}")
                assert del_res.status_code == 204

                # 9. Clearing evidence coordinates removes the evidence_point layer cleanly
                ev_clear = client.patch(
                    f"/api/v1/evidence/{ev.id}/coordinates",
                    json={"latitude": None, "longitude": None},
                )
                assert ev_clear.status_code == 200
                assert ev_clear.json()["latitude"] is None
                map_after_clear = client.get(
                    f"/api/v1/geospatial/map?project_id={p1.id}"
                ).json()
                assert all(
                    f["properties"]["feature_kind"] != "evidence_point"
                    for f in map_after_clear["geojson"]["features"]
                )

                # 10. Deleting referenced document preserves geospatial site via ON DELETE SET NULL
                # (Upload an unreferenced doc, link a site, delete doc, verify site stays)
                extra_doc = upload_document(
                    db,
                    p1.id,
                    upload_file("temp_map_ref.txt", b"GPS Annex", "text/plain"),
                    b"GPS Annex",
                    document_role="evidence_report",
                )
                linked_site = client.post(
                    f"/api/v1/projects/{p1.id}/sites",
                    json={
                        "name": "Temp Linked Site",
                        "site_type": "reference_site",
                        "latitude": 11.665,
                        "longitude": 78.148,
                        "source_document_id": str(extra_doc.id),
                    },
                )
                assert linked_site.status_code == 201
                assert (
                    client.delete(f"/api/v1/documents/{extra_doc.id}").status_code
                    == 204
                )
                sites_after = client.get(f"/api/v1/projects/{p1.id}/sites").json()
                matched_temp = next(
                    s for s in sites_after if s["id"] == linked_site.json()["id"]
                )
                assert matched_temp["source_document_id"] is None

                # 11. Invalid spatial queries return clean 422 errors without traceback leak
                assert client.get("/api/v1/geospatial/map?bbox=bad").status_code == 422
                assert (
                    client.get(
                        "/api/v1/geospatial/map?near_lat=11.6&radius_km=10"
                    ).status_code
                    == 422
                )
    finally:
        with SessionLocal() as cleanup_db:
            if auth_user is not None:
                auth_user.cleanup(cleanup_db)
            for pid in created_projects:
                delete_project(cleanup_db, pid)

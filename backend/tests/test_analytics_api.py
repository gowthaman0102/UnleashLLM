"""PostgreSQL & FastAPI integration tests for Phase 6 analytics endpoints."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.accountability import CommitmentEvidenceMatch
from app.models.commitment import Commitment
from app.models.evidence import Evidence
from app.models.finding import Finding
from app.models.geospatial import GeospatialSite
from app.schemas.project import ProjectCreate
from app.services.document_service import upload_document
from app.services.project_service import create_project, delete_project
from tests.auth_helpers import create_test_auth_user
from tests.test_extraction import upload_file


def test_analytics_overview_filters_and_phase5_parity(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))

    project_ids: list[UUID] = []
    auth_user = None
    try:
        with SessionLocal() as db:
            p1 = create_project(
                db,
                ProjectCreate(
                    name=f"Phase6 Analytics Plant A {uuid4().hex[:6]}",
                    project_type="Energy",
                    proponent="TerraGrid Power",
                    location="Madurai Zone",
                    state="Tamil Nadu",
                    district="Madurai",
                    latitude=Decimal("9.925201"),
                    longitude=Decimal("78.119774"),
                ),
            )
            p2 = create_project(
                db,
                ProjectCreate(
                    name=f"Phase6 Analytics Mine B {uuid4().hex[:6]}",
                    project_type="Mining",
                    proponent="Kaveri Minerals",
                    location="Ballari Zone",
                    state="Karnataka",
                    district="Ballari",
                ),
            )
            project_ids.extend([p1.id, p2.id])

            doc_p1 = upload_document(
                db,
                p1.id,
                upload_file(
                    "p1_clearance.txt", b"Afforestation commitment.", "text/plain"
                ),
                b"Afforestation commitment.",
                document_role="commitment_source",
                document_date=date(2026, 3, 5),
            )
            doc_p1_ev = upload_document(
                db,
                p1.id,
                upload_file(
                    "p1_report.txt", b"Q1 & Q2 compliance evidence.", "text/plain"
                ),
                b"Q1 & Q2 compliance evidence.",
                document_role="evidence_report",
                document_date=date(2026, 4, 15),
            )

            c_pending = Commitment(
                project_id=p1.id,
                document_id=doc_p1.id,
                statement="Pending commitment excluded from approved count.",
                category="water_conservation",
                review_status="pending_review",
                is_active=True,
            )
            c_trees = Commitment(
                project_id=p1.id,
                document_id=doc_p1.id,
                statement="Plant 4000 native trees around buffer belt.",
                category="afforestation_and_greenbelt",
                target_quantity=Decimal("4000"),
                unit="trees",
                review_status="approved",
                reviewed_at=datetime(2026, 3, 10, tzinfo=UTC),
                is_active=True,
            )
            c_air = Commitment(
                project_id=p1.id,
                document_id=doc_p1.id,
                statement="Operate continuous ambient air monitoring station.",
                category="air_pollution_control",
                target_quantity=Decimal("40"),
                unit="ug/m3",
                review_status="approved",
                reviewed_at=datetime(2026, 3, 12, tzinfo=UTC),
                is_active=True,
            )
            c_awaiting = Commitment(
                project_id=p2.id,
                statement="Construct rainwater recharge pit before monsoon.",
                category="water_conservation",
                review_status="approved",
                reviewed_at=datetime(2026, 3, 20, tzinfo=UTC),
                is_active=True,
            )
            db.add_all([c_pending, c_trees, c_air, c_awaiting])
            db.flush()

            ev_trees = Evidence(
                project_id=p1.id,
                commitment_id=c_trees.id,
                source_document_id=doc_p1_ev.id,
                evidence_type="monitoring_report",
                evidence_tier="outcome_verified",
                category="afforestation_and_greenbelt",
                title="March plantation survival audit",
                measured_value=Decimal("2200"),
                unit="trees",
                evidence_date=date(2026, 3, 28),
                review_status="approved",
                reviewed_at=datetime(2026, 3, 29, tzinfo=UTC),
                is_active=True,
            )
            ev_air = Evidence(
                project_id=p1.id,
                commitment_id=c_air.id,
                source_document_id=doc_p1_ev.id,
                evidence_type="inspection_log",
                evidence_tier="evidence_submitted",
                category="air_pollution_control",
                title="April stack PM10 test",
                measured_value=Decimal("32"),
                unit="ug/m3",
                evidence_date=date(2026, 4, 10),
                review_status="approved",
                reviewed_at=datetime(2026, 4, 11, tzinfo=UTC),
                is_active=True,
            )
            db.add_all([ev_trees, ev_air])
            db.flush()

            match_trees = CommitmentEvidenceMatch(
                project_id=p1.id,
                commitment_id=c_trees.id,
                evidence_id=ev_trees.id,
                match_status="partial_support",
                review_status="approved",
                is_active=True,
            )
            match_air = CommitmentEvidenceMatch(
                project_id=p1.id,
                commitment_id=c_air.id,
                evidence_id=ev_air.id,
                match_status="supports",
                review_status="approved",
                is_active=True,
            )
            db.add_all([match_trees, match_air])
            db.flush()

            finding_shortfall = Finding(
                project_id=p1.id,
                commitment_id=c_trees.id,
                evidence_id=ev_trees.id,
                match_id=match_trees.id,
                finding_type="quantity_shortfall",
                classification="shortfall",
                discrepancy_status="confirmed_discrepancy",
                original_statement="Plant 4000 trees.",
                later_statement="Reported 2200 trees.",
                difference="-1800 trees",
                explanation="Confirmed interim plantation gap.",
                reported_date=date(2026, 4, 12),
                review_status="approved",
                reviewed_at=datetime(2026, 4, 14, tzinfo=UTC),
                is_active=True,
            )
            site_p1 = GeospatialSite(
                project_id=p1.id,
                commitment_id=c_air.id,
                evidence_id=ev_air.id,
                source_document_id=doc_p1_ev.id,
                name="Ambient Air Station North",
                site_type="monitoring_station",
                latitude=Decimal("9.930000"),
                longitude=Decimal("78.122000"),
                buffer_radius_km=Decimal("10.000"),
                coordinate_source="field_gps",
                precision_label="exact_gps",
                verification_status="verified",
                reviewed_at=datetime.now(UTC) - timedelta(days=1),
            )
            db.add_all([finding_shortfall, site_p1])
            db.commit()

            auth_user = create_test_auth_user(
                db, role="administrator", project_ids=project_ids
            )
            with TestClient(app, headers=auth_user.headers) as client:
                # 1. Single-project analytics matches Phase 5 indicator breakdown
                p1_analytics = client.get(f"/api/v1/analytics/projects/{p1.id}")
                assert p1_analytics.status_code == 200
                p1_data = p1_analytics.json()
                p5_dash = client.get(f"/api/v1/projects/{p1.id}/accountability").json()

                assert p1_data["indicator_breakdown"] == p5_dash["indicator_breakdown"]
                assert p1_data["summary"]["approved_commitments"] == 2
                assert p1_data["summary"]["pending_commitments"] == 1
                assert p1_data["summary"]["evidence_verified"] == 2
                assert p1_data["summary"]["confirmed_discrepancies"] == 1
                assert p1_data["summary"]["geospatial_sites_total"] == 1
                assert p1_data["summary"]["geospatial_sites_verified"] == 1
                assert (
                    p1_data["project_comparisons"][0]["attention_level"]
                    == "critical_review"
                )

                # 2. Quarterly aggregation and month trend points
                q_res = client.get(
                    f"/api/v1/analytics/overview?project_id={p1.id}&granularity=quarter"
                )
                assert q_res.status_code == 200
                periods = [pt["period"] for pt in q_res.json()["reporting_trends"]]
                assert "2026-Q1" in periods
                assert "2026-Q2" in periods

                # 3. Category filter isolates only afforestation commitment
                cat_res = client.get(
                    f"/api/v1/analytics/overview?project_id={p1.id}&category=afforestation_and_greenbelt"
                )
                assert cat_res.status_code == 200
                cat_json = cat_res.json()
                assert cat_json["summary"]["approved_commitments"] == 1
                assert cat_json["summary"]["confirmed_discrepancies"] == 1
                assert len(cat_json["category_breakdown"]) == 1

                # 4. State filter includes only Karnataka unmapped project p2
                state_res = client.get("/api/v1/analytics/overview?state=Karnataka")
                assert state_res.status_code == 200
                state_json = state_res.json()
                assert any(
                    row["project_id"] == str(p2.id)
                    for row in state_json["project_comparisons"]
                )
                assert all(
                    row["project_id"] != str(p1.id)
                    for row in state_json["project_comparisons"]
                )

                # 5. Date window validation and 404 check
                bad_dates = client.get(
                    "/api/v1/analytics/overview?date_from=2026-05-01&date_to=2026-04-01"
                )
                assert bad_dates.status_code == 422
                missing = client.get(f"/api/v1/analytics/projects/{uuid4()}")
                assert missing.status_code == 404
    finally:
        with SessionLocal() as cleanup_db:
            if auth_user is not None:
                auth_user.cleanup(cleanup_db)
            for pid in project_ids:
                delete_project(cleanup_db, pid)


def test_analytics_missed_reporting_periods_parity() -> None:
    """Regression test: analytics counts missing_periodic_report using missing_period_count."""
    project_id: UUID | None = None
    auth_user = None
    try:
        with SessionLocal() as db:
            proj = create_project(
                db,
                ProjectCreate(
                    name=f"Phase10 Periodic Gap {uuid4().hex[:6]}",
                    project_type="Forestry",
                    proponent="TN Forest Wing",
                    location="Nilgiris",
                    state="Tamil Nadu",
                    district="Nilgiris",
                ),
            )
            project_id = proj.id
            comm = Commitment(
                project_id=proj.id,
                statement="Submit quarterly survival monitoring reports.",
                category="afforestation_and_greenbelt",
                review_status="approved",
                reviewed_at=datetime(2026, 1, 10, tzinfo=UTC),
                is_active=True,
            )
            db.add(comm)
            db.flush()
            finding = Finding(
                project_id=proj.id,
                commitment_id=comm.id,
                finding_type="missing_periodic_report",
                classification="missing_evidence",
                discrepancy_status="potential_discrepancy",
                original_statement="Submit quarterly survival monitoring reports.",
                later_statement="Missing quarterly report(s) for Q1, Q2, Q3.",
                difference="3 expected quarterly reporting periods have no matched evidence.",
                explanation="Missing periodic filings do not prove non-execution.",
                deterministic_metrics={"missing_period_count": 3},
                reported_date=date(2026, 10, 1),
                review_status="pending_review",
                is_active=True,
            )
            db.add(finding)
            db.commit()

            auth_user = create_test_auth_user(
                db, role="administrator", project_ids=[proj.id]
            )
            with TestClient(app, headers=auth_user.headers) as client:
                p5 = client.get(f"/api/v1/projects/{proj.id}/accountability")
                p6 = client.get(f"/api/v1/analytics/projects/{proj.id}")
                assert p5.status_code == 200
                assert p6.status_code == 200
                assert p5.json()["missed_reporting_periods_total"] == 3
                assert p6.json()["summary"]["missed_reporting_periods_total"] == 3
                assert (
                    p6.json()["indicator_breakdown"] == p5.json()["indicator_breakdown"]
                )
    finally:
        with SessionLocal() as cleanup_db:
            if auth_user is not None:
                auth_user.cleanup(cleanup_db)
            if project_id is not None:
                delete_project(cleanup_db, project_id)

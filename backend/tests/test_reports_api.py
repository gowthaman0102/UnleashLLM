"""Unit, security, bilingual PDF/CSV/JSON, and API integration tests for Phase 7 reports."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
import json
from uuid import UUID, uuid4

import fitz
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.ai.base import LLMGenerationRequest, LLMGenerationResponse, LLMHealthStatus
from app.ai.exceptions import LLMConnectionError
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.accountability import CommitmentEvidenceMatch
from app.models.amendment import CommitmentAmendment
from app.models.commitment import Commitment
from app.models.evidence import Evidence, EvidenceAssessment
from app.models.finding import Finding
from app.models.geospatial import GeospatialSite
from app.models.report import Report
from app.schemas.project import ProjectCreate
from app.services import report_job_manager, report_pdf_renderer, report_summary_service
from app.services.document_service import upload_document
from app.services.project_service import create_project, delete_project
from app.services.report_export_service import sanitize_csv_cell
from app.services.report_pdf_renderer import build_report_html, render_report_pdf
from app.services.report_storage_service import resolve_download_artifact
from tests.auth_helpers import create_test_auth_user
from tests.test_extraction import upload_file


def test_csv_formula_sanitization_and_html_escaping_and_path_guards(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "report_dir", str(tmp_path))

    # CSV formula injection neutralization preserves negative numbers
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_csv_cell("-1+1") == "'-1+1"
    assert sanitize_csv_cell("\twhoami") == "'\twhoami"
    assert sanitize_csv_cell("-1800") == "-1800"
    assert sanitize_csv_cell("-12.50") == "-12.50"

    # HTML escaping neutralizes <script> tags in snapshot text
    malicious_snapshot = {
        "metadata": {
            "report_id": str(uuid4()),
            "version": 1,
            "report_type": "project_accountability",
            "report_type_label": "Project Accountability Report",
            "language": "en",
            "title": "<script>alert(1)</script> Security Check",
            "generated_at": "2026-12-30T18:00:00+00:00",
        },
        "project": {
            "name": "<img src=x onerror=alert(1)>",
            "proponent": "Tester",
            "project_type": "Solar",
            "location": "Salem",
            "status": "active",
        },
        "kpis": {"approved_commitments": 1},
        "commitments": [],
        "source_documents": [],
        "audit_trail": [],
    }
    rendered_html = build_report_html(
        malicious_snapshot,
        executive_summary="<script>bad()</script> Summary",
        ai_summary_status="not_requested",
    )
    assert "<script>alert(1)</script>" not in rendered_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered_html

    # Storage path traversal guard rejects unsafe filename & format
    rid = uuid4()
    for bad in ("../secret.pdf", "..\\secret.pdf", "sub/file.pdf"):
        try:
            resolve_download_artifact(rid, bad, "pdf")
        except HTTPException as exc:
            assert exc.status_code == 404
        else:
            raise AssertionError(f"Unsafe filename allowed: {bad}")

    try:
        resolve_download_artifact(rid, "report.pdf", "exe")
    except HTTPException as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("Unsupported format should fail with 400")


def test_bilingual_tamil_pdf_multipage_and_pymupdf_fallback(monkeypatch) -> None:
    many_commitments = [
        {
            "commitment_id": str(uuid4()),
            "statement": f"மழைநீர் சேகரிப்பு & பசுமைப் பாதுகாப்பு {i} — Plant {i} native trees (கி, கு, கொ, த், ஸ்ரீ, க்ஷ)",
            "responsible_entity": "Salem Eco Ltd",
            "effective_target_quantity": str(100 * i),
            "effective_unit": "trees",
            "effective_deadline": "2026-12-31",
            "indicator_status": "evidence_verified",
            "indicator_label": "Evidence verified",
            "provenance_stage": "human_approved_commitment",
            "document_filename": "clearance.pdf",
            "source_page": 2,
        }
        for i in range(1, 42)
    ]
    ta_snapshot = {
        "metadata": {
            "report_id": str(uuid4()),
            "version": 1,
            "report_type": "environmental_commitments",
            "report_type_label": "சுற்றுச்சூழல் உறுதிமொழிகள் பதிவு",
            "language": "ta",
            "title": "தமிழ்நாடு சுற்றுச்சூழல் பொறுப்புணர்வு அறிக்கை",
            "generated_at": "2026-12-30T18:00:00+00:00",
        },
        "project": {
            "name": "சேலம் பசுமை மின் நிலையம்",
            "proponent": "சேலம் எக்கோ நிறுவனம்",
            "project_type": "Energy",
            "location": "சேலம், தமிழ்நாடு",
            "latitude": "11.664300",
            "longitude": "78.146000",
            "status": "active",
        },
        "kpis": {
            "approved_commitments": 41,
            "pending_commitments": 0,
            "evidence_total": 10,
            "evidence_verified": 10,
            "commitments_awaiting_evidence": 0,
            "overdue_commitments": 0,
            "potential_discrepancies": 0,
            "confirmed_discrepancies": 0,
            "geospatial_sites_total": 1,
            "geospatial_sites_verified": 1,
            "evidence_coverage_pct": 100.0,
        },
        "commitments": many_commitments,
        "source_documents": [],
        "audit_trail": [],
    }

    # Primary renderer (Chromium HarfBuzz on Windows host, or PyMuPDF Story fallback)
    pdf_bytes, pages, engine = render_report_pdf(
        ta_snapshot,
        executive_summary="சேலம் திட்டத்தின் சுற்றுச்சூழல் பொறுப்புணர்வு அறிக்கை சுருக்கம்.",
        ai_summary_status="not_requested",
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert pages >= 2
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        assert len(doc) == pages
        if engine == "chromium_skia":
            txt0 = doc[0].get_text()
            txt1 = doc[1].get_text()
            assert "சுற்றுச்சூழல்" in txt0
            assert "மழைநீர் சேகரிப்பு" in txt1

    # Explicitly exercise PyMuPDF fallback renderer as well
    monkeypatch.setattr(report_pdf_renderer, "_find_browser_binary", lambda: None)
    fb_bytes, fb_pages, fb_engine = render_report_pdf(
        ta_snapshot,
        executive_summary="Fallback Unicode test.",
        ai_summary_status="not_requested",
    )
    assert fb_engine == "pymupdf_story"
    assert fb_bytes.startswith(b"%PDF-")
    assert fb_pages >= 2


def test_reports_end_to_end_all_types_immutability_regeneration_and_cleanup(
    tmp_path, monkeypatch
) -> None:
    report_root = tmp_path / "reports"
    upload_root = tmp_path / "uploads"
    monkeypatch.setattr(settings, "report_dir", str(report_root))
    monkeypatch.setattr(settings, "upload_dir", str(upload_root))

    llm_mode = {"fail": True}

    def fake_llm_factory():
        class _StubReportLLM:
            model_name = "qwen3:4b"

            def check_health(self):
                if llm_mode["fail"]:
                    return LLMHealthStatus(
                        status="unhealthy",
                        provider="ollama",
                        configured_model="qwen3:4b",
                        model_available=False,
                    )
                return LLMHealthStatus(
                    status="healthy",
                    provider="ollama",
                    configured_model="qwen3:4b",
                    model_available=True,
                )

            def generate_structured(
                self, req: LLMGenerationRequest
            ) -> LLMGenerationResponse:
                if llm_mode["fail"]:
                    raise LLMConnectionError("Offline")
                payload = {
                    "executive_summary": (
                        "Grounded summary: Project Phase 7 Tester has 2 approved commitments, "
                        "1 confirmed interim discrepancy requiring follow-up, and 1 verified monitoring site."
                    )
                }
                return LLMGenerationResponse(
                    parsed_json=payload,
                    raw_text=json.dumps(payload),
                    model="qwen3:4b",
                )

        return _StubReportLLM()

    monkeypatch.setattr(report_summary_service, "get_llm_provider", fake_llm_factory)

    project_ids: list[UUID] = []
    report_ids: list[UUID] = []
    auth_user = None
    try:
        with SessionLocal() as db:
            project = create_project(
                db,
                ProjectCreate(
                    name=f"Phase 7 Report Plant {uuid4().hex[:6]}",
                    project_type="Energy",
                    proponent="TerraGrid Power",
                    location="Salem",
                    state="Tamil Nadu",
                    district="Salem",
                    latitude=Decimal("11.664300"),
                    longitude=Decimal("78.146000"),
                ),
            )
            project_ids.append(project.id)

            src_doc = upload_document(
                db,
                project.id,
                upload_file(
                    "clearance_p7.txt", b"Plant 5000 trees by 2025-01-01.", "text/plain"
                ),
                b"Plant 5000 trees by 2025-01-01.",
                document_role="commitment_source",
                document_date=date(2025, 1, 1),
            )
            ev_doc = upload_document(
                db,
                project.id,
                upload_file("ev_p7.txt", b"Planted 2400 saplings.", "text/plain"),
                b"Planted 2400 saplings.",
                document_role="evidence_report",
                document_date=date(2026, 3, 15),
            )

            c_overdue = Commitment(
                project_id=project.id,
                document_id=src_doc.id,
                statement="Plant 5000 trees along buffer belt (=CHECK_CSV_SAFE).",
                category="afforestation_and_greenbelt",
                responsible_entity="TerraGrid Power",
                target_quantity=Decimal("5000"),
                unit="trees",
                original_deadline=date(2025, 1, 1),
                source_page=1,
                source_quote="Plant 5000 trees by 2025-01-01.",
                review_status="approved",
                reviewed_at=datetime.now(UTC) - timedelta(days=5),
                is_active=True,
            )
            c_pending = Commitment(
                project_id=project.id,
                document_id=src_doc.id,
                statement="Unapproved AI promise awaiting review.",
                category="water_conservation",
                review_status="pending_review",
                is_active=True,
            )
            db.add_all([c_overdue, c_pending])
            db.flush()

            ev = Evidence(
                project_id=project.id,
                commitment_id=c_overdue.id,
                source_document_id=ev_doc.id,
                evidence_type="monitoring_report",
                evidence_tier="evidence_submitted",
                category="afforestation_and_greenbelt",
                title="March 2026 Sapling Count",
                measured_value=Decimal("2400"),
                unit="trees",
                evidence_date=date(2026, 3, 15),
                source_page=1,
                source_quote="Planted 2400 saplings.",
                latitude=Decimal("11.670000"),
                longitude=Decimal("78.150000"),
                spatial_precision="exact_gps",
                review_status="approved",
                reviewed_at=datetime.now(UTC) - timedelta(days=3),
                is_active=True,
            )
            db.add(ev)
            db.flush()

            db.add(
                EvidenceAssessment(
                    evidence_id=ev.id,
                    commitment_id=c_overdue.id,
                    assessment_level="output",
                    status="partial",
                    what_it_supports="Count of 2400 saplings planted.",
                    what_it_does_not_establish="5-year survival outcome.",
                    review_status="approved",
                )
            )
            match = CommitmentEvidenceMatch(
                project_id=project.id,
                commitment_id=c_overdue.id,
                evidence_id=ev.id,
                match_status="partial_support",
                review_status="approved",
                is_active=True,
            )
            db.add(match)
            db.flush()

            finding = Finding(
                project_id=project.id,
                commitment_id=c_overdue.id,
                evidence_id=ev.id,
                match_id=match.id,
                finding_type="quantity_shortfall",
                classification="shortfall",
                discrepancy_status="potential_discrepancy",
                original_statement="Plant 5000 trees.",
                later_statement="Reported 2400 saplings.",
                difference="-2600 trees",
                explanation="Reported 2400 trees vs target 5000 trees.",
                expected_value=Decimal("5000"),
                reported_value=Decimal("2400"),
                expected_unit="trees",
                reported_unit="trees",
                reported_date=date(2026, 3, 15),
                review_status="pending_review",
                is_active=True,
            )
            amend = CommitmentAmendment(
                project_id=project.id,
                commitment_id=c_overdue.id,
                source_document_id=ev_doc.id,
                amendment_title="Phase 1 interim extension",
                amendment_summary="Interim review note.",
                is_authorized=False,
                review_status="pending_review",
            )
            site = GeospatialSite(
                project_id=project.id,
                commitment_id=c_overdue.id,
                evidence_id=ev.id,
                source_document_id=ev_doc.id,
                name="Greenbelt Block North",
                site_type="plantation_plot",
                latitude=Decimal("11.670000"),
                longitude=Decimal("78.150000"),
                buffer_radius_km=Decimal("15.000"),
                coordinate_source="field_gps",
                precision_label="exact_gps",
                source_page=1,
                verification_status="verified",
            )
            db.add_all([finding, amend, site])
            db.commit()

            auth_user = create_test_auth_user(
                db, role="administrator", project_ids=[project.id]
            )
            with TestClient(app, headers=auth_user.headers) as client:
                # 1. Invalid requests rejected cleanly (422)
                assert (
                    client.post(
                        "/api/v1/reports",
                        json={"report_type": "project_accountability"},
                    ).status_code
                    == 422
                )
                assert (
                    client.post(
                        "/api/v1/reports",
                        json={
                            "report_type": "portfolio_accountability",
                            "project_id": str(project.id),
                        },
                    ).status_code
                    == 422
                )
                assert (
                    client.post(
                        "/api/v1/reports",
                        json={
                            "report_type": "project_accountability",
                            "project_id": str(project.id),
                            "reporting_period_start": "2026-05-01",
                            "reporting_period_end": "2026-04-01",
                        },
                    ).status_code
                    == 422
                )

                # 2. Generate comprehensive report with AI summary unavailable -> falls back cleanly!
                create_res = client.post(
                    "/api/v1/reports",
                    json={
                        "report_type": "comprehensive_project",
                        "project_id": str(project.id),
                        "language": "en",
                        "reporting_period_start": "2026-01-01",
                        "reporting_period_end": "2026-12-31",
                        "include_ai_summary": True,
                    },
                )
                assert create_res.status_code == 202
                r1_id = UUID(create_res.json()["id"])
                report_ids.append(r1_id)
                report_job_manager.wait_for_report_job(r1_id)

                r1_detail = client.get(f"/api/v1/reports/{r1_id}")
                assert r1_detail.status_code == 200
                r1 = r1_detail.json()
                assert r1["status"] == "completed"
                assert r1["version"] == 1
                assert r1["ai_summary_status"] == "unavailable_fallback"
                assert r1["pdf_available"] is True
                assert r1["csv_available"] is True
                assert r1["json_available"] is True
                assert r1["pdf_page_count"] >= 1
                assert r1["source_summary"]["commitments_count"] == 2
                assert r1["source_summary"]["overdue_count"] == 1
                # Snapshot uses real DB values and non-violation language
                snap = r1["report_snapshot"]
                assert snap["kpis"]["potential_discrepancies"] == 1
                assert snap["kpis"]["confirmed_discrepancies"] == 0
                assert (
                    "never constitute automatic determinations" in snap["limitations"]
                )

                # 3. Verify PDF, CSV (BOM + formula neutralization), and JSON downloads
                pdf_dl = client.get(f"/api/v1/reports/{r1_id}/download/pdf")
                assert pdf_dl.status_code == 200
                assert pdf_dl.headers["content-type"].startswith("application/pdf")
                assert pdf_dl.headers["x-content-type-options"] == "nosniff"
                assert pdf_dl.content.startswith(b"%PDF-")

                csv_dl = client.get(f"/api/v1/reports/{r1_id}/export/csv")
                assert csv_dl.status_code == 200
                assert csv_dl.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM
                csv_text = csv_dl.content.decode("utf-8-sig")
                assert "Plant 5000 trees along buffer belt" in csv_text
                assert str(src_doc.id) in csv_text

                json_dl = client.get(f"/api/v1/reports/{r1_id}/export/json")
                assert json_dl.status_code == 200
                parsed_json = json.loads(json_dl.content.decode("utf-8"))
                assert parsed_json["metadata"]["report_id"] == str(r1_id)
                assert {d["sha256"] for d in parsed_json["source_documents"]} == {
                    src_doc.sha256,
                    ev_doc.sha256,
                }

                # 4. Mutate project evidence AFTER v1 -> regenerate v2 in Tamil with Ollama available; v1 stays immutable!
                llm_mode["fail"] = False
                db.add(
                    Evidence(
                        project_id=project.id,
                        commitment_id=c_overdue.id,
                        source_document_id=ev_doc.id,
                        evidence_type="monitoring_report",
                        evidence_tier="outcome_verified",
                        title="Post-v1 extra record",
                        review_status="pending_review",
                        is_active=True,
                    )
                )
                db.commit()

                # v1 snapshot unchanged
                r1_check = client.get(f"/api/v1/reports/{r1_id}").json()
                assert r1_check["pdf_sha256"] == r1["pdf_sha256"]
                assert r1_check["source_summary"]["evidence_count"] == 1

                regen_res = client.post(
                    f"/api/v1/reports/{r1_id}/regenerate",
                    json={"language": "ta", "include_ai_summary": True},
                )
                assert regen_res.status_code == 202
                r2_id = UUID(regen_res.json()["id"])
                report_ids.append(r2_id)
                report_job_manager.wait_for_report_job(r2_id)

                r2 = client.get(f"/api/v1/reports/{r2_id}").json()
                assert r2["status"] == "completed"
                assert r2["version"] == 2
                assert r2["parent_report_id"] == str(r1_id)
                assert r2["language"] == "ta"
                assert r2["ai_summary_status"] == "generated"
                assert r2["source_summary"]["evidence_count"] == 2

                # 5. Generate portfolio_accountability report & verify filterable history
                port_res = client.post(
                    "/api/v1/reports",
                    json={
                        "report_type": "portfolio_accountability",
                        "language": "en",
                    },
                )
                assert port_res.status_code == 202
                rp_id = UUID(port_res.json()["id"])
                report_ids.append(rp_id)
                report_job_manager.wait_for_report_job(rp_id)
                assert (
                    client.get(f"/api/v1/reports/{rp_id}/status").json()["status"]
                    == "completed"
                )

                hist = client.get(
                    f"/api/v1/reports?project_id={project.id}&language=ta"
                )
                assert hist.status_code == 200
                assert [item["id"] for item in hist.json()] == [str(r2_id)]

                # 5b. Exercise remaining project report types cleanly
                for extra_type in (
                    "project_accountability",
                    "environmental_commitments",
                    "evidence_verification",
                    "promise_drift_discrepancy",
                    "geospatial_project",
                ):
                    res_extra = client.post(
                        "/api/v1/reports",
                        json={
                            "report_type": extra_type,
                            "project_id": str(project.id),
                            "language": "en",
                        },
                    )
                    assert res_extra.status_code == 202
                    re_id = UUID(res_extra.json()["id"])
                    report_ids.append(re_id)
                    report_job_manager.wait_for_report_job(re_id)
                    assert (
                        client.get(f"/api/v1/reports/{re_id}/status").json()["status"]
                        == "completed"
                    )

                # 6. Simulate failure + cleanup verification
                def broken_renderer(*_args, **_kwargs):
                    raise RuntimeError("secret_internal_db_dsn_crash")

                monkeypatch.setattr(
                    report_job_manager, "render_report_pdf", broken_renderer
                )
                fail_res = client.post(
                    "/api/v1/reports",
                    json={
                        "report_type": "environmental_analytics",
                        "project_id": str(project.id),
                        "language": "en",
                    },
                )
                assert fail_res.status_code == 202
                rf_id = UUID(fail_res.json()["id"])
                report_ids.append(rf_id)
                report_job_manager.wait_for_report_job(rf_id)
                rf = client.get(f"/api/v1/reports/{rf_id}").json()
                assert rf["status"] == "failed"
                assert rf["error_code"] == "REPORT_GENERATION_FAILED"
                assert "secret_internal_db_dsn_crash" not in (rf["error"] or "")
                assert not (report_root / str(rf_id)).exists()
                assert (
                    client.get(f"/api/v1/reports/{rf_id}/download/pdf").status_code
                    == 409
                )

                # 7. Delete portfolio report cleanly removes disk folder too
                assert (report_root / str(rp_id)).exists()
                assert client.delete(f"/api/v1/reports/{rp_id}").status_code == 204
                assert not (report_root / str(rp_id)).exists()
                report_ids.remove(rp_id)

                # 8. Orphaned startup recovery marks interrupted jobs failed cleanly
                stale_id = uuid4()
                db.add(
                    Report(
                        id=stale_id,
                        project_id=project.id,
                        version=99,
                        report_type="geospatial_project",
                        language="en",
                        status="processing",
                        title="Stale worker report",
                        worker_instance_id="dead-worker-pid",
                        started_at=datetime.now(UTC) - timedelta(minutes=10),
                    )
                )
                db.commit()
                recovered = report_job_manager.recover_orphaned_reports()
                assert recovered >= 1
                db.expire_all()
                assert db.get(Report, stale_id).status == "failed"
                assert db.get(Report, stale_id).error_code == "REPORT_INTERRUPTED"
    finally:
        with SessionLocal() as cleanup_db:
            if auth_user is not None:
                auth_user.cleanup(cleanup_db)
            for rid in report_ids:
                existing = cleanup_db.get(Report, rid)
                if existing is not None:
                    cleanup_db.delete(existing)
            cleanup_db.commit()
            for pid in project_ids:
                delete_project(cleanup_db, pid)

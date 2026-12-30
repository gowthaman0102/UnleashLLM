"""PostgreSQL & FastAPI integration tests for Stages 5.3, 5.4, 5.5, and 5.6."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient

from app.ai.base import LLMGenerationRequest, LLMGenerationResponse, LLMHealthStatus
from app.ai.exceptions import LLMConnectionError
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.accountability import AccountabilityAnalysisRun
from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment
from app.models.evidence import Evidence
from app.models.review import Review
from app.schemas.project import ProjectCreate
from app.services import accountability_job_manager
from app.services.document_service import upload_document
from app.services.extraction_service import extract_document
from app.services.project_service import create_project, delete_project
from tests.auth_helpers import create_test_auth_user
from tests.test_extraction import upload_file


def test_accountability_matching_drift_amendment_reassessment_and_dashboard(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))

    mode = {"fail": True}

    def provider_factory():
        class _StubAccLLM:
            model_name = "qwen3:4b"

            def check_health(self):
                return LLMHealthStatus(
                    status="healthy",
                    provider="ollama",
                    configured_model="qwen3:4b",
                    model_available=True,
                )

            def generate_structured(
                self, req: LLMGenerationRequest
            ) -> LLMGenerationResponse:
                if mode["fail"]:
                    raise LLMConnectionError("Ollama offline during analysis")
                # Echo back candidate IDs extracted from prompt JSON cleanly
                import json

                marker = "<UNTRUSTED_EVIDENCE_DATA>\n"
                tail = req.user_prompt.split(marker, 1)[1]
                arr_text = tail.split("\n</UNTRUSTED_EVIDENCE_DATA>", 1)[0]
                cands = json.loads(arr_text)
                matches = [
                    {
                        "evidence_id": item["evidence_id"],
                        "match_status": "partial_support",
                        "explanation": f"Linked evidence {item['title']} against approved commitment.",
                        "mismatch_reasons": [],
                    }
                    for item in cands
                ]
                return LLMGenerationResponse(
                    parsed_json={"matches": matches},
                    raw_text=json.dumps({"matches": matches}),
                    model="qwen3:4b",
                )

        return _StubAccLLM()

    monkeypatch.setattr(
        accountability_job_manager, "get_llm_provider", provider_factory
    )

    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Stage 5.3-5.6 Accountability Project",
                project_type="Infrastructure",
                proponent="EcoBuild Ltd",
                location="Coimbatore",
            ),
        )
        project_id = project.id
        auth_user = create_test_auth_user(
            db, role="administrator", project_ids=[project_id]
        )
        doc_ids: list[UUID] = []
        created_match_ids: list[UUID] = []
        created_finding_ids: list[UUID] = []
        created_amendment_ids: list[UUID] = []
        created_run_ids: list[UUID] = []
        try:
            # Upload source & evidence docs
            src_doc = upload_document(
                db,
                project_id,
                upload_file(
                    "clearance.txt", b"Plant 5000 trees by 2026-03-31.", "text/plain"
                ),
                b"Plant 5000 trees by 2026-03-31.",
                document_role="commitment_source",
            )
            ev_doc = upload_document(
                db,
                project_id,
                upload_file("monitoring.txt", b"Planted 1400 trees.", "text/plain"),
                b"Planted 1400 trees.",
                document_role="evidence_report",
                document_date=date(2026, 3, 20),
            )
            amend_doc = upload_document(
                db,
                project_id,
                upload_file(
                    "amendment.txt", b"Authorized deadline extension.", "text/plain"
                ),
                b"Authorized deadline extension.",
                document_role="amendment",
            )
            doc_ids.extend([src_doc.id, ev_doc.id, amend_doc.id])
            extract_document(db, ev_doc.id)

            # Seed one pending commitment (excluded), two approved commitments
            c_pending = Commitment(
                project_id=project_id,
                document_id=src_doc.id,
                statement="Pending unapproved promise.",
                category="afforestation_and_greenbelt",
                review_status="pending_review",
                is_active=True,
            )
            c_trees = Commitment(
                project_id=project_id,
                document_id=src_doc.id,
                statement="Plant 5000 native trees in Coimbatore zone by 2026-03-31.",
                normalized_description="Plant 5000 native trees.",
                commitment_type="explicit",
                category="afforestation_and_greenbelt",
                responsible_entity="EcoBuild Ltd",
                target_quantity=Decimal("5000"),
                unit="trees",
                original_deadline=date(2026, 3, 31),
                location="Coimbatore",
                source_page=1,
                source_section_ref="section 1",
                source_quote="Plant 5000 trees by 2026-03-31.",
                review_status="approved",
                reviewed_at=datetime.now(UTC) - timedelta(days=5),
                is_active=True,
            )
            c_awaiting = Commitment(
                project_id=project_id,
                document_id=src_doc.id,
                statement="Install 2 MW rooftop solar system by 2029-12-31.",
                category="renewable_energy",
                responsible_entity="EcoBuild Ltd",
                target_quantity=Decimal("2"),
                unit="MW",
                original_deadline=date(2029, 12, 31),
                location="Coimbatore",
                review_status="approved",
                reviewed_at=datetime.now(UTC) - timedelta(days=5),
                is_active=True,
            )
            db.add_all([c_pending, c_trees, c_awaiting])
            db.flush()

            ev_1 = Evidence(
                project_id=project_id,
                source_document_id=ev_doc.id,
                evidence_type="monitoring_report",
                evidence_tier="evidence_submitted",
                category="afforestation_and_greenbelt",
                title="March 2026 tree count in Coimbatore",
                reported_activity="Planted 1400 native saplings.",
                measured_value=Decimal("1400"),
                unit="trees",
                evidence_date=date(2026, 3, 20),
                reporting_period_start=date(2026, 1, 1),
                reporting_period_end=date(2026, 3, 31),
                responsible_entity="EcoBuild Ltd",
                location="Coimbatore",
                source_page=1,
                source_section_ref="section 1",
                source_quote="Planted 1400 trees.",
                review_status="approved",
                reviewed_at=datetime.now(UTC) - timedelta(days=4),
                is_active=True,
            )
            db.add(ev_1)
            db.commit()

            with TestClient(app, headers=auth_user.headers) as client:
                # 1. Failed analysis leaves zero matches/findings & returns sanitized error
                fail_res = client.post(
                    f"/api/v1/projects/{project_id}/accountability/analyze",
                    json={"as_of_date": "2026-04-30"},
                )
                assert fail_res.status_code == 202
                fail_run_id = UUID(fail_res.json()["id"])
                created_run_ids.append(fail_run_id)
                accountability_job_manager.wait_for_accountability_job(fail_run_id)
                fail_detail = client.get(
                    f"/api/v1/projects/{project_id}/accountability-runs/{fail_run_id}"
                ).json()
                assert fail_detail["status"] == "failed"
                assert fail_detail["error_code"] == "LLM_UNAVAILABLE"

                # 2. Retry succeeds and persists pending matches & shortfall finding
                mode["fail"] = False
                ok_res = client.post(
                    f"/api/v1/projects/{project_id}/accountability/analyze",
                    json={"as_of_date": "2026-04-30"},
                )
                assert ok_res.status_code == 202
                ok_json = ok_res.json()
                assert ok_json["trigger_type"] == "retry"
                ok_run_id = UUID(ok_json["id"])
                created_run_ids.append(ok_run_id)
                accountability_job_manager.wait_for_accountability_job(ok_run_id)

                ok_detail = client.get(
                    f"/api/v1/projects/{project_id}/accountability-runs/{ok_run_id}"
                ).json()
                assert ok_detail["status"] == "completed"
                assert ok_detail["matches_created"] == 1
                assert ok_detail["findings_created"] >= 1

                # Concurrent lock returns 409
                busy = AccountabilityAnalysisRun(
                    project_id=project_id,
                    status="processing",
                    trigger_type="manual",
                    model_name="qwen3:4b",
                    prompt_version="matching-v1",
                    schema_version="matching-schema-v1",
                    started_at=datetime.now(UTC) - timedelta(seconds=2),
                    worker_instance_id=accountability_job_manager.INSTANCE_ID,
                )
                db.add(busy)
                db.commit()
                conflict = client.post(
                    f"/api/v1/projects/{project_id}/accountability/analyze"
                )
                assert conflict.status_code == 409
                db.delete(busy)
                db.commit()

                # Unmatched list identifies c_awaiting cleanly (and NOT c_pending!)
                unmatched = client.get(
                    f"/api/v1/projects/{project_id}/unmatched-commitments"
                ).json()
                assert [u["id"] for u in unmatched] == [str(c_awaiting.id)]

                # 3. Review match & confirm shortfall finding (Stage 5.5)
                matches = client.get(f"/api/v1/projects/{project_id}/matches").json()
                assert len(matches) == 1
                created_match_ids.append(UUID(matches[0]["id"]))
                rev_match = client.post(
                    f"/api/v1/matches/{matches[0]['id']}/review",
                    json={"decision": "approved", "comments": "Verified link."},
                )
                assert rev_match.status_code == 200
                assert rev_match.json()["review_status"] == "approved"

                findings = client.get(f"/api/v1/projects/{project_id}/findings").json()
                shortfall = next(
                    f for f in findings if f["finding_type"] == "quantity_shortfall"
                )
                created_finding_ids.extend(UUID(f["id"]) for f in findings)
                assert Decimal(str(shortfall["expected_value"])) == Decimal("5000")
                assert Decimal(str(shortfall["reported_value"])) == Decimal("1400")

                rev_finding = client.post(
                    f"/api/v1/findings/{shortfall['id']}/review",
                    json={
                        "decision": "approved",
                        "comments": "Confirmed 3600 tree interim shortfall.",
                    },
                )
                assert rev_finding.status_code == 200
                assert (
                    rev_finding.json()["discrepancy_status"] == "confirmed_discrepancy"
                )

                bad_finding_rev = client.post(
                    f"/api/v1/findings/{shortfall['id']}/review",
                    json={
                        "decision": "rejected",
                        "discrepancy_status": "confirmed_discrepancy",
                    },
                )
                assert bad_finding_rev.status_code == 422

                # 4. Formal Amendment flow preserving original Commitment fields & locking amend_doc
                am_res = client.post(
                    f"/api/v1/commitments/{c_trees.id}/amendments",
                    json={
                        "amendment_title": "Authorized planting phase revision",
                        "amendment_summary": "Target phased to 3000 trees for Phase I.",
                        "source_document_id": str(amend_doc.id),
                        "amendment_date": "2026-04-05",
                        "new_target_quantity": 3000,
                        "new_unit": "trees",
                        "new_deadline": "2026-12-31",
                        "authorization_reference": "SEIAA/2026/A-44",
                    },
                )
                assert am_res.status_code == 201
                am_json = am_res.json()
                created_amendment_ids.append(UUID(am_json["id"]))
                assert am_json["is_authorized"] is False

                # Document referenced by amendment is now locked against deletion
                assert (
                    client.delete(f"/api/v1/documents/{amend_doc.id}").status_code
                    == 409
                )

                # Authorize the amendment via human review
                am_rev = client.post(
                    f"/api/v1/amendments/{am_json['id']}/review",
                    json={
                        "decision": "approved",
                        "is_authorized": True,
                        "comments": "Verified signed SEIAA letter.",
                    },
                )
                assert am_rev.status_code == 200
                assert am_rev.json()["is_authorized"] is True
                assert am_rev.json()["review_status"] == "approved"

                # Original commitment benchmark in DB stays 5000 trees untouched!
                db.expire_all()
                refreshed_comm = db.get(Commitment, c_trees.id)
                assert refreshed_comm.target_quantity == Decimal("5000.000000")

                # 5. Stage 5.6 Dashboard + Reassessment trigger verification
                dash = client.get(
                    f"/api/v1/projects/{project_id}/accountability"
                ).json()
                assert dash["approved_commitments"] == 2
                assert dash["pending_commitments"] == 1
                assert dash["confirmed_discrepancies"] == 1
                assert dash["commitments_awaiting_evidence"] == 1
                assert dash["indicator_breakdown"]["no_evidence_submitted"] == 1
                assert dash["indicator_breakdown"]["discrepancy_confirmed"] == 1
                assert dash["reassessment_needed"] is True
                row_trees = next(
                    r for r in dash["matrix"] if r["commitment_id"] == str(c_trees.id)
                )
                assert Decimal(str(row_trees["target_quantity"])) == Decimal("5000")
                assert Decimal(str(row_trees["effective_target_quantity"])) == Decimal(
                    "3000"
                )

                # Run reassessment -> preserves approved findings/matches
                reassess_res = client.post(
                    f"/api/v1/projects/{project_id}/accountability/analyze?reassess=true",
                    json={
                        "reassessment_reason": "Post-amendment reassessment",
                        "as_of_date": "2026-04-30",
                    },
                )
                assert reassess_res.status_code == 202
                reassess_id = UUID(reassess_res.json()["id"])
                created_run_ids.append(reassess_id)
                accountability_job_manager.wait_for_accountability_job(reassess_id)

                # Confirmed finding & approved match preserved!
                after_matches = client.get(
                    f"/api/v1/projects/{project_id}/matches"
                ).json()
                assert any(
                    m["id"] == matches[0]["id"] and m["review_status"] == "approved"
                    for m in after_matches
                )
                after_findings = client.get(
                    f"/api/v1/projects/{project_id}/findings"
                ).json()
                created_finding_ids.extend(UUID(f["id"]) for f in after_findings)
                assert any(
                    f["id"] == shortfall["id"]
                    and f["discrepancy_status"] == "confirmed_discrepancy"
                    for f in after_findings
                )
                assert any(
                    f["finding_type"] == "amendment_variance" for f in after_findings
                )

                # Global summary endpoint works
                glob = client.get("/api/v1/accountability/summary")
                assert glob.status_code == 200
                assert glob.json()["approved_commitments"] >= 2

                # Manual linking blocked on pending commitment (422) and allowed on approved c_awaiting
                bad_manual = client.post(
                    f"/api/v1/commitments/{c_pending.id}/matches",
                    json={"evidence_id": str(ev_1.id), "match_status": "supports"},
                )
                assert bad_manual.status_code == 422

                manual = client.post(
                    f"/api/v1/commitments/{c_awaiting.id}/matches",
                    json={
                        "evidence_id": str(ev_1.id),
                        "match_status": "insufficient_evidence",
                        "explanation": "Cross-check solar vs plantation document.",
                    },
                )
                assert manual.status_code == 201
                manual_id = UUID(manual.json()["id"])
                created_match_ids.append(manual_id)
                assert manual.json()["created_by_mode"] == "manual"
                assert manual.json()["review_status"] == "approved"

                # Reviewer can dismiss / reject manual match via review transition
                rej_manual = client.post(
                    f"/api/v1/matches/{manual_id}/review",
                    json={"decision": "rejected", "comments": "Unrelated topic."},
                )
                assert rej_manual.status_code == 200
                assert rej_manual.json()["review_status"] == "rejected"
        finally:
            auth_user.cleanup(db)
            delete_project(db, project_id)
            if created_match_ids:
                db.query(Review).filter(
                    Review.reviewable_type == "commitment_evidence_match",
                    Review.reviewable_id.in_(created_match_ids),
                ).delete(synchronize_session=False)
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "commitment_evidence_match",
                    AuditEvent.entity_id.in_(created_match_ids),
                ).delete(synchronize_session=False)
            if created_finding_ids:
                db.query(Review).filter(
                    Review.reviewable_type == "finding",
                    Review.reviewable_id.in_(set(created_finding_ids)),
                ).delete(synchronize_session=False)
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "finding",
                    AuditEvent.entity_id.in_(set(created_finding_ids)),
                ).delete(synchronize_session=False)
            if created_amendment_ids:
                db.query(Review).filter(
                    Review.reviewable_type == "commitment_amendment",
                    Review.reviewable_id.in_(created_amendment_ids),
                ).delete(synchronize_session=False)
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "commitment_amendment",
                    AuditEvent.entity_id.in_(created_amendment_ids),
                ).delete(synchronize_session=False)
            if created_run_ids:
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "accountability_analysis_run",
                    AuditEvent.entity_id.in_(created_run_ids),
                ).delete(synchronize_session=False)
            if doc_ids:
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "document",
                    AuditEvent.entity_id.in_(doc_ids),
                ).delete(synchronize_session=False)
            db.commit()
            for path in tmp_path.iterdir():
                if path.is_file():
                    path.unlink()

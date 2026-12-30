"""Stage 4.3 database persistence, concurrency, API, and human review tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
import threading
from uuid import uuid4

from fastapi.testclient import TestClient

from app.ai.base import LLMGenerationRequest, LLMGenerationResponse, LLMHealthStatus
from app.ai.exceptions import LLMConnectionError
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment, CommitmentExtractionRun
from app.models.review import Review
from app.schemas.project import ProjectCreate
from app.services import commitment_job_manager
from app.services.document_service import upload_document
from app.services.extraction_service import extract_document
from app.services.project_service import create_project, delete_project
from tests.auth_helpers import create_test_auth_user
from tests.test_extraction import upload_file


class _StubProvider:
    def __init__(self, handler, model: str = "qwen3:4b") -> None:
        self._handler = handler
        self._model = model

    @property
    def model_name(self) -> str:
        return self._model

    def check_health(self) -> LLMHealthStatus:
        return LLMHealthStatus(
            status="healthy",
            provider="ollama",
            configured_model=self._model,
            model_available=True,
        )

    def generate_structured(
        self, request: LLMGenerationRequest
    ) -> LLMGenerationResponse:
        result = self._handler(request)
        if isinstance(result, Exception):
            raise result
        return LLMGenerationResponse(
            parsed_json=result,
            raw_text=str(result),
            model=self._model,
        )


def _sample_commitment_payload() -> dict:
    return {
        "commitments": [
            {
                "statement": "Plant 5,000 native trees along the northern greenbelt by December 31, 2027.",
                "normalized_description": "Plant 5,000 native trees along the northern greenbelt.",
                "commitment_type": "explicit",
                "category": "afforestation_and_greenbelt",
                "responsible_organization": "Greenfield Mining Ltd",
                "responsible_department": "Environment Cell",
                "target_value": 5000,
                "target_unit": "trees",
                "location": "Northern Greenbelt",
                "deadline": "December 31, 2027",
                "frequency": "once",
                "confidence": 0.94,
                "ambiguous_or_missing": [],
                "source_references": [
                    {
                        "block_ref": "block_1",
                        "page_number": 1,
                        "source_section": "form_feed_page",
                        "source_section_index": 1,
                        "quote": "Plant 5,000 native trees along the northern greenbelt by December 31, 2027.",
                    }
                ],
            },
            {
                "statement": "Maintain at least 80% survival rate of planted saplings for 5 years.",
                "normalized_description": "Maintain 80% sapling survival rate for 5 years.",
                "commitment_type": "conditional",
                "category": "afforestation_and_greenbelt",
                "responsible_organization": "Greenfield Mining Ltd",
                "responsible_department": None,
                "target_value": 80,
                "target_unit": "%",
                "location": "Plantation Zone A",
                "deadline": "within 5 years",
                "frequency": "annual",
                "confidence": 0.87,
                "ambiguous_or_missing": ["responsible_department"],
                "source_references": [
                    {
                        "block_ref": "block_1",
                        "page_number": 1,
                        "source_section": "form_feed_page",
                        "source_section_index": 1,
                        "quote": "Maintain at least 80% survival rate of planted saplings for 5 years.",
                    }
                ],
            },
        ]
    }


def test_end_to_end_extraction_persistence_review_edit_and_filtering(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(
        commitment_job_manager,
        "get_llm_provider",
        lambda: _StubProvider(lambda _req: _sample_commitment_payload()),
    )

    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Phase 4 API Project",
                project_type="Mining",
                proponent="Greenfield Mining Ltd",
                location="Salem",
            ),
        )
        project_id = project.id
        auth_user = create_test_auth_user(
            db, role="administrator", project_ids=[project_id]
        )
        try:
            doc_bytes = (
                "Plant 5,000 native trees along the northern greenbelt by December 31, 2027.\n"
                "Maintain at least 80% survival rate of planted saplings for 5 years."
            ).encode("utf-8")
            unextracted = upload_document(
                db,
                project_id,
                upload_file("raw.txt", doc_bytes, "text/plain"),
                doc_bytes,
            )
            extracted_doc = upload_document(
                db,
                project_id,
                upload_file("clearance.txt", doc_bytes, "text/plain"),
                doc_bytes,
            )
            extract_document(db, extracted_doc.id)

            with TestClient(app, headers=auth_user.headers) as client:
                # Prerequisite check: unextracted document returns 422
                prereq = client.post(
                    f"/api/v1/documents/{unextracted.id}/commitments/extract"
                )
                assert prereq.status_code == 422

                # Missing document returns 404
                missing = client.post(
                    f"/api/v1/documents/{uuid4()}/commitments/extract"
                )
                assert missing.status_code == 404

                # Start AI extraction -> 202 Accepted
                started = client.post(
                    f"/api/v1/documents/{extracted_doc.id}/commitments/extract"
                )
                assert started.status_code == 202
                run = started.json()
                assert run["status"] in {"processing", "completed"}
                commitment_job_manager.wait_for_commitment_job(
                    uuid_from_str := __import__("uuid").UUID(run["id"])
                )

                # Poll completed run & run history
                run_detail = client.get(
                    f"/api/v1/documents/{extracted_doc.id}/commitment-extraction-runs/{uuid_from_str}"
                )
                assert run_detail.status_code == 200
                run_json = run_detail.json()
                assert run_json["status"] == "completed"
                assert run_json["candidate_count"] == 2
                assert run_json["processed_chunks"] == 1

                runs_list = client.get(
                    f"/api/v1/documents/{extracted_doc.id}/commitment-extraction-runs"
                )
                assert runs_list.status_code == 200
                assert len(runs_list.json()) == 1

                # Duplicate non-reextract blocked with 409
                dup = client.post(
                    f"/api/v1/documents/{extracted_doc.id}/commitments/extract"
                )
                assert dup.status_code == 409

                # Document commitments persisted in PostgreSQL
                doc_commitments = client.get(
                    f"/api/v1/documents/{extracted_doc.id}/commitments"
                )
                assert doc_commitments.status_code == 200
                items = doc_commitments.json()
                assert len(items) == 2
                c1_id = items[0]["id"]
                c2_id = items[1]["id"]
                assert items[0]["review_status"] == "pending_review"
                assert items[0]["source_char_start"] == 0

                # Project summary metrics reflect actual DB state
                summary = client.get(
                    f"/api/v1/projects/{project_id}/commitments/summary"
                )
                assert summary.status_code == 200
                assert summary.json()["total_candidates"] == 2
                assert summary.json()["pending_review"] == 2
                assert summary.json()["approved"] == 0

                # Detail endpoint returns immutable snapshot + source_pages
                detail = client.get(f"/api/v1/commitments/{c1_id}")
                assert detail.status_code == 200
                detail_json = detail.json()
                assert detail_json["ai_extraction_snapshot"]["statement"] == (
                    "Plant 5,000 native trees along the northern greenbelt by December 31, 2027."
                )
                assert len(detail_json["source_pages"]) == 1
                assert (
                    "Plant 5,000 native trees"
                    in (detail_json["source_pages"][0]["extracted_text"])
                )

                # Human edit preserves ai_raw_statement and ai_extraction_snapshot
                edited = client.patch(
                    f"/api/v1/commitments/{c1_id}",
                    json={
                        "target_quantity": 5500,
                        "location": "Northern Greenbelt Sector B",
                        "reviewer_notes": "Updated per annexure correction.",
                    },
                )
                assert edited.status_code == 200
                edited_json = edited.json()
                assert Decimal(edited_json["target_quantity"]) == Decimal("5500.000000")
                assert edited_json["location"] == "Northern Greenbelt Sector B"
                assert edited_json["human_edited"] is True
                assert (
                    edited_json["ai_extraction_snapshot"]["target_quantity"]
                    == "5000.000000"
                )

                # Validation rejects blank statement on edit
                bad_edit = client.patch(
                    f"/api/v1/commitments/{c1_id}",
                    json={"statement": "   "},
                )
                assert bad_edit.status_code == 422

                # Human review: approve c1, reject c2
                approved = client.post(
                    f"/api/v1/commitments/{c1_id}/review",
                    json={
                        "decision": "approved",
                        "comments": "Verified against page 1.",
                    },
                )
                assert approved.status_code == 200
                assert approved.json()["review_status"] == "approved"
                assert approved.json()["reviewed_at"] is not None
                assert len(approved.json()["reviews"]) == 1

                rejected = client.post(
                    f"/api/v1/commitments/{c2_id}/review",
                    json={"decision": "rejected", "comments": "Duplicate condition."},
                )
                assert rejected.status_code == 200
                assert rejected.json()["review_status"] == "rejected"

                # Invalid decision rejected
                bad_review = client.post(
                    f"/api/v1/commitments/{c2_id}/review",
                    json={"decision": "invalid"},
                )
                assert bad_review.status_code == 422

                # Project-level filtering & search
                by_status = client.get(
                    f"/api/v1/projects/{project_id}/commitments?review_status=approved"
                )
                assert by_status.status_code == 200
                assert [row["id"] for row in by_status.json()] == [c1_id]

                by_location = client.get(
                    f"/api/v1/projects/{project_id}/commitments?location=Sector%20B"
                )
                assert [row["id"] for row in by_location.json()] == [c1_id]

                by_deadline = client.get(
                    f"/api/v1/projects/{project_id}/commitments?deadline_before=2028-01-01&deadline_after=2027-01-01"
                )
                assert [row["id"] for row in by_deadline.json()] == [c1_id]

                # Explicit re-extraction preserves human-approved/rejected commitments
                reextracted = client.post(
                    f"/api/v1/documents/{extracted_doc.id}/commitments/extract?reextract=true"
                )
                assert reextracted.status_code == 202
                commitment_job_manager.wait_for_commitment_job(
                    __import__("uuid").UUID(reextracted.json()["id"])
                )

                # Updated summary reflects new counts
                updated_summary = client.get(
                    f"/api/v1/projects/{project_id}/commitments/summary"
                ).json()
                assert updated_summary["approved"] == 1
                assert updated_summary["rejected"] == 1
                assert updated_summary["pending_review"] == 2
                assert updated_summary["total_candidates"] == 4

                # AuditEvents were persisted for edit & reviews
                db.expire_all()
                audits = (
                    db.query(AuditEvent)
                    .filter(AuditEvent.entity_type == "commitment")
                    .all()
                )
                assert any(a.action == "commitment.edited" for a in audits)
                assert any(a.action == "commitment.review.approved" for a in audits)
                assert (
                    db.query(Review)
                    .filter(Review.reviewable_type == "commitment")
                    .count()
                    >= 2
                )
        finally:
            auth_user.cleanup(db)
            test_commitment_ids = [
                row[0]
                for row in db.query(Commitment.id)
                .filter(Commitment.project_id == project_id)
                .all()
            ]
            delete_project(db, project_id)
            if test_commitment_ids:
                db.query(Review).filter(
                    Review.reviewable_type == "commitment",
                    Review.reviewable_id.in_(test_commitment_ids),
                ).delete(synchronize_session=False)
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "commitment",
                    AuditEvent.entity_id.in_(test_commitment_ids),
                ).delete(synchronize_session=False)
                db.commit()
            for path in tmp_path.iterdir():
                path.unlink()


def test_failed_extraction_persists_no_commitments_sanitizes_error_and_allows_retry(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    should_fail = {"flag": True}

    def provider_factory():
        if should_fail["flag"]:
            return _StubProvider(
                lambda _req: LLMConnectionError(
                    "Internal detail C:\\secret\\path connection failed"
                )
            )
        return _StubProvider(lambda _req: _sample_commitment_payload())

    monkeypatch.setattr(commitment_job_manager, "get_llm_provider", provider_factory)

    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Failure and retry project",
                project_type="Solar",
                proponent="SunPower Synthetic",
                location="Madurai",
            ),
        )
        project_id = project.id
        auth_user = create_test_auth_user(
            db, role="administrator", project_ids=[project_id]
        )
        try:
            doc_bytes = (
                "Plant 5,000 native trees along the northern greenbelt by December 31, 2027.\n"
                "Maintain at least 80% survival rate of planted saplings for 5 years."
            ).encode("utf-8")
            doc = upload_document(
                db,
                project_id,
                upload_file("fail_retry.txt", doc_bytes, "text/plain"),
                doc_bytes,
            )
            extract_document(db, doc.id)

            with TestClient(app, headers=auth_user.headers) as client:
                failed_start = client.post(
                    f"/api/v1/documents/{doc.id}/commitments/extract"
                )
                assert failed_start.status_code == 202
                failed_run_id = __import__("uuid").UUID(failed_start.json()["id"])
                commitment_job_manager.wait_for_commitment_job(failed_run_id)

                failed_run = client.get(
                    f"/api/v1/documents/{doc.id}/commitment-extraction-runs/{failed_run_id}"
                ).json()
                assert failed_run["status"] == "failed"
                assert failed_run["candidate_count"] == 0
                assert "C:\\secret\\path" not in (failed_run["error"] or "")
                assert "Ollama" in (failed_run["error"] or "")
                assert (
                    client.get(f"/api/v1/documents/{doc.id}/commitments").json() == []
                )

                summary = client.get(
                    f"/api/v1/projects/{project_id}/commitments/summary"
                ).json()
                assert summary["failed_extraction_jobs"] == 1
                assert summary["total_candidates"] == 0

                # Retry after failure succeeds without ?reextract=true
                should_fail["flag"] = False
                retry_start = client.post(
                    f"/api/v1/documents/{doc.id}/commitments/extract"
                )
                assert retry_start.status_code == 202
                retry_run = retry_start.json()
                assert retry_run["trigger_type"] == "retry"
                commitment_job_manager.wait_for_commitment_job(
                    __import__("uuid").UUID(retry_run["id"])
                )
                assert (
                    len(client.get(f"/api/v1/documents/{doc.id}/commitments").json())
                    == 2
                )
        finally:
            auth_user.cleanup(db)
            test_commitment_ids = [
                row[0]
                for row in db.query(Commitment.id)
                .filter(Commitment.project_id == project_id)
                .all()
            ]
            delete_project(db, project_id)
            if test_commitment_ids:
                db.query(Review).filter(
                    Review.reviewable_type == "commitment",
                    Review.reviewable_id.in_(test_commitment_ids),
                ).delete(synchronize_session=False)
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "commitment",
                    AuditEvent.entity_id.in_(test_commitment_ids),
                ).delete(synchronize_session=False)
                db.commit()
            for path in tmp_path.iterdir():
                path.unlink()


def test_concurrent_extraction_conflict_and_stale_run_recovery(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    entered = threading.Event()
    release = threading.Event()

    def slow_handler(_req: LLMGenerationRequest) -> dict:
        entered.set()
        release.wait(timeout=5)
        return {"commitments": []}

    monkeypatch.setattr(
        commitment_job_manager,
        "get_llm_provider",
        lambda: _StubProvider(slow_handler),
    )

    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Concurrency project",
                project_type="Wind",
                proponent="Breeze Corp",
                location="Coimbatore",
            ),
        )
        project_id = project.id
        auth_user = create_test_auth_user(
            db, role="administrator", project_ids=[project_id]
        )
        try:
            doc = upload_document(
                db,
                project_id,
                upload_file(
                    "conc.txt", b"Maintain ambient noise below 55 dB(A).", "text/plain"
                ),
                b"Maintain ambient noise below 55 dB(A).",
            )
            extract_document(db, doc.id)

            with TestClient(app, headers=auth_user.headers) as client:
                first = client.post(f"/api/v1/documents/{doc.id}/commitments/extract")
                assert first.status_code == 202
                assert entered.wait(timeout=5)

                # Simultaneous request returns 409 Conflict
                second = client.post(f"/api/v1/documents/{doc.id}/commitments/extract")
                assert second.status_code == 409

                release.set()
                commitment_job_manager.wait_for_commitment_job(
                    __import__("uuid").UUID(first.json()["id"])
                )

                # Simulate an abandoned processing run from a dead worker instance
                orphan = CommitmentExtractionRun(
                    document_id=doc.id,
                    status="processing",
                    trigger_type="manual",
                    model_name="qwen3:4b",
                    prompt_version="v1",
                    schema_version="v1",
                    started_at=datetime.now(UTC) - timedelta(minutes=10),
                    worker_instance_id="dead-instance-id",
                )
                db.add(orphan)
                db.commit()

                recover_resp = client.post(
                    f"/api/v1/documents/{doc.id}/commitments/extract?reextract=true"
                )
                assert recover_resp.status_code == 409
                db.expire_all()
                refreshed_orphan = db.get(CommitmentExtractionRun, orphan.id)
                assert refreshed_orphan.status == "failed"
                assert db.query(Commitment).filter_by(document_id=doc.id).count() == 0
        finally:
            release.set()
            auth_user.cleanup(db)
            delete_project(db, project_id)
            for path in tmp_path.iterdir():
                path.unlink()

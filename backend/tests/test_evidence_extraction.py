"""Stage 5.2 tests: bounded AI evidence extraction, validation, provenance, persistence, and review."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.ai.base import LLMGenerationRequest, LLMGenerationResponse, LLMHealthStatus
from app.ai.exceptions import LLMConnectionError
from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.audit_event import AuditEvent
from app.models.evidence import EvidenceExtractionRun
from app.models.review import Review
from app.schemas.project import ProjectCreate
from app.services import evidence_job_manager
from app.services.document_service import upload_document
from app.services.evidence_extraction_engine import (
    _deduplicate_evidence,
    run_evidence_extraction_engine,
)
from app.services.extraction_service import extract_document
from app.services.project_service import create_project, delete_project
from tests.auth_helpers import create_test_auth_user
from tests.test_extraction import upload_file


@dataclass
class _FakePage:
    id: UUID
    document_id: UUID
    extraction_run_id: UUID | None
    page_number: int
    extracted_text: str
    source_section: str | None = "form_feed_page"
    source_section_index: int | None = 1


class _StubEvidenceProvider:
    def __init__(self, handler, model: str = "qwen3:4b") -> None:
        self._handler = handler
        self._model = model
        self.calls: list[LLMGenerationRequest] = []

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
        self.calls.append(request)
        payload = self._handler(request, len(self.calls) - 1)
        if isinstance(payload, Exception):
            raise payload
        return LLMGenerationResponse(
            parsed_json=payload,
            raw_text=str(payload),
            model=self._model,
        )


def test_evidence_engine_empty_and_zero_items() -> None:
    doc_id = uuid4()
    run_id = uuid4()
    empty_pages = [
        _FakePage(
            id=uuid4(),
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=1,
            extracted_text="  \n\t ",
        )
    ]
    provider = _StubEvidenceProvider(lambda _req, _idx: {"evidence_items": []})
    empty_result = run_evidence_extraction_engine(
        document_id=doc_id,
        document_filename="empty.txt",
        document_extraction_run_id=run_id,
        pages=empty_pages,
        llm_provider=provider,
    )
    assert empty_result.status == "completed"
    assert empty_result.chunk_count == 0
    assert empty_result.candidates == []
    assert provider.calls == []

    non_empty_pages = [
        _FakePage(
            id=uuid4(),
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=1,
            extracted_text="This cover sheet lists table of contents only.",
        )
    ]
    zero_result = run_evidence_extraction_engine(
        document_id=doc_id,
        document_filename="toc.txt",
        document_extraction_run_id=run_id,
        pages=non_empty_pages,
        llm_provider=provider,
    )
    assert zero_result.status == "completed"
    assert zero_result.chunk_count == 1
    assert zero_result.candidates == []


def test_evidence_engine_tiers_normalization_source_rejection_and_overlap_dedup() -> (
    None
):
    doc_id = uuid4()
    run_id = uuid4()
    page1_id = uuid4()
    page2_id = uuid4()
    text1 = (
        "Q1 Contractor Log: Initiated sapling nursery preparation across Zone A with boundary fencing "
        "and topsoil conservation along all plantation rows prior to field certification.\n"
        "Field Inspection Certificate: 1200 saplings surviving over 2.5 ha with third-party audit completed."
    )
    text2 = (
        "Laboratory analysis verified effluent BOD at 18 mg/L on 2026-03-20 across outlet compliance stations "
        "operated continuously throughout the quarterly monitoring campaign."
    )
    pages = [
        _FakePage(
            id=page1_id,
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=1,
            extracted_text=text1,
        ),
        _FakePage(
            id=page2_id,
            document_id=doc_id,
            extraction_run_id=run_id,
            page_number=2,
            extracted_text=text2,
        ),
    ]

    def handler(_req: LLMGenerationRequest, call_idx: int) -> dict:
        if call_idx == 0:
            return {
                "evidence_items": [
                    {
                        "title": "Nursery preparation initiated",
                        "description": "Self-reported nursery work.",
                        "reported_activity": "Initiated sapling nursery preparation across Zone A.",
                        "evidence_type": "activity_log",
                        "evidence_tier": "activity_reported",
                        "category": "afforestation_and_greenbelt",
                        "responsible_organization": "Greenfield Contractor",
                        "measured_value": None,
                        "unit": None,
                        "evidence_date": "Q1 2026",
                        "reporting_period_start": "2026-06-01",
                        "reporting_period_end": "2026-01-01",  # Inverted -> cleared deterministically
                        "location": "Zone A",
                        "confidence": 0.72,
                        "ambiguous_or_missing": ["survival outcome"],
                        "source_references": [
                            {
                                "block_ref": "block_1",
                                "page_number": 1,
                                "source_section": "form_feed_page",
                                "source_section_index": 1,
                                "quote": "Initiated sapling nursery preparation across Zone A",
                            }
                        ],
                    },
                    {
                        "title": "Plantation coverage audit",
                        "description": "Third-party field inspection across plantation area.",
                        "reported_activity": "Audit confirmed plantation footprint.",
                        "evidence_type": "audit_certificate",
                        "evidence_tier": "outcome_verified",
                        "category": "afforestation_and_greenbelt",
                        "responsible_organization": "EcoAudit Labs",
                        "measured_value": 2.5,
                        "unit": "ha",
                        "evidence_date": "2026-03-15",
                        "reporting_period_start": "2026-01-01",
                        "reporting_period_end": "2026-03-31",
                        "location": "Zone A",
                        "confidence": 0.91,
                        "ambiguous_or_missing": [],
                        "source_references": [
                            {
                                "block_ref": "block_1",
                                "page_number": 1,
                                "source_section": "form_feed_page",
                                "source_section_index": 1,
                                "quote": "2.5 ha with third-party audit completed.",
                            }
                        ],
                    },
                    {
                        "title": "Fabricated page hallucination",
                        "description": "Should be rejected by provenance validator.",
                        "reported_activity": "None",
                        "evidence_type": "monitoring_report",
                        "evidence_tier": "evidence_submitted",
                        "category": "water_pollution_prevention",
                        "measured_value": 5,
                        "unit": "mg/l",
                        "evidence_date": "2026-03-10",
                        "confidence": 0.5,
                        "source_references": [
                            {
                                "block_ref": "block_99",
                                "page_number": 99,
                                "source_section": "form_feed_page",
                                "source_section_index": 99,
                                "quote": "Nonexistent quote",
                            }
                        ],
                    },
                ]
            }
        # Second chunk repeats Plantation coverage audit AND extracts BOD lab reading
        return {
            "evidence_items": [
                {
                    "title": "Plantation coverage audit",
                    "description": "Duplicate entry from chunk overlap.",
                    "reported_activity": "Audit confirmed plantation footprint.",
                    "evidence_type": "audit_certificate",
                    "evidence_tier": "outcome_verified",
                    "category": "afforestation_and_greenbelt",
                    "responsible_organization": "EcoAudit Labs",
                    "measured_value": "2.5",
                    "unit": "hectares",
                    "evidence_date": "2026-03-15",
                    "reporting_period_start": "2026-01-01",
                    "reporting_period_end": "2026-03-31",
                    "location": "Zone A",
                    "confidence": 0.96,
                    "source_references": [
                        {
                            "block_ref": "block_1",
                            "page_number": 1,
                            "source_section": "form_feed_page",
                            "source_section_index": 1,
                            "quote": "2.5 ha with third-party audit completed.",
                        }
                    ],
                },
                {
                    "title": "Treated effluent BOD analysis",
                    "description": "Lab analysis confirmed BOD concentration.",
                    "reported_activity": "Sample analyzed for BOD.",
                    "evidence_type": "lab_analysis",
                    "evidence_tier": "evidence_submitted",
                    "category": "water_pollution_prevention",
                    "responsible_organization": "State Lab",
                    "measured_value": 18,
                    "unit": "mg/l",
                    "evidence_date": "2026-03-20",
                    "confidence": 0.93,
                    "source_references": [
                        {
                            "block_ref": "block_2",
                            "page_number": 2,
                            "source_section": "form_feed_page",
                            "source_section_index": 1,
                            "quote": "Laboratory analysis verified effluent BOD at 18 mg/L on 2026-03-20",
                        }
                    ],
                },
            ]
        }

    provider = _StubEvidenceProvider(handler)
    result = run_evidence_extraction_engine(
        document_id=doc_id,
        document_filename="q1_monitoring.txt",
        document_extraction_run_id=run_id,
        pages=pages,
        llm_provider=provider,
        document_date=date(2026, 4, 2),
        chunk_size_chars=500,
        chunk_overlap_chars=120,
    )
    assert result.status == "completed"
    assert result.rejected_candidates_count == 1
    assert result.deduplicated_count == 1
    assert len(result.candidates) == 3

    tiers = {c.title: c.evidence_tier for c in result.candidates}
    assert tiers == {
        "Nursery preparation initiated": "activity_reported",
        "Plantation coverage audit": "outcome_verified",
        "Treated effluent BOD analysis": "evidence_submitted",
    }
    nursery = next(
        c for c in result.candidates if c.title == "Nursery preparation initiated"
    )
    assert nursery.evidence_date == date(2026, 4, 2)
    assert nursery.reporting_period_start is None
    assert nursery.reporting_period_end is None
    assert "invalid_reporting_period_cleared" in nursery.validation_flags
    assert "activity_only_no_outcome_verification" in nursery.validation_flags

    plantation = next(
        c for c in result.candidates if c.title == "Plantation coverage audit"
    )
    assert plantation.unit == "hectares"
    assert plantation.measured_value == Decimal("2.500000")
    assert plantation.confidence == Decimal("0.9600")

    bod = next(
        c for c in result.candidates if c.title == "Treated effluent BOD analysis"
    )
    assert bod.unit == "mg/L"
    assert bod.source_page == 2
    assert bod.document_page_id == page2_id

    # Different evidence_tier with same title must not collapse into one item
    tier_alt = plantation.model_copy(update={"evidence_tier": "activity_reported"})
    kept, removed = _deduplicate_evidence([plantation, tier_alt])
    assert len(kept) == 2
    assert removed == 0


def test_evidence_extraction_api_persistence_retry_edit_assessment_review_and_reextract(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))

    mode = {"fail": True}

    def provider_factory():
        def handler(_req: LLMGenerationRequest) -> dict:
            if mode["fail"]:
                raise LLMConnectionError("Ollama temporarily down")
            return {
                "evidence_items": [
                    {
                        "title": "Q1 native sapling planting",
                        "description": "1,400 native saplings planted along northern boundary.",
                        "reported_activity": "Planted 1,400 native saplings in Q1 2026.",
                        "evidence_type": "monitoring_report",
                        "evidence_tier": "evidence_submitted",
                        "category": "afforestation_and_greenbelt",
                        "responsible_organization": "Greenfield Environment Cell",
                        "measured_value": 1400,
                        "unit": "saplings",
                        "evidence_date": "2026-04-02",
                        "reporting_period_start": "2026-01-01",
                        "reporting_period_end": "2026-03-31",
                        "reporting_period_label": "Q1 2026",
                        "location": "Northern Greenbelt",
                        "confidence": 0.92,
                        "ambiguous_or_missing": ["survival rate not yet measured"],
                        "source_references": [
                            {
                                "block_ref": "block_1",
                                "page_number": 1,
                                "source_section": "form_feed_page",
                                "source_section_index": 1,
                                "quote": "Planted 1,400 native saplings in Northern Greenbelt during Q1 2026.",
                            }
                        ],
                    },
                    {
                        "title": "Rainwater pit excavation activity",
                        "description": "Contractor started excavating recharge pits.",
                        "reported_activity": "Contractor initiated recharge pit excavation.",
                        "evidence_type": "activity_log",
                        "evidence_tier": "activity_reported",
                        "category": "water_conservation",
                        "responsible_organization": "Site Civil Team",
                        "measured_value": None,
                        "unit": None,
                        "evidence_date": "2026-03-28",
                        "location": "South Block",
                        "confidence": 0.81,
                        "ambiguous_or_missing": ["storage capacity in kL"],
                        "source_references": [
                            {
                                "block_ref": "block_1",
                                "page_number": 1,
                                "source_section": "form_feed_page",
                                "source_section_index": 1,
                                "quote": "Contractor initiated recharge pit excavation in South Block.",
                            }
                        ],
                    },
                ]
            }

        class _ApiStub:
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
                res = handler(req)
                return LLMGenerationResponse(
                    parsed_json=res, raw_text=str(res), model="qwen3:4b"
                )

        return _ApiStub()

    monkeypatch.setattr(evidence_job_manager, "get_llm_provider", provider_factory)

    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Stage 5.2 API Project",
                project_type="Mining",
                proponent="Greenfield Corp",
                location="Salem",
            ),
        )
        project_id = project.id
        auth_user = create_test_auth_user(
            db, role="administrator", project_ids=[project_id]
        )
        doc_ids: list[UUID] = []
        evidence_ids: list[UUID] = []
        assessment_ids: list[UUID] = []
        try:
            doc_bytes = (
                "Planted 1,400 native saplings in Northern Greenbelt during Q1 2026.\n"
                "Contractor initiated recharge pit excavation in South Block."
            ).encode("utf-8")
            unextracted = upload_document(
                db,
                project_id,
                upload_file("raw_ev.txt", doc_bytes, "text/plain"),
                doc_bytes,
                document_role="evidence_report",
            )
            doc_ids.append(unextracted.id)

            ev_doc = upload_document(
                db,
                project_id,
                upload_file("q1_report.txt", doc_bytes, "text/plain"),
                doc_bytes,
                document_role="evidence_report",
                document_date=date(2026, 4, 2),
                reporting_period_start=date(2026, 1, 1),
                reporting_period_end=date(2026, 3, 31),
            )
            doc_ids.append(ev_doc.id)
            extract_document(db, ev_doc.id)

            with TestClient(app, headers=auth_user.headers) as client:
                # Prerequisite check -> 422 on unextracted doc
                prereq = client.post(
                    f"/api/v1/documents/{unextracted.id}/evidence/extract"
                )
                assert prereq.status_code == 422

                # 1. Failed extraction leaves zero persisted Evidence rows
                fail_res = client.post(
                    f"/api/v1/documents/{ev_doc.id}/evidence/extract"
                )
                assert fail_res.status_code == 202
                fail_run_id = UUID(fail_res.json()["id"])
                evidence_job_manager.wait_for_evidence_job(fail_run_id)

                fail_detail = client.get(
                    f"/api/v1/documents/{ev_doc.id}/evidence-extraction-runs/{fail_run_id}"
                ).json()
                assert fail_detail["status"] == "failed"
                assert fail_detail["error_code"] == "LLM_UNAVAILABLE"
                assert (
                    client.get(f"/api/v1/documents/{ev_doc.id}/evidence").json() == []
                )

                # 2. Retry after failure -> trigger_type == "retry", succeeds
                mode["fail"] = False
                retry_res = client.post(
                    f"/api/v1/documents/{ev_doc.id}/evidence/extract"
                )
                assert retry_res.status_code == 202
                retry_run_json = retry_res.json()
                assert retry_run_json["trigger_type"] == "retry"
                retry_run_id = UUID(retry_run_json["id"])
                evidence_job_manager.wait_for_evidence_job(retry_run_id)

                runs_hist = client.get(
                    f"/api/v1/documents/{ev_doc.id}/evidence-extraction-runs"
                ).json()
                assert len(runs_hist) == 2
                assert runs_hist[0]["status"] == "completed"
                assert runs_hist[0]["candidate_count"] == 2

                # 3. Duplicate non-reextract rejected with 409
                dup = client.post(f"/api/v1/documents/{ev_doc.id}/evidence/extract")
                assert dup.status_code == 409

                # 4. Concurrent active processing run rejected with 409
                busy_run = EvidenceExtractionRun(
                    document_id=ev_doc.id,
                    status="processing",
                    trigger_type="manual",
                    model_name="qwen3:4b",
                    prompt_version="v1",
                    schema_version="v1",
                    started_at=datetime.now(UTC) - timedelta(seconds=2),
                    worker_instance_id=evidence_job_manager.INSTANCE_ID,
                )
                db.add(busy_run)
                db.commit()
                concurrent = client.post(
                    f"/api/v1/documents/{ev_doc.id}/evidence/extract?reextract=true"
                )
                assert concurrent.status_code == 409
                db.delete(busy_run)
                db.commit()

                # 5. Filter project evidence by evidence_tier
                proj_ev = client.get(
                    f"/api/v1/projects/{project_id}/evidence?evidence_tier=evidence_submitted"
                ).json()
                assert len(proj_ev) == 1
                sapling_ev = proj_ev[0]
                sapling_id = sapling_ev["id"]
                evidence_ids = [
                    UUID(row["id"])
                    for row in client.get(
                        f"/api/v1/documents/{ev_doc.id}/evidence"
                    ).json()
                ]
                assert len(evidence_ids) == 2

                # 6. Edit evidence while preserving immutable AI snapshot
                patched = client.patch(
                    f"/api/v1/evidence/{sapling_id}",
                    json={
                        "measured_value": 1350,
                        "unit": "trees",
                        "evidence_tier": "outcome_verified",
                    },
                )
                assert patched.status_code == 200
                patched_json = patched.json()
                assert patched_json["human_edited"] is True
                assert Decimal(str(patched_json["measured_value"])) == Decimal("1350")
                assert patched_json["unit"] == "trees"
                assert patched_json["evidence_tier"] == "outcome_verified"
                assert (
                    patched_json["ai_extraction_snapshot"]["evidence_tier"]
                    == "evidence_submitted"
                )
                assert Decimal(
                    str(patched_json["ai_extraction_snapshot"]["measured_value"])
                ) == Decimal("1400")
                assert len(patched_json["source_pages"]) == 1

                # 7. Attach activity-vs-outcome EvidenceAssessment and review it
                assess_res = client.post(
                    f"/api/v1/evidence/{sapling_id}/assessments",
                    json={
                        "assessment_level": "output",
                        "status": "partially_supported",
                        "what_it_supports": "Confirms 1,350 trees planted.",
                        "what_it_does_not_establish": "Does not verify long-term survival.",
                        "limitations": "Needs 1-year survival follow-up.",
                        "confidence": 0.88,
                        "review_recommendation": "approve_with_followup",
                    },
                )
                assert assess_res.status_code == 201
                assess_id = assess_res.json()["id"]
                assessment_ids.append(UUID(assess_id))

                assess_rev = client.post(
                    f"/api/v1/assessments/{assess_id}/review",
                    json={"decision": "approved", "comments": "Verified output level."},
                )
                assert assess_rev.status_code == 200
                assert assess_rev.json()["review_status"] == "approved"

                # 8. Review evidence -> approved, persists Review & AuditEvent, locks source document
                reviewed = client.post(
                    f"/api/v1/evidence/{sapling_id}/review",
                    json={
                        "decision": "approved",
                        "comments": "Matches signed tally sheet.",
                    },
                )
                assert reviewed.status_code == 200
                assert reviewed.json()["review_status"] == "approved"
                assert len(reviewed.json()["reviews"]) == 1

                doc_meta = client.get(f"/api/v1/documents/{ev_doc.id}").json()
                assert doc_meta["is_locked"] is True

                # 9. Explicit re-extraction supersedes pending_review items while preserving approved items!
                reex = client.post(
                    f"/api/v1/documents/{ev_doc.id}/evidence/extract?reextract=true"
                )
                assert reex.status_code == 202
                reex_run_id = UUID(reex.json()["id"])
                evidence_job_manager.wait_for_evidence_job(reex_run_id)

                all_ev_after = client.get(
                    f"/api/v1/documents/{ev_doc.id}/evidence?include_superseded=true"
                ).json()
                active_ev = [e for e in all_ev_after if e["is_active"]]
                superseded_ev = [e for e in all_ev_after if not e["is_active"]]
                # 1 preserved approved + 2 newly extracted = 3 active; 1 old pending_review superseded
                assert len(active_ev) == 3
                assert len(superseded_ev) == 1
                assert any(
                    e["id"] == sapling_id and e["review_status"] == "approved"
                    for e in active_ev
                )
                evidence_ids = [UUID(e["id"]) for e in all_ev_after]
        finally:
            auth_user.cleanup(db)
            delete_project(db, project_id)
            if doc_ids:
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "document",
                    AuditEvent.entity_id.in_(doc_ids),
                ).delete(synchronize_session=False)
            if evidence_ids:
                db.query(Review).filter(
                    Review.reviewable_type == "evidence",
                    Review.reviewable_id.in_(evidence_ids),
                ).delete(synchronize_session=False)
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "evidence",
                    AuditEvent.entity_id.in_(evidence_ids),
                ).delete(synchronize_session=False)
            if assessment_ids:
                db.query(Review).filter(
                    Review.reviewable_type == "evidence_assessment",
                    Review.reviewable_id.in_(assessment_ids),
                ).delete(synchronize_session=False)
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "evidence_assessment",
                    AuditEvent.entity_id.in_(assessment_ids),
                ).delete(synchronize_session=False)
            db.commit()
            for path in tmp_path.iterdir():
                if path.is_file():
                    path.unlink()

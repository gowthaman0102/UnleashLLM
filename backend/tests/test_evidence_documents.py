"""Stage 5.1 tests: evidence document upload metadata, filtering, and verification lock protection."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.session import SessionLocal
from app.main import app
from app.models.audit_event import AuditEvent
from app.models.evidence import Evidence
from app.schemas.project import ProjectCreate
from app.services.project_service import create_project, delete_project
from tests.auth_helpers import create_test_auth_user


def test_evidence_document_metadata_filtering_and_lock_protection(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Stage 5.1 Evidence Docs",
                project_type="Mining",
                proponent="Synthetic Corp",
                location="Salem",
            ),
        )
        project_id = project.id
        auth_user = create_test_auth_user(
            db, role="administrator", project_ids=[project_id]
        )
        doc_ids: list[UUID] = []
        try:
            with TestClient(app, headers=auth_user.headers) as client:
                # Invalid reporting period rejected
                bad_period = client.post(
                    f"/api/v1/projects/{project_id}/documents",
                    files={"file": ("report.txt", b"Q1 monitoring", "text/plain")},
                    data={
                        "document_role": "evidence_report",
                        "reporting_period_start": "2026-06-30",
                        "reporting_period_end": "2026-01-01",
                    },
                )
                assert bad_period.status_code == 422

                # Valid evidence document upload with metadata
                ev_res = client.post(
                    f"/api/v1/projects/{project_id}/documents",
                    files={
                        "file": (
                            "q1_monitoring.txt",
                            b"Planted 1200 trees in Q1 2026.",
                            "text/plain",
                        )
                    },
                    data={
                        "document_role": "evidence_report",
                        "document_date": "2026-04-05",
                        "reporting_period_start": "2026-01-01",
                        "reporting_period_end": "2026-03-31",
                        "description": "Q1 compliance monitoring report",
                    },
                )
                assert ev_res.status_code == 201
                ev_doc = ev_res.json()
                doc_ids.append(UUID(ev_doc["id"]))
                assert ev_doc["document_role"] == "evidence_report"
                assert ev_doc["document_date"] == "2026-04-05"
                assert ev_doc["reporting_period_start"] == "2026-01-01"
                assert ev_doc["reporting_period_end"] == "2026-03-31"
                assert ev_doc["description"] == "Q1 compliance monitoring report"
                assert ev_doc["is_locked"] is False

                # Valid disposable general document
                gen_res = client.post(
                    f"/api/v1/projects/{project_id}/documents",
                    files={"file": ("draft.txt", b"Draft note", "text/plain")},
                    data={"document_role": "general"},
                )
                assert gen_res.status_code == 201
                gen_doc_id = gen_res.json()["id"]
                doc_ids.append(UUID(gen_doc_id))

                # Filter by document_role
                only_ev = client.get(
                    f"/api/v1/projects/{project_id}/documents?document_role=evidence_report"
                )
                assert only_ev.status_code == 200
                assert [d["id"] for d in only_ev.json()] == [ev_doc["id"]]

                # Update metadata on unlocked document
                patched = client.patch(
                    f"/api/v1/documents/{ev_doc['id']}/metadata",
                    json={"description": "Q1 verified monitoring submission"},
                )
                assert patched.status_code == 200
                assert (
                    patched.json()["description"] == "Q1 verified monitoring submission"
                )

                # Delete unlocked document succeeds and cleans file
                deleted = client.delete(f"/api/v1/documents/{gen_doc_id}")
                assert deleted.status_code == 204
                assert len(list(tmp_path.iterdir())) == 1

                # Attach verified evidence referencing ev_doc -> document becomes locked!
                ev_row = Evidence(
                    project_id=project_id,
                    source_document_id=UUID(ev_doc["id"]),
                    evidence_type="monitoring_report",
                    title="Q1 tree planting",
                    evidence_date=date(2026, 4, 5),
                    review_status="approved",
                )
                db.add(ev_row)
                db.commit()

                locked_detail = client.get(f"/api/v1/documents/{ev_doc['id']}").json()
                assert locked_detail["is_locked"] is True
                assert "verified" in (locked_detail["lock_reason"] or "").lower()

                blocked_patch = client.patch(
                    f"/api/v1/documents/{ev_doc['id']}/metadata",
                    json={"description": "Tamper attempt"},
                )
                assert blocked_patch.status_code == 409

                blocked_del = client.delete(f"/api/v1/documents/{ev_doc['id']}")
                assert blocked_del.status_code == 409
                assert len(list(tmp_path.iterdir())) == 1
        finally:
            auth_user.cleanup(db)
            delete_project(db, project_id)
            if doc_ids:
                db.query(AuditEvent).filter(
                    AuditEvent.entity_type == "document",
                    AuditEvent.entity_id.in_(doc_ids),
                ).delete(synchronize_session=False)
                db.commit()
            for path in tmp_path.iterdir():
                path.unlink()

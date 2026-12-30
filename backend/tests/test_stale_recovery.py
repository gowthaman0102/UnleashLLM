"""Stale extraction recovery tests."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
import shutil
import threading
import time
from uuid import uuid4

from fastapi import HTTPException

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.document import Document, DocumentExtractionRun, DocumentPage
from app.schemas.project import ProjectCreate
from app.services.document_service import upload_document
from app.services.extraction_service import extract_document
from app.services.project_service import create_project, delete_project
from app.services.worker_registry import write_registry
from tests.test_extraction import upload_file


def test_stale_recovery_requires_stopped_worker_and_retry(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Stale recovery",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            content = b"hello"
            document = upload_document(
                db,
                project.id,
                upload_file("x.txt", content, "text/plain"),
                content,
            )
            worker_token = uuid4().hex
            run = DocumentExtractionRun(
                document_id=document.id,
                status="processing",
                extraction_method="txt",
                method_version="utf8-1",
                started_at=datetime.now(UTC)
                - timedelta(
                    seconds=settings.extraction_timeout_seconds
                    + settings.extraction_stale_grace_seconds
                    + 1
                ),
                trigger_type="manual",
                worker_token=worker_token,
            )
            document.status = "processing"
            db.add(run)
            db.commit()
            write_registry(
                run.id,
                worker_token,
                999999,
                "missing-process",
                999998,
                "missing-supervisor",
                999997,
                tmp_path,
            )
            try:
                extract_document(db, document.id)
            except HTTPException as exc:
                assert exc.status_code == 409
            else:
                raise AssertionError("stale recovery should return conflict")
            db.refresh(run)
            assert run.status == "failed"
            assert run.error == "Abandoned extraction worker stopped; run recovered."
            assert document.status == "failed"
            retry = extract_document(db, document.id)
            assert retry.status == "processed"
            runs = (
                db.query(DocumentExtractionRun)
                .filter_by(document_id=document.id)
                .order_by(DocumentExtractionRun.created_at.asc())
                .all()
            )
            assert len(runs) == 2
            assert runs[0].status == "failed"
            assert runs[1].status == "processed"
        finally:
            delete_project(db, project.id)
            shutil.rmtree(tmp_path, ignore_errors=True)


def test_late_result_cannot_overwrite_recovered_run(
    tmp_path: Path, monkeypatch
) -> None:
    from app.services import extraction_service

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path))
    release = threading.Event()
    result = {
        "status": "ok",
        "pages": [
            {
                "page_number": 1,
                "text": "late",
                "section": "form_feed_page",
                "section_index": 1,
                "warning": None,
            }
        ],
        "warnings": [],
    }

    def blocked(*_args, **_kwargs):
        release.wait(timeout=5)
        return result

    monkeypatch.setattr(extraction_service, "run_extraction_process", blocked)
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Late result",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            content = b"hello"
            document = upload_document(
                db,
                project.id,
                upload_file("x.txt", content, "text/plain"),
                content,
            )
            document_id = document.id

            def run_extract() -> None:
                with SessionLocal() as session:
                    extract_document(session, document_id)

            thread = threading.Thread(target=run_extract)
            thread.start()
            for _ in range(100):
                db.expire_all()
                active = (
                    db.query(DocumentExtractionRun)
                    .filter_by(document_id=document_id, status="processing")
                    .first()
                )
                if active:
                    break
                time.sleep(0.02)
            assert active is not None
            active.status = "failed"
            active.completed_at = datetime.now(UTC)
            active.error = "Recovered before late result."
            document = db.get(Document, document_id)
            document.status = "failed"
            document.extraction_error = "Recovered."
            db.commit()
            release.set()
            thread.join(timeout=5)
            assert not thread.is_alive()
            db.expire_all()
            run = db.get(DocumentExtractionRun, active.id)
            assert run.status == "failed"
            assert (
                db.query(DocumentPage).filter_by(extraction_run_id=run.id).count() == 0
            )
            assert (
                db.query(DocumentExtractionRun)
                .filter_by(document_id=document_id)
                .count()
                == 1
            )
        finally:
            delete_project(db, project.id)
            shutil.rmtree(tmp_path, ignore_errors=True)

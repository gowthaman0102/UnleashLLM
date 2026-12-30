"""Synchronous document extraction orchestration."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import logging
from pathlib import Path
import time
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import ROOT_DIR, settings
from app.models.document import Document, DocumentExtractionRun, DocumentPage
from app.services.extraction_process_manager import (
    ExtractionProcessError,
    WorkerExecutionError,
    run_extraction_process,
)
from app.services.worker_registry import (
    process_is_alive,
    read_registry,
)

logger = logging.getLogger(__name__)

METHOD_VERSIONS = {
    "pdf": "pymupdf-1.26.7",
    "txt": "utf8-1",
    "docx": "python-docx-1.2.0",
}


def _safe_path(document: Document) -> Path:
    upload_root = Path(settings.upload_dir)
    if not upload_root.is_absolute():
        upload_root = ROOT_DIR / upload_root
    upload_root = upload_root.resolve()
    path = Path(document.storage_path)
    if path.is_symlink():
        raise HTTPException(status_code=422, detail="Stored file path is unsafe.")
    if not path.is_absolute():
        path = upload_root / path
    path = path.resolve()
    if path.parent != upload_root or path.is_symlink():
        raise HTTPException(status_code=422, detail="Stored file path is unsafe.")
    if not path.is_file():
        raise HTTPException(status_code=422, detail="Stored file is missing.")
    return path


def _hash_matches(path: Path, expected: str) -> bool:
    return sha256(path.read_bytes()).hexdigest() == expected


def _classify_extraction_failure(exc: Exception) -> tuple[str, str]:
    """Map internal extraction/process exceptions to sanitized error codes and public messages."""
    if isinstance(exc, WorkerExecutionError):
        msg_lower = str(exc).lower()
        if "encrypted pdf" in msg_lower:
            return (
                "ENCRYPTED_PDF",
                "Encrypted PDF requires a password and cannot be extracted.",
            )
        if "exceeds maximum" in msg_lower or "exceeds configured" in msg_lower:
            return (
                "EXTRACTION_LIMIT_EXCEEDED",
                "Document exceeds configured extraction limits.",
            )
        if any(
            token in msg_lower
            for token in (
                "docx",
                "dtd/entity",
                "content types",
                "relationship",
                "zip",
                "word/",
            )
        ):
            return (
                "DOCX_VALIDATION_FAILED",
                "DOCX document failed structural safety validation.",
            )
        if "unsupported document type" in msg_lower:
            return "UNSUPPORTED_DOCUMENT_TYPE", "Unsupported document type."
        return (
            "EXTRACTION_FAILED",
            "Extraction failed. Verify that the uploaded file is valid and uncorrupted.",
        )

    if isinstance(exc, ExtractionProcessError):
        return exc.error_code, exc.public_message

    return "EXTRACTION_FAILED", "Extraction failed."


def extract_document(
    db: Session, document_id: UUID, trigger_type: str = "manual"
) -> DocumentExtractionRun:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    active = db.execute(
        select(DocumentExtractionRun)
        .where(
            DocumentExtractionRun.document_id == document_id,
            DocumentExtractionRun.status == "processing",
        )
        .with_for_update()
    ).scalar_one_or_none()
    if active:
        registry = (
            read_registry(active.id, active.worker_token)
            if active.worker_token
            else None
        )
        threshold = datetime.now(UTC) - timedelta(
            seconds=settings.extraction_timeout_seconds
            + settings.extraction_stale_grace_seconds
        )
        if (
            active.started_at <= threshold
            and registry
            and registry.get("pid")
            and registry.get("process_start_time")
            and registry.get("supervisor_pid")
            and registry.get("supervisor_start_time")
            and not process_is_alive(
                int(registry["pid"]), str(registry["process_start_time"])
            )
            and not process_is_alive(
                int(registry["supervisor_pid"]),
                str(registry["supervisor_start_time"]),
            )
        ):
            active.status = "failed"
            active.completed_at = datetime.now(UTC)
            active.error = "Abandoned extraction worker stopped; run recovered."
            document.status = "failed"
            document.extraction_error = "Abandoned extraction run recovered."
            db.commit()
            raise HTTPException(
                status_code=409,
                detail="Abandoned extraction run recovered. Retry extraction.",
            )
        raise HTTPException(status_code=409, detail="Extraction already in progress.")
    latest = db.execute(
        select(DocumentExtractionRun)
        .where(DocumentExtractionRun.document_id == document_id)
        .order_by(DocumentExtractionRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if (
        latest
        and latest.status in {"processed", "processed_with_warning"}
        and trigger_type != "explicit_reextract"
    ):
        raise HTTPException(
            status_code=409,
            detail="Document already extracted. Use explicit re-extraction.",
        )
    ext = Path(document.filename).suffix.lower()
    if ext not in {".pdf", ".txt", ".docx"}:
        raise HTTPException(status_code=422, detail="Unsupported document type.")
    path = _safe_path(document)
    if not _hash_matches(path, document.sha256):
        raise HTTPException(status_code=409, detail="Stored file SHA-256 mismatch.")
    worker_token = uuid4().hex
    run = DocumentExtractionRun(
        document_id=document_id,
        status="processing",
        extraction_method=ext[1:],
        method_version=METHOD_VERSIONS[ext[1:]],
        started_at=datetime.now(UTC),
        trigger_type=trigger_type,
        worker_token=worker_token,
    )
    document.status = "processing"
    document.extraction_error = None
    db.add(run)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_document_extraction_one_processing":
            raise HTTPException(
                status_code=409, detail="Extraction already in progress."
            ) from exc
        raise
    db.refresh(run)
    started_monotonic = time.monotonic()
    try:
        result = run_extraction_process(
            run.id,
            worker_token,
            {
                "run_id": str(run.id),
                "worker_token": worker_token,
                "extension": ext,
                "storage_path": str(path),
                "parent_pid": 0,
                "timeout_seconds": settings.extraction_timeout_seconds,
                "extraction_temp_dir": str(settings.extraction_temp_dir),
                "resource_limits": {
                    "max_extraction_pages": settings.max_extraction_pages,
                    "max_text_per_page_chars": settings.max_text_per_page_chars,
                    "max_total_text_chars": settings.max_total_text_chars,
                },
            },
        )
        if result.get("status") != "ok":
            raise RuntimeError(result.get("error", "Extraction worker failed."))
        pages = result["pages"]
        warnings = result["warnings"]
        warning = bool(warnings)
        warning_text = warnings[-1] if warnings else None
        for page in pages:
            db.add(
                DocumentPage(
                    document_id=document_id,
                    extraction_run_id=run.id,
                    page_number=page["page_number"],
                    extracted_text=page["text"],
                    extraction_method=ext[1:],
                    extraction_warning=page.get("warning"),
                    source_section=page["section"],
                    source_section_index=page["section_index"],
                    extraction_timestamp=datetime.now(UTC),
                    extraction_method_version=METHOD_VERSIONS[ext[1:]],
                )
            )
        result_status = "processed_with_warning" if warning else "processed"
        transitioned = db.execute(
            update(DocumentExtractionRun)
            .where(
                DocumentExtractionRun.id == run.id,
                DocumentExtractionRun.status == "processing",
            )
            .values(
                status=result_status,
                completed_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        )
        if transitioned.rowcount != 1:
            db.rollback()
            return db.get(DocumentExtractionRun, run.id)
        run.status = result_status
        document.status = result_status
        document.extraction_error = warning_text
        document.extraction_error_code = None
        document.public_extraction_error = None
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:
        db.rollback()
        run = db.get(DocumentExtractionRun, run.id)
        document = db.get(Document, document_id)
        error_code, public_error = _classify_extraction_failure(exc)
        elapsed_ms = int((time.monotonic() - started_monotonic) * 1000)
        logger.error(
            "Document text extraction failed",
            extra={
                "run_id": str(run.id),
                "document_id": str(document_id),
                "worker_pid": getattr(exc, "worker_pid", None),
                "supervisor_pid": getattr(exc, "supervisor_pid", None),
                "failure_category": getattr(exc, "failure_category", "execution"),
                "exception_type": type(exc).__name__,
                "error_code": error_code,
                "elapsed_ms": elapsed_ms,
            },
        )
        failed = db.execute(
            update(DocumentExtractionRun)
            .where(
                DocumentExtractionRun.id == run.id,
                DocumentExtractionRun.status == "processing",
            )
            .values(
                status="failed",
                completed_at=datetime.now(UTC),
                error=str(exc)[:4000],
                error_code=error_code,
                public_error=public_error,
                updated_at=datetime.now(UTC),
            )
        )
        if failed.rowcount == 1:
            document.status = "failed"
            document.extraction_error = str(exc)[:4000]
            document.extraction_error_code = error_code
            document.public_extraction_error = public_error
        else:
            document = db.get(Document, document_id)
        db.commit()
        current = db.get(DocumentExtractionRun, run.id)
        if current.status == "failed":
            raise HTTPException(
                status_code=422,
                detail={"code": error_code, "message": public_error},
            ) from exc
        return current

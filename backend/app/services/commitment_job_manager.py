"""Bounded background job manager and transactional persistence for commitment extraction."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import logging
import threading
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import LLMProvider
from app.ai.ollama_client import get_llm_provider
from app.ai.prompts import PROMPT_VERSION, SCHEMA_VERSION
from app.ai.schemas import ChunkProcessingResult, ValidatedCommitmentCandidate
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.commitment import Commitment, CommitmentExtractionRun
from app.models.document import Document, DocumentExtractionRun, DocumentPage
from app.services.commitment_extraction_engine import run_commitment_extraction_engine

logger = logging.getLogger(__name__)

INSTANCE_ID = uuid4().hex
_lock = threading.Lock()
_executor: ThreadPoolExecutor | None = None
_active_futures: dict[UUID, Future[None]] = {}


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    with _lock:
        if _executor is None or getattr(_executor, "_shutdown", False):
            _executor = ThreadPoolExecutor(
                max_workers=settings.llm_max_concurrent_jobs,
                thread_name_prefix="terratrace-llm",
            )
        return _executor


def shutdown_commitment_jobs(wait: bool = True) -> None:
    """Wait briefly for active LLM jobs and shut down the bounded thread pool."""
    global _executor
    with _lock:
        futures = list(_active_futures.values())
        executor = _executor
        _executor = None
    for future in futures:
        try:
            future.result(timeout=5.0)
        except Exception:
            pass
    if executor is not None:
        executor.shutdown(wait=wait)


def wait_for_commitment_job(run_id: UUID, timeout: float = 30.0) -> None:
    """Await completion of an active in-process commitment extraction run (primarily for tests)."""
    with _lock:
        future = _active_futures.get(run_id)
    if future is not None:
        future.result(timeout=timeout)


def recover_orphaned_commitment_runs() -> int:
    """Mark leftover processing commitment extraction runs from earlier server instances as failed."""
    recovered = 0
    try:
        with SessionLocal() as db:
            now = datetime.now(UTC)
            stmt = update(CommitmentExtractionRun).where(
                CommitmentExtractionRun.status == "processing",
                CommitmentExtractionRun.worker_instance_id != INSTANCE_ID,
            )
            if settings.uvicorn_workers > 1:
                stale_cutoff = now - timedelta(
                    seconds=max(
                        settings.ollama_timeout_seconds * 2,
                        settings.extraction_stale_grace_seconds,
                    )
                )
                stmt = stmt.where(CommitmentExtractionRun.started_at <= stale_cutoff)
            result = db.execute(
                stmt.values(
                    status="failed",
                    completed_at=now,
                    updated_at=now,
                    error="Server restarted while commitment extraction was processing.",
                    error_code="EXTRACTION_INTERRUPTED",
                    public_error="Commitment extraction was interrupted and recovered. Retry extraction.",
                )
            )
            recovered = int(result.rowcount or 0)
            db.commit()
    except Exception:
        logger.warning(
            "Unable to inspect orphaned commitment extraction runs during startup.",
            exc_info=True,
        )
    return recovered


def _candidate_snapshot(candidate: ValidatedCommitmentCandidate) -> dict[str, object]:
    """Build immutable AI extraction baseline snapshot stored on Commitment."""
    return {
        "statement": candidate.statement,
        "normalized_description": candidate.normalized_description,
        "commitment_type": candidate.commitment_type,
        "category": candidate.category,
        "responsible_entity": candidate.responsible_entity,
        "responsible_department": candidate.responsible_department,
        "target_quantity": (
            str(candidate.target_quantity)
            if candidate.target_quantity is not None
            else None
        ),
        "unit": candidate.unit,
        "original_deadline": (
            candidate.original_deadline.isoformat()
            if candidate.original_deadline is not None
            else None
        ),
        "deadline_text": candidate.deadline_text,
        "frequency": candidate.frequency,
        "location": candidate.location,
        "confidence": str(candidate.confidence),
        "ambiguous_or_missing": list(candidate.ambiguous_or_missing),
        "validation_flags": list(candidate.validation_flags),
        "source_page": candidate.source_page,
        "source_section_ref": candidate.source_section_ref,
        "source_quote": candidate.source_quote,
        "source_char_start": candidate.source_char_start,
        "source_char_end": candidate.source_char_end,
        "source_references": [
            ref.model_dump(mode="json") for ref in candidate.source_references
        ],
        "model_name": candidate.model_name,
        "prompt_version": candidate.prompt_version,
        "schema_version": candidate.schema_version,
        "extraction_timestamp": candidate.extraction_timestamp.isoformat(),
    }


def _execute_commitment_run(
    run_id: UUID,
    document_id: UUID,
    text_run_id: UUID,
    *,
    reextract: bool,
    llm_provider_factory: Callable[[], LLMProvider] | None = None,
) -> None:
    """Worker entrypoint running in bounded ThreadPoolExecutor with transactional persistence."""
    provider_factory = llm_provider_factory or get_llm_provider
    try:
        with SessionLocal() as db:
            document = db.get(Document, document_id)
            run = db.get(CommitmentExtractionRun, run_id)
            if document is None or run is None or run.status != "processing":
                return

            pages = list(
                db.execute(
                    select(DocumentPage)
                    .where(
                        DocumentPage.document_id == document_id,
                        DocumentPage.extraction_run_id == text_run_id,
                    )
                    .order_by(
                        DocumentPage.page_number.asc(),
                        DocumentPage.source_section_index.asc(),
                        DocumentPage.created_at.asc(),
                    )
                )
                .scalars()
                .all()
            )
            doc_filename = document.filename
            doc_project_id = document.project_id

        provider = provider_factory()

        def on_progress(
            processed: int,
            failed: int,
            total: int,
            chunk_statuses: list[ChunkProcessingResult],
        ) -> None:
            with SessionLocal() as progress_db:
                progress_db.execute(
                    update(CommitmentExtractionRun)
                    .where(
                        CommitmentExtractionRun.id == run_id,
                        CommitmentExtractionRun.status == "processing",
                    )
                    .values(
                        chunk_count=total,
                        processed_chunks=processed,
                        failed_chunks=failed,
                        chunk_statuses=[
                            item.model_dump(mode="json") for item in chunk_statuses
                        ],
                        updated_at=datetime.now(UTC),
                    )
                )
                progress_db.commit()

        engine_result = run_commitment_extraction_engine(
            document_id=document_id,
            document_filename=doc_filename,
            document_extraction_run_id=text_run_id,
            pages=pages,
            llm_provider=provider,
            progress_callback=on_progress,
        )

        with SessionLocal() as persist_db:
            locked_run = persist_db.execute(
                select(CommitmentExtractionRun)
                .where(CommitmentExtractionRun.id == run_id)
                .with_for_update()
            ).scalar_one_or_none()
            if locked_run is None or locked_run.status != "processing":
                persist_db.rollback()
                return

            now = datetime.now(UTC)
            chunk_statuses_json = [
                item.model_dump(mode="json") for item in engine_result.chunk_statuses
            ]

            if engine_result.status == "failed":
                locked_run.status = "failed"
                locked_run.completed_at = now
                locked_run.chunk_count = engine_result.chunk_count
                locked_run.processed_chunks = engine_result.processed_chunks
                locked_run.failed_chunks = engine_result.failed_chunks
                locked_run.candidate_count = 0
                locked_run.rejected_candidates_count = (
                    engine_result.rejected_candidates_count
                )
                locked_run.deduplicated_count = 0
                locked_run.chunk_statuses = chunk_statuses_json
                locked_run.error = (
                    engine_result.error_message or "Commitment extraction failed."
                )[:4000]
                locked_run.error_code = engine_result.error_code or "EXTRACTION_FAILED"
                locked_run.public_error = (
                    engine_result.public_error or "Commitment extraction failed."
                )
                persist_db.commit()
                return

            # Atomic persistence: supersede only unreviewed pending candidates on reextract
            if reextract:
                persist_db.execute(
                    update(Commitment)
                    .where(
                        Commitment.document_id == document_id,
                        Commitment.is_active.is_(True),
                        Commitment.review_status == "pending_review",
                    )
                    .values(
                        is_active=False,
                        superseded_by_run_id=run_id,
                        updated_at=now,
                    )
                )

            for candidate in engine_result.candidates:
                persist_db.add(
                    Commitment(
                        project_id=doc_project_id,
                        document_id=document_id,
                        commitment_extraction_run_id=run_id,
                        document_extraction_run_id=text_run_id,
                        document_page_id=candidate.document_page_id,
                        statement=candidate.statement,
                        normalized_description=candidate.normalized_description,
                        commitment_type=candidate.commitment_type,
                        responsible_entity=candidate.responsible_entity,
                        responsible_department=candidate.responsible_department,
                        category=candidate.category,
                        target_quantity=candidate.target_quantity,
                        unit=candidate.unit,
                        original_deadline=candidate.original_deadline,
                        deadline_text=candidate.deadline_text,
                        frequency=candidate.frequency,
                        location=candidate.location,
                        required_activity=candidate.required_activity,
                        expected_outcome=candidate.expected_outcome,
                        source_page=candidate.source_page,
                        source_quote=candidate.source_quote,
                        source_section_ref=candidate.source_section_ref,
                        source_char_start=candidate.source_char_start,
                        source_char_end=candidate.source_char_end,
                        source_references=[
                            ref.model_dump(mode="json")
                            for ref in candidate.source_references
                        ],
                        ambiguous_or_missing=list(candidate.ambiguous_or_missing),
                        validation_flags=list(candidate.validation_flags),
                        confidence=candidate.confidence,
                        ai_raw_statement=candidate.statement,
                        ai_extraction_snapshot=_candidate_snapshot(candidate),
                        model_name=candidate.model_name,
                        prompt_version=candidate.prompt_version,
                        schema_version=candidate.schema_version,
                        extraction_timestamp=candidate.extraction_timestamp,
                        is_active=True,
                        review_status="pending_review",
                        human_edited=False,
                    )
                )

            locked_run.status = engine_result.status
            locked_run.completed_at = now
            locked_run.chunk_count = engine_result.chunk_count
            locked_run.processed_chunks = engine_result.processed_chunks
            locked_run.failed_chunks = engine_result.failed_chunks
            locked_run.candidate_count = len(engine_result.candidates)
            locked_run.rejected_candidates_count = (
                engine_result.rejected_candidates_count
            )
            locked_run.deduplicated_count = engine_result.deduplicated_count
            locked_run.chunk_statuses = chunk_statuses_json
            locked_run.error = (
                engine_result.error_message[:4000]
                if engine_result.error_message
                else None
            )
            locked_run.error_code = engine_result.error_code
            locked_run.public_error = engine_result.public_error
            persist_db.commit()
    except Exception as exc:
        logger.exception(
            "Unhandled failure inside commitment extraction worker for run %s", run_id
        )
        try:
            with SessionLocal() as err_db:
                err_db.execute(
                    update(CommitmentExtractionRun)
                    .where(
                        CommitmentExtractionRun.id == run_id,
                        CommitmentExtractionRun.status == "processing",
                    )
                    .values(
                        status="failed",
                        completed_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC),
                        error=str(exc)[:4000],
                        error_code="COMMITMENT_EXTRACTION_ERROR",
                        public_error="Commitment extraction failed unexpectedly. Retry extraction.",
                    )
                )
                err_db.commit()
        except Exception:
            logger.exception("Failed to record worker failure for run %s", run_id)
    finally:
        with _lock:
            _active_futures.pop(run_id, None)


def enqueue_commitment_extraction(
    db: Session,
    document_id: UUID,
    *,
    reextract: bool = False,
    llm_provider_factory: Callable[[], LLMProvider] | None = None,
) -> CommitmentExtractionRun:
    """Validate prerequisites, enforce concurrency protection, and enqueue background AI extraction."""
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    active = db.execute(
        select(CommitmentExtractionRun)
        .where(
            CommitmentExtractionRun.document_id == document_id,
            CommitmentExtractionRun.status == "processing",
        )
        .with_for_update()
    ).scalar_one_or_none()

    if active is not None:
        with _lock:
            active_future = _active_futures.get(active.id)
        is_running_locally = active_future is not None and not active_future.done()
        stale_cutoff = datetime.now(UTC) - timedelta(
            seconds=max(
                settings.ollama_timeout_seconds * 2,
                settings.extraction_stale_grace_seconds,
            )
        )
        multi_worker = settings.uvicorn_workers > 1 or bool(settings.redis_url)
        is_orphaned = (
            (not is_running_locally and active.started_at <= stale_cutoff)
            if multi_worker
            else (
                active.worker_instance_id != INSTANCE_ID
                or (not is_running_locally and active.started_at <= stale_cutoff)
            )
        )
        if is_orphaned and not is_running_locally:
            now = datetime.now(UTC)
            active.status = "failed"
            active.completed_at = now
            active.error = "Abandoned commitment extraction run recovered."
            active.error_code = "EXTRACTION_RECOVERED"
            active.public_error = (
                "Previous commitment extraction did not finish. Retry extraction."
            )
            db.commit()
            raise HTTPException(
                status_code=409,
                detail="Abandoned commitment extraction run recovered. Retry extraction.",
            )
        raise HTTPException(
            status_code=409, detail="Commitment extraction already in progress."
        )

    if document.status not in {"processed", "processed_with_warning"}:
        raise HTTPException(
            status_code=422,
            detail="Document text must be extracted before AI commitment extraction.",
        )

    latest_text_run = db.execute(
        select(DocumentExtractionRun)
        .where(
            DocumentExtractionRun.document_id == document_id,
            DocumentExtractionRun.status.in_(["processed", "processed_with_warning"]),
        )
        .order_by(DocumentExtractionRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest_text_run is None:
        raise HTTPException(
            status_code=422,
            detail="No completed text extraction run found for this document.",
        )

    latest_ai_run = db.execute(
        select(CommitmentExtractionRun)
        .where(CommitmentExtractionRun.document_id == document_id)
        .order_by(CommitmentExtractionRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if (
        latest_ai_run is not None
        and latest_ai_run.status in {"completed", "partial_completed"}
        and not reextract
    ):
        raise HTTPException(
            status_code=409,
            detail="Commitments already extracted for this document. Use explicit re-extraction.",
        )

    if reextract:
        trigger_type = "reextract"
    elif latest_ai_run is not None and latest_ai_run.status == "failed":
        trigger_type = "retry"
    else:
        trigger_type = "manual"

    run = CommitmentExtractionRun(
        document_id=document_id,
        document_extraction_run_id=latest_text_run.id,
        status="processing",
        trigger_type=trigger_type,
        model_name=settings.ollama_model,
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
        started_at=datetime.now(UTC),
        worker_instance_id=INSTANCE_ID,
    )
    db.add(run)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_commitment_extraction_one_processing":
            raise HTTPException(
                status_code=409,
                detail="Commitment extraction already in progress.",
            ) from exc
        raise
    db.refresh(run)

    run_id = run.id
    text_run_id = latest_text_run.id
    executor = _get_executor()
    with _lock:
        future = executor.submit(
            _execute_commitment_run,
            run_id,
            document_id,
            text_run_id,
            reextract=reextract,
            llm_provider_factory=llm_provider_factory,
        )
        _active_futures[run_id] = future

    return run

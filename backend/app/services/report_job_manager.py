"""Bounded background execution, versioning, and persistence for Phase 7 reports."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import logging
import threading
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.audit_event import AuditEvent
from app.models.project import Project
from app.models.report import Report
from app.schemas.report import ReportCreateRequest, ReportRegenerateRequest
from app.services.report_data_builder import build_report_snapshot
from app.services.report_export_service import (
    export_report_csv_bytes,
    export_report_json_bytes,
)
from app.services.report_pdf_renderer import render_report_pdf
from app.services.report_storage_service import (
    cleanup_report_artifacts,
    write_report_artifact,
)
from app.services.report_summary_service import generate_executive_summary
from app.services.report_translations import t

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
                max_workers=settings.report_max_concurrent_jobs,
                thread_name_prefix="terratrace-report",
            )
        return _executor


def shutdown_report_jobs(wait: bool = True) -> None:
    """Wait briefly for active report generation jobs and shut down the thread pool."""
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


def wait_for_report_job(report_id: UUID, timeout: float = 90.0) -> None:
    """Await completion of an active in-process report generation job."""
    with _lock:
        future = _active_futures.get(report_id)
    if future is not None:
        future.result(timeout=timeout)


def recover_orphaned_reports() -> int:
    """Mark leftover processing reports from previous server processes as failed and clean partials."""
    recovered = 0
    try:
        with SessionLocal() as db:
            now = datetime.now(UTC)
            id_stmt = select(Report.id).where(
                Report.status == "processing",
                Report.worker_instance_id != INSTANCE_ID,
            )
            upd_stmt = update(Report).where(
                Report.status == "processing",
                Report.worker_instance_id != INSTANCE_ID,
            )
            if settings.uvicorn_workers > 1:
                stale_cutoff = now - timedelta(
                    seconds=max(settings.report_generation_timeout_seconds * 2, 180)
                )
                id_stmt = id_stmt.where(Report.started_at <= stale_cutoff)
                upd_stmt = upd_stmt.where(Report.started_at <= stale_cutoff)

            stale_ids = list(db.scalars(id_stmt).all())
            result = db.execute(
                upd_stmt.values(
                    status="failed",
                    completed_at=now,
                    updated_at=now,
                    error="Server restarted while report generation was running.",
                    public_error="Report generation was interrupted. Please regenerate the report.",
                    error_code="REPORT_INTERRUPTED",
                )
            )
            recovered = int(result.rowcount or 0)
            db.commit()
        for rid in stale_ids:
            cleanup_report_artifacts(rid)
        if recovered:
            logger.warning("Recovered %s orphaned report jobs on startup.", recovered)
    except Exception:
        logger.exception("Failed recovering orphaned reports.")
    return recovered


def _default_report_title(
    report_type: str,
    language: str,
    *,
    project_name: str | None = None,
) -> str:
    label = t(language, f"report_type_{report_type}")
    if project_name:
        combined = f"{label} — {project_name}"
        return combined[:255]
    return label[:255]


def _next_version_for_scope(
    db: Session,
    *,
    project_id: UUID | None,
    report_type: str,
) -> int:
    stmt = select(func.max(Report.version)).where(Report.report_type == report_type)
    if project_id is None:
        stmt = stmt.where(Report.project_id.is_(None))
    else:
        stmt = stmt.where(Report.project_id == project_id)
    current_max = db.scalar(stmt)
    return int(current_max or 0) + 1


def _run_report_job(
    report_id: UUID,
    *,
    provider_factory: Callable[..., Any] | None = None,
) -> None:
    try:
        with SessionLocal() as db:
            report = db.get(Report, report_id)
            if report is None or report.status != "processing":
                return

            snapshot, source_summary = build_report_snapshot(db, report)
            exec_summary, ai_status, ai_model = generate_executive_summary(
                snapshot,
                report.language,
                include_ai_summary=report.include_ai_summary,
                provider_factory=provider_factory,
            )

            pdf_bytes, page_count, renderer_engine = render_report_pdf(
                snapshot,
                executive_summary=exec_summary,
                ai_summary_status=ai_status,
            )
            csv_bytes = export_report_csv_bytes(
                snapshot,
                executive_summary=exec_summary,
                ai_summary_status=ai_status,
                ai_model_name=ai_model,
            )
            json_bytes = export_report_json_bytes(
                snapshot,
                executive_summary=exec_summary,
                ai_summary_status=ai_status,
                ai_model_name=ai_model,
            )

            # Re-verify report still exists before writing immutable artifacts
            db.expire(report)
            fresh_report = db.get(Report, report_id)
            if fresh_report is None or fresh_report.status != "processing":
                cleanup_report_artifacts(report_id)
                return

            pdf_name, pdf_size, pdf_hash = write_report_artifact(
                report.id, "report.pdf", pdf_bytes
            )
            csv_name, csv_size, csv_hash = write_report_artifact(
                report.id, "report.csv", csv_bytes
            )
            json_name, json_size, json_hash = write_report_artifact(
                report.id, "report.json", json_bytes
            )

            now = datetime.now(UTC)
            report.status = "completed"
            report.executive_summary = exec_summary
            report.ai_summary_status = ai_status
            report.ai_model_name = ai_model
            report.pdf_renderer_engine = renderer_engine
            report.pdf_stored_filename = pdf_name
            report.pdf_size_bytes = pdf_size
            report.pdf_sha256 = pdf_hash
            report.pdf_page_count = page_count
            report.csv_stored_filename = csv_name
            report.csv_size_bytes = csv_size
            report.csv_sha256 = csv_hash
            report.json_stored_filename = json_name
            report.json_size_bytes = json_size
            report.json_sha256 = json_hash
            report.report_snapshot = snapshot
            report.source_summary = source_summary
            report.completed_at = now
            report.updated_at = now
            report.error = None
            report.public_error = None
            report.error_code = None

            db.add(
                AuditEvent(
                    action="report_generated",
                    entity_type="report",
                    entity_id=report.id,
                    changes={
                        "report_type": report.report_type,
                        "language": report.language,
                        "version": report.version,
                        "pdf_sha256": pdf_hash,
                        "pdf_page_count": page_count,
                        "ai_summary_status": ai_status,
                    },
                )
            )
            db.commit()
    except Exception as exc:
        logger.exception("Report generation failed for %s", report_id)
        cleanup_report_artifacts(report_id)
        with SessionLocal() as err_db:
            report = err_db.get(Report, report_id)
            if report is not None and report.status == "processing":
                now = datetime.now(UTC)
                report.status = "failed"
                report.error = f"{type(exc).__name__}: {str(exc)[:1000]}"
                report.public_error = (
                    "Report generation failed due to an internal processing error."
                )
                report.error_code = "REPORT_GENERATION_FAILED"
                report.pdf_stored_filename = None
                report.pdf_size_bytes = None
                report.pdf_sha256 = None
                report.pdf_page_count = None
                report.csv_stored_filename = None
                report.csv_size_bytes = None
                report.csv_sha256 = None
                report.json_stored_filename = None
                report.json_size_bytes = None
                report.json_sha256 = None
                report.completed_at = now
                report.updated_at = now
                err_db.commit()


def _enqueue(
    report_id: UUID,
    *,
    provider_factory: Callable[..., Any] | None = None,
) -> None:
    executor = _get_executor()

    def _runner() -> None:
        try:
            _run_report_job(report_id, provider_factory=provider_factory)
        finally:
            with _lock:
                _active_futures.pop(report_id, None)

    future = executor.submit(_runner)
    with _lock:
        _active_futures[report_id] = future


def create_and_enqueue_report(
    db: Session,
    data: ReportCreateRequest,
    *,
    provider_factory: Callable[..., Any] | None = None,
) -> Report:
    """Create a pending Report row and submit background generation."""
    project_name: str | None = None
    if data.project_id is not None:
        project = db.get(Project, data.project_id)
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
            )
        project_name = project.name

    title = data.title or _default_report_title(
        data.report_type, data.language, project_name=project_name
    )
    version = _next_version_for_scope(
        db, project_id=data.project_id, report_type=data.report_type
    )
    report = Report(
        project_id=data.project_id,
        version=version,
        report_type=data.report_type,
        language=data.language,
        status="processing",
        title=title,
        reporting_period_start=data.reporting_period_start,
        reporting_period_end=data.reporting_period_end,
        include_ai_summary=data.include_ai_summary,
        ai_summary_status=("pending" if data.include_ai_summary else "not_requested"),
        worker_instance_id=INSTANCE_ID,
        started_at=datetime.now(UTC),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    _enqueue(report.id, provider_factory=provider_factory)
    return report


def regenerate_report(
    db: Session,
    source_report_id: UUID,
    data: ReportRegenerateRequest | None = None,
    *,
    provider_factory: Callable[..., Any] | None = None,
) -> Report:
    """Create a new versioned report row derived from an existing report without mutating it."""
    source = db.get(Report, source_report_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report not found."
        )

    lang = data.language if (data and data.language) else source.language
    p_start = (
        data.reporting_period_start
        if (data and data.reporting_period_start is not None)
        else source.reporting_period_start
    )
    p_end = (
        data.reporting_period_end
        if (data and data.reporting_period_end is not None)
        else source.reporting_period_end
    )
    if p_start is not None and p_end is not None and p_end < p_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="reporting_period_end must be on or after reporting_period_start.",
        )

    include_ai = (
        data.include_ai_summary
        if (data and data.include_ai_summary is not None)
        else source.include_ai_summary
    )
    project_name = None
    if source.project_id is not None:
        proj = db.get(Project, source.project_id)
        if proj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
            )
        project_name = proj.name

    title = (
        data.title
        if (data and data.title)
        else _default_report_title(source.report_type, lang, project_name=project_name)
    )
    version = _next_version_for_scope(
        db, project_id=source.project_id, report_type=source.report_type
    )
    new_report = Report(
        project_id=source.project_id,
        parent_report_id=source.id,
        version=version,
        report_type=source.report_type,
        language=lang,
        status="processing",
        title=title,
        reporting_period_start=p_start,
        reporting_period_end=p_end,
        include_ai_summary=include_ai,
        ai_summary_status="pending" if include_ai else "not_requested",
        worker_instance_id=INSTANCE_ID,
        started_at=datetime.now(UTC),
    )
    db.add(new_report)
    db.commit()
    db.refresh(new_report)
    _enqueue(new_report.id, provider_factory=provider_factory)
    return new_report


def list_reports(
    db: Session,
    *,
    project_id: UUID | None = None,
    report_type: str | None = None,
    status_filter: str | None = None,
    language: str | None = None,
    limit: int = 50,
    offset: int = 0,
    allowed_project_ids: list[UUID] | None = None,
    include_portfolio: bool = True,
    stakeholder_only_project_ids: list[UUID] | None = None,
) -> list[Report]:
    """List persisted reports scoped to authorized projects and stakeholder completion constraints."""
    from sqlalchemy import and_, or_

    stmt = (
        select(Report)
        .options(selectinload(Report.project))
        .order_by(Report.created_at.desc(), Report.version.desc())
    )
    if allowed_project_ids is not None:
        clauses = []
        if allowed_project_ids:
            clauses.append(Report.project_id.in_(allowed_project_ids))
        if include_portfolio:
            clauses.append(Report.project_id.is_(None))
        if not clauses:
            return []
        stmt = stmt.where(or_(*clauses))
    elif not include_portfolio:
        stmt = stmt.where(Report.project_id.is_not(None))

    if stakeholder_only_project_ids:
        stmt = stmt.where(
            or_(
                Report.project_id.not_in(stakeholder_only_project_ids),
                and_(
                    Report.project_id.in_(stakeholder_only_project_ids),
                    Report.status == "completed",
                ),
            )
        )

    if project_id is not None:
        stmt = stmt.where(Report.project_id == project_id)
    if report_type:
        stmt = stmt.where(Report.report_type == report_type)
    if status_filter:
        stmt = stmt.where(Report.status == status_filter)
    if language:
        stmt = stmt.where(Report.language == language)
    stmt = stmt.offset(offset).limit(min(max(limit, 1), 200))
    return list(db.scalars(stmt).all())


def get_report(db: Session, report_id: UUID) -> Report:
    """Retrieve a report with project metadata or raise 404."""
    report = db.scalar(
        select(Report)
        .options(selectinload(Report.project))
        .where(Report.id == report_id)
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report not found."
        )
    return report


def delete_report(db: Session, report_id: UUID) -> None:
    """Delete a finished or failed report and its stored export artifacts cleanly."""
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report not found."
        )
    if report.status == "processing":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete a report while generation is still processing.",
        )
    db.add(
        AuditEvent(
            action="report_deleted",
            entity_type="report",
            entity_id=report.id,
            changes={
                "report_type": report.report_type,
                "version": report.version,
                "project_id": str(report.project_id) if report.project_id else None,
            },
        )
    )
    db.delete(report)
    db.commit()
    cleanup_report_artifacts(report_id)

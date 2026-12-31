"""Bounded background job manager and transactional persistence for accountability analysis."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
import logging
import threading
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import LLMProvider
from app.ai.exceptions import LLMError
from app.ai.matching_prompts import MATCHING_PROMPT_VERSION, MATCHING_SCHEMA_VERSION
from app.ai.ollama_client import get_llm_provider
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.accountability import (
    AccountabilityAnalysisRun,
    CommitmentEvidenceMatch,
)
from app.models.amendment import CommitmentAmendment
from app.models.audit_event import AuditEvent
from app.models.commitment import Commitment
from app.models.evidence import Evidence
from app.models.finding import Finding
from app.services.commitment_matching_service import evaluate_project_matches
from app.services.drift_detection_service import detect_promise_drift
from app.services.project_service import get_project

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
                thread_name_prefix="terratrace-accountability",
            )
        return _executor


def shutdown_accountability_jobs(wait: bool = True) -> None:
    """Wait briefly for active accountability jobs and shut down the thread pool."""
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


def wait_for_accountability_job(run_id: UUID, timeout: float = 45.0) -> None:
    """Await completion of an active in-process accountability analysis run."""
    with _lock:
        future = _active_futures.get(run_id)
    if future is not None:
        future.result(timeout=timeout)


def recover_orphaned_accountability_runs() -> int:
    """Mark leftover processing accountability runs from previous server instances as failed."""
    recovered = 0
    try:
        with SessionLocal() as db:
            now = datetime.now(UTC)
            stmt = update(AccountabilityAnalysisRun).where(
                AccountabilityAnalysisRun.status == "processing",
                AccountabilityAnalysisRun.worker_instance_id != INSTANCE_ID,
            )
            if settings.uvicorn_workers > 1:
                stale_cutoff = now - timedelta(
                    seconds=max(
                        settings.ollama_timeout_seconds * 2,
                        settings.extraction_stale_grace_seconds,
                    )
                )
                stmt = stmt.where(AccountabilityAnalysisRun.started_at <= stale_cutoff)
            result = db.execute(
                stmt.values(
                    status="failed",
                    completed_at=now,
                    updated_at=now,
                    error="Server restarted while accountability analysis was running.",
                    error_code="ANALYSIS_INTERRUPTED",
                    public_error="Accountability analysis was interrupted. Retry analysis.",
                )
            )
            recovered = int(result.rowcount or 0)
            db.commit()
    except Exception:
        logger.warning(
            "Unable to inspect orphaned accountability runs during startup.",
            exc_info=True,
        )
    return recovered


def _execute_accountability_run(
    run_id: UUID,
    project_id: UUID,
    *,
    as_of_date: date | None = None,
    llm_provider_factory: Callable[[], LLMProvider] | None = None,
) -> None:
    provider_factory = llm_provider_factory or get_llm_provider
    try:
        with SessionLocal() as db:
            run = db.get(AccountabilityAnalysisRun, run_id)
            if run is None or run.status != "processing":
                return

            approved_commitments = list(
                db.execute(
                    select(Commitment)
                    .where(
                        Commitment.project_id == project_id,
                        Commitment.is_active.is_(True),
                        Commitment.review_status == "approved",
                    )
                    .order_by(Commitment.created_at.asc())
                )
                .scalars()
                .all()
            )
            active_evidence = list(
                db.execute(
                    select(Evidence)
                    .where(
                        Evidence.project_id == project_id,
                        Evidence.is_active.is_(True),
                        Evidence.review_status != "rejected",
                    )
                    .order_by(Evidence.created_at.asc())
                )
                .scalars()
                .all()
            )
            amendments = list(
                db.execute(
                    select(CommitmentAmendment).where(
                        CommitmentAmendment.project_id == project_id
                    )
                )
                .scalars()
                .all()
            )

        provider = provider_factory()
        try:
            (
                evaluated_matches,
                llm_failures,
                last_err_code,
                last_pub_err,
            ) = evaluate_project_matches(
                approved_commitments=approved_commitments,
                active_evidence=active_evidence,
                llm_provider=provider,
            )
        except LLMError as exc:
            with SessionLocal() as err_db:
                err_db.execute(
                    update(AccountabilityAnalysisRun)
                    .where(
                        AccountabilityAnalysisRun.id == run_id,
                        AccountabilityAnalysisRun.status == "processing",
                    )
                    .values(
                        status="failed",
                        completed_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC),
                        commitments_analyzed=len(approved_commitments),
                        evidence_analyzed=len(active_evidence),
                        error=str(exc)[:4000],
                        error_code=exc.code,
                        public_error=exc.public_message,
                    )
                )
                err_db.commit()
            return

        with SessionLocal() as persist_db:
            locked_run = persist_db.execute(
                select(AccountabilityAnalysisRun)
                .where(AccountabilityAnalysisRun.id == run_id)
                .with_for_update()
            ).scalar_one_or_none()
            if locked_run is None or locked_run.status != "processing":
                persist_db.rollback()
                return

            now = datetime.now(UTC)

            # Re-query current active entities inside the persistence transaction so
            # mid-run edits, rejections, or amendment approvals are reflected accurately.
            approved_commitments = list(
                persist_db.execute(
                    select(Commitment)
                    .where(
                        Commitment.project_id == project_id,
                        Commitment.is_active.is_(True),
                        Commitment.review_status == "approved",
                    )
                    .order_by(Commitment.created_at.asc())
                )
                .scalars()
                .all()
            )
            active_evidence = list(
                persist_db.execute(
                    select(Evidence)
                    .where(
                        Evidence.project_id == project_id,
                        Evidence.is_active.is_(True),
                        Evidence.review_status != "rejected",
                    )
                    .order_by(Evidence.created_at.asc())
                )
                .scalars()
                .all()
            )
            amendments = list(
                persist_db.execute(
                    select(CommitmentAmendment).where(
                        CommitmentAmendment.project_id == project_id
                    )
                )
                .scalars()
                .all()
            )
            commitment_by_id = {c.id: c for c in approved_commitments}
            evidence_by_id = {e.id: e for e in active_evidence}

            # Re-fetch active matches to preserve human-verified matches & supersede pending ones cleanly.
            existing_matches = list(
                persist_db.execute(
                    select(CommitmentEvidenceMatch)
                    .where(
                        CommitmentEvidenceMatch.project_id == project_id,
                        CommitmentEvidenceMatch.is_active.is_(True),
                    )
                    .with_for_update()
                )
                .scalars()
                .all()
            )
            verified_pairs: dict[tuple[UUID, UUID], CommitmentEvidenceMatch] = {}
            for em in existing_matches:
                pair = (em.commitment_id, em.evidence_id)
                if em.review_status != "pending_review":
                    verified_pairs[pair] = em
                else:
                    em.is_active = False
                    em.superseded_by_run_id = run_id
                    em.updated_at = now
            persist_db.flush()

            new_matches_by_pair: dict[tuple[UUID, UUID], CommitmentEvidenceMatch] = {}
            created_match_rows: list[CommitmentEvidenceMatch] = []
            for cand in evaluated_matches:
                if (
                    cand.commitment_id not in commitment_by_id
                    or cand.evidence_id not in evidence_by_id
                ):
                    continue
                pair = (cand.commitment_id, cand.evidence_id)
                if pair in verified_pairs:
                    # Preserve human decision & existing verified link!
                    continue
                if pair in new_matches_by_pair:
                    continue
                row = CommitmentEvidenceMatch(
                    project_id=project_id,
                    commitment_id=cand.commitment_id,
                    evidence_id=cand.evidence_id,
                    analysis_run_id=run_id,
                    match_status=cand.match_status,
                    match_score=cand.match_score,
                    matched_dimensions=cand.matched_dimensions,
                    mismatch_reasons=cand.mismatch_reasons,
                    explanation=cand.explanation,
                    source_citations=cand.source_citations,
                    ai_snapshot=cand.ai_snapshot,
                    model_name=cand.model_name,
                    prompt_version=MATCHING_PROMPT_VERSION,
                    schema_version=MATCHING_SCHEMA_VERSION,
                    created_by_mode="ai_assisted",
                    is_active=True,
                    review_status="pending_review",
                )
                persist_db.add(row)
                new_matches_by_pair[pair] = row
                created_match_rows.append(row)

            persist_db.flush()

            # Build full active links mapping for Stage 5.4 drift detection
            all_active_matches = list(verified_pairs.values()) + created_match_rows
            matches_and_evidence: list[
                tuple[UUID | None, Commitment, str, str, Evidence]
            ] = []
            seen_direct_pairs: set[tuple[UUID, UUID]] = set()
            for m in all_active_matches:
                comm = commitment_by_id.get(m.commitment_id)
                ev = evidence_by_id.get(m.evidence_id)
                if comm is None or ev is None:
                    continue
                seen_direct_pairs.add((comm.id, ev.id))
                matches_and_evidence.append(
                    (m.id, comm, m.match_status, m.review_status, ev)
                )

            # Also include direct manually attached Evidence.commitment_id links if not yet paired
            for ev in active_evidence:
                if (
                    ev.commitment_id
                    and (ev.commitment_id, ev.id) not in seen_direct_pairs
                ):
                    comm = commitment_by_id.get(ev.commitment_id)
                    if comm is not None:
                        matches_and_evidence.append(
                            (None, comm, "partial_support", "approved", ev)
                        )

            drift_candidates = detect_promise_drift(
                approved_commitments=approved_commitments,
                matches_and_evidence=matches_and_evidence,
                amendments=amendments,
                as_of_date=as_of_date,
            )

            existing_findings = list(
                persist_db.execute(
                    select(Finding)
                    .where(
                        Finding.project_id == project_id,
                        Finding.is_active.is_(True),
                    )
                    .with_for_update()
                )
                .scalars()
                .all()
            )
            verified_finding_keys: set[tuple[UUID, str, UUID | None, UUID | None]] = (
                set()
            )
            for f in existing_findings:
                if f.review_status != "pending_review":
                    verified_finding_keys.add(
                        (f.commitment_id, f.finding_type, f.evidence_id, f.amendment_id)
                    )
                else:
                    f.is_active = False
                    f.superseded_by_run_id = run_id
                    f.updated_at = now
            persist_db.flush()

            findings_created = 0
            for d in drift_candidates:
                fkey = (d.commitment_id, d.finding_type, d.evidence_id, d.amendment_id)
                if fkey in verified_finding_keys:
                    continue
                persist_db.add(
                    Finding(
                        project_id=project_id,
                        commitment_id=d.commitment_id,
                        evidence_id=d.evidence_id,
                        match_id=d.match_id,
                        analysis_run_id=run_id,
                        amendment_id=d.amendment_id,
                        finding_type=d.finding_type,
                        classification=d.classification,
                        discrepancy_status=d.discrepancy_status,
                        original_statement=d.original_statement,
                        later_statement=d.later_statement,
                        difference=d.difference,
                        explanation=d.explanation,
                        expected_value=d.expected_value,
                        reported_value=d.reported_value,
                        expected_unit=d.expected_unit,
                        reported_unit=d.reported_unit,
                        expected_deadline=d.expected_deadline,
                        reported_date=d.reported_date,
                        deterministic_metrics=d.deterministic_metrics,
                        missing_or_contradictory_details=d.missing_or_contradictory_details,
                        confidence=d.confidence,
                        source_citations=d.source_citations,
                        ai_snapshot=d.ai_snapshot,
                        is_active=True,
                        review_status="pending_review",
                    )
                )
                findings_created += 1

            locked_run.status = "partial_completed" if llm_failures > 0 else "completed"
            locked_run.completed_at = now
            locked_run.commitments_analyzed = len(approved_commitments)
            locked_run.evidence_analyzed = len(active_evidence)
            locked_run.matches_created = len(created_match_rows)
            locked_run.findings_created = findings_created
            if llm_failures > 0:
                locked_run.error_code = last_err_code
                locked_run.public_error = last_pub_err
            persist_db.add(
                AuditEvent(
                    action="accountability.analysis.completed",
                    entity_type="accountability_analysis_run",
                    entity_id=locked_run.id,
                    changes={
                        "project_id": str(project_id),
                        "matches_created": len(created_match_rows),
                        "findings_created": findings_created,
                        "status": locked_run.status,
                    },
                )
            )
            persist_db.commit()
    except Exception as exc:
        logger.exception(
            "Unhandled failure inside accountability analysis run %s", run_id
        )
        try:
            with SessionLocal() as err_db:
                err_db.execute(
                    update(AccountabilityAnalysisRun)
                    .where(
                        AccountabilityAnalysisRun.id == run_id,
                        AccountabilityAnalysisRun.status == "processing",
                    )
                    .values(
                        status="failed",
                        completed_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC),
                        error=str(exc)[:4000],
                        error_code="ANALYSIS_ERROR",
                        public_error="Accountability analysis failed unexpectedly. Retry analysis.",
                    )
                )
                err_db.commit()
        except Exception:
            logger.exception("Failed to record worker failure for run %s", run_id)
    finally:
        with _lock:
            _active_futures.pop(run_id, None)


def enqueue_accountability_analysis(
    db: Session,
    project_id: UUID,
    *,
    reassess: bool = False,
    reassessment_reason: str | None = None,
    as_of_date: date | None = None,
    llm_provider_factory: Callable[[], LLMProvider] | None = None,
) -> AccountabilityAnalysisRun:
    """Validate prerequisites, acquire project concurrency lock, and enqueue analysis."""
    get_project(db, project_id)

    active = db.execute(
        select(AccountabilityAnalysisRun)
        .where(
            AccountabilityAnalysisRun.project_id == project_id,
            AccountabilityAnalysisRun.status == "processing",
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
            active.error = "Abandoned accountability analysis run recovered."
            active.error_code = "ANALYSIS_RECOVERED"
            active.public_error = (
                "Previous accountability run did not finish. Retry analysis."
            )
            db.commit()
            raise HTTPException(
                status_code=409,
                detail="Abandoned accountability analysis recovered. Retry analysis.",
            )
        raise HTTPException(
            status_code=409,
            detail="Accountability analysis already in progress for project.",
        )

    approved_count = len(
        db.execute(
            select(Commitment.id).where(
                Commitment.project_id == project_id,
                Commitment.is_active.is_(True),
                Commitment.review_status == "approved",
            )
        )
        .scalars()
        .all()
    )
    if approved_count == 0:
        raise HTTPException(
            status_code=422,
            detail="Approve at least one extracted commitment before running matching and drift analysis.",
        )

    latest = db.execute(
        select(AccountabilityAnalysisRun)
        .where(AccountabilityAnalysisRun.project_id == project_id)
        .order_by(AccountabilityAnalysisRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if reassess:
        trigger_type = "reassessment"
    elif latest is not None and latest.status == "failed":
        trigger_type = "retry"
    else:
        trigger_type = "manual"

    run = AccountabilityAnalysisRun(
        project_id=project_id,
        status="processing",
        trigger_type=trigger_type,
        model_name=settings.ollama_model,
        prompt_version=MATCHING_PROMPT_VERSION,
        schema_version=MATCHING_SCHEMA_VERSION,
        reassessment_reason=reassessment_reason,
        started_at=datetime.now(UTC),
        worker_instance_id=INSTANCE_ID,
    )
    db.add(run)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_accountability_analysis_one_processing":
            raise HTTPException(
                status_code=409,
                detail="Accountability analysis already in progress for project.",
            ) from exc
        raise
    db.refresh(run)

    run_id = run.id
    executor = _get_executor()
    with _lock:
        future = executor.submit(
            _execute_accountability_run,
            run_id,
            project_id,
            as_of_date=as_of_date,
            llm_provider_factory=llm_provider_factory,
        )
        _active_futures[run_id] = future
    return run

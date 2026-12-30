"""Orchestration engine for bounded AI evidence extraction, validation, and provenance."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
import logging
import re
from uuid import UUID

from pydantic import ValidationError

from app.ai.base import LLMGenerationRequest, LLMProvider
from app.ai.evidence_prompts import (
    EVIDENCE_EXTRACTION_JSON_SCHEMA,
    EVIDENCE_PROMPT_VERSION,
    EVIDENCE_SCHEMA_VERSION,
    EVIDENCE_SYSTEM_PROMPT,
    build_evidence_chunk_user_prompt,
)
from app.ai.evidence_schemas import (
    EvidenceExtractionEngineResult,
    RawEvidenceExtractionResponse,
    RawExtractedEvidence,
    ValidatedEvidenceCandidate,
)
from app.ai.exceptions import (
    LLMConfigurationError,
    LLMConnectionError,
    LLMError,
    LLMModelNotFoundError,
)
from app.ai.ollama_client import get_llm_provider
from app.ai.schemas import ChunkProcessingResult, ValidationResult
from app.core.config import settings
from app.services.commitment_chunking import (
    DocumentChunk,
    PageRecordLike,
    build_document_chunks,
)
from app.services.commitment_validation import (
    normalize_category,
    normalize_unit,
    parse_deadline,
    verify_source_references,
)

logger = logging.getLogger(__name__)

EvidenceChunkProgressCallback = Callable[
    [int, int, int, list[ChunkProcessingResult]],
    None,
]


def _validate_and_normalize_evidence(
    raw: RawExtractedEvidence,
    *,
    document_id: UUID,
    document_extraction_run_id: UUID,
    chunk: DocumentChunk,
    pages_in_run: list[PageRecordLike],
    model_name: str,
    extraction_timestamp: datetime,
    fallback_document_date: date | None = None,
    fallback_period_start: date | None = None,
    fallback_period_end: date | None = None,
) -> tuple[ValidatedEvidenceCandidate | None, ValidationResult]:
    flags: list[str] = []
    verified_refs, ref_errors = verify_source_references(
        raw.source_references,
        document_id=document_id,
        document_extraction_run_id=document_extraction_run_id,
        chunk=chunk,
        pages_in_run=pages_in_run,
    )
    if ref_errors:
        flags.append("partial_unverified_source_reference")
    if not verified_refs:
        return None, ValidationResult(
            is_valid=False,
            flags=flags,
            rejection_reasons=ref_errors or ["No verified source reference found."],
        )

    measured = raw.measured_value
    if measured is not None:
        if measured < Decimal("0"):
            flags.append("negative_measurement_cleared")
            measured = None
        else:
            try:
                measured = measured.quantize(Decimal("0.000001"))
            except InvalidOperation:
                flags.append("measurement_precision_overflow")
                measured = None

    unit, unit_normalized = normalize_unit(raw.unit)
    if unit_normalized:
        flags.append("unit_normalized")

    ev_date, ev_date_text, _ = parse_deadline(raw.evidence_date)
    if ev_date is None and ev_date_text is not None:
        flags.append("non_exact_evidence_date")
    if ev_date is None and fallback_document_date is not None:
        ev_date = fallback_document_date
        flags.append("inherited_document_date")

    p_start, p_start_text, _ = parse_deadline(raw.reporting_period_start)
    p_end, p_end_text, _ = parse_deadline(raw.reporting_period_end)
    if p_start is None and fallback_period_start is not None:
        p_start = fallback_period_start
    if p_end is None and fallback_period_end is not None:
        p_end = fallback_period_end

    if p_start is not None and p_end is not None and p_end < p_start:
        flags.append("invalid_reporting_period_cleared")
        p_start = None
        p_end = None

    period_label = raw.reporting_period_label
    if period_label is None and (p_start_text or p_end_text):
        period_label = " to ".join(part for part in (p_start_text, p_end_text) if part)[
            :100
        ]

    if raw.evidence_tier == "activity_reported":
        flags.append("activity_only_no_outcome_verification")
    if measured is None:
        flags.append("missing_numeric_measurement")

    primary = verified_refs[0]
    confidence = Decimal(str(round(raw.confidence, 4))).quantize(Decimal("0.0001"))
    candidate = ValidatedEvidenceCandidate(
        title=raw.title[:255],
        description=raw.description,
        reported_activity=raw.reported_activity or raw.description or raw.title,
        evidence_type=raw.evidence_type,
        evidence_tier=raw.evidence_tier,
        category=normalize_category(raw.category),
        responsible_entity=(
            raw.responsible_organization[:255] if raw.responsible_organization else None
        ),
        measured_value=measured,
        unit=unit,
        evidence_date=ev_date,
        reporting_period_start=p_start,
        reporting_period_end=p_end,
        reporting_period_label=period_label[:100] if period_label else None,
        location=raw.location[:255] if raw.location else None,
        confidence=confidence,
        ambiguous_or_missing=list(dict.fromkeys(raw.ambiguous_or_missing)),
        validation_flags=list(dict.fromkeys(flags)),
        source_references=verified_refs,
        source_page=primary.page_number,
        source_reference=primary.source_section_ref[:500],
        source_quote=primary.quote,
        source_section_ref=primary.source_section_ref[:100],
        source_char_start=primary.char_start,
        source_char_end=primary.char_end,
        document_page_id=primary.document_page_id,
        review_status="pending_review",
        model_name=model_name,
        prompt_version=EVIDENCE_PROMPT_VERSION,
        schema_version=EVIDENCE_SCHEMA_VERSION,
        extraction_timestamp=extraction_timestamp,
    )
    return candidate, ValidationResult(is_valid=True, flags=candidate.validation_flags)


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _deduplicate_evidence(
    candidates: list[ValidatedEvidenceCandidate],
) -> tuple[list[ValidatedEvidenceCandidate], int]:
    unique: list[ValidatedEvidenceCandidate] = []
    removed = 0
    for item in candidates:
        matched_idx = next(
            (
                idx
                for idx, existing in enumerate(unique)
                if _norm_key(existing.title) == _norm_key(item.title)
                and existing.evidence_tier == item.evidence_tier
                and existing.measured_value == item.measured_value
                and (existing.unit or "").lower() == (item.unit or "").lower()
                and existing.evidence_date == item.evidence_date
                and existing.reporting_period_start == item.reporting_period_start
                and existing.reporting_period_end == item.reporting_period_end
                and (existing.location or "").lower() == (item.location or "").lower()
            ),
            None,
        )
        if matched_idx is None:
            unique.append(item)
        else:
            existing = unique[matched_idx]
            merged_refs = list(existing.source_references)
            seen = {
                (ref.document_page_id, ref.char_start, ref.char_end)
                for ref in merged_refs
            }
            for ref in item.source_references:
                key = (ref.document_page_id, ref.char_start, ref.char_end)
                if key not in seen:
                    seen.add(key)
                    merged_refs.append(ref)
            unique[matched_idx] = existing.model_copy(
                update={
                    "description": existing.description or item.description,
                    "reported_activity": existing.reported_activity
                    or item.reported_activity,
                    "confidence": max(existing.confidence, item.confidence),
                    "source_references": merged_refs,
                }
            )
            removed += 1
    return unique, removed


def run_evidence_extraction_engine(
    *,
    document_id: UUID,
    document_filename: str,
    document_extraction_run_id: UUID,
    pages: list[PageRecordLike],
    llm_provider: LLMProvider | None = None,
    document_date: date | None = None,
    reporting_period_start: date | None = None,
    reporting_period_end: date | None = None,
    chunk_size_chars: int | None = None,
    chunk_overlap_chars: int | None = None,
    max_input_tokens: int | None = None,
    max_output_tokens: int | None = None,
    progress_callback: EvidenceChunkProgressCallback | None = None,
) -> EvidenceExtractionEngineResult:
    """Chunk DocumentPage rows, extract structured evidence via LLM, validate, and deduplicate."""
    provider = llm_provider or get_llm_provider()
    effective_chunk_size = (
        chunk_size_chars
        if chunk_size_chars is not None
        else settings.llm_chunk_size_chars
    )
    effective_overlap = (
        chunk_overlap_chars
        if chunk_overlap_chars is not None
        else settings.llm_chunk_overlap_chars
    )
    effective_max_input = (
        max_input_tokens
        if max_input_tokens is not None
        else settings.llm_max_input_tokens
    )
    effective_max_output = (
        max_output_tokens
        if max_output_tokens is not None
        else settings.llm_max_output_tokens
    )

    chunks = build_document_chunks(
        pages,
        chunk_size_chars=effective_chunk_size,
        chunk_overlap_chars=effective_overlap,
        max_input_tokens=effective_max_input,
    )
    if not chunks:
        return EvidenceExtractionEngineResult(
            status="completed",
            document_id=document_id,
            document_extraction_run_id=document_extraction_run_id,
            model_name=provider.model_name,
            prompt_version=EVIDENCE_PROMPT_VERSION,
            schema_version=EVIDENCE_SCHEMA_VERSION,
            chunk_count=0,
            processed_chunks=0,
            failed_chunks=0,
            chunk_statuses=[],
            candidates=[],
        )

    period_label_meta = None
    if reporting_period_start or reporting_period_end:
        period_label_meta = (
            f"{reporting_period_start or '?'} to {reporting_period_end or '?'}"
        )

    chunk_statuses: list[ChunkProcessingResult] = []
    raw_valid: list[ValidatedEvidenceCandidate] = []
    rejected_count = 0
    processed_chunks = 0
    failed_chunks = 0
    last_error_code: str | None = None
    last_error_message: str | None = None
    last_public_error: str | None = None
    total_chunks = len(chunks)

    for chunk in chunks:
        user_prompt = build_evidence_chunk_user_prompt(
            document_filename=document_filename,
            chunk_index=chunk.chunk_index,
            total_chunks=total_chunks,
            rendered_blocks=chunk.rendered_text,
            document_date=document_date.isoformat() if document_date else None,
            reporting_period_label=period_label_meta,
        )
        try:
            llm_response = provider.generate_structured(
                LLMGenerationRequest(
                    system_prompt=EVIDENCE_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    json_schema=EVIDENCE_EXTRACTION_JSON_SCHEMA,
                    temperature=0.0,
                    max_input_tokens=effective_max_input,
                    max_output_tokens=effective_max_output,
                )
            )
            parsed = RawEvidenceExtractionResponse.model_validate(
                llm_response.parsed_json
            )
            now = datetime.now(UTC)
            chunk_candidates: list[ValidatedEvidenceCandidate] = []
            for raw_item in parsed.evidence_items:
                candidate, validation = _validate_and_normalize_evidence(
                    raw_item,
                    document_id=document_id,
                    document_extraction_run_id=document_extraction_run_id,
                    chunk=chunk,
                    pages_in_run=pages,
                    model_name=llm_response.model,
                    extraction_timestamp=now,
                    fallback_document_date=document_date,
                    fallback_period_start=reporting_period_start,
                    fallback_period_end=reporting_period_end,
                )
                if validation.is_valid and candidate is not None:
                    chunk_candidates.append(candidate)
                else:
                    rejected_count += 1
            raw_valid.extend(chunk_candidates)
            processed_chunks += 1
            chunk_statuses.append(
                ChunkProcessingResult(
                    chunk_index=chunk.chunk_index,
                    chunk_id=chunk.chunk_id,
                    status="completed",
                    page_ids=chunk.page_ids,
                    candidate_count=len(chunk_candidates),
                )
            )
        except (LLMModelNotFoundError, LLMConfigurationError) as exc:
            return EvidenceExtractionEngineResult(
                status="failed",
                document_id=document_id,
                document_extraction_run_id=document_extraction_run_id,
                model_name=provider.model_name,
                prompt_version=EVIDENCE_PROMPT_VERSION,
                schema_version=EVIDENCE_SCHEMA_VERSION,
                chunk_count=total_chunks,
                processed_chunks=0,
                failed_chunks=total_chunks,
                chunk_statuses=[
                    ChunkProcessingResult(
                        chunk_index=chunk.chunk_index,
                        chunk_id=chunk.chunk_id,
                        status="failed",
                        page_ids=chunk.page_ids,
                        error_code=exc.code,
                        error_message=exc.public_message,
                    )
                ],
                candidates=[],
                error_code=exc.code,
                error_message=str(exc)[:4000],
                public_error=exc.public_message,
            )
        except (LLMError, ValidationError) as exc:
            failed_chunks += 1
            if isinstance(exc, LLMError):
                err_code = exc.code
                pub_msg = exc.public_message
                raw_msg = str(exc)
            else:
                err_code = "LLM_SCHEMA_VALIDATION_ERROR"
                pub_msg = (
                    "AI model returned evidence output that failed schema validation."
                )
                raw_msg = str(exc)
            last_error_code = err_code
            last_error_message = raw_msg[:4000]
            last_public_error = pub_msg
            chunk_statuses.append(
                ChunkProcessingResult(
                    chunk_index=chunk.chunk_index,
                    chunk_id=chunk.chunk_id,
                    status="failed",
                    page_ids=chunk.page_ids,
                    error_code=err_code,
                    error_message=pub_msg,
                )
            )
            if isinstance(exc, LLMConnectionError) and processed_chunks == 0:
                return EvidenceExtractionEngineResult(
                    status="failed",
                    document_id=document_id,
                    document_extraction_run_id=document_extraction_run_id,
                    model_name=provider.model_name,
                    prompt_version=EVIDENCE_PROMPT_VERSION,
                    schema_version=EVIDENCE_SCHEMA_VERSION,
                    chunk_count=total_chunks,
                    processed_chunks=0,
                    failed_chunks=failed_chunks,
                    chunk_statuses=chunk_statuses,
                    candidates=[],
                    error_code=err_code,
                    error_message=last_error_message,
                    public_error=pub_msg,
                )
        finally:
            if progress_callback is not None:
                progress_callback(
                    processed_chunks,
                    failed_chunks,
                    total_chunks,
                    list(chunk_statuses),
                )

    if processed_chunks == 0 and failed_chunks > 0:
        return EvidenceExtractionEngineResult(
            status="failed",
            document_id=document_id,
            document_extraction_run_id=document_extraction_run_id,
            model_name=provider.model_name,
            prompt_version=EVIDENCE_PROMPT_VERSION,
            schema_version=EVIDENCE_SCHEMA_VERSION,
            chunk_count=total_chunks,
            processed_chunks=0,
            failed_chunks=failed_chunks,
            rejected_candidates_count=rejected_count,
            chunk_statuses=chunk_statuses,
            candidates=[],
            error_code=last_error_code or "EXTRACTION_FAILED",
            error_message=last_error_message
            or "All chunks failed during evidence extraction.",
            public_error=last_public_error
            or "Evidence extraction failed across all document chunks.",
        )

    deduped, deduplicated_count = _deduplicate_evidence(raw_valid)
    status_value = "partial_completed" if failed_chunks > 0 else "completed"
    return EvidenceExtractionEngineResult(
        status=status_value,
        document_id=document_id,
        document_extraction_run_id=document_extraction_run_id,
        model_name=provider.model_name,
        prompt_version=EVIDENCE_PROMPT_VERSION,
        schema_version=EVIDENCE_SCHEMA_VERSION,
        chunk_count=total_chunks,
        processed_chunks=processed_chunks,
        failed_chunks=failed_chunks,
        rejected_candidates_count=rejected_count,
        deduplicated_count=deduplicated_count,
        chunk_statuses=chunk_statuses,
        candidates=deduped,
        error_code=last_error_code if failed_chunks > 0 else None,
        error_message=last_error_message if failed_chunks > 0 else None,
        public_error=(
            f"Completed with {failed_chunks} failed chunk(s). Review extracted evidence or retry."
            if failed_chunks > 0
            else None
        ),
    )

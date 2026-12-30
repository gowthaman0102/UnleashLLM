"""Orchestration engine for bounded AI environmental commitment extraction."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
import logging
from uuid import UUID

from pydantic import ValidationError

from app.ai.base import LLMGenerationRequest, LLMProvider
from app.ai.exceptions import (
    LLMConfigurationError,
    LLMConnectionError,
    LLMError,
    LLMModelNotFoundError,
)
from app.ai.ollama_client import get_llm_provider
from app.ai.prompts import (
    COMMITMENT_EXTRACTION_JSON_SCHEMA,
    PROMPT_VERSION,
    SCHEMA_VERSION,
    SYSTEM_PROMPT,
    build_chunk_user_prompt,
)
from app.ai.schemas import (
    ChunkProcessingResult,
    ExtractionEngineResult,
    RawCommitmentExtractionResponse,
    ValidatedCommitmentCandidate,
)
from app.core.config import settings
from app.services.commitment_chunking import PageRecordLike, build_document_chunks
from app.services.commitment_validation import (
    deduplicate_candidates,
    validate_and_normalize_candidate,
)

logger = logging.getLogger(__name__)

ChunkProgressCallback = Callable[
    [int, int, int, list[ChunkProcessingResult]],
    None,
]


def run_commitment_extraction_engine(
    *,
    document_id: UUID,
    document_filename: str,
    document_extraction_run_id: UUID,
    pages: list[PageRecordLike],
    llm_provider: LLMProvider | None = None,
    chunk_size_chars: int | None = None,
    chunk_overlap_chars: int | None = None,
    max_input_tokens: int | None = None,
    max_output_tokens: int | None = None,
    progress_callback: ChunkProgressCallback | None = None,
) -> ExtractionEngineResult:
    """Chunk DocumentPage rows, extract structured commitments via LLM, validate, and deduplicate."""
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
        return ExtractionEngineResult(
            status="completed",
            document_id=document_id,
            document_extraction_run_id=document_extraction_run_id,
            model_name=provider.model_name,
            prompt_version=PROMPT_VERSION,
            schema_version=SCHEMA_VERSION,
            chunk_count=0,
            processed_chunks=0,
            failed_chunks=0,
            chunk_statuses=[],
            candidates=[],
        )

    chunk_statuses: list[ChunkProcessingResult] = []
    raw_validated_candidates: list[ValidatedCommitmentCandidate] = []
    rejected_count = 0
    processed_chunks = 0
    failed_chunks = 0
    last_error_code: str | None = None
    last_error_message: str | None = None
    last_public_error: str | None = None
    total_chunks = len(chunks)

    for chunk in chunks:
        user_prompt = build_chunk_user_prompt(
            document_filename=document_filename,
            chunk_index=chunk.chunk_index,
            total_chunks=total_chunks,
            rendered_blocks=chunk.rendered_text,
        )
        try:
            llm_response = provider.generate_structured(
                LLMGenerationRequest(
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    json_schema=COMMITMENT_EXTRACTION_JSON_SCHEMA,
                    temperature=0.0,
                    max_input_tokens=effective_max_input,
                    max_output_tokens=effective_max_output,
                )
            )
            parsed = RawCommitmentExtractionResponse.model_validate(
                llm_response.parsed_json
            )
            now = datetime.now(UTC)
            chunk_valid: list[ValidatedCommitmentCandidate] = []
            for raw_item in parsed.commitments:
                candidate, validation = validate_and_normalize_candidate(
                    raw_item,
                    document_id=document_id,
                    document_extraction_run_id=document_extraction_run_id,
                    chunk=chunk,
                    pages_in_run=pages,
                    model_name=llm_response.model,
                    extraction_timestamp=now,
                )
                if validation.is_valid and candidate is not None:
                    chunk_valid.append(candidate)
                else:
                    rejected_count += 1
                    logger.info(
                        "Rejected unverified commitment candidate on document %s chunk %s: %s",
                        document_id,
                        chunk.chunk_index,
                        validation.rejection_reasons,
                    )

            raw_validated_candidates.extend(chunk_valid)
            processed_chunks += 1
            chunk_statuses.append(
                ChunkProcessingResult(
                    chunk_index=chunk.chunk_index,
                    chunk_id=chunk.chunk_id,
                    status="completed",
                    page_ids=chunk.page_ids,
                    candidate_count=len(chunk_valid),
                )
            )
        except (LLMModelNotFoundError, LLMConfigurationError) as exc:
            # Non-recoverable configuration/model errors abort immediately without persisting partial candidates
            return ExtractionEngineResult(
                status="failed",
                document_id=document_id,
                document_extraction_run_id=document_extraction_run_id,
                model_name=provider.model_name,
                prompt_version=PROMPT_VERSION,
                schema_version=SCHEMA_VERSION,
                chunk_count=total_chunks,
                processed_chunks=0,
                failed_chunks=total_chunks,
                rejected_candidates_count=0,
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
                    "AI model returned structured output that failed schema validation."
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
            # If Ollama becomes unreachable on the very first chunk, fail immediately
            if isinstance(exc, LLMConnectionError) and processed_chunks == 0:
                return ExtractionEngineResult(
                    status="failed",
                    document_id=document_id,
                    document_extraction_run_id=document_extraction_run_id,
                    model_name=provider.model_name,
                    prompt_version=PROMPT_VERSION,
                    schema_version=SCHEMA_VERSION,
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
        return ExtractionEngineResult(
            status="failed",
            document_id=document_id,
            document_extraction_run_id=document_extraction_run_id,
            model_name=provider.model_name,
            prompt_version=PROMPT_VERSION,
            schema_version=SCHEMA_VERSION,
            chunk_count=total_chunks,
            processed_chunks=0,
            failed_chunks=failed_chunks,
            rejected_candidates_count=rejected_count,
            chunk_statuses=chunk_statuses,
            candidates=[],
            error_code=last_error_code or "EXTRACTION_FAILED",
            error_message=last_error_message or "All chunks failed during extraction.",
            public_error=last_public_error
            or "Commitment extraction failed across all document chunks.",
        )

    deduped, deduplicated_count = deduplicate_candidates(raw_validated_candidates)
    status_value = "partial_completed" if failed_chunks > 0 else "completed"
    return ExtractionEngineResult(
        status=status_value,
        document_id=document_id,
        document_extraction_run_id=document_extraction_run_id,
        model_name=provider.model_name,
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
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
            f"Completed with {failed_chunks} failed chunk(s). Review extracted candidates or retry."
            if failed_chunks > 0
            else None
        ),
    )

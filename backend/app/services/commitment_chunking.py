"""Bounded document chunking over verified Phase 3 DocumentPage records."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Protocol
from uuid import UUID

from app.ai.ollama_client import estimate_tokens
from app.ai.prompts import SYSTEM_PROMPT


class PageRecordLike(Protocol):
    """Minimal protocol satisfied by DocumentPage ORM models and test doubles."""

    id: UUID
    document_id: UUID
    extraction_run_id: UUID | None
    page_number: int
    extracted_text: str
    source_section: str | None
    source_section_index: int | None


@dataclass(frozen=True)
class SourceBlockSlice:
    """One slice of a DocumentPage with exact character offset provenance."""

    block_ref: str
    document_page_id: UUID
    document_id: UUID
    extraction_run_id: UUID
    page_number: int
    source_section: str | None
    source_section_index: int | None
    source_section_ref: str
    full_page_text: str
    text: str
    char_start: int
    char_end: int


@dataclass(frozen=True)
class DocumentChunk:
    """Bounded prompt-ready group of SourceBlockSlice segments."""

    chunk_index: int
    chunk_id: str
    blocks: list[SourceBlockSlice] = field(default_factory=list)
    rendered_text: str = ""
    page_ids: list[UUID] = field(default_factory=list)


def format_source_section_ref(
    page_number: int,
    source_section: str | None,
    source_section_index: int | None,
) -> str:
    """Produce a human-readable section reference respecting PDF/TXT/DOCX conventions."""
    if source_section in {"paragraph", "table"}:
        index_label = source_section_index if source_section_index is not None else 1
        return f"{source_section} {index_label} (logical page {page_number})"
    if source_section == "form_feed_page":
        return f"section {page_number}"
    return f"page {page_number}"


def _find_split_end(text: str, start: int, max_len: int) -> int:
    limit = min(len(text), start + max_len)
    if limit >= len(text):
        return len(text)
    window = text[start:limit]
    for pattern in ("\n\n", "\n", ". ", "? ", "! ", "; ", " "):
        pos = window.rfind(pattern)
        if pos >= max(1, int(max_len * 0.45)):
            return start + pos + len(pattern)
    return limit


def split_page_into_slices(
    page: PageRecordLike,
    *,
    max_slice_chars: int,
    overlap_chars: int,
    block_counter_start: int = 1,
) -> list[SourceBlockSlice]:
    """Split an individual DocumentPage into bounded slices preserving exact offsets."""
    text = page.extracted_text or ""
    if not text.strip():
        return []
    extraction_run_id = page.extraction_run_id
    if extraction_run_id is None:
        raise ValueError(f"DocumentPage {page.id} is missing extraction_run_id.")

    section_ref = format_source_section_ref(
        page.page_number, page.source_section, page.source_section_index
    )

    if len(text) <= max_slice_chars:
        return [
            SourceBlockSlice(
                block_ref=f"block_{block_counter_start}",
                document_page_id=page.id,
                document_id=page.document_id,
                extraction_run_id=extraction_run_id,
                page_number=page.page_number,
                source_section=page.source_section,
                source_section_index=page.source_section_index,
                source_section_ref=section_ref,
                full_page_text=text,
                text=text,
                char_start=0,
                char_end=len(text),
            )
        ]

    slices: list[SourceBlockSlice] = []
    start = 0
    counter = block_counter_start
    effective_overlap = min(overlap_chars, max(0, max_slice_chars // 3))
    while start < len(text):
        end = _find_split_end(text, start, max_slice_chars)
        segment = text[start:end]
        if segment.strip():
            slices.append(
                SourceBlockSlice(
                    block_ref=f"block_{counter}",
                    document_page_id=page.id,
                    document_id=page.document_id,
                    extraction_run_id=extraction_run_id,
                    page_number=page.page_number,
                    source_section=page.source_section,
                    source_section_index=page.source_section_index,
                    source_section_ref=section_ref,
                    full_page_text=text,
                    text=segment,
                    char_start=start,
                    char_end=end,
                )
            )
            counter += 1
        if end >= len(text):
            break
        next_start = max(start + 1, end - effective_overlap)
        # Advance cleanly to next word boundary when inside whitespace/text
        while (
            next_start < end and next_start > start and text[next_start - 1].isalnum()
        ):
            if end - next_start <= 30:
                break
            next_start += 1
        start = next_start
    return slices


def _render_block(block: SourceBlockSlice) -> str:
    section_attr = block.source_section or "page"
    section_idx = (
        block.source_section_index if block.source_section_index is not None else 1
    )
    return (
        f'[SOURCE_BLOCK block_ref="{block.block_ref}" '
        f"page_number={block.page_number} "
        f'source_section="{section_attr}" '
        f"source_section_index={section_idx}]\n"
        f"{block.text.strip()}\n"
        "[/SOURCE_BLOCK]"
    )


def _trailing_overlap_block(
    previous_block: SourceBlockSlice,
    *,
    overlap_chars: int,
    block_ref: str,
) -> SourceBlockSlice | None:
    """Create a small tail overlap slice without duplicating full pages."""
    if overlap_chars <= 0:
        return None
    text = previous_block.text
    if len(text) <= overlap_chars:
        return SourceBlockSlice(
            block_ref=block_ref,
            document_page_id=previous_block.document_page_id,
            document_id=previous_block.document_id,
            extraction_run_id=previous_block.extraction_run_id,
            page_number=previous_block.page_number,
            source_section=previous_block.source_section,
            source_section_index=previous_block.source_section_index,
            source_section_ref=previous_block.source_section_ref,
            full_page_text=previous_block.full_page_text,
            text=text,
            char_start=previous_block.char_start,
            char_end=previous_block.char_end,
        )

    tail_start_rel = max(0, len(text) - overlap_chars)
    boundary = re.search(r"(?<=[.\n])\s+", text[tail_start_rel:])
    if boundary and tail_start_rel + boundary.end() < len(text) - 40:
        tail_start_rel += boundary.end()
    else:
        space_pos = text.find(" ", tail_start_rel)
        if space_pos != -1 and space_pos < len(text) - 20:
            tail_start_rel = space_pos + 1

    snippet = text[tail_start_rel:]
    if not snippet.strip():
        return None
    return SourceBlockSlice(
        block_ref=block_ref,
        document_page_id=previous_block.document_page_id,
        document_id=previous_block.document_id,
        extraction_run_id=previous_block.extraction_run_id,
        page_number=previous_block.page_number,
        source_section=previous_block.source_section,
        source_section_index=previous_block.source_section_index,
        source_section_ref=previous_block.source_section_ref,
        full_page_text=previous_block.full_page_text,
        text=snippet,
        char_start=previous_block.char_start + tail_start_rel,
        char_end=previous_block.char_end,
    )


def build_document_chunks(
    pages: list[PageRecordLike],
    *,
    chunk_size_chars: int,
    chunk_overlap_chars: int,
    max_input_tokens: int,
) -> list[DocumentChunk]:
    """Build bounded, ordered DocumentChunks over DocumentPage rows."""
    ordered_pages = sorted(
        pages,
        key=lambda p: (
            p.page_number,
            p.source_section_index if p.source_section_index is not None else 0,
            str(p.id),
        ),
    )

    system_tokens = estimate_tokens(SYSTEM_PROMPT) + 350
    max_chunk_tokens = max(512, max_input_tokens - system_tokens)
    effective_max_chars = min(chunk_size_chars, max_chunk_tokens * 3 - 400)
    effective_max_chars = max(500, effective_max_chars)
    # Leave room for [SOURCE_BLOCK] framing per block inside a slice
    max_slice_chars = max(350, effective_max_chars - 250)

    all_slices: list[SourceBlockSlice] = []
    next_counter = 1
    for page in ordered_pages:
        page_slices = split_page_into_slices(
            page,
            max_slice_chars=max_slice_chars,
            overlap_chars=chunk_overlap_chars,
            block_counter_start=next_counter,
        )
        all_slices.extend(page_slices)
        next_counter += len(page_slices)

    if not all_slices:
        return []

    chunks: list[DocumentChunk] = []
    current_blocks: list[SourceBlockSlice] = []
    current_rendered: list[str] = []
    current_chars = 0

    def flush_chunk() -> None:
        nonlocal current_blocks, current_rendered, current_chars
        if not current_blocks:
            return
        idx = len(chunks)
        seen_ids: list[UUID] = []
        for blk in current_blocks:
            if blk.document_page_id not in seen_ids:
                seen_ids.append(blk.document_page_id)
        chunks.append(
            DocumentChunk(
                chunk_index=idx,
                chunk_id=f"chunk_{idx + 1}",
                blocks=list(current_blocks),
                rendered_text="\n\n".join(current_rendered),
                page_ids=seen_ids,
            )
        )
        current_blocks = []
        current_rendered = []
        current_chars = 0

    for block in all_slices:
        rendered = _render_block(block)
        rendered_len = len(rendered) + 2
        projected_chars = current_chars + rendered_len
        projected_tokens = estimate_tokens("\n\n".join([*current_rendered, rendered]))

        if current_blocks and (
            projected_chars > effective_max_chars or projected_tokens > max_chunk_tokens
        ):
            last_block = current_blocks[-1]
            flush_chunk()
            # Carry a bounded tail overlap only across distinct blocks to catch split sentences
            if (
                chunk_overlap_chars > 0
                and last_block.document_page_id != block.document_page_id
            ):
                overlap = _trailing_overlap_block(
                    last_block,
                    overlap_chars=min(chunk_overlap_chars, effective_max_chars // 4),
                    block_ref=f"{last_block.block_ref}_overlap",
                )
                if overlap is not None:
                    overlap_rendered = _render_block(overlap)
                    if len(overlap_rendered) + rendered_len <= effective_max_chars:
                        current_blocks.append(overlap)
                        current_rendered.append(overlap_rendered)
                        current_chars += len(overlap_rendered) + 2

        current_blocks.append(block)
        current_rendered.append(rendered)
        current_chars += rendered_len

    flush_chunk()
    return chunks

"""Synchronous document extraction orchestration."""

from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import fitz
from docx import Document as DocxDocument
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import ROOT_DIR, settings
from app.models.document import Document, DocumentExtractionRun, DocumentPage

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


def _limit_text(text: str) -> tuple[str, bool]:
    if len(text) > settings.max_text_per_page_chars:
        return text[: settings.max_text_per_page_chars], True
    return text, False


def _extract_pdf(path: Path) -> tuple[list[dict], bool, str | None]:
    pages = []
    warning = None
    with fitz.open(path) as pdf:
        if pdf.needs_pass:
            raise ValueError("Encrypted PDF requires a password.")
        if pdf.page_count > settings.max_extraction_pages:
            raise ValueError("PDF exceeds maximum page limit.")
        total = 0
        for index in range(pdf.page_count):
            page = pdf[index]
            text = page.get_text("text")
            if not text.strip() and page.get_images(full=True):
                warning = "OCR unavailable for image-only PDF page."
            text, truncated = _limit_text(text)
            total += len(text)
            if total > settings.max_total_text_chars:
                raise ValueError("PDF exceeds maximum total text limit.")
            pages.append(
                {
                    "page_number": index + 1,
                    "text": text,
                    "section": "page",
                    "section_index": index + 1,
                    "warning": "OCR unavailable for image-only PDF page."
                    if not text.strip() and page.get_images(full=True)
                    else ("Text truncated by configured limit." if truncated else None),
                }
            )
    if not pages:
        warning = "Empty PDF."
    return pages, warning is not None, warning


def _extract_txt(path: Path) -> tuple[list[dict], bool, str | None]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    segments = text.split("\f")
    pages = []
    total = 0
    for index, segment in enumerate(segments, start=1):
        segment, truncated = _limit_text(segment)
        total += len(segment)
        if total > settings.max_total_text_chars:
            raise ValueError("TXT exceeds maximum total text limit.")
        pages.append(
            {
                "page_number": index,
                "text": segment,
                "section": "form_feed_page",
                "section_index": index,
                "warning": "Text truncated by configured limit." if truncated else None,
            }
        )
    if not text:
        return (
            [
                {
                    "page_number": 1,
                    "text": "",
                    "section": "form_feed_page",
                    "section_index": 1,
                    "warning": "Empty TXT document.",
                }
            ],
            True,
            "Empty TXT document.",
        )
    return pages, any(p["warning"] for p in pages), None


def _extract_docx(path: Path) -> tuple[list[dict], bool, str | None]:
    document = DocxDocument(path)
    blocks = []
    paragraph_index = table_index = 0
    body = document.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph_index += 1
            paragraph = next((p for p in document.paragraphs if p._p is child), None)
            if paragraph:
                blocks.append((paragraph.text, "paragraph", paragraph_index))
        elif tag == "tbl":
            table_index += 1
            table = next((t for t in document.tables if t._tbl is child), None)
            if table:
                rows = []
                for row_index, row in enumerate(table.rows, start=1):
                    rows.append(" | ".join(cell.text for cell in row.cells))
                blocks.append(("\n".join(rows), "table", table_index))
    text = "\n".join(value for value, _, _ in blocks)
    text, truncated = _limit_text(text)
    if len(text) > settings.max_total_text_chars:
        raise ValueError("DOCX exceeds maximum total text limit.")
    warning = "Text truncated by configured limit." if truncated else None
    if not text.strip():
        warning = "Empty DOCX document."
    return (
        [
            {
                "page_number": 1,
                "text": text,
                "section": "document",
                "section_index": 1,
                "warning": warning,
            }
        ],
        warning is not None,
        warning,
    )


def extract_document(
    db: Session, document_id: UUID, trigger_type: str = "manual"
) -> DocumentExtractionRun:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    active = db.execute(
        select(DocumentExtractionRun).where(
            DocumentExtractionRun.document_id == document_id,
            DocumentExtractionRun.status == "processing",
        )
    ).scalar_one_or_none()
    if active:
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
    run = DocumentExtractionRun(
        document_id=document_id,
        status="processing",
        extraction_method=ext[1:],
        method_version=METHOD_VERSIONS[ext[1:]],
        started_at=datetime.now(UTC),
        trigger_type=trigger_type,
    )
    document.status = "processing"
    document.extraction_error = None
    db.add(run)
    db.commit()
    db.refresh(run)
    try:
        if ext == ".pdf":
            pages, warning, warning_text = _extract_pdf(path)
        elif ext == ".txt":
            pages, warning, warning_text = _extract_txt(path)
        else:
            pages, warning, warning_text = _extract_docx(path)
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
        run.status = "processed_with_warning" if warning else "processed"
        run.completed_at = datetime.now(UTC)
        document.status = run.status
        document.extraction_error = warning_text
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:
        db.rollback()
        run = db.get(DocumentExtractionRun, run.id)
        document = db.get(Document, document_id)
        run.status = "failed"
        run.completed_at = datetime.now(UTC)
        run.error = str(exc)[:4000]
        document.status = "failed"
        document.extraction_error = str(exc)[:4000]
        db.commit()
        raise HTTPException(
            status_code=422, detail=f"Extraction failed: {str(exc)[:300]}"
        ) from exc

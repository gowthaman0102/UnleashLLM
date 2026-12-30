"""Importable extraction worker process."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import fitz
from docx import Document as DocxDocument

from app.core.config import settings
from app.services.docx_package_service import validate_docx_package
from app.services.worker_registry import process_start_time, write_registry


def _limit(text: str, limits: dict) -> tuple[str, bool]:
    limit = int(limits["max_text_per_page_chars"])
    if len(text) > limit:
        return text[:limit], True
    return text, False


def extract_pdf(path: Path, limits: dict) -> tuple[list[dict], list[str]]:
    pages = []
    warnings = []
    with fitz.open(path) as pdf:
        if pdf.needs_pass:
            raise ValueError("Encrypted PDF requires a password.")
        if pdf.page_count > int(limits["max_extraction_pages"]):
            raise ValueError("PDF exceeds maximum page limit.")
        total = 0
        for index in range(pdf.page_count):
            page = pdf[index]
            text = page.get_text("text")
            image_only = not text.strip() and bool(page.get_images(full=True))
            text, truncated = _limit(text, limits)
            total += len(text)
            if total > int(limits["max_total_text_chars"]):
                raise ValueError("PDF exceeds maximum total text limit.")
            warning = None
            if image_only:
                warning = "OCR unavailable for image-only PDF page."
                warnings.append(warning)
            elif truncated:
                warning = "Text truncated by configured limit."
                warnings.append(warning)
            pages.append(
                {
                    "page_number": index + 1,
                    "text": text,
                    "section": "page",
                    "section_index": index + 1,
                    "warning": warning,
                }
            )
    if not pages:
        warnings.append("Empty PDF.")
    return pages, warnings


def extract_txt(path: Path, limits: dict) -> tuple[list[dict], list[str]]:
    text = path.read_bytes().decode("utf-8-sig")
    segments = text.split("\f")
    pages = []
    warnings = []
    total = 0
    for index, segment in enumerate(segments, start=1):
        segment, truncated = _limit(segment, limits)
        total += len(segment)
        if total > int(limits["max_total_text_chars"]):
            raise ValueError("TXT exceeds maximum total text limit.")
        warning = "Text truncated by configured limit." if truncated else None
        if warning:
            warnings.append(warning)
        pages.append(
            {
                "page_number": index,
                "text": segment,
                "section": "form_feed_page",
                "section_index": index,
                "warning": warning,
            }
        )
    if not text:
        warnings.append("Empty TXT document.")
    return pages, warnings


def extract_docx(path: Path, limits: dict) -> tuple[list[dict], list[str]]:
    validate_docx_package(path)
    document = DocxDocument(path)
    blocks = []
    paragraph_index = table_index = 0
    body = document.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph_index += 1
            paragraph = next(
                (item for item in document.paragraphs if item._p is child), None
            )
            if paragraph is not None:
                blocks.append((paragraph.text, "paragraph", paragraph_index))
        elif tag == "tbl":
            table_index += 1
            table = next((item for item in document.tables if item._tbl is child), None)
            if table is not None:
                rows = []
                for row in table.rows:
                    rows.append(" | ".join(cell.text for cell in row.cells))
                blocks.append(("\n".join(rows), "table", table_index))
    pages = []
    warnings = []
    total = 0
    for block_text, section, section_index in blocks:
        block_text, truncated = _limit(block_text, limits)
        total += len(block_text)
        if total > int(limits["max_total_text_chars"]):
            raise ValueError("DOCX exceeds maximum total text limit.")
        warning = "Text truncated by configured limit." if truncated else None
        if warning:
            warnings.append(warning)
        pages.append(
            {
                "page_number": 1,
                "text": block_text,
                "section": section,
                "section_index": section_index,
                "warning": warning,
            }
        )
    if not blocks:
        warnings.append("Empty DOCX document.")
    return pages, warnings


def main() -> int:
    if len(sys.argv) != 4:
        return 2
    request_path = Path(sys.argv[1])
    result_path = Path(sys.argv[2])
    request = json.loads(request_path.read_text(encoding="utf-8"))
    run_id = request["run_id"]
    worker_token = request["worker_token"]
    pid = os.getpid()
    start_time = process_start_time(pid)
    if start_time is None:
        raise RuntimeError("Unable to verify worker process start time.")
    write_registry(
        run_id,
        worker_token,
        pid,
        start_time,
        int(request["supervisor_pid"]),
        request["supervisor_start_time"],
        int(request["parent_pid"]),
        Path(request["extraction_temp_dir"]),
    )
    if request.get("test_sleep_seconds"):
        time.sleep(float(request["test_sleep_seconds"]))
    try:
        extension = request["extension"]
        path = Path(request["storage_path"])
        limits = request.get(
            "resource_limits",
            {
                "max_extraction_pages": settings.max_extraction_pages,
                "max_text_per_page_chars": settings.max_text_per_page_chars,
                "max_total_text_chars": settings.max_total_text_chars,
            },
        )
        if extension == ".pdf":
            pages, warnings = extract_pdf(path, limits)
        elif extension == ".txt":
            pages, warnings = extract_txt(path, limits)
        elif extension == ".docx":
            pages, warnings = extract_docx(path, limits)
        else:
            raise ValueError("Unsupported document type.")
        result = {
            "status": "ok",
            "pages": pages,
            "warnings": warnings,
            "worker_token": worker_token,
        }
    except Exception as exc:
        result = {
            "status": "error",
            "error_code": type(exc).__name__,
            "error": str(exc)[:4000],
            "worker_token": worker_token,
        }
    temporary = result_path.with_suffix(".json.part")
    temporary.write_text(
        json.dumps(result, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(temporary, result_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

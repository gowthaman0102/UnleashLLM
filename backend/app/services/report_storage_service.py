"""Secure local atomic filesystem storage and cleanup for generated report files."""

from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
from uuid import UUID

from fastapi import HTTPException, status

from app.core.config import ROOT_DIR, settings

_SAFE_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_ALLOWED_FORMATS = {
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
    "json": "application/json; charset=utf-8",
}


def resolve_report_root() -> Path:
    """Resolve the configured report root directory safely inside or from ROOT_DIR."""
    configured = Path(settings.report_dir)
    if configured.is_absolute():
        return configured.resolve()
    return (ROOT_DIR / configured).resolve()


def report_directory(report_id: UUID) -> Path:
    """Return the validated directory path for a specific report UUID."""
    root = resolve_report_root()
    target = (root / str(report_id)).resolve()
    if target.parent != root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid report storage identifier.",
        )
    return target


def write_report_artifact(
    report_id: UUID, filename: str, content: bytes
) -> tuple[str, int, str]:
    """Atomically write report artifact bytes using a .part temporary file and return metadata."""
    if (
        "/" in filename
        or "\\" in filename
        or "\x00" in filename
        or filename in {"", ".", ".."}
    ):
        raise ValueError("Unsafe report artifact filename.")
    directory = report_directory(report_id)
    directory.mkdir(parents=True, exist_ok=True)
    target = (directory / filename).resolve()
    if target.parent != directory:
        raise ValueError("Unsafe resolved report artifact path.")

    part_path = directory / f".{filename}.{os.getpid()}.part"
    try:
        part_path.write_bytes(content)
        os.replace(part_path, target)
    except Exception:
        part_path.unlink(missing_ok=True)
        raise

    digest = sha256(content).hexdigest()
    return filename, len(content), digest


def resolve_download_artifact(
    report_id: UUID, stored_filename: str | None, export_format: str
) -> tuple[Path, str]:
    """Validate and resolve a stored report artifact path safely for streaming download."""
    if export_format not in _ALLOWED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported report export format.",
        )
    if (
        not stored_filename
        or "/" in stored_filename
        or "\\" in stored_filename
        or "\x00" in stored_filename
        or stored_filename in {".", ".."}
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report {export_format.upper()} artifact is unavailable.",
        )
    directory = report_directory(report_id)
    candidate = (directory / stored_filename).resolve()
    if candidate.parent != directory or not candidate.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report {export_format.upper()} artifact was not found.",
        )
    return candidate, _ALLOWED_FORMATS[export_format]


def cleanup_report_artifacts(report_id: UUID) -> None:
    """Remove all stored artifacts and temporary files for a failed or deleted report."""
    try:
        directory = report_directory(report_id)
    except HTTPException:
        return
    if directory.exists():
        shutil.rmtree(directory, ignore_errors=True)


def build_safe_download_filename(
    report_type: str,
    version: int,
    language: str,
    export_format: str,
    report_id: UUID,
) -> str:
    """Build an ASCII-safe HTTP Content-Disposition attachment filename."""
    slug = _SAFE_SLUG_RE.sub("-", report_type.lower()).strip("-") or "report"
    short_id = str(report_id).split("-", 1)[0]
    return f"terratrace-{slug}-v{version}-{language}-{short_id}.{export_format}"

"""Safe local filesystem storage for uploaded documents."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, UploadFile

from app.core.config import ROOT_DIR, settings

ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
}

CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
WORDPROCESSING_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOCX_MAIN_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
)


def _resolve_upload_dir() -> Path:
    configured = Path(settings.upload_dir)
    if configured.is_absolute():
        return configured
    return ROOT_DIR / configured


def validate_upload(file: UploadFile, content: bytes) -> tuple[str, str]:
    """Validate extension, MIME, signature, and size."""
    original_name = file.filename or ""
    if (
        not original_name
        or len(original_name) > 255
        or "\x00" in original_name
        or "/" in original_name
        or "\\" in original_name
    ):
        raise HTTPException(status_code=422, detail="Invalid original filename.")
    extension = Path(original_name).suffix.lower()
    if extension not in settings.allowed_upload_extensions:
        raise HTTPException(status_code=422, detail="Unsupported file extension.")
    if extension not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported file type.")
    if file.content_type not in ALLOWED_MIME_TYPES[extension]:
        raise HTTPException(
            status_code=422, detail="MIME type does not match extension."
        )
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds maximum size.")
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=422, detail="Invalid PDF file signature.")
    if extension == ".docx":
        try:
            with ZipFile(BytesIO(content)) as archive:
                names = set(archive.namelist())
                if not {"[Content_Types].xml", "word/document.xml"}.issubset(names):
                    raise HTTPException(
                        status_code=422,
                        detail="Invalid DOCX ZIP container.",
                    )
                limit = settings.max_upload_mb * 1024 * 1024 + 1
                for entry_name in ("[Content_Types].xml", "word/document.xml"):
                    with archive.open(entry_name) as entry:
                        entry_content = entry.read(limit)
                    if len(entry_content) >= limit:
                        raise HTTPException(
                            status_code=422,
                            detail="DOCX XML entry exceeds upload limit.",
                        )
                    try:
                        root = ElementTree.fromstring(entry_content)
                    except ElementTree.ParseError as exc:
                        raise HTTPException(
                            status_code=422,
                            detail="Invalid DOCX XML structure.",
                        ) from exc
                    if entry_name == "[Content_Types].xml":
                        if root.tag != f"{{{CONTENT_TYPES_NS}}}Types":
                            raise HTTPException(
                                status_code=422,
                                detail="Invalid DOCX content types.",
                            )
                        override = next(
                            (
                                item
                                for item in root
                                if item.tag == f"{{{CONTENT_TYPES_NS}}}Override"
                                and item.get("PartName") == "/word/document.xml"
                            ),
                            None,
                        )
                        if (
                            override is None
                            or override.get("ContentType") != DOCX_MAIN_CONTENT_TYPE
                        ):
                            raise HTTPException(
                                status_code=422,
                                detail="Invalid DOCX document content type.",
                            )
                    elif root.tag != f"{{{WORDPROCESSING_NS}}}document":
                        raise HTTPException(
                            status_code=422,
                            detail="Invalid DOCX document XML.",
                        )
        except BadZipFile as exc:
            raise HTTPException(
                status_code=422,
                detail="Invalid DOCX ZIP container.",
            ) from exc
    if extension == ".txt":
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(
                status_code=422,
                detail="TXT file must be valid UTF-8.",
            ) from exc
        decoded = content.decode("utf-8-sig")
        if any(
            (ord(character) < 32 and character not in "\t\n\r\f")
            or ord(character) == 127
            for character in decoded
        ):
            raise HTTPException(
                status_code=422,
                detail="TXT file contains suspicious control characters.",
            )
    return extension, original_name


def save_upload(content: bytes, extension: str) -> tuple[Path, str, str]:
    """Save upload to safe UUID-based storage and return path/hash/name."""
    upload_dir = _resolve_upload_dir()
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{extension}"
    path = upload_dir / stored_name
    try:
        with path.open("xb") as stored:
            stored.write(content)
    except OSError:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path, stored_name, sha256(content).hexdigest()


def remove_stored_file(path: Path) -> None:
    """Remove a stored file if cleanup is possible."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def resolve_stored_upload_path(
    stored_filename: str, media_type: str | None
) -> tuple[Path, str]:
    """Validate and resolve a stored upload file safely without allowing path traversal."""
    if (
        not stored_filename
        or "/" in stored_filename
        or "\\" in stored_filename
        or "\x00" in stored_filename
        or stored_filename in {".", ".."}
    ):
        raise HTTPException(status_code=404, detail="Stored document file not found.")
    upload_dir = _resolve_upload_dir().resolve()
    candidate = (upload_dir / stored_filename).resolve()
    if candidate.parent != upload_dir or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Stored document file not found.")
    safe_media = media_type if media_type else "application/octet-stream"
    return candidate, safe_media

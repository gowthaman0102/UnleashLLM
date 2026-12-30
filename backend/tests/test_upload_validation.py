"""Secure document upload validation and storage tests."""

from io import BytesIO
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from app.core.config import settings
from app.db.session import SessionLocal
from app.schemas.project import ProjectCreate
from app.services.document_service import upload_document
from app.services.project_service import create_project, delete_project
from app.services.storage_service import validate_upload


def upload_file(name: str, content: bytes, mime: str) -> UploadFile:
    """Create an UploadFile with controlled metadata."""
    return UploadFile(
        filename=name,
        file=BytesIO(content),
        headers=Headers({"content-type": mime}),
    )


def docx_bytes() -> bytes:
    """Create a minimal valid DOCX ZIP container."""
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/'
            'package/2006/content-types"><Override '
            'PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.document.main+xml"/></Types>',
        )
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main"><w:body/></w:document>',
        )
    return buffer.getvalue()


def test_valid_pdf_txt_and_docx_signatures() -> None:
    assert (
        validate_upload(
            upload_file("x.pdf", b"%PDF-1.7\n", "application/pdf"),
            b"%PDF-1.7\n",
        )[0]
        == ".pdf"
    )
    assert (
        validate_upload(
            upload_file("x.txt", "hello".encode(), "text/plain"),
            "hello".encode(),
        )[0]
        == ".txt"
    )
    assert (
        validate_upload(
            upload_file(
                "x.docx",
                docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
            docx_bytes(),
        )[0]
        == ".docx"
    )


def test_valid_pdf_txt_and_docx_uploads_persist(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Valid upload project",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            uploads = [
                ("sample.pdf", b"%PDF-1.7\n", "application/pdf"),
                ("sample.txt", b"hello", "text/plain"),
                (
                    "sample.docx",
                    docx_bytes(),
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document",
                ),
            ]
            for name, content, mime in uploads:
                document = upload_document(
                    db,
                    project.id,
                    upload_file(name, content, mime),
                    content,
                )
                assert document.filename == name
                assert document.status == "uploaded"
                assert Path(document.storage_path).exists()
            assert len(list(tmp_path.iterdir())) == 3
        finally:
            delete_project(db, project.id)
            for path in tmp_path.iterdir():
                path.unlink()


def test_rejects_extension_mime_signature_and_size(monkeypatch) -> None:
    try:
        validate_upload(
            upload_file("x.exe", b"bad", "application/octet-stream"),
            b"bad",
        )
    except HTTPException as exc:
        assert exc.status_code == 422
    else:
        raise AssertionError("unsupported extension should fail")
    try:
        validate_upload(
            upload_file("x.pdf", b"%PDF-1.7\n", "image/png"),
            b"%PDF-1.7\n",
        )
    except HTTPException as exc:
        assert exc.status_code == 422
    else:
        raise AssertionError("MIME spoof should fail")
    try:
        validate_upload(
            upload_file("x.pdf", b"not pdf", "application/pdf"),
            b"not pdf",
        )
    except HTTPException as exc:
        assert exc.status_code == 422
    else:
        raise AssertionError("invalid PDF signature should fail")
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    try:
        validate_upload(
            upload_file("x.txt", b"hello", "text/plain"),
            b"hello",
        )
    except HTTPException as exc:
        assert exc.status_code == 413
    else:
        raise AssertionError("oversized upload should fail")


def test_upload_persists_sha_uuid_metadata_and_project_association(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Upload test project",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            document = upload_document(
                db,
                project.id,
                upload_file("original.pdf", b"%PDF-1.7\n", "application/pdf"),
                b"%PDF-1.7\n",
            )
            assert document.project_id == project.id
            assert document.filename == "original.pdf"
            assert document.stored_filename != "original.pdf"
            assert "/" not in document.stored_filename
            assert "\\" not in document.stored_filename
            assert document.sha256 == sha256(b"%PDF-1.7\n").hexdigest()
            assert document.status == "uploaded"
            assert document.size_bytes == len(b"%PDF-1.7\n")
            stored = Path(document.storage_path)
            assert stored.exists()
            assert stored.name == document.stored_filename
            stored.unlink()
        finally:
            delete_project(db, project.id)


def test_missing_project_and_database_failure_cleanup(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        try:
            upload_document(
                db,
                uuid4(),
                upload_file("x.txt", b"hello", "text/plain"),
                b"hello",
            )
        except HTTPException as exc:
            assert exc.status_code == 404
        else:
            raise AssertionError("missing project should fail")

    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="DB failure project",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        original_commit = db.commit

        def fail_commit() -> None:
            raise RuntimeError("simulated database failure")

        db.commit = fail_commit
        try:
            upload_document(
                db,
                project.id,
                upload_file("x.txt", b"hello", "text/plain"),
                b"hello",
            )
        except RuntimeError:
            pass
        else:
            raise AssertionError("database failure should propagate")
        db.commit = original_commit
        delete_project(db, project.id)
        assert list(tmp_path.iterdir()) == []


def test_rejects_path_traversal_filename() -> None:
    for filename in ("../../evil.pdf", "..\\evil.pdf", "C:\\evil.pdf"):
        try:
            validate_upload(
                upload_file(filename, b"%PDF-1.7\n", "application/pdf"),
                b"%PDF-1.7\n",
            )
        except HTTPException as exc:
            assert exc.status_code == 422
        else:
            raise AssertionError("path traversal filename should fail")


def test_rejects_suspicious_docx_structure() -> None:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
    try:
        validate_upload(
            upload_file(
                "fake.docx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document",
            ),
            buffer.getvalue(),
        )
    except HTTPException as exc:
        assert exc.status_code == 422
    else:
        raise AssertionError("suspicious DOCX structure should fail")


def test_txt_form_feed_is_allowed() -> None:
    assert (
        validate_upload(
            upload_file("pages.txt", "one\fsecond".encode(), "text/plain"),
            "one\fsecond".encode(),
        )[0]
        == ".txt"
    )

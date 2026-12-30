"""Extraction lifecycle tests."""

from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import fitz
from docx import Document
from fastapi import HTTPException
from fastapi import UploadFile
from starlette.datastructures import Headers

from app.db.session import SessionLocal
from app.schemas.project import ProjectCreate
from app.services.document_service import upload_document
from app.services.extraction_service import extract_document
from app.services.project_service import create_project, delete_project


def upload_file(name: str, content: bytes, mime: str) -> UploadFile:
    return UploadFile(
        filename=name, file=BytesIO(content), headers=Headers({"content-type": mime})
    )


def pdf_bytes(pages: int = 1) -> bytes:
    path = Path("stage3_test.pdf")
    document = fitz.open()
    for index in range(pages):
        page = document.new_page()
        page.insert_text((72, 72), f"தமிழ் page {index + 1}")
    document.save(str(path))
    document.close()
    content = path.read_bytes()
    path.unlink()
    return content


def docx_bytes() -> bytes:
    document = Document()
    document.add_paragraph("தமிழ் paragraph")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "தமிழ் table"
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def corrupt_pdf_bytes() -> bytes:
    return b"%PDF-1.7\nbroken"


def encrypted_pdf_bytes() -> bytes:
    path = Path("stage3_encrypted.pdf")
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "encrypted")
    document.save(
        str(path),
        encryption=fitz.PDF_ENCRYPT_AES_256,
        owner_pw="owner",
        user_pw="secret",
    )
    document.close()
    content = path.read_bytes()
    path.unlink()
    return content


def image_only_pdf_bytes() -> bytes:
    path = Path("stage3_image_only.pdf")
    document = fitz.open()
    document.new_page()
    document.save(str(path))
    document.close()
    content = path.read_bytes()
    path.unlink()
    return content


def malformed_docx_bytes() -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        )
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
        )
        archive.writestr(
            "word/_rels/document.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://example.invalid/target" Target="../missing.xml"/></Relationships>',
        )
    return buffer.getvalue()


def test_pdf_txt_docx_extraction_and_history(tmp_path: Path, monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Extraction test",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            uploads = [
                ("multi.pdf", pdf_bytes(2), "application/pdf"),
                ("unicode.txt", "தமிழ்\fsecond".encode(), "text/plain"),
                (
                    "unicode.docx",
                    docx_bytes(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
            ]
            for name, content, mime in uploads:
                document = upload_document(
                    db, project.id, upload_file(name, content, mime), content
                )
                run = extract_document(db, document.id)
                assert run.status in {"processed", "processed_with_warning"}
                assert document.status == run.status
                assert run.extraction_method in {"pdf", "txt", "docx"}
                pages = (
                    db.query(
                        __import__(
                            "app.models.document", fromlist=["DocumentPage"]
                        ).DocumentPage
                    )
                    .filter_by(extraction_run_id=run.id)
                    .all()
                )
                assert pages
                assert all(page.extraction_run_id == run.id for page in pages)
                assert all(page.extraction_method_version for page in pages)
                assert all(page.extraction_timestamp for page in pages)
            assert len(list(tmp_path.iterdir())) == 3
        finally:
            delete_project(db, project.id)
            for path in tmp_path.iterdir():
                path.unlink()


def test_malformed_encrypted_and_image_only_pdf_failures(
    tmp_path: Path, monkeypatch
) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    cases = [
        ("malformed.pdf", corrupt_pdf_bytes(), "application/pdf"),
        ("encrypted.pdf", encrypted_pdf_bytes(), "application/pdf"),
        ("image.pdf", image_only_pdf_bytes(), "application/pdf"),
    ]
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="PDF edge extraction",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            for name, content, mime in cases:
                document = upload_document(
                    db,
                    project.id,
                    upload_file(name, content, mime),
                    content,
                )
                if name == "image.pdf":
                    run = extract_document(db, document.id)
                    assert run.status in {"processed", "processed_with_warning"}
                else:
                    try:
                        extract_document(db, document.id)
                    except HTTPException as exc:
                        assert exc.status_code == 422
                    else:
                        raise AssertionError("malformed/encrypted PDF should fail")
                    db.refresh(document)
                    assert document.status == "failed"
        finally:
            delete_project(db, project.id)
            for path in tmp_path.iterdir():
                path.unlink()


def test_malformed_docx_and_resource_limit(tmp_path: Path, monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="DOCX edge extraction",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            corrupt = upload_document(
                db,
                project.id,
                upload_file(
                    "corrupt.docx",
                    malformed_docx_bytes(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
                malformed_docx_bytes(),
            )
            try:
                extract_document(db, corrupt.id)
            except HTTPException as exc:
                assert exc.status_code == 422
            else:
                raise AssertionError("malformed DOCX should fail")

            document = upload_document(
                db,
                project.id,
                upload_file("limited.txt", b"a" * 100, "text/plain"),
                b"a" * 100,
            )
            monkeypatch.setattr(settings, "max_total_text_chars", 10)
            try:
                extract_document(db, document.id)
            except HTTPException as exc:
                assert exc.status_code == 422
            else:
                raise AssertionError("TXT resource limit should fail")
        finally:
            monkeypatch.setattr(settings, "max_total_text_chars", 5000000)
            delete_project(db, project.id)
            for path in tmp_path.iterdir():
                path.unlink()


def test_duplicate_reextract_and_hash_mismatch(tmp_path: Path, monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Extraction lifecycle",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            content = b"hello"
            document = upload_document(
                db, project.id, upload_file("x.txt", content, "text/plain"), content
            )
            extract_document(db, document.id)
            try:
                extract_document(db, document.id)
            except HTTPException as exc:
                assert exc.status_code == 409
            else:
                raise AssertionError("duplicate extraction should fail")
            reextract = extract_document(db, document.id, "explicit_reextract")
            assert reextract.trigger_type == "explicit_reextract"
            runs = (
                db.query(
                    __import__(
                        "app.models.document", fromlist=["DocumentExtractionRun"]
                    ).DocumentExtractionRun
                )
                .filter_by(document_id=document.id)
                .all()
            )
            assert len(runs) == 2
            Path(document.storage_path).write_bytes(b"changed")
            try:
                extract_document(db, document.id, "explicit_reextract")
            except HTTPException as exc:
                assert exc.status_code == 409
            else:
                raise AssertionError("hash mismatch should fail")
        finally:
            delete_project(db, project.id)
            for path in tmp_path.iterdir():
                path.unlink()


def docx_with_system_and_public_words_bytes() -> bytes:
    """Create a valid DOCX containing prose words 'system' and 'public' plus a table."""
    document = Document()
    document.add_paragraph(
        "The proponent shall install an effluent treatment system and hold a public hearing."
    )
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Monitoring System"
    table.cell(0, 1).text = "Public Disclosure"
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def docx_with_doctype_bytes() -> bytes:
    """Create a DOCX containing an actual XML DOCTYPE declaration."""
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        archive.writestr(
            "word/document.xml",
            '<?xml version="1.0"?>'
            '<!DOCTYPE document SYSTEM "http://example.invalid/xxe.dtd">'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>',
        )
    return buffer.getvalue()


def test_docx_prose_with_system_and_public_extracts_while_real_doctype_is_rejected(
    tmp_path: Path, monkeypatch
) -> None:
    from app.core.config import settings
    from app.models.document import DocumentExtractionRun, DocumentPage

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="DOCX regression project",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            valid_bytes = docx_with_system_and_public_words_bytes()
            valid_doc = upload_document(
                db,
                project.id,
                upload_file(
                    "system_public.docx",
                    valid_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
                valid_bytes,
            )
            run = extract_document(db, valid_doc.id)
            assert run.status == "processed"
            assert run.error_code is None
            pages = (
                db.query(DocumentPage)
                .filter_by(extraction_run_id=run.id)
                .order_by(DocumentPage.source_section_index.asc())
                .all()
            )
            assert len(pages) == 2
            assert pages[0].source_section == "paragraph"
            assert "treatment system" in pages[0].extracted_text
            assert pages[1].source_section == "table"
            assert "Public Disclosure" in pages[1].extracted_text

            xxe_bytes = docx_with_doctype_bytes()
            xxe_doc = upload_document(
                db,
                project.id,
                upload_file(
                    "xxe.docx",
                    xxe_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
                xxe_bytes,
            )
            try:
                extract_document(db, xxe_doc.id)
            except HTTPException as exc:
                assert exc.status_code == 422
                assert exc.detail["code"] == "DOCX_VALIDATION_FAILED"
            else:
                raise AssertionError("DOCX with DOCTYPE should fail")
            xxe_run = (
                db.query(DocumentExtractionRun).filter_by(document_id=xxe_doc.id).one()
            )
            assert xxe_run.status == "failed"
            assert xxe_run.error_code == "DOCX_VALIDATION_FAILED"
            assert "timeout" not in (xxe_run.public_error or "").lower()
            assert "DTD/entity" in (xxe_run.error or "")

            # Verify HTTP API returns clean structured JSON error (not stringified dict)
            from fastapi.testclient import TestClient
            from app.main import app
            from tests.auth_helpers import create_test_auth_user

            auth_user = create_test_auth_user(
                db, role="administrator", project_ids=[project.id]
            )
            try:
                with TestClient(app, headers=auth_user.headers) as client:
                    http_res = client.post(f"/api/v1/documents/{xxe_doc.id}/extract")
                    assert http_res.status_code == 422
                    err_body = http_res.json()
                    assert err_body["error"]["code"] == "DOCX_VALIDATION_FAILED"
                    assert (
                        err_body["error"]["message"]
                        == "DOCX document failed structural safety validation."
                    )
            finally:
                auth_user.cleanup(db)
        finally:
            delete_project(db, project.id)
            for path in tmp_path.iterdir():
                path.unlink()

"""Extraction lifecycle tests."""

from io import BytesIO
from pathlib import Path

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

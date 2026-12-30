"""Document API integration tests."""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.main import app
from app.schemas.project import ProjectCreate
from app.services.project_service import create_project, delete_project
from tests.auth_helpers import create_test_auth_user


def test_document_upload_list_detail_and_missing_project(tmp_path, monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Document API project",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        project_id = project.id
        auth_user = create_test_auth_user(
            db, role="administrator", project_ids=[project_id]
        )
        try:
            with TestClient(app, headers=auth_user.headers) as client:
                response = client.post(
                    f"/api/v1/projects/{project_id}/documents",
                    files={
                        "file": (
                            "sample.pdf",
                            b"%PDF-1.7\n",
                            "application/pdf",
                        )
                    },
                )
                assert response.status_code == 201
                document = response.json()
                assert document["filename"] == "sample.pdf"
                assert document["status"] == "uploaded"
                assert document["project_id"] == str(project_id)
                assert "storage_path" not in document
                assert "stored_filename" not in document

                listed = client.get(f"/api/v1/projects/{project_id}/documents")
                assert listed.status_code == 200
                assert [item["id"] for item in listed.json()] == [document["id"]]

                detail = client.get(f"/api/v1/documents/{document['id']}")
                assert detail.status_code == 200
                assert detail.json()["filename"] == "sample.pdf"

                missing = client.get(f"/api/v1/projects/{uuid4()}/documents")
                assert missing.status_code == 404
        finally:
            auth_user.cleanup(db)
            delete_project(db, project_id)
            for path in tmp_path.iterdir():
                path.unlink()


def test_storage_failure_does_not_persist_document(tmp_path, monkeypatch) -> None:
    from app.core.config import settings
    from app.services import document_service

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))

    def fail_storage(*_args, **_kwargs):
        raise OSError("simulated storage failure")

    monkeypatch.setattr(document_service, "save_upload", fail_storage)
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Storage failure project",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        project_id = project.id
        auth_user = create_test_auth_user(
            db, role="administrator", project_ids=[project_id]
        )
        try:
            with TestClient(
                app, raise_server_exceptions=False, headers=auth_user.headers
            ) as client:
                response = client.post(
                    f"/api/v1/projects/{project_id}/documents",
                    files={
                        "file": (
                            "sample.pdf",
                            b"%PDF-1.7\n",
                            "application/pdf",
                        )
                    },
                )
                assert response.status_code == 500
                assert (
                    client.get(f"/api/v1/projects/{project_id}/documents").json() == []
                )
        finally:
            auth_user.cleanup(db)
            delete_project(db, project_id)

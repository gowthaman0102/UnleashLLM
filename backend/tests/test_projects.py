"""Project schema and API integration tests."""

from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError

from app.db.session import SessionLocal
from app.schemas.project import ProjectCreate, ProjectStatus, ProjectUpdate
from app.services.project_service import (
    create_project,
    delete_project,
    get_project,
    list_projects,
    update_project,
)


def test_project_create_schema_validates_coordinates() -> None:
    try:
        ProjectCreate(
            name="Synthetic project",
            project_type="Mining",
            proponent="Synthetic proponent",
            location="Synthetic location",
            latitude=91,
        )
    except ValidationError:
        return
    raise AssertionError("latitude 91 should be rejected")


def test_project_update_schema_accepts_partial_update() -> None:
    update = ProjectUpdate(status="completed")
    assert update.status.value == "completed"


def test_project_crud_against_postgresql() -> None:
    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Stage 1 synthetic project",
                project_type="Synthetic",
                proponent="Synthetic proponent",
                location="Synthetic location",
                status=ProjectStatus.ACTIVE,
            ),
        )
        project_id = project.id
        UUID(str(project_id))
        try:
            listed = list_projects(
                db,
                search="Stage 1 synthetic",
                status_filter=ProjectStatus.ACTIVE,
            )
            assert any(item.id == project_id for item in listed)
            assert get_project(db, project_id).name == "Stage 1 synthetic project"
            updated = update_project(
                db,
                project_id,
                ProjectUpdate(
                    name="Stage 1 synthetic project updated",
                    status=ProjectStatus.ON_HOLD,
                ),
            )
            assert updated.name == "Stage 1 synthetic project updated"
            assert updated.status == "on_hold"
        finally:
            delete_project(db, project_id)
        try:
            get_project(db, project_id)
        except HTTPException as exc:
            assert exc.status_code == 404
        else:
            raise AssertionError("deleted project should not be found")

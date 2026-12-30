"""SQLAlchemy model definition tests."""

from sqlalchemy import inspect

from app.db.base import Base
from app.models import (
    AuditEvent,
    Commitment,
    Document,
    DocumentPage,
    Evidence,
    EvidenceAssessment,
    Finding,
    GeospatialSite,
    Project,
    Report,
    Review,
    User,
)


def test_initial_model_tables_are_registered() -> None:
    expected = {
        "users",
        "projects",
        "documents",
        "document_pages",
        "commitments",
        "evidence",
        "evidence_assessments",
        "findings",
        "geospatial_sites",
        "reports",
        "reviews",
        "audit_events",
    }
    assert expected.issubset(Base.metadata.tables.keys())


def test_project_relationships_are_defined() -> None:
    relationships = {rel.key for rel in inspect(Project).relationships}
    assert {
        "created_by",
        "documents",
        "commitments",
        "evidence",
        "findings",
        "geospatial_sites",
        "reports",
    }.issubset(relationships)


def test_core_model_primary_keys_and_timestamps() -> None:
    for model in (
        User,
        Project,
        Document,
        DocumentPage,
        Commitment,
        Evidence,
        EvidenceAssessment,
        Finding,
        GeospatialSite,
        Report,
        Review,
        AuditEvent,
    ):
        mapper = inspect(model)
        assert "id" in mapper.columns.keys()
        assert "created_at" in mapper.columns.keys()
        assert "updated_at" in mapper.columns.keys()

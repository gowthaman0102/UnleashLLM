"""Health endpoint tests."""

from fastapi import Response
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1 import health as health_module
from app.api.v1.health import health, live


def test_live_endpoint_returns_application_liveness() -> None:
    response = live()
    assert response["status"] == "ok"
    assert response["application"]["name"] == "TerraTrace AI"


def test_health_endpoint_reports_successful_database_test(monkeypatch) -> None:
    monkeypatch.setattr(health_module, "test_database_connection", lambda: None)
    response = health(Response())
    assert response["status"] == "healthy"
    assert response["database"]["connection_tested"] is True
    assert response["database"]["status"] == "healthy"


def test_health_endpoint_reports_database_failure(monkeypatch) -> None:
    def fail_connection() -> None:
        raise SQLAlchemyError("postgresql://terratrace:secret-pw@localhost/db down")

    monkeypatch.setattr(health_module, "test_database_connection", fail_connection)
    response_object = Response()
    response = health(response_object)
    assert response_object.status_code == 503
    assert response["status"] == "degraded"
    assert response["database"]["status"] == "unhealthy"
    assert response["database"]["connection_tested"] is True
    assert "secret-pw" not in response["database"]["detail"]
    assert "postgresql://" not in response["database"]["detail"]

"""Database configuration tests."""

from app.db.session import engine


def test_engine_uses_postgresql_dialect() -> None:
    assert engine.dialect.name == "postgresql"


def test_engine_is_configured_for_pool_pre_ping() -> None:
    assert engine.pool._pre_ping is True

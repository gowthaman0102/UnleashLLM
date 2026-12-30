"""SQLAlchemy engine and session management."""

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=settings.database_pool_pre_ping,
    pool_recycle=settings.database_pool_recycle,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and close it after use."""
    with SessionLocal() as session:
        yield session


def test_database_connection() -> None:
    """Execute a real PostgreSQL connection test."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

"""Settings configuration tests."""

from app.core.config import Settings


def test_settings_parse_comma_separated_cors_origins() -> None:
    settings = Settings(
        _env_file=None,
        BACKEND_CORS_ORIGINS="http://localhost:3000, https://example.test",
    )
    assert settings.cors_origins == [
        "http://localhost:3000",
        "https://example.test",
    ]


def test_settings_load_database_url_from_environment() -> None:
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+psycopg://test:test@localhost:5432/testdb",
    )
    assert settings.database_url == (
        "postgresql+psycopg://test:test@localhost:5432/testdb"
    )

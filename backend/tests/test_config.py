"""Settings configuration tests."""

from pathlib import Path

from app.core.config import ROOT_ENV_FILE, Settings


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


def test_root_env_file_path_resolves_to_repository_root() -> None:
    expected = Path(__file__).resolve().parents[2] / ".env"
    assert ROOT_ENV_FILE == expected


def test_settings_load_database_url_from_explicit_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql+psycopg://test:test@127.0.0.1:5432/testdb\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env_file)
    assert settings.database_url == (
        "postgresql+psycopg://test:test@127.0.0.1:5432/testdb"
    )


def test_settings_reject_insecure_samesite_none_without_secure_cookie() -> None:
    from pydantic import ValidationError

    try:
        Settings(_env_file=None, COOKIE_SAMESITE="none", COOKIE_SECURE=False)
    except ValidationError:
        return
    raise AssertionError("SameSite=none without COOKIE_SECURE=true must be rejected")

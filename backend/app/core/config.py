"""Environment-based application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="TerraTrace AI", validation_alias="APP_NAME")
    app_version: str = Field(default="0.1.0", validation_alias="APP_VERSION")
    app_env: str = Field(default="development", validation_alias="APP_ENV")
    api_v1_prefix: str = Field(default="/api/v1", validation_alias="API_V1_PREFIX")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")
    secret_key: str = Field(default="change-me", validation_alias="SECRET_KEY")
    database_url: str = Field(
        default="postgresql+psycopg://terratrace:change-me@localhost:5432/terratrace",
        validation_alias="DATABASE_URL",
    )
    database_pool_pre_ping: bool = Field(
        default=True, validation_alias="DATABASE_POOL_PRE_PING"
    )
    database_pool_recycle: int = Field(
        default=1800, validation_alias="DATABASE_POOL_RECYCLE"
    )
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"],
        validation_alias="BACKEND_CORS_ORIGINS",
    )
    upload_dir: str = Field(default="storage/uploads", validation_alias="UPLOAD_DIR")
    max_upload_mb: int = Field(default=25, gt=0, validation_alias="MAX_UPLOAD_MB")
    allowed_upload_extensions: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [".pdf", ".txt", ".docx"],
        validation_alias="ALLOWED_UPLOAD_EXTENSIONS",
    )
    max_extraction_pages: int = Field(
        default=1000, gt=0, validation_alias="MAX_EXTRACTION_PAGES"
    )
    max_text_per_page_chars: int = Field(
        default=500000, gt=0, validation_alias="MAX_TEXT_PER_PAGE_CHARS"
    )
    max_total_text_chars: int = Field(
        default=5000000, gt=0, validation_alias="MAX_TOTAL_TEXT_CHARS"
    )
    extraction_timeout_seconds: int = Field(
        default=120, gt=0, validation_alias="EXTRACTION_TIMEOUT_SECONDS"
    )
    extraction_stale_grace_seconds: int = Field(
        default=60,
        gt=0,
        validation_alias="EXTRACTION_STALE_GRACE_SECONDS",
    )
    extraction_temp_dir: str = Field(
        default="storage/extraction-temp",
        validation_alias="EXTRACTION_TEMP_DIR",
    )
    max_docx_entries: int = Field(
        default=1000, gt=0, validation_alias="MAX_DOCX_ENTRIES"
    )
    max_docx_uncompressed_bytes: int = Field(
        default=100000000,
        gt=0,
        validation_alias="MAX_DOCX_UNCOMPRESSED_BYTES",
    )
    max_docx_entry_uncompressed_bytes: int = Field(
        default=25000000,
        gt=0,
        validation_alias="MAX_DOCX_ENTRY_UNCOMPRESSED_BYTES",
    )
    max_docx_compression_ratio: float = Field(
        default=100.0,
        gt=0,
        validation_alias="MAX_DOCX_COMPRESSION_RATIO",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        """Parse comma-separated CORS origins from environment configuration."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("allowed_upload_extensions", mode="before")
    @classmethod
    def parse_allowed_extensions(cls, value: object) -> object:
        """Parse comma-separated upload extensions."""
        if isinstance(value, str):
            extensions = [
                extension.strip().lower()
                for extension in value.split(",")
                if extension.strip()
            ]
            return [
                extension if extension.startswith(".") else f".{extension}"
                for extension in extensions
            ]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


settings = get_settings()

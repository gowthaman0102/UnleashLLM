"""Environment-based application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator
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

    # Reports
    report_dir: str = Field(default="storage/reports", validation_alias="REPORT_DIR")
    report_max_concurrent_jobs: int = Field(
        default=2, gt=0, le=8, validation_alias="REPORT_MAX_CONCURRENT_JOBS"
    )
    report_generation_timeout_seconds: int = Field(
        default=90, gt=0, validation_alias="REPORT_GENERATION_TIMEOUT_SECONDS"
    )
    report_max_records_per_section: int = Field(
        default=500, gt=0, le=5000, validation_alias="REPORT_MAX_RECORDS_PER_SECTION"
    )
    report_pdf_browser_path: str | None = Field(
        default=None, validation_alias="REPORT_PDF_BROWSER_PATH"
    )
    report_font_path: str | None = Field(
        default=None, validation_alias="REPORT_FONT_PATH"
    )

    # Ollama and LLM settings
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        validation_alias="OLLAMA_BASE_URL",
    )
    ollama_model: str = Field(
        default="qwen3:4b",
        validation_alias="OLLAMA_MODEL",
    )
    ollama_timeout_seconds: int = Field(
        default=120,
        gt=0,
        validation_alias="OLLAMA_TIMEOUT_SECONDS",
    )
    ollama_max_retries: int = Field(
        default=2,
        ge=0,
        le=10,
        validation_alias="OLLAMA_MAX_RETRIES",
    )
    llm_max_input_tokens: int = Field(
        default=4096,
        gt=0,
        validation_alias="LLM_MAX_INPUT_TOKENS",
    )
    llm_max_output_tokens: int = Field(
        default=2048,
        gt=0,
        validation_alias="LLM_MAX_OUTPUT_TOKENS",
    )
    llm_chunk_size_chars: int = Field(
        default=4500,
        gt=0,
        validation_alias="LLM_CHUNK_SIZE_CHARS",
    )
    llm_chunk_overlap_chars: int = Field(
        default=400,
        ge=0,
        validation_alias="LLM_CHUNK_OVERLAP_CHARS",
    )
    llm_max_concurrent_jobs: int = Field(
        default=2,
        gt=0,
        le=8,
        validation_alias="LLM_MAX_CONCURRENT_JOBS",
    )
    llm_enable_thinking: bool = Field(
        default=False,
        validation_alias="LLM_ENABLE_THINKING",
    )

    @field_validator("ollama_base_url")
    @classmethod
    def validate_ollama_base_url(cls, value: str) -> str:
        """Ensure Ollama communication uses a local-only HTTP/HTTPS URL."""
        cleaned = value.strip().rstrip("/")
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("OLLAMA_BASE_URL must use http or https.")
        host = (parsed.hostname or "").lower()
        if host not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError(
                "OLLAMA_BASE_URL must target a local loopback host (localhost, 127.0.0.1, or ::1)."
            )
        return cleaned

    @field_validator("ollama_model")
    @classmethod
    def validate_ollama_model(cls, value: str) -> str:
        """Reject blank model identifiers."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("OLLAMA_MODEL must not be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_chunk_settings(self) -> "Settings":
        """Ensure chunk overlap is strictly smaller than chunk size."""
        if self.llm_chunk_overlap_chars >= self.llm_chunk_size_chars:
            raise ValueError(
                "LLM_CHUNK_OVERLAP_CHARS must be smaller than LLM_CHUNK_SIZE_CHARS."
            )
        return self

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

"""Environment-based application settings."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote_plus, urlparse

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
ROOT_DIR = Path(__file__).resolve().parents[3]

_PLACEHOLDER_SECRETS = {
    "change-me",
    "changeme",
    "replace-with-at-least-32-random-characters-in-production",
    "dev-secret",
}
_PLACEHOLDER_PREFIXES = ("replace-with-", "change_me", "change-me")


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=ROOT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="TerraTrace AI", validation_alias="APP_NAME")
    app_version: str = Field(default="1.0.0", validation_alias="APP_VERSION")
    app_env: str = Field(default="development", validation_alias="APP_ENV")
    api_v1_prefix: str = Field(default="/api/v1", validation_alias="API_V1_PREFIX")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")
    secret_key: str = Field(default="change-me", validation_alias="SECRET_KEY")
    access_token_expire_minutes: int = Field(
        default=30, ge=5, le=240, validation_alias="ACCESS_TOKEN_EXPIRE_MINUTES"
    )
    refresh_token_expire_days: int = Field(
        default=14, ge=1, le=90, validation_alias="REFRESH_TOKEN_EXPIRE_DAYS"
    )
    password_reset_token_expire_minutes: int = Field(
        default=30, ge=5, le=120, validation_alias="PASSWORD_RESET_TOKEN_EXPIRE_MINUTES"
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = Field(
        default="HS256", validation_alias="JWT_ALGORITHM"
    )
    jwt_issuer: str = Field(default="terratrace-ai", validation_alias="JWT_ISSUER")
    jwt_audience: str = Field(
        default="terratrace-ai-api", validation_alias="JWT_AUDIENCE"
    )
    access_cookie_name: str = Field(
        default="terratrace_access_token", validation_alias="ACCESS_COOKIE_NAME"
    )
    refresh_cookie_name: str = Field(
        default="terratrace_refresh_token", validation_alias="REFRESH_COOKIE_NAME"
    )
    csrf_cookie_name: str = Field(
        default="terratrace_csrf_token", validation_alias="CSRF_COOKIE_NAME"
    )
    cookie_secure: bool = Field(default=False, validation_alias="COOKIE_SECURE")
    cookie_samesite: Literal["lax", "strict", "none"] = Field(
        default="lax", validation_alias="COOKIE_SAMESITE"
    )
    cookie_domain: str | None = Field(default=None, validation_alias="COOKIE_DOMAIN")
    password_min_length: int = Field(
        default=10, ge=8, le=128, validation_alias="PASSWORD_MIN_LENGTH"
    )
    max_failed_login_attempts: int = Field(
        default=5, ge=3, le=20, validation_alias="MAX_FAILED_LOGIN_ATTEMPTS"
    )
    account_lockout_minutes: int = Field(
        default=15, ge=1, le=240, validation_alias="ACCOUNT_LOCKOUT_MINUTES"
    )
    auth_rate_limit_per_minute: int = Field(
        default=30, ge=5, le=600, validation_alias="AUTH_RATE_LIMIT_PER_MINUTE"
    )
    max_json_body_bytes: int = Field(
        default=2 * 1024 * 1024,
        ge=65536,
        le=50 * 1024 * 1024,
        validation_alias="MAX_JSON_BODY_BYTES",
    )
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

    # Deployment, ASGI & distributed rate limiting
    uvicorn_workers: int = Field(
        default=1, ge=1, le=32, validation_alias="UVICORN_WORKERS"
    )
    forwarded_allow_ips: str = Field(
        default="127.0.0.1", validation_alias="FORWARDED_ALLOW_IPS"
    )
    postgres_host: str = Field(default="localhost", validation_alias="POSTGRES_HOST")
    postgres_port: int = Field(
        default=5432, ge=1, le=65535, validation_alias="POSTGRES_PORT"
    )
    postgres_db: str = Field(default="terratrace_db", validation_alias="POSTGRES_DB")
    postgres_user: str = Field(default="terratrace", validation_alias="POSTGRES_USER")
    postgres_password: str | None = Field(
        default=None, validation_alias="POSTGRES_PASSWORD"
    )
    redis_host: str = Field(default="redis", validation_alias="REDIS_HOST")
    redis_port: int = Field(default=6379, ge=1, le=65535, validation_alias="REDIS_PORT")
    redis_db: int = Field(default=0, ge=0, le=15, validation_alias="REDIS_DB")
    redis_password: str | None = Field(default=None, validation_alias="REDIS_PASSWORD")
    redis_url: str | None = Field(default=None, validation_alias="REDIS_URL")
    rate_limit_backend: Literal["auto", "memory", "redis"] = Field(
        default="auto", validation_alias="RATE_LIMIT_BACKEND"
    )
    rate_limit_fail_closed: bool = Field(
        default=False, validation_alias="RATE_LIMIT_FAIL_CLOSED"
    )
    backup_retention_days: int = Field(
        default=14, ge=1, le=3650, validation_alias="BACKUP_RETENTION_DAYS"
    )

    # SMTP and email delivery
    email_delivery_mode: Literal["disabled", "smtp", "memory"] = Field(
        default="disabled", validation_alias="EMAIL_DELIVERY_MODE"
    )
    smtp_host: str | None = Field(default=None, validation_alias="SMTP_HOST")
    smtp_port: int = Field(default=587, ge=1, le=65535, validation_alias="SMTP_PORT")
    smtp_username: str | None = Field(default=None, validation_alias="SMTP_USERNAME")
    smtp_password: str | None = Field(default=None, validation_alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(
        default="no-reply@terratrace.local", validation_alias="SMTP_FROM_EMAIL"
    )
    smtp_from_name: str = Field(
        default="TerraTrace AI", validation_alias="SMTP_FROM_NAME"
    )
    smtp_use_tls: bool = Field(default=True, validation_alias="SMTP_USE_TLS")
    smtp_use_ssl: bool = Field(default=False, validation_alias="SMTP_USE_SSL")
    smtp_timeout_seconds: int = Field(
        default=15, ge=1, le=60, validation_alias="SMTP_TIMEOUT_SECONDS"
    )
    frontend_base_url: str = Field(
        default="http://localhost:3000", validation_alias="FRONTEND_BASE_URL"
    )

    # Ollama and LLM settings
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        validation_alias="OLLAMA_BASE_URL",
    )
    ollama_allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "localhost",
            "127.0.0.1",
            "::1",
            "ollama",
            "host.docker.internal",
        ],
        validation_alias="OLLAMA_ALLOWED_HOSTS",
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

    @field_validator("ollama_allowed_hosts", mode="before")
    @classmethod
    def parse_ollama_allowed_hosts(cls, value: object) -> object:
        """Parse comma-separated allowed internal/local Ollama hostnames."""
        if isinstance(value, str):
            return [host.strip().lower() for host in value.split(",") if host.strip()]
        return value

    @field_validator("ollama_base_url")
    @classmethod
    def validate_ollama_base_url(cls, value: str) -> str:
        """Normalize Ollama URL and require HTTP/HTTPS scheme."""
        cleaned = value.strip().rstrip("/")
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("OLLAMA_BASE_URL must use a valid http or https URL.")
        return cleaned

    @field_validator("frontend_base_url")
    @classmethod
    def validate_frontend_base_url(cls, value: str) -> str:
        """Normalize frontend URL used in email recovery links."""
        cleaned = value.strip().rstrip("/")
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("FRONTEND_BASE_URL must use a valid http or https URL.")
        return cleaned

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, value: str | None) -> str | None:
        """Validate Redis connection URL scheme when configured."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
            raise ValueError("REDIS_URL must use redis:// or rediss:// with a host.")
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
        """Assemble URLs from component env vars when unset and enforce security/chunk invariants."""
        if "database_url" not in self.model_fields_set and self.postgres_password:
            user = quote_plus(self.postgres_user)
            password = quote_plus(self.postgres_password)
            db_name = quote_plus(self.postgres_db)
            self.database_url = f"postgresql+psycopg://{user}:{password}@{self.postgres_host}:{self.postgres_port}/{db_name}"

        if not self.redis_url and self.redis_password:
            password = quote_plus(self.redis_password)
            self.redis_url = f"redis://:{password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"

        if self.llm_chunk_overlap_chars >= self.llm_chunk_size_chars:
            raise ValueError(
                "LLM_CHUNK_OVERLAP_CHARS must be smaller than LLM_CHUNK_SIZE_CHARS."
            )

        ollama_host = (urlparse(self.ollama_base_url).hostname or "").lower()
        allowed_ollama = {
            h.strip().lower() for h in self.ollama_allowed_hosts if h.strip()
        }
        if ollama_host not in allowed_ollama:
            raise ValueError(
                "OLLAMA_BASE_URL host is not in OLLAMA_ALLOWED_HOSTS (local loopback or approved private service host required)."
            )

        if self.smtp_use_tls and self.smtp_use_ssl:
            raise ValueError("SMTP_USE_TLS and SMTP_USE_SSL cannot both be true.")

        if self.email_delivery_mode == "smtp":
            if not self.smtp_host or not self.smtp_host.strip():
                raise ValueError(
                    "SMTP_HOST is required when EMAIL_DELIVERY_MODE is 'smtp'."
                )
            if "@" not in self.smtp_from_email:
                raise ValueError(
                    "SMTP_FROM_EMAIL must be a valid email address when EMAIL_DELIVERY_MODE is 'smtp'."
                )

        if self.rate_limit_backend == "redis" and not self.redis_url:
            raise ValueError(
                "REDIS_URL is required when RATE_LIMIT_BACKEND is 'redis'."
            )

        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError(
                "COOKIE_SECURE must be true when COOKIE_SAMESITE is 'none'."
            )

        if self.app_env.strip().lower() == "production":
            key = self.secret_key.strip()
            if (
                not key
                or key.lower() in _PLACEHOLDER_SECRETS
                or key.lower().startswith(_PLACEHOLDER_PREFIXES)
                or len(key) < 32
            ):
                raise ValueError(
                    "SECRET_KEY must be at least 32 non-default characters in production."
                )
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production.")
            if not self.cors_origins or any(
                "*" in origin for origin in self.cors_origins
            ):
                raise ValueError(
                    "BACKEND_CORS_ORIGINS must explicitly list origins without '*' in production."
                )
            if self.email_delivery_mode == "memory":
                raise ValueError(
                    "EMAIL_DELIVERY_MODE='memory' is for automated testing only and is disallowed in production."
                )
            if (
                self.email_delivery_mode == "smtp"
                and not self.frontend_base_url.startswith("https://")
            ):
                raise ValueError(
                    "FRONTEND_BASE_URL must use https:// when SMTP email delivery is enabled in production."
                )
            if self.redis_url:
                parsed_redis = urlparse(self.redis_url)
                if not parsed_redis.password:
                    raise ValueError(
                        "REDIS_URL must include authentication credentials in production."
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

"""Health and readiness endpoint response schemas."""

from pydantic import BaseModel


class ApplicationHealth(BaseModel):
    """Application identity and environment."""

    name: str
    version: str
    environment: str


class DatabaseHealth(BaseModel):
    """Database connection test result."""

    status: str
    backend: str
    connection_tested: bool
    detail: str


class HealthResponse(BaseModel):
    """Application and database health response."""

    status: str
    application: ApplicationHealth
    database: DatabaseHealth


class LLMHealthDetails(BaseModel):
    """Local LLM provider health check result."""

    status: str
    provider: str
    model: str
    model_available: bool
    available_models: list[str]
    detail: str


class LLMHealthResponse(BaseModel):
    """Application and local LLM readiness response."""

    status: str
    application: ApplicationHealth
    llm: LLMHealthDetails


class StorageHealthDetails(BaseModel):
    """Persistent application storage directory status."""

    status: str
    detail: str


class RedisHealthDetails(BaseModel):
    """Optional Redis distributed rate-limiter health details."""

    configured: bool
    status: str
    backend: str
    detail: str


class ReadinessChecks(BaseModel):
    """Aggregated dependency readiness checks."""

    database: DatabaseHealth
    storage: StorageHealthDetails
    redis: RedisHealthDetails
    llm: LLMHealthDetails


class ReadinessResponse(BaseModel):
    """Deployment readiness check response."""

    status: str
    application: ApplicationHealth
    checks: ReadinessChecks

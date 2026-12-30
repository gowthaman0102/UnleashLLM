"""Replaceable LLM provider abstractions and typed transfer objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMHealthStatus:
    """Health check result for the configured LLM provider."""

    status: str  # "healthy" | "model_unavailable" | "unavailable"
    provider: str
    configured_model: str
    model_available: bool
    available_models: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass(frozen=True)
class LLMGenerationRequest:
    """Bounded structured generation request passed to an LLM provider."""

    system_prompt: str
    user_prompt: str
    json_schema: dict[str, Any] | None = None
    temperature: float = 0.0
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    enable_thinking: bool | None = None


@dataclass(frozen=True)
class LLMGenerationResponse:
    """Validated JSON response returned by an LLM provider."""

    parsed_json: dict[str, Any]
    raw_text: str
    model: str
    duration_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMProvider(Protocol):
    """Provider interface isolating LLM transport from services and routes."""

    @property
    def model_name(self) -> str:
        """Return configured model identifier."""
        ...

    def check_health(self) -> LLMHealthStatus:
        """Inspect provider reachability and configured model availability."""
        ...

    def generate_structured(
        self, request: LLMGenerationRequest
    ) -> LLMGenerationResponse:
        """Execute bounded structured JSON generation."""
        ...

"""Local Ollama HTTP client implementing the LLMProvider abstraction."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlparse

import httpx

from app.ai.base import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    LLMHealthStatus,
)
from app.ai.exceptions import (
    LLMConfigurationError,
    LLMConnectionError,
    LLMInputLimitError,
    LLMModelNotFoundError,
    LLMResponseFormatError,
    LLMTimeoutError,
)
from app.ai.json_parser import parse_llm_json
from app.core.config import settings

logger = logging.getLogger(__name__)


def _validate_local_url(
    base_url: str, *, allowed_hosts: Iterable[str] | None = None
) -> str:
    cleaned = base_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise LLMConfigurationError("Ollama base URL must use http or https.")
    host = (parsed.hostname or "").lower()
    permitted = {
        h.strip().lower()
        for h in (
            allowed_hosts
            if allowed_hosts is not None
            else settings.ollama_allowed_hosts
        )
        if h.strip()
    }
    if not host or host not in permitted:
        raise LLMConfigurationError(
            "Ollama endpoint host is not in the allowed local or internal service hosts."
        )
    return cleaned


def _model_matches(configured_model: str, installed_names: list[str]) -> bool:
    if configured_model in installed_names:
        return True
    if ":" not in configured_model and f"{configured_model}:latest" in installed_names:
        return True
    return False


def estimate_tokens(text: str) -> int:
    """Conservative character-to-token estimate (~3.2 chars/token + overhead)."""
    if not text:
        return 0
    return max(1, (len(text) + 2) // 3)


class OllamaClient:
    """Local-only Ollama client with retries, timeouts, and structured parsing."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
        timeout_seconds: int | None = None,
        max_retries: int | None = None,
        max_input_tokens: int | None = None,
        max_output_tokens: int | None = None,
        enable_thinking: bool | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._base_url = _validate_local_url(base_url or settings.ollama_base_url)
        configured_model = (model or settings.ollama_model).strip()
        if not configured_model:
            raise LLMConfigurationError("Configured Ollama model must not be blank.")
        self._model = configured_model
        self._timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else settings.ollama_timeout_seconds
        )
        self._max_retries = (
            max_retries if max_retries is not None else settings.ollama_max_retries
        )
        self._max_input_tokens = (
            max_input_tokens
            if max_input_tokens is not None
            else settings.llm_max_input_tokens
        )
        self._max_output_tokens = (
            max_output_tokens
            if max_output_tokens is not None
            else settings.llm_max_output_tokens
        )
        self._enable_thinking = (
            enable_thinking
            if enable_thinking is not None
            else settings.llm_enable_thinking
        )
        self._transport = transport
        self._sleep = sleep_fn

    @property
    def model_name(self) -> str:
        return self._model

    def _build_client(self, *, read_timeout: float) -> httpx.Client:
        timeout = httpx.Timeout(
            connect=min(10.0, read_timeout),
            read=read_timeout,
            write=min(10.0, read_timeout),
            pool=min(10.0, read_timeout),
        )
        return httpx.Client(
            base_url=self._base_url,
            timeout=timeout,
            trust_env=False,
            transport=self._transport,
        )

    def check_health(self) -> LLMHealthStatus:
        """Check local Ollama connectivity and whether the configured model is installed."""
        try:
            with self._build_client(
                read_timeout=min(10.0, float(self._timeout_seconds))
            ) as client:
                response = client.get("/api/tags")
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException:
            return LLMHealthStatus(
                status="unavailable",
                provider="ollama",
                configured_model=self._model,
                model_available=False,
                detail="Timed out connecting to local Ollama service.",
            )
        except (httpx.ConnectError, httpx.HTTPError, ValueError):
            return LLMHealthStatus(
                status="unavailable",
                provider="ollama",
                configured_model=self._model,
                model_available=False,
                detail="Local Ollama service is unreachable. Start Ollama with 'ollama serve'.",
            )

        models_raw = payload.get("models") if isinstance(payload, dict) else []
        installed: list[str] = []
        if isinstance(models_raw, list):
            for entry in models_raw:
                if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                    installed.append(entry["name"])

        available = _model_matches(self._model, installed)
        if not available:
            return LLMHealthStatus(
                status="model_unavailable",
                provider="ollama",
                configured_model=self._model,
                model_available=False,
                available_models=installed,
                detail=(
                    f"Model '{self._model}' is not installed in Ollama. "
                    f"Run 'ollama pull {self._model}'."
                ),
            )
        return LLMHealthStatus(
            status="healthy",
            provider="ollama",
            configured_model=self._model,
            model_available=True,
            available_models=installed,
            detail=f"Ollama is reachable and model '{self._model}' is available.",
        )

    def generate_structured(
        self, request: LLMGenerationRequest
    ) -> LLMGenerationResponse:
        """Call Ollama /api/chat with bounded input/output, schema format, and retries."""
        max_input = request.max_input_tokens or self._max_input_tokens
        max_output = request.max_output_tokens or self._max_output_tokens
        enable_thinking = (
            request.enable_thinking
            if request.enable_thinking is not None
            else self._enable_thinking
        )

        estimated_tokens = estimate_tokens(request.system_prompt) + estimate_tokens(
            request.user_prompt
        )
        if estimated_tokens > max_input:
            raise LLMInputLimitError(
                f"Estimated input tokens ({estimated_tokens}) exceeded limit ({max_input})."
            )

        body: dict[str, Any] = {
            "model": self._model,
            "stream": False,
            "think": enable_thinking,
            "format": request.json_schema
            if request.json_schema is not None
            else "json",
            "options": {
                "temperature": request.temperature,
                "num_ctx": max_input,
                "num_predict": max_output,
            },
            "messages": [
                {"role": "system", "content": request.system_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
        }

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                return self._execute_chat_once(body)
            except (LLMModelNotFoundError, LLMConfigurationError, LLMInputLimitError):
                raise
            except (LLMConnectionError, LLMTimeoutError, LLMResponseFormatError) as exc:
                last_error = exc
                if attempt >= self._max_retries:
                    raise
                delay = min(0.5 * (2**attempt), 4.0)
                logger.warning(
                    "Ollama request retryable failure (attempt %s/%s): %s",
                    attempt + 1,
                    self._max_retries + 1,
                    exc.code,
                )
                self._sleep(delay)

        assert last_error is not None
        raise last_error

    def _execute_chat_once(self, body: dict[str, Any]) -> LLMGenerationResponse:
        try:
            with self._build_client(
                read_timeout=float(self._timeout_seconds)
            ) as client:
                response = client.post("/api/chat", json=body)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(
                f"Ollama request timed out after {self._timeout_seconds}s."
            ) from exc
        except httpx.ConnectError as exc:
            raise LLMConnectionError("Could not connect to local Ollama.") from exc
        except httpx.HTTPError as exc:
            raise LLMConnectionError(f"Ollama HTTP transport failure: {exc}") from exc

        if response.status_code == 404:
            raise LLMModelNotFoundError(self._model)
        if response.status_code >= 500:
            raise LLMConnectionError(
                f"Ollama server returned HTTP {response.status_code}."
            )
        if response.status_code >= 400:
            detail_text = ""
            try:
                err_json = response.json()
                if isinstance(err_json, dict) and isinstance(
                    err_json.get("error"), str
                ):
                    detail_text = err_json["error"]
            except ValueError:
                detail_text = ""
            if "not found" in detail_text.lower() and "model" in detail_text.lower():
                raise LLMModelNotFoundError(self._model, detail_text)
            raise LLMResponseFormatError(
                f"Ollama rejected request with HTTP {response.status_code}."
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise LLMResponseFormatError(
                "Ollama returned non-JSON HTTP response."
            ) from exc

        if not isinstance(payload, dict):
            raise LLMResponseFormatError("Ollama HTTP payload was not an object.")
        if isinstance(payload.get("error"), str):
            err_msg = payload["error"]
            if "not found" in err_msg.lower() and "model" in err_msg.lower():
                raise LLMModelNotFoundError(self._model, err_msg)
            raise LLMResponseFormatError(f"Ollama error payload: {err_msg}")

        message = payload.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise LLMResponseFormatError(
                "Ollama chat payload missing message.content string."
            )

        parsed_json = parse_llm_json(content)
        total_duration_ns = payload.get("total_duration")
        duration_ms = (
            int(total_duration_ns // 1_000_000)
            if isinstance(total_duration_ns, int)
            else None
        )
        prompt_tokens = payload.get("prompt_eval_count")
        completion_tokens = payload.get("eval_count")

        return LLMGenerationResponse(
            parsed_json=parsed_json,
            raw_text=content,
            model=str(payload.get("model") or self._model),
            duration_ms=duration_ms,
            prompt_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            completion_tokens=(
                completion_tokens if isinstance(completion_tokens, int) else None
            ),
        )


def get_llm_provider() -> OllamaClient:
    """Factory returning the configured local LLM provider."""
    return OllamaClient()

"""Controlled exception types for LLM provider interactions."""


class LLMError(Exception):
    """Base exception for sanitized LLM provider failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "LLM_ERROR",
        public_message: str = "AI processing failed.",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.public_message = public_message
        self.retryable = retryable


class LLMConfigurationError(LLMError):
    """Raised when LLM configuration violates local-only or bounds policies."""

    def __init__(self, message: str, *, public_message: str | None = None) -> None:
        super().__init__(
            message,
            code="LLM_CONFIGURATION_ERROR",
            public_message=public_message or "LLM service configuration is invalid.",
            retryable=False,
        )


class LLMConnectionError(LLMError):
    """Raised when the local Ollama service cannot be reached."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            code="LLM_UNAVAILABLE",
            public_message="Local AI service (Ollama) is unreachable. Start Ollama and retry.",
            retryable=True,
        )


class LLMTimeoutError(LLMError):
    """Raised when an Ollama request exceeds the configured timeout."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            code="LLM_TIMEOUT",
            public_message="AI model request timed out. Retry extraction.",
            retryable=True,
        )


class LLMModelNotFoundError(LLMError):
    """Raised when the configured model is not installed locally in Ollama."""

    def __init__(self, model_name: str, message: str | None = None) -> None:
        super().__init__(
            message or f"Configured model '{model_name}' is not available in Ollama.",
            code="LLM_MODEL_UNAVAILABLE",
            public_message=(
                f"Configured model '{model_name}' is not installed in Ollama. "
                f"Run 'ollama pull {model_name}' and retry."
            ),
            retryable=False,
        )


class LLMResponseFormatError(LLMError):
    """Raised when the LLM returns malformed or non-JSON output."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            code="LLM_INVALID_RESPONSE",
            public_message="AI model returned an invalid structured response.",
            retryable=True,
        )


class LLMInputLimitError(LLMError):
    """Raised when input exceeds the configured bounded token/character limit."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message,
            code="LLM_INPUT_LIMIT_EXCEEDED",
            public_message="Document chunk exceeded the configured model input limit.",
            retryable=False,
        )

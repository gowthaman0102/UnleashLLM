"""Structured application logging configuration."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.core.config import settings


_SAFE_EXTRA_FIELDS = (
    "request_id",
    "run_id",
    "document_id",
    "project_id",
    "worker_pid",
    "supervisor_pid",
    "failure_category",
    "exception_type",
    "error_code",
    "elapsed_ms",
)


class JsonFormatter(logging.Formatter):
    """Render log records as JSON for structured log ingestion."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in _SAFE_EXTRA_FIELDS:
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=True)


def configure_logging() -> None:
    """Configure application logging without exposing secrets."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.log_level.upper())

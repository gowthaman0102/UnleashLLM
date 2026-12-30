"""Deterministic unit tests for Stage 4.1 LLM infrastructure."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi import Response
from pydantic import ValidationError

from app.ai.base import LLMGenerationRequest, LLMHealthStatus
from app.ai.exceptions import (
    LLMConfigurationError,
    LLMConnectionError,
    LLMInputLimitError,
    LLMModelNotFoundError,
    LLMResponseFormatError,
    LLMTimeoutError,
)
from app.ai.json_parser import parse_llm_json
from app.ai.ollama_client import OllamaClient
from app.api.v1 import health as health_module
from app.core.config import Settings


def test_settings_enforce_local_only_ollama_url_and_bounds() -> None:
    cfg = Settings(
        _env_file=None,
        OLLAMA_BASE_URL="http://127.0.0.1:11434/",
        OLLAMA_MODEL="qwen3:4b",
        OLLAMA_TIMEOUT_SECONDS=90,
        OLLAMA_MAX_RETRIES=3,
        LLM_MAX_INPUT_TOKENS=4096,
        LLM_CHUNK_SIZE_CHARS=4000,
        LLM_CHUNK_OVERLAP_CHARS=300,
    )
    assert cfg.ollama_base_url == "http://127.0.0.1:11434"
    assert cfg.ollama_max_retries == 3

    with pytest.raises(ValidationError):
        Settings(_env_file=None, OLLAMA_BASE_URL="https://api.openai.com/v1")

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            LLM_CHUNK_SIZE_CHARS=500,
            LLM_CHUNK_OVERLAP_CHARS=500,
        )


def test_json_parser_handles_think_blocks_fences_and_malformed_json() -> None:
    raw = '<think>internal reasoning</think>\n```json\n{"commitments": [{"statement": "Plant 100 trees"}]}\n```'
    parsed = parse_llm_json(raw)
    assert parsed == {"commitments": [{"statement": "Plant 100 trees"}]}

    with pytest.raises(LLMResponseFormatError):
        parse_llm_json("{not valid json")

    with pytest.raises(LLMResponseFormatError):
        parse_llm_json('["not", "an", "object"]')

    with pytest.raises(LLMResponseFormatError):
        parse_llm_json('{"score": NaN}')


def test_ollama_client_rejects_non_local_url() -> None:
    with pytest.raises(LLMConfigurationError):
        OllamaClient(base_url="https://remote-llm.example.com")


def test_ollama_health_reports_healthy_missing_model_and_unreachable() -> None:
    healthy_transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={"models": [{"name": "qwen3:4b"}, {"name": "qwen3:8b"}]},
        )
    )
    healthy_client = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        transport=healthy_transport,
    )
    health = healthy_client.check_health()
    assert health.status == "healthy"
    assert health.model_available is True
    assert "qwen3:4b" in health.available_models

    missing_transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
    )
    missing_client = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        transport=missing_transport,
    )
    missing = missing_client.check_health()
    assert missing.status == "model_unavailable"
    assert missing.model_available is False
    assert "ollama pull qwen3:4b" in missing.detail

    def raise_connect(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    unreachable_client = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        transport=httpx.MockTransport(raise_connect),
    )
    unreachable = unreachable_client.check_health()
    assert unreachable.status == "unavailable"
    assert unreachable.model_available is False


def test_ollama_generate_structured_success_and_error_handling() -> None:
    calls: list[dict] = []

    def ok_handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "message": {
                    "role": "assistant",
                    "content": '{"commitments": []}',
                },
                "total_duration": 250_000_000,
                "prompt_eval_count": 40,
                "eval_count": 10,
            },
        )

    client = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        max_retries=1,
        transport=httpx.MockTransport(ok_handler),
        sleep_fn=lambda _sec: None,
    )
    result = client.generate_structured(
        LLMGenerationRequest(
            system_prompt="Extract commitments.",
            user_prompt="No obligations.",
            json_schema={"type": "object"},
        )
    )
    assert result.parsed_json == {"commitments": []}
    assert result.duration_ms == 250
    assert calls[0]["model"] == "qwen3:4b"
    assert calls[0]["stream"] is False
    assert calls[0]["think"] is False

    # Model missing returns LLMModelNotFoundError without substituting
    missing_model_client = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        max_retries=2,
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                404, json={"error": "model 'qwen3:4b' not found"}
            )
        ),
        sleep_fn=lambda _sec: None,
    )
    with pytest.raises(LLMModelNotFoundError):
        missing_model_client.generate_structured(
            LLMGenerationRequest(system_prompt="sys", user_prompt="usr")
        )

    # Timeout retries then succeeds
    attempts = {"count": 0}

    def flaky_timeout(_request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise httpx.ReadTimeout("timed out")
        return httpx.Response(
            200,
            json={"model": "qwen3:4b", "message": {"content": '{"ok": true}'}},
        )

    retry_client = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        max_retries=1,
        transport=httpx.MockTransport(flaky_timeout),
        sleep_fn=lambda _sec: None,
    )
    retried = retry_client.generate_structured(
        LLMGenerationRequest(system_prompt="sys", user_prompt="usr")
    )
    assert retried.parsed_json == {"ok": True}
    assert attempts["count"] == 2

    # Exhausted timeouts raise LLMTimeoutError
    always_timeout = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        max_retries=1,
        transport=httpx.MockTransport(
            lambda _req: (_ for _ in ()).throw(httpx.ReadTimeout("timed out"))
        ),
        sleep_fn=lambda _sec: None,
    )
    with pytest.raises(LLMTimeoutError):
        always_timeout.generate_structured(
            LLMGenerationRequest(system_prompt="sys", user_prompt="usr")
        )

    # Exhausted connection errors raise LLMConnectionError
    always_down = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        max_retries=1,
        transport=httpx.MockTransport(
            lambda _req: (_ for _ in ()).throw(httpx.ConnectError("refused"))
        ),
        sleep_fn=lambda _sec: None,
    )
    with pytest.raises(LLMConnectionError):
        always_down.generate_structured(
            LLMGenerationRequest(system_prompt="sys", user_prompt="usr")
        )

    # Input limit guard prevents sending oversized prompts
    with pytest.raises(LLMInputLimitError):
        client.generate_structured(
            LLMGenerationRequest(
                system_prompt="sys",
                user_prompt="x" * 1000,
                max_input_tokens=50,
            )
        )

    # Malformed JSON retries then fails cleanly with LLMResponseFormatError
    bad_json_attempts = {"count": 0}

    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        bad_json_attempts["count"] += 1
        return httpx.Response(
            200,
            json={"model": "qwen3:4b", "message": {"content": "not json"}},
        )

    bad_json_client = OllamaClient(
        base_url="http://localhost:11434",
        model="qwen3:4b",
        max_retries=1,
        transport=httpx.MockTransport(bad_json_handler),
        sleep_fn=lambda _sec: None,
    )
    with pytest.raises(LLMResponseFormatError):
        bad_json_client.generate_structured(
            LLMGenerationRequest(system_prompt="sys", user_prompt="usr")
        )
    assert bad_json_attempts["count"] == 2


def test_llm_health_endpoint_returns_200_and_503(monkeypatch) -> None:
    class StubProvider:
        def __init__(self, status_obj: LLMHealthStatus) -> None:
            self._status = status_obj

        def check_health(self) -> LLMHealthStatus:
            return self._status

    monkeypatch.setattr(
        health_module,
        "get_llm_provider",
        lambda: StubProvider(
            LLMHealthStatus(
                status="healthy",
                provider="ollama",
                configured_model="qwen3:4b",
                model_available=True,
                available_models=["qwen3:4b"],
                detail="ok",
            )
        ),
    )
    ok_response = Response()
    ok_body = health_module.llm_health(ok_response)
    assert ok_response.status_code == 200
    assert ok_body["status"] == "healthy"
    assert ok_body["llm"]["model_available"] is True

    monkeypatch.setattr(
        health_module,
        "get_llm_provider",
        lambda: StubProvider(
            LLMHealthStatus(
                status="unavailable",
                provider="ollama",
                configured_model="qwen3:4b",
                model_available=False,
                available_models=[],
                detail="unreachable",
            )
        ),
    )
    err_response = Response()
    err_body = health_module.llm_health(err_response)
    assert err_response.status_code == 503
    assert err_body["status"] == "degraded"
    assert err_body["llm"]["model_available"] is False

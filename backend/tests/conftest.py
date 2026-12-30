"""Shared pytest fixtures for test rate-limiter and reset-hook isolation."""

from __future__ import annotations

import pytest

from app.core.rate_limiter import auth_rate_limiter
from app.core.security import register_password_reset_delivery_hook


@pytest.fixture(autouse=True)
def reset_security_test_state():
    """Ensure rate limiter buckets and delivery hooks are isolated across tests."""
    auth_rate_limiter.reset()
    register_password_reset_delivery_hook(None)
    yield
    auth_rate_limiter.reset()
    register_password_reset_delivery_hook(None)

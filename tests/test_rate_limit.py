"""Tests for the rate limiter middleware contract."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agent.main import app

client = TestClient(app)


def test_rate_limit_headers_present_on_normal_request():
    # Redis is unavailable in tests → limiter fails open but still stamps headers.
    response = client.post(
        "/classify",
        json={"filename": "note.txt", "content": "hello world"},
    )
    assert response.status_code == 200
    assert "X-RateLimit-Limit" in response.headers
    assert "X-RateLimit-Remaining" in response.headers


def test_health_is_exempt_from_rate_limiting():
    # Exempt paths should never stamp limit headers.
    response = client.get("/health")
    assert response.status_code == 200
    assert "Retry-After" not in response.headers

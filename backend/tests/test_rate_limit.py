"""Tests for API rate limiting."""

import pytest

from config import TestingConfig
from duckling import create_app
from rate_limit import limiter


class _LimitedConfig(TestingConfig):
    RATELIMIT_ENABLED = True
    RATELIMIT_API_DEFAULT = "5 per minute"
    RATELIMIT_CONVERT = "2 per minute"
    RATELIMIT_HEAVY = "1 per minute"
    RATELIMIT_STORAGE_URI = "memory://"


class _ProxiedConfig(_LimitedConfig):
    TRUSTED_PROXIES = 1


@pytest.fixture()
def limited_app(app):
    """An app with tight limits. Restores the shared limiter for other tests afterwards."""
    limited = create_app(_LimitedConfig)
    limiter.reset()
    yield limited
    limiter.reset()
    # The limiter is a module-level singleton: re-bind it to the session app's
    # (disabled) configuration so later tests are not rate limited.
    limiter.init_app(app)


@pytest.fixture()
def limited_client(limited_app):
    return limited_app.test_client()


def test_limiting_is_disabled_in_the_default_test_app(client):
    for _ in range(20):
        assert client.post("/api/settings/reset").status_code == 200


def test_default_limit_returns_429_json(limited_client):
    statuses = [limited_client.get("/api/settings").status_code for _ in range(6)]
    assert statuses == [200] * 5 + [429]

    response = limited_client.get("/api/settings")
    assert response.status_code == 429
    body = response.get_json()
    assert body["error"] == "Too many requests"
    assert "Retry-After" in response.headers


def test_convert_endpoints_use_the_convert_limit(limited_client):
    statuses = [
        limited_client.post("/api/convert/url/batch", json={"urls": []}).status_code for _ in range(3)
    ]
    # The first two reach the handler (400: empty list); the third is limited.
    assert statuses == [400, 400, 429]


def test_heavy_endpoints_use_the_heavy_limit(limited_client):
    first = limited_client.post("/api/history/cleanup", json={"days": 0})
    second = limited_client.post("/api/history/cleanup", json={"days": 0})
    assert first.status_code == 400  # reached the handler, rejected by validation
    assert second.status_code == 429


def test_limits_are_tracked_per_endpoint_group(limited_client):
    assert limited_client.post("/api/history/cleanup", json={"days": 0}).status_code == 400
    assert limited_client.post("/api/history/cleanup", json={"days": 0}).status_code == 429
    # Exhausting the heavy limit does not block ordinary endpoints.
    assert limited_client.get("/api/settings").status_code == 200


def test_health_and_status_polling_are_exempt(limited_client):
    for _ in range(20):
        assert limited_client.get("/api/health").status_code == 200
        assert limited_client.get("/api/convert/does-not-exist/status").status_code == 404


def test_limits_are_per_client_address(limited_client):
    for _ in range(5):
        assert limited_client.get("/api/settings", environ_base={"REMOTE_ADDR": "198.51.100.1"}).status_code == 200
    assert limited_client.get("/api/settings", environ_base={"REMOTE_ADDR": "198.51.100.1"}).status_code == 429
    assert limited_client.get("/api/settings", environ_base={"REMOTE_ADDR": "198.51.100.2"}).status_code == 200


def test_forwarded_for_is_ignored_without_trusted_proxies(limited_client):
    """A client must not be able to reset its limit by sending X-Forwarded-For."""
    statuses = [
        limited_client.get("/api/settings", headers={"X-Forwarded-For": f"203.0.113.{i}"}).status_code
        for i in range(6)
    ]
    assert statuses[-1] == 429


def test_forwarded_for_is_used_behind_a_trusted_proxy(app):
    proxied = create_app(_ProxiedConfig)
    limiter.reset()
    client = proxied.test_client()
    try:
        for _ in range(5):
            assert client.get("/api/settings", headers={"X-Forwarded-For": "203.0.113.10"}).status_code == 200
        assert client.get("/api/settings", headers={"X-Forwarded-For": "203.0.113.10"}).status_code == 429
        # A different real client behind the same proxy has its own budget...
        assert client.get("/api/settings", headers={"X-Forwarded-For": "203.0.113.11"}).status_code == 200
        # ...and only the entry added by the trusted proxy (the last one) counts.
        spoofed = {"X-Forwarded-For": "1.2.3.4, 203.0.113.10"}
        assert client.get("/api/settings", headers=spoofed).status_code == 429
    finally:
        limiter.reset()
        limiter.init_app(app)

"""F14: health routes answer offline and readiness never reveals configuration values."""

from contextlib import ExitStack

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client_with(monkeypatch):
    """Build a client for an app with the given settings. The app shuts down after the test."""
    with ExitStack() as stack:

        def build(**settings) -> TestClient:
            for name, value in settings.items():
                monkeypatch.setenv(name.upper(), str(value))
            return stack.enter_context(TestClient(create_app()))

        yield build


@pytest.mark.parametrize("path", ["/health", "/health/live"])
def test_f14_health_does_not_depend_on_configuration(client_with, path):
    response = client_with(vector_store="qdrant", qdrant_url="").get(path)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_f14_offline_defaults_are_ready(client_with):
    client = client_with(
        redis_url="",
        vector_store="memory",
        llm_provider="fake",
    )
    response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert set(body["checks"]) == {"database", "redis", "vector_store", "llm"}
    assert all(check["ok"] for check in body["checks"].values())


@pytest.mark.parametrize(
    ("check", "settings"),
    [
        ("database", {"database_url": "mysql://user:hide-me@db/app"}),
        ("redis", {"redis_url": "http://:hide-me@cache", "use_fake_redis": False}),
        ("vector_store", {"vector_store": "qdrant", "qdrant_url": "", "qdrant_api_key": "hide-me"}),
        ("llm", {"llm_provider": "hide-me", "llm_api_key": ""}),
    ],
)
def test_bad_configuration_is_degraded_without_leaking_it(client_with, check, settings):
    response = client_with(**settings).get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"][check]["ok"] is False
    assert "hide-me" not in response.text


def test_external_services_are_ready_when_configured(client_with):
    response = client_with(
        vector_store="qdrant",
        qdrant_url="https://qdrant.test?api_key=hide-me",
        llm_provider="anthropic",
        llm_api_key="hide-me",
    ).get("/health/ready")
    assert response.status_code == 200
    assert "hide-me" not in response.text


def test_unreachable_database_is_degraded(client_with, closed_port, monkeypatch):
    monkeypatch.setattr("app.services.seed_service._STARTUP_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr("app.services.health_service._PROBE_TIMEOUT_SECONDS", 0.2)
    url = f"postgresql+asyncpg://user:hide-me@127.0.0.1:{closed_port}/app"
    response = client_with(database_url=url).get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == {
        "ok": False,
        "detail": "Database is not reachable or has no tables",
    }


def test_unreachable_redis_is_degraded(client_with, closed_port, monkeypatch):
    monkeypatch.setattr("app.services.health_service._PROBE_TIMEOUT_SECONDS", 0.2)
    url = f"redis://:hide-me@127.0.0.1:{closed_port}/0"
    response = client_with(redis_url=url, use_fake_redis=False).get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["redis"] == {"ok": False, "detail": "Redis is not reachable"}


def test_reachable_redis_server_is_ready(client_with, redis_server_url):
    response = client_with(redis_url=redis_server_url, use_fake_redis=False).get("/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"]["redis"] == {"ok": True, "detail": "redis reachable"}

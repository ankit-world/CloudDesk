"""F14: health routes answer offline and readiness never reveals configuration values."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app


def client_with(**settings) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, **settings)
    return TestClient(app)


@pytest.mark.parametrize("path", ["/health", "/health/live"])
def test_f14_health_does_not_depend_on_configuration(path):
    response = client_with(vector_store="qdrant", qdrant_url="").get(path)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_f14_offline_defaults_are_ready():
    client = client_with(
        database_url="sqlite+aiosqlite:///./data/support.db",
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
def test_bad_configuration_is_degraded_without_leaking_it(check, settings):
    response = client_with(**settings).get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"][check]["ok"] is False
    assert "hide-me" not in response.text


def test_external_services_are_ready_when_configured():
    response = client_with(
        database_url="postgresql+asyncpg://user:hide-me@db/app",
        redis_url="rediss://:hide-me@cache:6379/0",
        use_fake_redis=False,
        vector_store="qdrant",
        qdrant_url="https://qdrant.test?api_key=hide-me",
        llm_provider="anthropic",
        llm_api_key="hide-me",
    ).get("/health/ready")
    assert response.status_code == 200
    assert "hide-me" not in response.text

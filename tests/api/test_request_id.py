"""N3: every application response carries `X-Request-ID`, and logs use the same id."""

import json
from uuid import UUID

import pytest
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

HEADER = "X-Request-ID"
ORIGIN = "http://console.test"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", ORIGIN)
    get_settings.cache_clear()
    app = create_app()

    @app.get("/boom")
    def boom():
        raise RuntimeError("private detail")

    @app.get("/broken-stream")
    def broken_stream():
        def body():
            yield "partial"
            raise RuntimeError("late failure")

        return StreamingResponse(body())

    yield TestClient(app)
    get_settings.cache_clear()


def test_n3_creates_a_new_uuid_for_each_request(client):
    first, second = (client.get("/health").headers[HEADER] for _ in range(2))
    assert UUID(first) != UUID(second)


def test_n3_echoes_a_safe_id(client):
    response = client.get("/health", headers={HEADER: "web-123_a.b"})
    assert response.headers.get_list(HEADER) == ["web-123_a.b"]


@pytest.mark.parametrize("unsafe", ["", "has space", "<script>", "x" * 129, "caf\u00e9"])
def test_n3_replaces_an_unsafe_id(client, unsafe):
    response = client.get("/health", headers={HEADER: unsafe.encode("latin-1")})
    assert UUID(response.headers[HEADER])


def test_n3_not_found_has_an_id(client):
    response = client.get("/missing", headers={HEADER: "r1"})
    assert response.status_code == 404
    assert response.headers[HEADER] == "r1"


def test_n3_unhandled_error_has_id_cors_and_log_but_no_detail(client, capsys):
    response = client.get("/boom", headers={HEADER: "r1", "Origin": ORIGIN})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert response.headers[HEADER] == "r1"
    assert response.headers["access-control-allow-origin"] == ORIGIN

    entries = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    [error] = [entry for entry in entries if entry["level"] == "ERROR"]
    assert error["request_id"] == "r1"
    assert "private detail" in error["exception"]


def test_n3_error_after_response_started_is_not_hidden(client):
    with pytest.raises(RuntimeError, match="late failure"):
        client.get("/broken-stream")


def test_n3_browser_can_read_and_send_the_header(client):
    response = client.get("/health", headers={"Origin": ORIGIN})
    assert response.headers["access-control-expose-headers"] == HEADER

    preflight = client.options(
        "/health",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": f"authorization,{HEADER}",
        },
    )
    assert preflight.status_code == 200


def test_cors_ignores_unknown_origins(client):
    response = client.get("/health", headers={"Origin": "http://evil.test"})
    assert "access-control-allow-origin" not in response.headers

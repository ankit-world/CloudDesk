"""F14: the test suite itself is isolated from the network and the developer's machine."""

import asyncio
import os
import socket
import tempfile
from pathlib import Path

import pytest

from app.core.config import Settings, get_settings

EXTERNAL_IP = "192.0.2.1"  # Reserved for documentation, so it never answers.


def test_f14_settings_are_offline():
    settings = get_settings()
    assert settings.demo_mode and settings.use_fake_redis
    assert settings.llm_provider == settings.embedding_provider == "fake"
    assert settings.vector_store == "memory"
    assert settings.checkpoint_db_path == ":memory:"
    assert settings.langchain_tracing_v2 is False
    assert Settings.model_config["env_file"] is None


def test_f14_database_is_temporary():
    path = Path(get_settings().database_url.removeprefix("sqlite+aiosqlite:///"))
    assert path.parent.is_dir()
    assert path.is_relative_to(Path(tempfile.gettempdir()))


def test_no_api_keys_reach_the_tests():
    settings = get_settings()
    assert not (settings.llm_api_key or settings.qdrant_api_key or settings.langchain_api_key)
    assert "LANGSMITH_API_KEY" not in os.environ


@pytest.mark.parametrize("host", ["example.com", EXTERNAL_IP])
def test_f14_blocking_connections_are_refused(host):
    with pytest.raises(RuntimeError, match="offline"):
        socket.create_connection((host, 443), timeout=1)
    with socket.socket() as sock, pytest.raises(RuntimeError, match="offline"):
        sock.connect_ex((host, 443))


@pytest.mark.parametrize("host", ["example.com", EXTERNAL_IP])
async def test_f14_async_connections_are_refused(host):
    with pytest.raises(RuntimeError, match="offline"):
        await asyncio.wait_for(asyncio.open_connection(host, 443), timeout=2)


async def test_loopback_still_works():
    assert socket.getaddrinfo("localhost", 80)

    async def reply(_, writer):
        writer.write(b"ok")
        writer.close()

    async with await asyncio.start_server(reply, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        assert await reader.read() == b"ok"
        writer.close()


_loops = []


@pytest.mark.parametrize("_", range(2))
async def test_async_tests_share_one_event_loop(_):
    _loops.append(asyncio.get_running_loop())
    assert all(loop is _loops[0] for loop in _loops)


@pytest.mark.parametrize("model", ["first", "second"])
def test_settings_are_not_cached_between_tests(monkeypatch, model):
    monkeypatch.setenv("LLM_MODEL", model)
    assert get_settings().llm_model == model


def test_client_runs_the_app(client):
    assert client.get("/health/ready").json()["status"] == "ready"

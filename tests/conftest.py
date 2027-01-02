"""Offline test harness (F14).

The environment is set when this file is imported, before any test imports `app.main`. Nothing from
the developer's shell or `.env` reaches the tests, and connections beyond this machine fail.
"""

import asyncio
import os
import socket
import sys
import tempfile
import threading
from ipaddress import ip_address
from pathlib import Path

import pytest
from fakeredis import TcpFakeServer
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.database import close_database, create_tables, get_engine
from app.core.redis import get_redis

# Removed when the test process exits.
_TEMP_DIR = tempfile.TemporaryDirectory(prefix="clouddesk-tests-", ignore_cleanup_errors=True)

OFFLINE_ENV = {
    "DEMO_MODE": "true",
    "LLM_PROVIDER": "fake",
    "EMBEDDING_PROVIDER": "fake",
    "VECTOR_STORE": "memory",
    "USE_FAKE_REDIS": "true",
    "DATABASE_URL": f"sqlite+aiosqlite:///{Path(_TEMP_DIR.name).as_posix()}/test.db",
    "CHECKPOINT_DB_PATH": ":memory:",
    # LangSmith reads both names directly from the environment.
    "LANGCHAIN_TRACING_V2": "false",
    "LANGSMITH_TRACING": "false",
}


def _use_offline_environment() -> None:
    settings_names = {name.upper() for name in Settings.model_fields}
    for name in list(os.environ):
        if name.upper() in settings_names or name.upper().startswith(("LANGCHAIN_", "LANGSMITH_")):
            del os.environ[name]
    os.environ.update(OFFLINE_ENV)
    Settings.model_config["env_file"] = None


_use_offline_environment()


class NetworkBlockedError(RuntimeError):
    """A test tried to reach another machine."""


def _require_local(host: object) -> None:
    if isinstance(host, bytes):
        host = host.decode()
    if host in (None, "", "localhost"):
        return
    try:
        if ip_address(str(host)).is_loopback:
            return
    except ValueError:
        pass
    raise NetworkBlockedError(f"Tests run offline; blocked a connection to {host}")


@pytest.fixture(scope="session", autouse=True)
def block_network():
    """Allow loopback only, for both blocking sockets and asyncio."""

    def guard(original):
        def connect(self, address, *args):
            if isinstance(address, tuple):  # Unix socket addresses are plain paths.
                _require_local(address[0])
            return original(self, address, *args)

        return connect

    real_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host, *args, **kwargs):
        _require_local(host)
        return real_getaddrinfo(host, *args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket, "getaddrinfo", getaddrinfo)
        patch.setattr(socket.socket, "connect", guard(socket.socket.connect))
        patch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))
        if sys.platform == "win32":
            # The Windows event loop connects without calling socket.connect.
            proactor = asyncio.IocpProactor
            real_connect = proactor.connect

            def connect(self, conn, address):
                _require_local(address[0])
                return real_connect(self, conn, address)

            patch.setattr(proactor, "connect", connect)
        yield


@pytest.fixture(autouse=True)
def fresh_settings():
    """Give each test its own settings, database engine and empty fake Redis."""
    caches = (get_settings, get_redis, get_engine)
    for cache in caches:
        cache.cache_clear()
    yield
    for cache in caches:
        cache.cache_clear()


@pytest.fixture
def empty_database(tmp_path, monkeypatch):
    """Point the settings at a new SQLite file, used by this test only."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path.as_posix()}/test.db")
    get_settings.cache_clear()


@pytest.fixture
async def database(empty_database):
    """An empty database with its tables, for async tests that use `session_scope()`."""
    await create_tables()
    yield
    await close_database()


@pytest.fixture
def client(empty_database):
    """A client for a new app, with startup and shutdown run."""
    from app.main import create_app  # Imported late so the environment is ready first.

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def closed_port():
    """A local port that nothing listens on."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        yield sock.getsockname()[1]  # Bound but not listening, so connections are refused.


@pytest.fixture
def redis_server_url():
    """A real TCP server that speaks the Redis protocol, on this machine only."""
    server = TcpFakeServer(("127.0.0.1", 0), server_type="redis")
    server.daemon_threads = True  # Do not wait for open connections when closing.
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    yield f"redis://127.0.0.1:{server.server_address[1]}/0"
    server.shutdown()
    server.server_close()

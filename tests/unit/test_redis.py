"""F14 and N2: one Redis client that works offline and fails fast when a server is down."""

import time

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.redis import close_redis, create_redis, get_redis
from app.main import create_app

PRIVATE_SECRET = "x" * 32


def real(url: str) -> Settings:
    return Settings(redis_url=url, use_fake_redis=False)


@pytest.mark.parametrize(
    "settings",
    [
        {"redis_url": "", "use_fake_redis": False},
        {"redis_url": "redis://cache:6379/0", "use_fake_redis": True},
    ],
)
async def test_f14_fake_is_used_without_a_server(settings):
    client = create_redis(Settings(**settings))
    await client.set("key", "caf\u00e9", ex=60)
    assert await client.get("key") == "caf\u00e9"
    assert 0 < await client.ttl("key") <= 60


async def test_fake_clients_do_not_share_data():
    settings = Settings(use_fake_redis=True)
    await create_redis(settings).set("key", "value")
    assert await create_redis(settings).get("key") is None


async def test_n2_fixed_window_commands_work_on_the_fake():
    async with get_redis().pipeline(transaction=True) as pipe:
        results = await pipe.incr("rate").expire("rate", 60, nx=True).incr("rate").execute()
    assert results == [1, True, 2]


async def test_real_server_round_trip(redis_server_url):
    client = create_redis(real(redis_server_url))
    await client.set("key", "caf\u00e9")
    assert await client.get("key") == "caf\u00e9"
    await client.aclose()


async def test_unreachable_server_fails_fast(monkeypatch, closed_port):
    monkeypatch.setattr("app.core.redis.TIMEOUT_SECONDS", 0.2)
    client = create_redis(real(f"redis://127.0.0.1:{closed_port}/0"))
    started = time.monotonic()
    with pytest.raises(RedisError):
        await client.ping()
    assert time.monotonic() - started < 1.5


@pytest.mark.parametrize(
    "url", ["http://:hide-me@cache", "redis://:x/hide-me@cache:6379", "redis://cache:hide-me/0"]
)
def test_invalid_url_error_does_not_leak_it(url):
    with pytest.raises(ValueError, match="REDIS_URL") as error:
        create_redis(real(url))
    assert "hide-me" not in str(error.value)
    assert error.value.__suppress_context__ or error.value.__context__ is None


async def test_client_is_shared_until_closed():
    first = get_redis()
    assert get_redis() is first
    await close_redis()
    assert get_redis() is not first


async def test_close_without_a_client_creates_none():
    await close_redis()
    assert get_redis.cache_info().currsize == 0


def test_app_shutdown_closes_the_client():
    with TestClient(create_app()) as client:
        client.get("/health/ready")
        assert get_redis.cache_info().currsize == 1
    assert get_redis.cache_info().currsize == 0


@pytest.mark.parametrize(("environment", "warns"), [("dev", False), ("prod", True)])
def test_fake_outside_dev_is_logged(caplog, environment, warns):
    create_redis(Settings(environment=environment, jwt_secret=PRIVATE_SECRET, redis_url=""))
    assert ("fakeredis" in caplog.text) is warns

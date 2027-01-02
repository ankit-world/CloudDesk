"""The shared Redis client, with an in-process fake when no server is configured.

Callers own their keys and expiry. Values are text, so store JSON for anything structured.
"""

import logging
from functools import lru_cache

from fakeredis import FakeAsyncRedis, FakeServer
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import ExponentialBackoff

from app.core.config import Settings, get_settings

# Redis sits in the request path, so an unreachable server must fail fast.
TIMEOUT_SECONDS = 2
_URL_SCHEMES = ("redis://", "rediss://")

logger = logging.getLogger(__name__)


def uses_fake_redis(settings: Settings) -> bool:
    return settings.use_fake_redis or not settings.redis_url


def create_redis(settings: Settings) -> Redis:
    """Build a client. It connects on first use, not here.

    Raises ValueError when REDIS_URL is invalid. The message never includes the URL.
    """
    if uses_fake_redis(settings):
        if settings.environment != "dev":
            logger.warning("Using fakeredis: limits and memory are per process and lost on restart")
        return FakeAsyncRedis(server=FakeServer(), decode_responses=True)

    if not settings.redis_url.startswith(_URL_SCHEMES):
        raise ValueError("REDIS_URL must use redis or rediss")
    try:
        return Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=TIMEOUT_SECONDS,
            socket_timeout=TIMEOUT_SECONDS,
            retry=Retry(ExponentialBackoff(cap=0.5, base=0.1), retries=1),
        )
    except ValueError:
        # The original message can quote part of the password.
        raise ValueError("REDIS_URL is not a valid Redis URL") from None


@lru_cache
def get_redis() -> Redis:
    """Return the process-wide client."""
    return create_redis(get_settings())


async def close_redis() -> None:
    """Close the client if one was created. The next `get_redis()` builds a new one."""
    if get_redis.cache_info().currsize:
        client = get_redis()
        get_redis.cache_clear()
        await client.aclose()

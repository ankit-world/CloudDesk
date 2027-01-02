"""Readiness of the services the API depends on.

Redis is probed. The other checks only look at configuration; replace each with a real probe when
its client exists.
Details are public, so they name the setting to fix and never include its value.
"""

import asyncio
import logging

from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.redis import get_redis, uses_fake_redis
from app.schemas.health import DependencyCheck, Readiness, ReadinessChecks

_DATABASE_SCHEMES = ("sqlite+aiosqlite://", "postgresql+asyncpg://")
_PROBE_TIMEOUT_SECONDS = 1

logger = logging.getLogger(__name__)


def _check(ok: bool, configured: str, problem: str) -> DependencyCheck:
    return DependencyCheck(ok=ok, detail=f"{configured} configured" if ok else problem)


def _database(settings: Settings) -> DependencyCheck:
    url = settings.database_url
    return _check(
        url.startswith(_DATABASE_SCHEMES),
        "sqlite" if url.startswith("sqlite") else "postgresql",
        "DATABASE_URL must use sqlite+aiosqlite or postgresql+asyncpg",
    )


async def _redis(settings: Settings) -> DependencyCheck:
    try:
        client = get_redis()
    except ValueError as error:
        return DependencyCheck(ok=False, detail=str(error))
    try:
        async with asyncio.timeout(_PROBE_TIMEOUT_SECONDS):
            await client.ping()
    except (RedisError, OSError) as error:  # TimeoutError is an OSError.
        logger.warning("Redis is not reachable", extra={"error": type(error).__name__})
        return DependencyCheck(ok=False, detail="Redis is not reachable")
    name = "fakeredis" if uses_fake_redis(settings) else "redis"
    return DependencyCheck(ok=True, detail=f"{name} reachable")


def _vector_store(settings: Settings) -> DependencyCheck:
    if settings.vector_store == "memory":
        return _check(True, "in-memory store", "")
    return _check(bool(settings.qdrant_url), "qdrant", "QDRANT_URL is not set")


def _llm(settings: Settings) -> DependencyCheck:
    if settings.llm_provider == "fake":
        return _check(True, "fake provider", "")
    return _check(bool(settings.llm_api_key), "provider", "LLM_API_KEY is not set")


async def check_readiness(settings: Settings) -> Readiness:
    """Report whether every dependency is usable."""
    checks = ReadinessChecks(
        database=_database(settings),
        redis=await _redis(settings),
        vector_store=_vector_store(settings),
        llm=_llm(settings),
    )
    ready = all(check.ok for _, check in checks)
    return Readiness(status="ready" if ready else "degraded", checks=checks)

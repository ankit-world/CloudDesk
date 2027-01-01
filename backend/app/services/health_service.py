"""Readiness of the services the API depends on.

These checks only look at configuration. Replace each with a real probe when its client exists.
Details are public, so they name the setting to fix and never include its value.
"""

from app.core.config import Settings
from app.schemas.health import DependencyCheck, Readiness, ReadinessChecks

_DATABASE_SCHEMES = ("sqlite+aiosqlite://", "postgresql+asyncpg://")
_REDIS_SCHEMES = ("redis://", "rediss://")


def _check(ok: bool, configured: str, problem: str) -> DependencyCheck:
    return DependencyCheck(ok=ok, detail=f"{configured} configured" if ok else problem)


def _database(settings: Settings) -> DependencyCheck:
    url = settings.database_url
    return _check(
        url.startswith(_DATABASE_SCHEMES),
        "sqlite" if url.startswith("sqlite") else "postgresql",
        "DATABASE_URL must use sqlite+aiosqlite or postgresql+asyncpg",
    )


def _redis(settings: Settings) -> DependencyCheck:
    if settings.use_fake_redis or not settings.redis_url:
        return _check(True, "fakeredis", "")
    return _check(
        settings.redis_url.startswith(_REDIS_SCHEMES),
        "redis",
        "REDIS_URL must use redis or rediss",
    )


def _vector_store(settings: Settings) -> DependencyCheck:
    if settings.vector_store == "memory":
        return _check(True, "in-memory store", "")
    return _check(bool(settings.qdrant_url), "qdrant", "QDRANT_URL is not set")


def _llm(settings: Settings) -> DependencyCheck:
    if settings.llm_provider == "fake":
        return _check(True, "fake provider", "")
    return _check(bool(settings.llm_api_key), "provider", "LLM_API_KEY is not set")


def check_readiness(settings: Settings) -> Readiness:
    """Report whether every dependency is usable."""
    checks = ReadinessChecks(
        database=_database(settings),
        redis=_redis(settings),
        vector_store=_vector_store(settings),
        llm=_llm(settings),
    )
    ready = all(check.ok for _, check in checks)
    return Readiness(status="ready" if ready else "degraded", checks=checks)

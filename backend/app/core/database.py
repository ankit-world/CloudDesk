"""The shared async database engine and the transaction used by services.

SQLite tables are created at startup. Postgres is set up with the scripts in `database/`, because
tables created from the models would have no row level security.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import event, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.config import Settings, get_settings
from app.models.entities import Base, Ticket

_DRIVERS = ("sqlite+aiosqlite", "postgresql+asyncpg")


def uses_sqlite(settings: Settings) -> bool:
    return settings.database_url.startswith("sqlite")


def _configure_sqlite(connection, _) -> None:
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")  # Off by default; Postgres always enforces them.
    cursor.execute("PRAGMA journal_mode=WAL")  # Reads do not wait for a running workflow's writes.
    cursor.close()


def create_engine(settings: Settings) -> AsyncEngine:
    """Build an engine. It connects on first use, not here.

    Raises ValueError when DATABASE_URL is invalid. The message never includes the URL.
    """
    try:
        url = make_url(settings.database_url)
    except (ArgumentError, ValueError):
        # The original message can quote part of the password.
        raise ValueError("DATABASE_URL is not a valid database URL") from None
    if url.drivername not in _DRIVERS:
        raise ValueError("DATABASE_URL must use sqlite+aiosqlite or postgresql+asyncpg")

    if url.drivername.startswith("postgresql"):
        # Replace connections the server has closed. Errors must not quote customer data.
        return create_async_engine(url, pool_pre_ping=True, hide_parameters=True)

    if url.database and url.database != ":memory:":
        Path(url.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_async_engine(url, hide_parameters=True)
    event.listen(engine.sync_engine, "connect", _configure_sqlite)
    return engine


@lru_cache
def get_engine() -> AsyncEngine:
    """Return the process-wide engine."""
    return create_engine(get_settings())


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """One transaction: commits when the block ends, rolls back if it raises.

    Records stay readable after the block, but anything not loaded inside it cannot be loaded later.
    """
    async with AsyncSession(get_engine(), expire_on_commit=False) as session, session.begin():
        yield session


async def create_tables() -> None:
    """Create any missing SQLite tables. Does nothing for other databases."""
    if uses_sqlite(get_settings()):
        async with get_engine().begin() as connection:
            await connection.run_sync(Base.metadata.create_all)


async def ping_database() -> None:
    """Raise if the database cannot be reached or its tables are missing."""
    async with get_engine().connect() as connection:
        await connection.execute(select(Ticket.id).limit(1))


async def close_database() -> None:
    """Close the engine if one was created. The next `get_engine()` builds a new one."""
    if get_engine.cache_info().currsize:
        engine = get_engine()
        get_engine.cache_clear()
        await engine.dispose()

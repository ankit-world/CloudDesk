"""CLAUDE.md section 6: the engine, the startup tables and the service transaction."""

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.database import create_engine, create_tables, get_engine, session_scope
from app.models.entities import Base, Product


def product(slug: str) -> Product:
    return Product(slug=slug, name="Storage", description="Files")


async def count_products() -> int:
    async with session_scope() as session:
        return await session.scalar(text("SELECT count(*) FROM products"))


async def test_create_tables_can_run_again(database):
    await create_tables()
    async with get_engine().connect() as connection:
        names = await connection.run_sync(lambda c: inspect(c).get_table_names())
    assert set(names) == set(Base.metadata.tables)


async def test_startup_never_creates_postgres_tables(monkeypatch, closed_port):
    monkeypatch.setenv("DATABASE_URL", f"postgresql+asyncpg://u:p@127.0.0.1:{closed_port}/app")
    await create_tables()  # Would fail if it tried to connect.


async def test_session_scope_commits(database):
    async with session_scope() as session:
        session.add(product("storage"))
    assert await count_products() == 1


async def test_session_scope_rolls_back_everything_on_error(database):
    with pytest.raises(RuntimeError):
        async with session_scope() as session:
            session.add(product("storage"))
            await session.flush()
            raise RuntimeError
    assert await count_products() == 0


async def test_sqlite_enforces_foreign_keys(database):
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        async with session_scope() as session:
            await session.execute(
                text("INSERT INTO ticket_messages VALUES ('m', 'missing', 'agent', 'a', 'b', 0, 0)")
            )


async def test_errors_do_not_quote_customer_data(database):
    with pytest.raises(IntegrityError) as caught:
        async with session_scope() as session:
            session.add_all([product("private-value"), product("private-value")])
    assert "private-value" not in str(caught.value)


def test_engine_creates_the_data_folder(tmp_path):
    create_engine(Settings(database_url=f"sqlite+aiosqlite:///{tmp_path.as_posix()}/data/x.db"))
    assert (tmp_path / "data").is_dir()


@pytest.mark.parametrize(
    "url", ["mysql://user:hide-me@db/app", "hide-me", "postgresql+asyncpg://user@db:hide-me/app"]
)
def test_invalid_url_is_rejected_without_showing_it(url):
    with pytest.raises(ValueError, match="DATABASE_URL") as caught:
        create_engine(Settings(database_url=url))
    assert "hide-me" not in str(caught.value)

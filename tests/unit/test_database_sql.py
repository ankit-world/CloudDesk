"""CLAUDE.md section 6: the Postgres scripts match the models, and no table is left unprotected."""

import re
from pathlib import Path

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.models.entities import Base

DATABASE = Path(__file__).parents[2] / "database"
MIGRATIONS = DATABASE / "migrations"
TABLES = sorted(Base.metadata.tables)


def read_sql(path: Path) -> str:
    """Return the file without comments or layout."""
    return " ".join(re.sub(r"--.*", "", path.read_text(encoding="utf-8")).split())


def model_ddl() -> list[str]:
    tables = Base.metadata.sorted_tables
    statements = [CreateTable(table) for table in tables]
    statements += [CreateIndex(index) for table in tables for index in table.indexes]
    dialect = postgresql.dialect()
    return sorted(" ".join(str(s.compile(dialect=dialect)).split()) for s in statements)


def test_schema_matches_the_models():
    found = re.findall(
        r"CREATE (?:TABLE|INDEX|UNIQUE INDEX) [^;]+", read_sql(DATABASE / "schema.sql")
    )
    assert sorted(found) == model_ddl()


def test_every_table_has_the_updated_at_trigger():
    found = re.findall(
        r"CREATE TRIGGER set_updated_at BEFORE UPDATE ON (\w+)"
        r" FOR EACH ROW EXECUTE FUNCTION set_updated_at\(\);",
        read_sql(DATABASE / "schema.sql"),
    )
    assert sorted(found) == TABLES


def test_every_table_has_row_level_security():
    sql = read_sql(DATABASE / "rls_policies.sql")
    assert sorted(re.findall(r"ALTER TABLE (\w+) ENABLE ROW LEVEL SECURITY;", sql)) == TABLES
    revoked = re.search(r"table_name IN ARRAY ARRAY\[(.*?)\]", sql).group(1)
    assert sorted(re.findall(r"'(\w+)'", revoked)) == TABLES


def test_the_browser_is_given_no_access():
    sql = read_sql(DATABASE / "rls_policies.sql").upper()
    assert "CREATE POLICY" not in sql
    assert re.findall(r"GRANT .*? TO (\w+)", sql) == ["SERVICE_ROLE"]


def test_migrations_are_numbered_without_gaps():
    numbers = [path.name[:5] for path in sorted(MIGRATIONS.glob("*.sql"))]
    assert numbers == [f"{number:04}_" for number in range(1, len(numbers) + 1)]


# When migration 0003 changes the schema, drop the affected case: 0001 and 0002 stay as they are,
# and schema.sql moves on.
@pytest.mark.parametrize(
    ("script", "migration"),
    [
        ("schema.sql", "0001_initial_schema.sql"),
        ("rls_policies.sql", "0002_row_level_security.sql"),
    ],
)
def test_the_first_migrations_build_the_current_schema(script, migration):
    assert read_sql(MIGRATIONS / migration) == read_sql(DATABASE / script)

"""`make seed-sql`: write `database/seed.sql` from `sample_data/`."""

import json
from datetime import datetime
from itertools import groupby
from pathlib import Path
from typing import Any

from app.models.entities import Base
from app.services.seed_service import build_demo_records

ROOT = Path(__file__).resolve().parents[1]
SEED_SQL = ROOT / "database" / "seed.sql"

_HEADER = """\
-- CloudDesk: demo data. Generated from sample_data/ by `make seed-sql`; do not edit.
--
-- For demo databases only. Run after schema.sql and rls_policies.sql.
-- Running it again changes nothing.

BEGIN;
"""


def _literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, dict | list):
        value = json.dumps(value)
    elif isinstance(value, datetime):
        value = value.isoformat()
    return "'" + value.replace("'", "''") + "'"


def render_seed_sql() -> str:
    parts = [_HEADER]
    records = build_demo_records(ROOT / "sample_data")
    for table, rows in groupby(records, key=lambda record: record.__table__):
        columns = [column.name for column in table.columns]
        values = ",\n".join(f"    ({', '.join(_values(row, columns))})" for row in rows)
        parts.append(
            f"INSERT INTO {table.name} ({', '.join(columns)}) VALUES\n{values}\n"
            "ON CONFLICT DO NOTHING;\n"
        )
    return "\n".join([*parts, "COMMIT;\n"])


def _values(record: Base, columns: list[str]) -> list[str]:
    return [_literal(getattr(record, column)) for column in columns]


if __name__ == "__main__":
    SEED_SQL.write_text(render_seed_sql(), encoding="utf-8", newline="\n")
    print(f"Wrote {SEED_SQL.relative_to(ROOT).as_posix()}")

"""Shared by every repository."""

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession


class Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _page(self, query: Select[Any], limit: int, offset: int) -> tuple[list[Any], int]:
        """Return one page of records and the total number of matches."""
        total = await self.session.scalar(
            select(func.count()).select_from(query.order_by(None).subquery())
        )
        rows = await self.session.scalars(query.limit(limit).offset(offset))
        return list(rows), total or 0

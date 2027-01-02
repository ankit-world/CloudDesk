"""The audit log. Entries are only ever added."""

from sqlalchemy import select

from app.models.entities import AuditLog
from app.repositories.base import Repository


class AuditRepository(Repository):
    async def add(
        self, *, actor: str | None, method: str, path: str, status_code: int, request_id: str
    ) -> AuditLog:
        entry = AuditLog(
            actor=actor, method=method, path=path, status_code=status_code, request_id=request_id
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def list(
        self,
        *,
        actor: str | None = None,
        path: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditLog], int]:
        """Newest first. `path` matches the start of the path."""
        query = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id)
        if actor is not None:
            query = query.where(AuditLog.actor == actor)
        if path is not None:
            query = query.where(AuditLog.path.startswith(path, autoescape=True))
        return await self._page(query, limit, offset)

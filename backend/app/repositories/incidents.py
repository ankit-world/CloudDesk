"""Service incidents."""

from sqlalchemy import select

from app.models.entities import Incident
from app.repositories.base import Repository
from app.schemas.common import IncidentStatus


class IncidentRepository(Repository):
    async def list_active(self, service: str | None = None) -> list[Incident]:
        """Unresolved incidents, newest first."""
        query = (
            select(Incident)
            .where(Incident.status != IncidentStatus.RESOLVED)
            .order_by(Incident.started_at.desc(), Incident.id)
        )
        if service is not None:
            query = query.where(Incident.service == service)
        return list(await self.session.scalars(query))

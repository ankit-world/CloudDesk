"""Escalations to a named team."""

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.entities import Escalation
from app.repositories.base import Repository
from app.schemas.common import DecidedBy, EscalationStatus, Severity


class EscalationRepository(Repository):
    async def create(
        self,
        *,
        ticket_id: str,
        team: str,
        reason: str,
        decided_by: DecidedBy,
        severity: Severity | None = None,
        run_id: str | None = None,
    ) -> Escalation:
        """`run_id` is empty when a person escalates by hand."""
        escalation = Escalation(
            ticket_id=ticket_id,
            workflow_run_id=run_id,
            team=team,
            reason=reason,
            severity=severity,
            decided_by=decided_by,
        )
        self.session.add(escalation)
        await self.session.flush()
        return escalation

    async def list(
        self,
        *,
        team: str | None = None,
        status: EscalationStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Escalation], int]:
        """Newest first, with the ticket loaded."""
        query = (
            select(Escalation)
            .options(joinedload(Escalation.ticket))
            .order_by(Escalation.created_at.desc(), Escalation.id)
        )
        if team is not None:
            query = query.where(Escalation.team == team)
        if status is not None:
            query = query.where(Escalation.status == status)
        return await self._page(query, limit, offset)

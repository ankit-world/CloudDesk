"""Workflow runs, their events and their planned actions."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models.entities import ResolutionAction, WorkflowEvent, WorkflowRun
from app.repositories.base import Repository
from app.schemas.common import EventType

# How Postgres and SQLite name the one-active-run rule in their errors.
_ACTIVE_RUN_ERRORS = (
    "uq_workflow_runs_active_ticket",
    "UNIQUE constraint failed: workflow_runs.ticket_id",
)


class ActiveRunError(Exception):
    """The ticket already has a run that is running or waiting on approval."""


class WorkflowRepository(Repository):
    async def create_run(self, ticket_id: str) -> WorkflowRun:
        """Start a run. Raises ActiveRunError when the ticket already has an active one.

        Let the error leave the `session_scope()`, because its transaction can no longer be used.
        """
        run = WorkflowRun(ticket_id=ticket_id)
        self.session.add(run)
        try:
            await self.session.flush()
        except IntegrityError as error:
            if any(name in str(error.orig) for name in _ACTIVE_RUN_ERRORS):
                raise ActiveRunError(ticket_id) from error
            raise
        return run

    async def get_run(self, run_id: str) -> WorkflowRun | None:
        return await self.session.get(WorkflowRun, run_id)

    async def latest_run(self, ticket_id: str) -> WorkflowRun | None:
        return await self.session.scalar(
            select(WorkflowRun)
            .where(WorkflowRun.ticket_id == ticket_id)
            .order_by(WorkflowRun.created_at.desc())
            .limit(1)
        )

    async def add_event(
        self,
        *,
        run_id: str,
        event_type: EventType,
        node: str | None = None,
        duration_ms: int | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        estimated_cost_usd: float | None = None,
        payload: dict[str, Any] | None = None,
    ) -> WorkflowEvent:
        """Append an event to the run. The payload must not hold raw prompts or secrets."""
        last = await self.session.scalar(
            select(func.max(WorkflowEvent.sequence)).where(WorkflowEvent.workflow_run_id == run_id)
        )
        event = WorkflowEvent(
            workflow_run_id=run_id,
            sequence=(last or 0) + 1,
            event_type=event_type,
            node=node,
            duration_ms=duration_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=estimated_cost_usd,
            payload=payload or {},
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_events(
        self, ticket_id: str, *, run_id: str | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[WorkflowEvent], int]:
        """Oldest first, across all of the ticket's runs unless `run_id` is given."""
        query = (
            select(WorkflowEvent)
            .join(WorkflowRun, WorkflowEvent.workflow_run_id == WorkflowRun.id)
            .where(WorkflowRun.ticket_id == ticket_id)
            .order_by(
                WorkflowRun.created_at,
                WorkflowRun.id,
                WorkflowEvent.sequence,
                WorkflowEvent.created_at,
                WorkflowEvent.id,
            )
        )
        if run_id is not None:
            query = query.where(WorkflowRun.id == run_id)
        return await self._page(query, limit, offset)

    async def add_action(
        self,
        *,
        run_id: str,
        position: int,
        tool: str,
        args: dict[str, Any],
        requires_approval: bool,
    ) -> ResolutionAction:
        action = ResolutionAction(
            workflow_run_id=run_id,
            position=position,
            tool=tool,
            args=args,
            requires_approval=requires_approval,
        )
        self.session.add(action)
        await self.session.flush()
        return action

    async def list_actions(self, run_id: str) -> list[ResolutionAction]:
        """In plan order."""
        rows = await self.session.scalars(
            select(ResolutionAction)
            .where(ResolutionAction.workflow_run_id == run_id)
            .order_by(ResolutionAction.position)
        )
        return list(rows)

"""Approval requests."""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import joinedload

from app.models.entities import ApprovalRequest, WorkflowRun
from app.repositories.base import Repository
from app.schemas.common import ApprovalStatus

_WITH_TICKET_AND_PERSON = (
    joinedload(ApprovalRequest.workflow_run).joinedload(WorkflowRun.ticket),
    joinedload(ApprovalRequest.decided_by),
)


class ApprovalRepository(Repository):
    async def create(self, *, run_id: str, reason: str) -> ApprovalRequest:
        request = ApprovalRequest(workflow_run_id=run_id, reason=reason)
        self.session.add(request)
        await self.session.flush()
        return request

    async def get(self, approval_id: str) -> ApprovalRequest | None:
        """Load a request with its run, ticket and decider."""
        return await self.session.scalar(
            select(ApprovalRequest)
            .where(ApprovalRequest.id == approval_id)
            .options(*_WITH_TICKET_AND_PERSON)
            .execution_options(populate_existing=True)
        )

    async def list(
        self, *, status: ApprovalStatus | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[ApprovalRequest], int]:
        """Newest first, with the run, ticket and decider loaded."""
        query = (
            select(ApprovalRequest)
            .options(*_WITH_TICKET_AND_PERSON)
            .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id)
        )
        if status is not None:
            query = query.where(ApprovalRequest.status == status)
        return await self._page(query, limit, offset)

    async def decide(
        self, approval_id: str, *, approved: bool, decided_by_id: str, note: str | None = None
    ) -> bool:
        """Record the decision. Returns False if there is no such pending request.

        One conditional update, so of two people deciding at once only one gets True.
        """
        decided = await self.session.scalar(
            update(ApprovalRequest)
            .where(
                ApprovalRequest.id == approval_id, ApprovalRequest.status == ApprovalStatus.PENDING
            )
            .values(
                status=ApprovalStatus.APPROVED if approved else ApprovalStatus.REJECTED,
                decided_by_id=decided_by_id,
                decision_note=note,
                decided_at=datetime.now(UTC),
            )
            .returning(ApprovalRequest.id)
            .execution_options(synchronize_session=False)
        )
        return decided is not None

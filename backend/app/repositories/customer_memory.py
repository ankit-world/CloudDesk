"""Long-term customer notes. Use them through `memory/`, which removes secrets first."""

from sqlalchemy import select

from app.models.entities import CustomerMemory
from app.repositories.base import Repository
from app.schemas.common import NoteType


class CustomerMemoryRepository(Repository):
    async def recent(self, customer_id: str, limit: int = 10) -> list[CustomerMemory]:
        """Newest first."""
        rows = await self.session.scalars(
            select(CustomerMemory)
            .where(CustomerMemory.customer_id == customer_id)
            .order_by(CustomerMemory.created_at.desc(), CustomerMemory.id)
            .limit(limit)
        )
        return list(rows)

    async def add(self, *, customer_id: str, note_type: NoteType, content: str) -> bool:
        """Store a note. Returns False if the customer already has exactly this one."""
        existing = await self.session.scalar(
            select(CustomerMemory.id)
            .where(
                CustomerMemory.customer_id == customer_id,
                CustomerMemory.note_type == note_type,
                CustomerMemory.content == content,
            )
            .limit(1)
        )
        if existing:
            return False
        self.session.add(
            CustomerMemory(customer_id=customer_id, note_type=note_type, content=content)
        )
        await self.session.flush()
        return True

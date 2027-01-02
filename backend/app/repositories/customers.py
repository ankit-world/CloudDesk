"""Customers and their subscriptions and workspaces."""

from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app.models.entities import Customer, Subscription
from app.repositories.base import Repository
from app.schemas.common import Plan, SubscriptionStatus


class CustomerRepository(Repository):
    async def get(self, customer_id: str) -> Customer | None:
        """Load a customer with their workspaces."""
        return await self.session.scalar(
            select(Customer)
            .where(Customer.id == customer_id)
            .options(selectinload(Customer.workspaces))
        )

    async def list(
        self,
        *,
        plan: Plan | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Customer], int]:
        """In name order. `q` searches name, email and company."""
        query = select(Customer).order_by(Customer.name, Customer.id)
        if plan is not None:
            query = query.where(Customer.plan == plan)
        if q:
            searched = (Customer.name, Customer.email, Customer.company)
            query = query.where(or_(*(c.icontains(q, autoescape=True) for c in searched)))
        return await self._page(query, limit, offset)

    async def current_subscription(self, customer_id: str) -> Subscription | None:
        """The newest subscription, preferring one that is not canceled."""
        return await self.session.scalar(
            select(Subscription)
            .where(Subscription.customer_id == customer_id)
            .order_by(
                Subscription.status == SubscriptionStatus.CANCELED, Subscription.created_at.desc()
            )
            .limit(1)
        )

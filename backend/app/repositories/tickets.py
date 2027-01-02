"""Tickets and their messages."""

from sqlalchemy import Integer, String, cast, func, literal, or_, select
from sqlalchemy.orm import contains_eager, joinedload, selectinload

from app.models.entities import Customer, Ticket, TicketMessage
from app.repositories.base import Repository
from app.schemas.common import AuthorType, Category, Channel, Severity, TicketStatus

_PREFIX = "CD-"
_FIRST_NUMBER = 1001
_NUMBER_LOCK = 1001  # Any fixed value that no other advisory lock uses.


class TicketRepository(Repository):
    async def get(self, id_or_number: str) -> Ticket | None:
        """Load a ticket with its customer and messages, by id or by number ("CD-1002")."""
        return await self.session.scalar(
            select(Ticket)
            .where(or_(Ticket.id == id_or_number, Ticket.ticket_number == id_or_number))
            .options(joinedload(Ticket.customer), selectinload(Ticket.messages))
        )

    async def list(
        self,
        *,
        status: TicketStatus | None = None,
        severity: Severity | None = None,
        category: Category | None = None,
        customer_id: str | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Ticket], int]:
        """Newest first, with the customer loaded. `q` searches number, subject and customer."""
        query = (
            select(Ticket)
            .join(Ticket.customer)
            .options(contains_eager(Ticket.customer))
            .order_by(Ticket.created_at.desc(), Ticket.ticket_number.desc())
        )
        for column, value in (
            (Ticket.status, status),
            (Ticket.severity, severity),
            (Ticket.category, category),
            (Ticket.customer_id, customer_id),
        ):
            if value is not None:
                query = query.where(column == value)
        if q:
            searched = (Ticket.ticket_number, Ticket.subject, Customer.name, Customer.company)
            query = query.where(or_(*(c.icontains(q, autoescape=True) for c in searched)))
        return await self._page(query, limit, offset)

    async def create(
        self, *, customer: Customer, subject: str, body: str, channel: Channel
    ) -> Ticket:
        """Create a ticket with the next number. The body becomes its first message."""
        if self.session.get_bind().dialect.name == "postgresql":
            # Two tickets created together would otherwise pick the same number. SQLite allows
            # one writer at a time, so it needs no lock.
            await self.session.execute(select(func.pg_advisory_xact_lock(_NUMBER_LOCK)))
        number = cast(func.substr(Ticket.ticket_number, len(_PREFIX) + 1), Integer)
        next_number = func.coalesce(func.max(number) + 1, _FIRST_NUMBER)
        ticket = Ticket(
            ticket_number=select(
                literal(_PREFIX, String) + cast(next_number, String)
            ).scalar_subquery(),
            customer=customer,
            subject=subject,
            channel=channel,
            messages=[
                TicketMessage(author_type=AuthorType.CUSTOMER, author_name=customer.name, body=body)
            ],
        )
        self.session.add(ticket)
        await self.session.flush()
        await self.session.refresh(ticket, ["ticket_number"])
        return ticket

    async def add_message(
        self, *, ticket_id: str, author_type: AuthorType, author_name: str, body: str
    ) -> TicketMessage:
        message = TicketMessage(
            ticket_id=ticket_id, author_type=author_type, author_name=author_name, body=body
        )
        self.session.add(message)
        await self.session.flush()
        return message

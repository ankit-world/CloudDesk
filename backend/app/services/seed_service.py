"""The demo data: reads `sample_data/` and loads it into an empty database.

Ids are made from each record's key, so every database gets the same ones.
`previous_resolutions.json` has no table; the Knowledge Agent reads the file.
"""

import asyncio
import json
import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import ping_database, session_scope
from app.models.entities import (
    Base,
    Customer,
    Incident,
    Product,
    Profile,
    Subscription,
    SupportArticle,
    Ticket,
    TicketMessage,
    Workspace,
)
from app.repositories.customers import CustomerRepository
from app.repositories.tickets import TicketRepository
from app.schemas.common import (
    AuthorType,
    Category,
    Channel,
    IncidentStatus,
    Plan,
    Role,
    Severity,
    SubscriptionStatus,
    TicketStatus,
)
from rag.ingest import load_article_files

DEMO_USERS = (
    ("admin@clouddesk.demo", "Alex Admin", Role.ADMIN),
    ("sam.agent@clouddesk.demo", "Sam Agent", Role.AGENT),
    ("vic.viewer@clouddesk.demo", "Vic Viewer", Role.VIEWER),
)
# Creation time of records that have none of their own.
_DEFAULT_TIME = datetime(2026, 12, 1, 9, tzinfo=UTC)
_STARTUP_TIMEOUT_SECONDS = 5

logger = logging.getLogger(__name__)


def demo_id(kind: str, key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"clouddesk-demo/{kind}/{key}"))


def _time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def build_demo_records(folder: Path) -> list[Base]:
    """Every demo record, parents before children. Unknown enum values raise ValueError."""
    records = list(_build(folder))
    for record in records:
        record.created_at = record.created_at or _DEFAULT_TIME
        record.updated_at = record.created_at
    return records


def _build(folder: Path) -> Iterator[Base]:
    def read(name: str) -> list[dict[str, Any]]:
        return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))

    for email, full_name, role in DEMO_USERS:
        yield Profile(id=demo_id("profile", email), email=email, full_name=full_name, role=role)

    names = {}
    for row in read("customers"):
        names[row["key"]] = row["name"]
        yield Customer(
            id=demo_id("customer", row["key"]),
            name=row["name"],
            email=row["email"],
            company=row["company"],
            plan=Plan(row["plan"]),
            created_at=_time(row["created_at"]),
        )
    for row in read("subscriptions"):
        yield Subscription(
            id=demo_id("subscription", row["customer"]),
            customer_id=demo_id("customer", row["customer"]),
            status=SubscriptionStatus(row["status"]),
            seats_purchased=row["seats_purchased"],
            seats_used=row["seats_used"],
            price_per_seat_cents=row["price_per_seat_cents"],
            storage_limit_gb=row["storage_limit_gb"],
            renews_at=_time(row["renews_at"]),
        )
    for row in read("workspaces"):
        yield Workspace(
            id=demo_id("workspace", f"{row['customer']}/{row['name']}"),
            customer_id=demo_id("customer", row["customer"]),
            name=row["name"],
            storage_used_gb=row["storage_used_gb"],
            member_count=row["member_count"],
            settings=row["settings"],
        )
    for row in read("products"):
        yield Product(id=demo_id("product", row["slug"]), **row)
    for article in load_article_files(folder / "knowledge_base"):
        yield SupportArticle(
            id=demo_id("article", article.slug),
            slug=article.slug,
            title=article.title,
            category=Category(article.category),
            tags=article.tags,
            summary=article.summary,
            body_markdown=article.body,
        )
    for row in read("incidents"):
        yield Incident(
            id=demo_id("incident", row["key"]),
            service=row["service"],
            title=row["title"],
            description=row["description"],
            status=IncidentStatus(row["status"]),
            severity=Severity(row["severity"]),
            started_at=_time(row["started_at"]),
            resolved_at=_time(row["resolved_at"]),
            created_at=_time(row["started_at"]),
        )

    # Tickets have no category or severity: the workflow sets them.
    tickets = read("tickets")
    for row in tickets:
        yield Ticket(
            id=demo_id("ticket", row["ticket_number"]),
            ticket_number=row["ticket_number"],
            customer_id=demo_id("customer", row["customer"]),
            subject=row["subject"],
            channel=Channel(row["channel"]),
            status=TicketStatus.NEW,
            created_at=_time(row["created_at"]),
        )
    for row in tickets:
        yield TicketMessage(
            id=demo_id("message", row["ticket_number"]),
            ticket_id=demo_id("ticket", row["ticket_number"]),
            author_type=AuthorType.CUSTOMER,
            author_name=names[row["customer"]],
            body=row["body"],
            created_at=_time(row["created_at"]),
        )


async def _is_empty() -> bool:
    async with session_scope() as session:
        _, customers = await CustomerRepository(session).list(limit=1)
        _, tickets = await TicketRepository(session).list(limit=1)
    return customers == tickets == 0


async def load_demo_data() -> bool:
    """Load the demo data. Returns False, changing nothing, if there are customers or tickets."""
    if not await _is_empty():
        return False
    records = build_demo_records(get_settings().sample_data_dir)
    try:
        async with session_scope() as session:
            session.add_all(records)
    except IntegrityError:
        if await _is_empty():
            raise
        return False  # Another process loaded it at the same time.
    logger.info("Demo data loaded", extra={"records": len(records)})
    return True


async def bootstrap_demo_data() -> None:
    """Load the demo data at startup when DEMO_MODE is on.

    An unusable database is skipped, so the API still starts and /health/ready reports the problem.
    """
    if not get_settings().demo_mode:
        return
    try:
        async with asyncio.timeout(_STARTUP_TIMEOUT_SECONDS):
            await ping_database()
    except Exception as error:  # Drivers raise their own types.
        logger.warning(
            "Demo data skipped: the database is not ready", extra={"error": type(error).__name__}
        )
        return
    await load_demo_data()

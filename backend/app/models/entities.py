"""The 16 tables, portable between SQLite (demo) and Postgres (cloud).

- Ids are UUID text and JSON is plain JSON, so both databases use the same types.
- Enums are text with a CHECK constraint.
- JSON columns do not notice in-place changes. Assign a new value to save one.
- Relationships are never loaded implicitly. Queries choose what to load.
- Nothing cascades on delete, so history cannot disappear with its parent.
"""

import enum
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Dialect,
    Enum,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.schemas.common import (
    ActionStatus,
    ApprovalStatus,
    AuthorType,
    Category,
    Channel,
    DecidedBy,
    EscalationStatus,
    EventType,
    IncidentStatus,
    NoteType,
    Plan,
    Role,
    RunStatus,
    Severity,
    SubscriptionStatus,
    TicketStatus,
)


class UtcDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC timestamps. SQLite has no timezone support, so it is restored on read."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Timestamps must include a timezone")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _now() -> datetime:
    return datetime.now(UTC)


def _new_id() -> str:
    return str(uuid4())


def _foreign_key(target: str) -> Mapped[Any]:
    return mapped_column(ForeignKey(target), index=True)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )
    type_annotation_map = {
        datetime: UtcDateTime(),
        dict[str, Any]: JSON(),
        list[str]: JSON(),
        enum.Enum: Enum(
            enum.Enum,
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            length=32,
            values_callable=lambda members: [member.value for member in members],
        ),
    }

    # sort_order puts the id first and the timestamps last in every table.
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id, sort_order=-1)
    created_at: Mapped[datetime] = mapped_column(
        default=_now, server_default=func.now(), sort_order=1
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=_now, onupdate=_now, server_default=func.now(), sort_order=2
    )


# --- People and accounts ---


class Profile(Base):
    """A console user."""

    __tablename__ = "profiles"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role]


class Customer(Base):
    __tablename__ = "customers"

    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    company: Mapped[str] = mapped_column(String(200))
    plan: Mapped[Plan]  # The only place the current plan is stored.

    subscriptions: Mapped[list["Subscription"]] = relationship(lazy="raise")
    workspaces: Mapped[list["Workspace"]] = relationship(lazy="raise")


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "seats_purchased >= 0 AND seats_used >= 0"
            " AND price_per_seat_cents >= 0 AND storage_limit_gb >= 0",
            name="not_negative",
        ),
    )

    customer_id: Mapped[str] = _foreign_key("customers.id")
    status: Mapped[SubscriptionStatus]
    seats_purchased: Mapped[int]
    seats_used: Mapped[int]
    price_per_seat_cents: Mapped[int]  # Whole US cents per month, so money is always exact.
    storage_limit_gb: Mapped[int]
    renews_at: Mapped[datetime | None]


class Workspace(Base):
    __tablename__ = "workspaces"

    customer_id: Mapped[str] = _foreign_key("customers.id")
    name: Mapped[str] = mapped_column(String(200))
    storage_used_gb: Mapped[float]
    member_count: Mapped[int]
    settings: Mapped[dict[str, Any]] = mapped_column(default=dict)


class CustomerMemory(Base):
    """A scrubbed long-term note. Only the memory service writes these."""

    __tablename__ = "customer_memory"

    customer_id: Mapped[str] = _foreign_key("customers.id")
    note_type: Mapped[NoteType]
    content: Mapped[str] = mapped_column(Text)


# --- Reference data ---


class Product(Base):
    __tablename__ = "products"

    slug: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)


class SupportArticle(Base):
    __tablename__ = "support_articles"

    slug: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    category: Mapped[Category] = mapped_column(index=True)
    tags: Mapped[list[str]] = mapped_column(default=list)
    summary: Mapped[str] = mapped_column(Text)
    body_markdown: Mapped[str] = mapped_column(Text)


class Incident(Base):
    __tablename__ = "incidents"

    service: Mapped[str] = mapped_column(String(100), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[IncidentStatus]
    severity: Mapped[Severity]
    started_at: Mapped[datetime]
    resolved_at: Mapped[datetime | None]


# --- Tickets ---


class Ticket(Base):
    """A support request. The customer's text is the first message."""

    __tablename__ = "tickets"

    ticket_number: Mapped[str] = mapped_column(String(20), unique=True)  # "CD-1002"
    customer_id: Mapped[str] = _foreign_key("customers.id")
    subject: Mapped[str] = mapped_column(String(300))
    channel: Mapped[Channel]
    status: Mapped[TicketStatus] = mapped_column(default=TicketStatus.NEW, index=True)
    # Empty until the workflow sets them.
    category: Mapped[Category | None]
    severity: Mapped[Severity | None]
    summary: Mapped[str | None] = mapped_column(Text)

    customer: Mapped[Customer] = relationship(lazy="raise")
    messages: Mapped[list["TicketMessage"]] = relationship(
        lazy="raise", order_by="TicketMessage.created_at"
    )


class TicketMessage(Base):
    __tablename__ = "ticket_messages"

    ticket_id: Mapped[str] = _foreign_key("tickets.id")
    author_type: Mapped[AuthorType]
    author_name: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)


class Escalation(Base):
    __tablename__ = "escalations"

    ticket_id: Mapped[str] = _foreign_key("tickets.id")
    workflow_run_id: Mapped[str | None] = _foreign_key("workflow_runs.id")  # Empty when manual.
    team: Mapped[str] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(Text)
    severity: Mapped[Severity | None]
    decided_by: Mapped[DecidedBy]
    status: Mapped[EscalationStatus] = mapped_column(default=EscalationStatus.OPEN)

    ticket: Mapped[Ticket] = relationship(lazy="raise")


# --- Workflow ---

_ACTIVE_RUN = text("status IN ('running', 'waiting_on_approval')")
_PENDING = text("status = 'pending'")


class WorkflowRun(Base):
    """One workflow execution. Its id is the API's `workflow_id` and the graph's `thread_id`."""

    __tablename__ = "workflow_runs"
    __table_args__ = (
        # Two simultaneous requests must not start two runs, and so two refunds, for one ticket.
        Index(
            "uq_workflow_runs_active_ticket",
            "ticket_id",
            unique=True,
            sqlite_where=_ACTIVE_RUN,
            postgresql_where=_ACTIVE_RUN,
        ),
    )

    ticket_id: Mapped[str] = _foreign_key("tickets.id")
    status: Mapped[RunStatus] = mapped_column(default=RunStatus.RUNNING)
    state: Mapped[dict[str, Any]] = mapped_column(default=dict)
    finished_at: Mapped[datetime | None]

    ticket: Mapped[Ticket] = relationship(lazy="raise")


class WorkflowEvent(Base):
    __tablename__ = "workflow_events"
    __table_args__ = (Index(None, "workflow_run_id", "sequence"),)

    workflow_run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"))
    sequence: Mapped[int]  # Order within the run; fast events can share a timestamp.
    event_type: Mapped[EventType]
    node: Mapped[str | None] = mapped_column(String(100))
    duration_ms: Mapped[int | None]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    estimated_cost_usd: Mapped[float | None]  # An estimate, never a billed amount.
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)


class ResolutionAction(Base):
    """A planned tool call and its outcome."""

    __tablename__ = "resolution_actions"
    __table_args__ = (UniqueConstraint("workflow_run_id", "position"),)

    workflow_run_id: Mapped[str] = mapped_column(ForeignKey("workflow_runs.id"))
    position: Mapped[int]  # Order within the plan.
    tool: Mapped[str] = mapped_column(String(100))
    args: Mapped[dict[str, Any]] = mapped_column(default=dict)
    requires_approval: Mapped[bool]
    status: Mapped[ActionStatus] = mapped_column(default=ActionStatus.PLANNED)
    result: Mapped[str | None] = mapped_column(Text)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        # A decision always records who made it and when.
        CheckConstraint(
            "(status = 'pending' AND decided_by_id IS NULL AND decided_at IS NULL)"
            " OR (status <> 'pending' AND decided_by_id IS NOT NULL AND decided_at IS NOT NULL)",
            name="decision_recorded",
        ),
        Index(
            "uq_approval_requests_pending_run",
            "workflow_run_id",
            unique=True,
            sqlite_where=_PENDING,
            postgresql_where=_PENDING,
        ),
    )

    workflow_run_id: Mapped[str] = _foreign_key("workflow_runs.id")
    status: Mapped[ApprovalStatus] = mapped_column(default=ApprovalStatus.PENDING, index=True)
    reason: Mapped[str] = mapped_column(Text)
    decided_by_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id"))
    decision_note: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None]

    workflow_run: Mapped[WorkflowRun] = relationship(lazy="raise")
    decided_by: Mapped[Profile | None] = relationship(lazy="raise")


# --- Audit ---


class AuditLog(Base):
    """One state-changing request. Has no foreign keys, so it outlives what it describes."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index(None, "created_at"),)

    actor: Mapped[str | None] = mapped_column(String(320))  # Empty when not signed in.
    method: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(Text)
    status_code: Mapped[int]
    request_id: Mapped[str] = mapped_column(String(128))

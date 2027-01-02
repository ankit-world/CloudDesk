"""CLAUDE.md section 6, F1, F4 and F9: the data model and the rules the database enforces itself."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import JSON, String, create_engine, event, inspect, select, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError, InvalidRequestError, StatementError
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.schema import CreateTable

from app.models.entities import (
    ApprovalRequest,
    Base,
    Customer,
    Profile,
    ResolutionAction,
    Subscription,
    Ticket,
    TicketMessage,
    WorkflowRun,
)
from app.schemas.common import (
    ApprovalStatus,
    AuthorType,
    Category,
    Channel,
    Plan,
    Role,
    RunStatus,
    SubscriptionStatus,
    TicketStatus,
)

TABLES = {
    "profiles",
    "customers",
    "subscriptions",
    "workspaces",
    "products",
    "tickets",
    "ticket_messages",
    "support_articles",
    "incidents",
    "workflow_runs",
    "workflow_events",
    "resolution_actions",
    "approval_requests",
    "escalations",
    "customer_memory",
    "audit_logs",
}


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", lambda db, _: db.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        yield session


@pytest.fixture
def ticket(session):
    ticket = Ticket(
        ticket_number="CD-1002",
        subject="Refund",
        channel=Channel.EMAIL,
        customer=Customer(name="Ana", email="ana@example.test", company="Acme", plan=Plan.PRO),
    )
    session.add(ticket)
    session.commit()
    return ticket


@pytest.fixture
def run(session, ticket):
    run = WorkflowRun(ticket_id=ticket.id)
    session.add(run)
    session.commit()
    return run


@pytest.fixture
def approver(session):
    profile = Profile(email="sam.agent@clouddesk.demo", full_name="Sam", role=Role.AGENT)
    session.add(profile)
    session.commit()
    return profile


def test_f2_there_are_exactly_ten_categories():
    assert [category.value for category in Category] == [
        "login_issue",
        "billing",
        "api_failure",
        "workspace_permissions",
        "storage_quota",
        "integration",
        "feature_request",
        "account",
        "security",
        "other",
    ]


def test_the_sixteen_tables_exist(engine):
    assert set(Base.metadata.tables) == TABLES
    assert set(inspect(engine).get_table_names()) == TABLES


@pytest.mark.parametrize("table", Base.metadata.sorted_tables, ids=lambda table: table.name)
def test_tables_are_portable(table):
    columns = table.columns
    assert list(columns.keys())[0] == "id"
    assert {"created_at", "updated_at"} <= set(columns.keys())
    for column in (columns["id"], *(c for c in columns if c.foreign_keys)):
        assert isinstance(column.type, String) and column.type.length == 36
    for column in columns:
        assert not isinstance(column.type, postgresql.JSONB | postgresql.UUID)
        if isinstance(column.type, JSON):
            assert not column.nullable
    CreateTable(table).compile(dialect=postgresql.dialect())


def test_f1_new_ticket_has_defaults_and_is_not_classified(session, ticket):
    session.expire_all()
    assert len(ticket.id) == 36
    assert ticket.status is TicketStatus.NEW
    assert ticket.channel is Channel.EMAIL
    assert ticket.category is ticket.severity is ticket.summary is None


def test_enums_are_stored_as_their_values(session, ticket):
    ticket.category = Category.LOGIN_ISSUE
    session.commit()
    assert session.scalar(text("SELECT category FROM tickets")) == "login_issue"


def test_unknown_category_is_rejected_by_python_and_by_the_database(session, ticket):
    ticket.category = "not_a_category"
    with pytest.raises(StatementError):
        session.flush()
    session.rollback()
    with pytest.raises(IntegrityError):
        session.execute(text("UPDATE tickets SET category = 'not_a_category'"))


def test_timestamps_are_utc_and_must_have_a_timezone(session, ticket):
    local = datetime(2027, 1, 2, 12, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    run = WorkflowRun(ticket_id=ticket.id, status=RunStatus.COMPLETED, finished_at=local)
    session.add(run)
    session.commit()
    session.expire_all()
    assert run.finished_at == datetime(2027, 1, 2, 7, 0, tzinfo=UTC)
    assert run.finished_at.utcoffset() == run.created_at.utcoffset() == timedelta(0)

    run.finished_at = datetime(2027, 1, 2)
    with pytest.raises(StatementError, match="timezone"):
        session.flush()


def test_updated_at_moves_on_change(session, ticket):
    ticket.updated_at = datetime(2020, 1, 1, tzinfo=UTC)
    session.commit()
    created_at = ticket.created_at
    ticket.status = TicketStatus.IN_PROGRESS
    session.commit()
    assert ticket.updated_at.year > 2020
    assert ticket.created_at == created_at


def test_rows_inserted_with_sql_get_timestamps(session):
    session.execute(
        text("INSERT INTO products (id, slug, name, description) VALUES ('p', 's', 'n', 'd')")
    )
    age = session.scalar(select(Base.metadata.tables["products"].c.created_at))
    assert abs(datetime.now(UTC) - age) < timedelta(minutes=5)


def test_foreign_keys_are_enforced(session, ticket):
    session.add(WorkflowRun(ticket_id="missing"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_history_blocks_deleting_its_parent(session, run):
    with pytest.raises(IntegrityError):
        session.execute(text("DELETE FROM tickets"))


def test_related_rows_must_be_loaded_explicitly(session, ticket):
    session.add(
        TicketMessage(
            ticket_id=ticket.id, author_type=AuthorType.CUSTOMER, author_name="Ana", body="Hi"
        )
    )
    session.commit()
    session.expunge_all()
    with pytest.raises(InvalidRequestError):
        _ = session.scalars(select(Ticket)).one().messages
    session.expunge_all()
    loaded = session.scalars(select(Ticket).options(selectinload(Ticket.messages))).one()
    assert [message.body for message in loaded.messages] == ["Hi"]


def test_negative_seats_are_rejected(session, ticket):
    session.add(
        Subscription(
            customer_id=ticket.customer_id,
            status=SubscriptionStatus.ACTIVE,
            seats_purchased=8,
            seats_used=-1,
            price_per_seat_cents=1200,
            storage_limit_gb=100,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize("status", [RunStatus.RUNNING, RunStatus.WAITING_ON_APPROVAL])
def test_f9_a_ticket_has_one_active_run(session, run, status):
    run.status = status
    session.commit()
    session.add(WorkflowRun(ticket_id=run.ticket_id))
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize("status", [RunStatus.COMPLETED, RunStatus.FAILED])
def test_a_ticket_can_run_again_after_finishing(session, run, status):
    run.status = status
    session.add(WorkflowRun(ticket_id=run.ticket_id))
    session.commit()


@pytest.mark.parametrize("status", [ApprovalStatus.APPROVED, ApprovalStatus.REJECTED])
def test_f9_a_decision_must_record_who_and_when(session, run, approver, status):
    request = ApprovalRequest(workflow_run_id=run.id, reason="Refund")
    session.add(request)
    session.commit()
    request_id, approver_id = request.id, approver.id

    for incomplete in ({}, {"decided_by_id": approver_id}, {"decided_at": datetime.now(UTC)}):
        request = session.get_one(ApprovalRequest, request_id)
        request.status = status
        for name, value in incomplete.items():
            setattr(request, name, value)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    request = session.get_one(ApprovalRequest, request_id)
    request.status = status
    request.decided_by_id = approver_id
    request.decided_at = datetime.now(UTC)
    session.commit()


def test_f9_a_run_has_one_pending_approval(session, run):
    session.add_all(ApprovalRequest(workflow_run_id=run.id, reason="Refund") for _ in range(2))
    with pytest.raises(IntegrityError):
        session.flush()


def test_f9_a_plan_position_is_used_once(session, run):
    session.add_all(
        ResolutionAction(
            workflow_run_id=run.id, position=0, tool="create_refund_request", requires_approval=True
        )
        for _ in range(2)
    )
    with pytest.raises(IntegrityError):
        session.flush()

"""CLAUDE.md section 4.2: the queries behind F1, F4, F9, F10, F13 and N6."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.core.database import session_scope
from app.models.entities import (
    Customer,
    Incident,
    Profile,
    Subscription,
    SupportArticle,
    Ticket,
    Workspace,
)
from app.repositories.approvals import ApprovalRepository
from app.repositories.articles import ArticleRepository
from app.repositories.audit import AuditRepository
from app.repositories.customer_memory import CustomerMemoryRepository
from app.repositories.customers import CustomerRepository
from app.repositories.escalations import EscalationRepository
from app.repositories.incidents import IncidentRepository
from app.repositories.profiles import ProfileRepository
from app.repositories.tickets import TicketRepository
from app.repositories.workflows import ActiveRunError, WorkflowRepository
from app.schemas.common import (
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

pytestmark = pytest.mark.usefixtures("database")

NOW = datetime(2027, 1, 2, tzinfo=UTC)


@pytest.fixture
async def customer(database):
    async with session_scope() as session:
        customer = Customer(name="Ana", email="ana@acme.test", company="Acme", plan=Plan.PRO)
        session.add(customer)
    return customer


async def new_ticket(customer: Customer, subject: str = "Refund") -> Ticket:
    async with session_scope() as session:
        loaded = await CustomerRepository(session).get(customer.id)
        return await TicketRepository(session).create(
            customer=loaded, subject=subject, body="Please help", channel=Channel.EMAIL
        )


@pytest.fixture
async def ticket(customer):
    return await new_ticket(customer)


@pytest.fixture
async def run(ticket):
    async with session_scope() as session:
        return await WorkflowRepository(session).create_run(ticket.id)


@pytest.fixture
async def approver(database):
    async with session_scope() as session:
        profile = Profile(email="sam.agent@clouddesk.demo", full_name="Sam", role=Role.AGENT)
        session.add(profile)
    return profile


async def test_f1_a_created_ticket_is_numbered_and_keeps_its_text(customer, ticket):
    assert ticket.ticket_number == "CD-1001"
    for reference in (ticket.id, "CD-1001"):
        async with session_scope() as session:
            loaded = await TicketRepository(session).get(reference)
        assert loaded.customer.name == "Ana"
        assert [(m.author_type, m.body) for m in loaded.messages] == [
            (AuthorType.CUSTOMER, "Please help")
        ]


async def test_f1_numbers_continue_past_four_digits(customer):
    async with session_scope() as session:
        for number in ("CD-9999", "CD-10000"):
            session.add(
                Ticket(
                    ticket_number=number,
                    customer_id=customer.id,
                    subject="Old",
                    channel=Channel.WEB,
                )
            )
    assert (await new_ticket(customer)).ticket_number == "CD-10001"


async def test_f1_tickets_created_together_get_different_numbers(customer):
    tickets = await asyncio.gather(*(new_ticket(customer) for _ in range(5)))
    assert sorted(t.ticket_number for t in tickets) == [f"CD-{n}" for n in range(1001, 1006)]


async def test_an_unknown_ticket_is_none():
    async with session_scope() as session:
        assert await TicketRepository(session).get("CD-404") is None


async def test_tickets_are_filtered_and_newest_first(customer):
    await new_ticket(customer, "Refund")
    await new_ticket(customer, "100% full")
    async with session_scope() as session:
        newest = await TicketRepository(session).get("CD-1002")
        newest.status = TicketStatus.IN_PROGRESS
        newest.category = Category.STORAGE_QUOTA
        newest.severity = Severity.HIGH

    async def numbers(**filters):
        async with session_scope() as session:
            tickets, total = await TicketRepository(session).list(**filters)
        assert all(ticket.customer.name == "Ana" for ticket in tickets)
        return [ticket.ticket_number for ticket in tickets], total

    both, newer, older = ["CD-1002", "CD-1001"], ["CD-1002"], ["CD-1001"]
    assert await numbers() == (both, 2)
    assert await numbers(limit=1) == (newer, 2)
    assert await numbers(limit=1, offset=1) == (older, 2)
    assert await numbers(status=TicketStatus.NEW) == (older, 1)
    assert await numbers(category=Category.STORAGE_QUOTA, severity=Severity.HIGH) == (newer, 1)
    assert await numbers(customer_id=customer.id) == (both, 2)
    assert await numbers(customer_id="other") == ([], 0)
    assert await numbers(q="REFUND") == (older, 1)
    assert await numbers(q="acme") == (both, 2)
    assert await numbers(q="%") == (newer, 1)  # Wildcards are plain text.


async def test_messages_are_added_in_order(ticket):
    async with session_scope() as session:
        await TicketRepository(session).add_message(
            ticket_id=ticket.id, author_type=AuthorType.AGENT, author_name="Sam", body="Hello"
        )
    async with session_scope() as session:
        loaded = await TicketRepository(session).get(ticket.id)
    assert [message.body for message in loaded.messages] == ["Please help", "Hello"]


async def test_f4_customer_loads_with_workspaces_and_current_subscription(customer):
    def subscription(status, seats, created_at):
        return Subscription(
            customer_id=customer.id,
            status=status,
            seats_purchased=seats,
            seats_used=5,
            price_per_seat_cents=1200,
            storage_limit_gb=100,
            created_at=created_at,
        )

    async with session_scope() as session:
        assert await CustomerRepository(session).current_subscription(customer.id) is None
        session.add_all(
            [
                Workspace(customer_id=customer.id, name="Main", storage_used_gb=1, member_count=5),
                subscription(SubscriptionStatus.ACTIVE, 7, NOW - timedelta(days=2)),
                subscription(SubscriptionStatus.ACTIVE, 8, NOW - timedelta(days=1)),
                subscription(SubscriptionStatus.CANCELED, 9, NOW),
            ]
        )
    async with session_scope() as session:
        customers = CustomerRepository(session)
        loaded = await customers.get(customer.id)
        current = await customers.current_subscription(customer.id)
    assert [workspace.name for workspace in loaded.workspaces] == ["Main"]
    assert current.seats_purchased == 8


async def test_customers_are_filtered_by_plan_and_text(customer):
    async with session_scope() as session:
        session.add(Customer(name="Bo", email="bo@b.test", company="Birch", plan=Plan.FREE))
    async with session_scope() as session:
        customers = CustomerRepository(session)
        for filters, expected in (
            ({}, ["Ana", "Bo"]),
            ({"plan": Plan.FREE}, ["Bo"]),
            ({"q": "ACME"}, ["Ana"]),
        ):
            found, total = await customers.list(**filters)
            assert [c.name for c in found] == expected
            assert total == len(expected)


async def test_f9_a_second_active_run_is_refused(ticket, run):
    with pytest.raises(ActiveRunError):
        async with session_scope() as session:
            await WorkflowRepository(session).create_run(ticket.id)

    async with session_scope() as session:
        (await WorkflowRepository(session).get_run(run.id)).status = RunStatus.COMPLETED
    async with session_scope() as session:
        second = await WorkflowRepository(session).create_run(ticket.id)
    async with session_scope() as session:
        assert (await WorkflowRepository(session).latest_run(ticket.id)).id == second.id


async def test_f9_simultaneous_starts_create_one_run(ticket):
    async def start():
        async with session_scope() as session:
            await WorkflowRepository(session).create_run(ticket.id)

    results = await asyncio.gather(*(start() for _ in range(4)), return_exceptions=True)
    assert sorted(type(result).__name__ for result in results) == [
        *["ActiveRunError"] * 3,
        "NoneType",
    ]


async def test_f13_events_are_listed_in_order_for_each_run(ticket, run):
    async with session_scope() as session:
        workflows = WorkflowRepository(session)
        for event_type in (EventType.NODE_STARTED, EventType.NODE_COMPLETED):
            await workflows.add_event(run_id=run.id, event_type=event_type, node="risk_check")
        run = await workflows.get_run(run.id)
        run.status = RunStatus.COMPLETED
    async with session_scope() as session:
        workflows = WorkflowRepository(session)
        second = await workflows.create_run(ticket.id)
        await workflows.add_event(run_id=second.id, event_type=EventType.ERROR, payload={"a": 1})
    async with session_scope() as session:
        workflows = WorkflowRepository(session)
        events, total = await workflows.list_events(ticket.id)
        only_second, _ = await workflows.list_events(ticket.id, run_id=second.id)
    assert total == 3
    assert [(e.sequence, e.event_type) for e in events] == [
        (1, EventType.NODE_STARTED),
        (2, EventType.NODE_COMPLETED),
        (1, EventType.ERROR),
    ]
    assert [e.payload for e in only_second] == [{"a": 1}]


async def test_f9_actions_are_listed_in_plan_order(run):
    async with session_scope() as session:
        workflows = WorkflowRepository(session)
        for position, tool in ((1, "update_ticket"), (0, "create_refund_request")):
            await workflows.add_action(
                run_id=run.id, position=position, tool=tool, args={}, requires_approval=True
            )
        actions = await workflows.list_actions(run.id)
    assert [action.tool for action in actions] == ["create_refund_request", "update_ticket"]


async def test_f9_an_approval_is_decided_once(run, approver):
    async with session_scope() as session:
        request = await ApprovalRepository(session).create(run_id=run.id, reason="Refund")

    async def decide(approved):
        async with session_scope() as session:
            return await ApprovalRepository(session).decide(
                request.id, approved=approved, decided_by_id=approver.id, note="Checked"
            )

    results = await asyncio.gather(decide(True), decide(False), decide(True))
    assert sorted(results) == [False, False, True]

    async with session_scope() as session:
        approvals = ApprovalRepository(session)
        loaded = await approvals.get(request.id)
        pending, _ = await approvals.list(status=ApprovalStatus.PENDING)
        everything, total = await approvals.list()
    assert loaded.status is not ApprovalStatus.PENDING
    assert loaded.decided_by.full_name == "Sam"
    assert loaded.decided_at.tzinfo is not None
    assert loaded.workflow_run.ticket.ticket_number == "CD-1001"
    assert pending == []
    assert (len(everything), total) == (1, 1)


async def test_f9_a_decision_is_visible_in_the_same_transaction(run, approver):
    async with session_scope() as session:
        approvals = ApprovalRepository(session)
        request = await approvals.create(run_id=run.id, reason="Refund")
        assert await approvals.decide(request.id, approved=True, decided_by_id=approver.id)
        assert (await approvals.get(request.id)).status is ApprovalStatus.APPROVED
        assert not await approvals.decide("missing", approved=True, decided_by_id=approver.id)


async def test_f10_escalations_are_filtered(ticket):
    async with session_scope() as session:
        escalations = EscalationRepository(session)
        for team in ("security", "billing"):
            await escalations.create(
                ticket_id=ticket.id, team=team, reason="Policy", decided_by=DecidedBy.RULE
            )
    async with session_scope() as session:
        escalations = EscalationRepository(session)
        found, total = await escalations.list(team="security", status=EscalationStatus.OPEN)
        closed, _ = await escalations.list(status=EscalationStatus.CLOSED)
    assert (found[0].ticket.ticket_number, total) == ("CD-1001", 1)
    assert closed == []


async def test_f11_memory_skips_exact_duplicates_and_returns_the_newest(customer):
    async def add(note_type, content):
        async with session_scope() as session:
            return await CustomerMemoryRepository(session).add(
                customer_id=customer.id, note_type=note_type, content=content
            )

    assert await add(NoteType.NOTE, "Prefers email")
    assert not await add(NoteType.NOTE, "Prefers email")
    assert await add(NoteType.PREFERENCE, "Prefers email")
    async with session_scope() as session:
        notes = await CustomerMemoryRepository(session).recent(customer.id, limit=1)
    assert [note.note_type for note in notes] == [NoteType.PREFERENCE]


async def test_n6_audit_entries_are_newest_first_and_filtered():
    async with session_scope() as session:
        audit = AuditRepository(session)
        for actor, path in (("sam", "/api/v1/tickets"), (None, "/api/v1/approvals")):
            await audit.add(
                actor=actor, method="POST", path=path, status_code=201, request_id="r-1"
            )
    async with session_scope() as session:
        audit = AuditRepository(session)
        everything, total = await audit.list()
        by_actor, _ = await audit.list(actor="sam")
        by_path, _ = await audit.list(path="/api/v1/app")
    assert total == 2
    assert [entry.actor for entry in everything] == [None, "sam"]
    assert [entry.actor for entry in by_actor] == ["sam"]
    assert [entry.actor for entry in by_path] == [None]


async def test_only_unresolved_incidents_are_active():
    async with session_scope() as session:
        for service, status in (
            ("sso", IncidentStatus.IDENTIFIED),
            ("sso", IncidentStatus.RESOLVED),
            ("api", IncidentStatus.MONITORING),
        ):
            session.add(
                Incident(
                    service=service,
                    title="Outage",
                    description="",
                    status=status,
                    severity=Severity.HIGH,
                    started_at=NOW,
                )
            )
    async with session_scope() as session:
        incidents = IncidentRepository(session)
        assert len(await incidents.list_active()) == 2
        assert [i.status for i in await incidents.list_active("sso")] == [IncidentStatus.IDENTIFIED]


async def test_articles_and_profiles_are_found(approver):
    async with session_scope() as session:
        for title, category in (("B", Category.BILLING), ("A", Category.SECURITY)):
            session.add(
                SupportArticle(
                    slug=title, title=title, category=category, summary="", body_markdown=""
                )
            )
    async with session_scope() as session:
        articles = ArticleRepository(session)
        everything, _ = await articles.list()
        billing, total = await articles.list(category=Category.BILLING)
        assert [article.title for article in everything] == ["A", "B"]
        assert ([article.title for article in billing], total) == (["B"], 1)
        assert (await articles.get(billing[0].id)).slug == "B"
        profiles = ProfileRepository(session)
        assert (await profiles.get_by_email("sam.agent@clouddesk.demo")).id == approver.id
        assert await profiles.get("missing") is None

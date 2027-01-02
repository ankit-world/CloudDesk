"""CLAUDE.md section 5: the demo data loads once and supports every demo ticket."""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import session_scope
from app.main import create_app
from app.models.entities import Base, SupportArticle
from app.repositories.customers import CustomerRepository
from app.repositories.incidents import IncidentRepository
from app.repositories.profiles import ProfileRepository
from app.repositories.tickets import TicketRepository
from app.schemas.common import Category, Plan, Role, TicketStatus
from app.services.seed_service import bootstrap_demo_data, load_demo_data
from rag.ingest import load_article_files
from scripts.generate_seed_sql import SEED_SQL, render_seed_sql

SAMPLE_DATA = Path(__file__).parents[2] / "sample_data"
COUNTS = {
    "profiles": 3,
    "customers": 8,
    "subscriptions": 8,
    "workspaces": 9,
    "products": 5,
    "support_articles": 15,
    "incidents": 3,
    "tickets": 13,
    "ticket_messages": 13,
}


async def table_counts() -> dict[str, int]:
    async with session_scope() as session:
        counts = {
            name: await session.scalar(select(func.count()).select_from(table))
            for name, table in Base.metadata.tables.items()
        }
    return {name: count for name, count in counts.items() if count}


async def customer_of(ticket_number: str):
    """The ticket, its customer with workspaces, and the customer's subscription."""
    async with session_scope() as session:
        ticket = await TicketRepository(session).get(ticket_number)
        customers = CustomerRepository(session)
        return (
            ticket,
            await customers.get(ticket.customer_id),
            await customers.current_subscription(ticket.customer_id),
        )


@pytest.fixture
async def demo(database):
    await bootstrap_demo_data()


async def test_an_empty_database_gets_the_demo_data(demo):
    assert await table_counts() == COUNTS


async def test_loading_again_changes_nothing(demo):
    assert await load_demo_data() is False
    assert await table_counts() == COUNTS


async def test_two_processes_starting_together_load_it_once(database):
    assert sorted(await asyncio.gather(load_demo_data(), load_demo_data())) == [False, True]
    assert await table_counts() == COUNTS


async def test_nothing_is_loaded_when_demo_mode_is_off(database, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    get_settings.cache_clear()
    await bootstrap_demo_data()
    assert await table_counts() == {}


async def test_the_api_starts_when_the_database_is_unusable(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql://user:secret@db/app")
    get_settings.cache_clear()
    await bootstrap_demo_data()


def test_app_startup_loads_the_data_and_a_restart_keeps_it(empty_database):
    for _ in range(2):
        with TestClient(create_app()) as client:
            tickets = client.portal.call(table_counts)["tickets"]
        assert tickets == 13


async def test_the_three_demo_users_exist(demo):
    async with session_scope() as session:
        profiles = ProfileRepository(session)
        roles = [
            (await profiles.get_by_email(f"{name}@clouddesk.demo")).role
            for name in ("admin", "sam.agent", "vic.viewer")
        ]
    assert roles == [Role.ADMIN, Role.AGENT, Role.VIEWER]


async def test_tickets_wait_for_the_workflow_to_classify_them(demo):
    async with session_scope() as session:
        tickets, _ = await TicketRepository(session).list()
    assert sorted(t.ticket_number for t in tickets) == [f"CD-{n}" for n in range(1001, 1014)]
    assert {(t.status, t.category, t.severity) for t in tickets} == {(TicketStatus.NEW, None, None)}
    assert {t.customer.plan for t in tickets} == set(Plan)


async def test_cd_1001_is_enterprise_with_an_active_sign_in_incident(demo):
    _, customer, _ = await customer_of("CD-1001")
    async with session_scope() as session:
        incidents = await IncidentRepository(session).list_active("authentication")
    assert customer.plan is Plan.ENTERPRISE
    assert len(incidents) == 1


async def test_cd_1002_pays_for_eight_seats_and_uses_five(demo):
    _, _, subscription = await customer_of("CD-1002")
    assert (subscription.seats_purchased, subscription.seats_used) == (8, 5)


async def test_cd_1004_has_no_storage_left(demo):
    _, customer, subscription = await customer_of("CD-1004")
    assert sum(w.storage_used_gb for w in customer.workspaces) > subscription.storage_limit_gb - 1


async def test_cd_1007_workspace_blocks_external_sharing(demo):
    _, customer, _ = await customer_of("CD-1007")
    assert [w.settings["external_sharing"] for w in customer.workspaces] == [False]


async def test_cd_1009_names_a_workspace_that_exists(demo):
    ticket, customer, _ = await customer_of("CD-1009")
    assert any(w.name in ticket.messages[0].body for w in customer.workspaces)


async def test_subscriptions_match_the_limits_in_the_articles(demo):
    prices = {Plan.FREE: 0, Plan.PRO: 1200, Plan.BUSINESS: 2000, Plan.ENTERPRISE: 3000}
    storage = {Plan.FREE: 5, Plan.PRO: 100, Plan.BUSINESS: 1000, Plan.ENTERPRISE: 5000}
    articles = {a.slug: a.body for a in load_article_files(SAMPLE_DATA / "knowledge_base")}
    async with session_scope() as session:
        customers = CustomerRepository(session)
        for customer in (await customers.list())[0]:
            subscription = await customers.current_subscription(customer.id)
            name = customer.plan.value.title()
            assert subscription.price_per_seat_cents == prices[customer.plan]
            assert subscription.storage_limit_gb == storage[customer.plan]
            assert f"| {name} | ${prices[customer.plan] // 100}" in articles["seats-and-invoices"]
            assert f"| {name} | {storage[customer.plan]:,} GB |" in articles["storage-quota"]


async def test_every_category_has_an_article(demo):
    async with session_scope() as session:
        assert set(await session.scalars(select(SupportArticle.category))) == set(Category)


def test_previous_resolutions_are_complete():
    cases = json.loads((SAMPLE_DATA / "previous_resolutions.json").read_text(encoding="utf-8"))
    assert len({case["key"] for case in cases}) == len(cases) > 0
    for case in cases:
        assert set(case) == {"key", "category", "title", "resolution"}
        Category(case["category"])


def test_seed_sql_is_up_to_date():
    assert SEED_SQL.read_text(encoding="utf-8") == render_seed_sql(), "Run `make seed-sql`"


@pytest.mark.parametrize("text", ["# No front matter", "---\ntitle: Only a title\n---\nBody"])
def test_an_incomplete_article_is_reported_by_name(tmp_path, text):
    (tmp_path / "broken.md").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="broken.md"):
        load_article_files(tmp_path)

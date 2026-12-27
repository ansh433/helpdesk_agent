from contextlib import asynccontextmanager

import pytest

from helpdesk.chat import assistant as assistant_module
from helpdesk.tickets.tool import CreatedTicket


@pytest.fixture
def saved_trails(monkeypatch):
    """The answer trails that would have gone to the database."""
    trails = []

    async def save_trail(trail):
        trails.append(trail)

    monkeypatch.setattr(assistant_module, "save_trail", save_trail)
    return trails


@pytest.fixture
def outside_services(monkeypatch, saved_trails):
    """Replace the MCP server and the database, for tests with a stand-in assistant."""

    @asynccontextmanager
    async def no_records_tools(*_):
        yield []

    def create_ticket_without_database(raised_by, remember_ticket):
        async def tickets_create(title: str, description: str, department: str) -> str:
            remember_ticket(
                CreatedTicket(
                    ticket_id="T1001", title=title, department=department, status="open"
                )
            )
            return f"T1001 for {raised_by}"

        return tickets_create

    monkeypatch.setattr(assistant_module, "connect_records_tools", no_records_tools)
    monkeypatch.setattr(assistant_module, "create_tickets_create", create_ticket_without_database)

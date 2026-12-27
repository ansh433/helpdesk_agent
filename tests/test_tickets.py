"""Check what is really stored for a ticket, in a transaction that is rolled back."""

import asyncio
import os
from contextlib import asynccontextmanager

import psycopg
import pytest

from helpdesk.tickets import tool

pytestmark = pytest.mark.skipif(
    "OWNER_DATABASE_URL" not in os.environ,
    reason="needs the database: docker compose run --build --rm tests",
)


def test_a_ticket_is_stored_as_the_person_described_it(monkeypatch):
    async def create_and_read_ticket():
        connection = await psycopg.AsyncConnection.connect(os.environ["OWNER_DATABASE_URL"])

        @asynccontextmanager
        async def same_connection():
            yield connection

        async def connect():
            return same_connection()

        monkeypatch.setattr(tool.psycopg.AsyncConnection, "connect", connect)
        try:
            await tool.create_tickets_create("E102", created_tickets.append)(
                title="Broken screen", description="It cracked today.", department="it"
            )
            stored = await connection.execute(
                "SELECT title, description, department, raised_by FROM tickets WHERE ticket_id = %s",
                [created_tickets[0].ticket_id],
            )
            return await stored.fetchone()
        finally:
            await connection.rollback()
            await connection.close()

    created_tickets = []
    stored_ticket = asyncio.run(create_and_read_ticket())

    assert stored_ticket == ("Broken screen", "It cracked today.", "it", "E102")
    assert created_tickets[0].title == "Broken screen"

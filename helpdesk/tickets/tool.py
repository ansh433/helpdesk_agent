from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

import psycopg
from psycopg.rows import class_row
from pydantic import BaseModel, Field

DESCRIPTION = """\
Raise a ticket so a person in HR or IT follows up. Use it only when the user asks for a ticket or \
clearly asks for something to be reported or logged. Otherwise, offer a ticket instead of creating \
one. Write the title and description from what the user said; do not add facts. Choose the \
department that should handle it. Tell the user the ticket number exactly as returned."""


class CreatedTicket(BaseModel):
    ticket_id: str
    title: str
    department: Literal["hr", "it"]
    status: str


def create_tickets_create(
    raised_by: str, remember_ticket: Callable[[CreatedTicket], None]
) -> Callable[..., Awaitable[str]]:
    """`raised_by` comes from the login token and isn't a tool input, so the model can't choose it."""

    async def tickets_create(
        title: Annotated[str, Field(min_length=1, max_length=120, description="Short summary.")],
        description: Annotated[
            str, Field(min_length=1, description="The problem in the user's own terms.")
        ],
        department: Annotated[Literal["hr", "it"], Field(description="Who should handle it.")],
    ) -> str:
        # Async, so running out of time also cancels the insert instead of leaving it to finish.
        async with (
            await psycopg.AsyncConnection.connect() as connection,
            connection.cursor(row_factory=class_row(CreatedTicket)) as cursor,
        ):
            await cursor.execute(
                """
                INSERT INTO tickets (title, description, department, raised_by)
                VALUES (%s, %s, %s, %s)
                RETURNING ticket_id, title, department, status
                """,
                [title, description, department, raised_by],
            )
            ticket = await cursor.fetchone()
        remember_ticket(ticket)
        # The model wrote the title itself, so it isn't told again.
        return ticket.model_dump_json(exclude={"title"})

    return tickets_create

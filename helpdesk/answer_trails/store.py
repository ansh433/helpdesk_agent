from uuid import UUID

import psycopg

from helpdesk.answer_trails.trail import AnswerTrail


async def save_trail(trail: AnswerTrail) -> None:
    async with await psycopg.AsyncConnection.connect() as connection:
        await connection.execute(
            "INSERT INTO answer_trails (trail_id, asked_by, answered_at, trail) VALUES (%s, %s, %s, %s)",
            [trail.trail_id, trail.asked_by, trail.answered_at, trail.model_dump_json()],
        )


def read_trail(trail_id: UUID) -> AnswerTrail | None:
    with psycopg.connect() as connection:
        row = connection.execute(
            "SELECT trail FROM answer_trails WHERE trail_id = %s", [trail_id]
        ).fetchone()
    return AnswerTrail.model_validate(row[0]) if row else None

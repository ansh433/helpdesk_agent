from uuid import UUID

import psycopg
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row
from pydantic import TypeAdapter

from helpdesk.answer_test.questions import AnswerTest
from helpdesk.wrong_answer_reports.report import WrongAnswerReport
from helpdesk.wrong_answer_reports.reviewer import ReviewTeam

MAX_REPORTS_LISTED = 100

ANSWER_TEST = TypeAdapter(AnswerTest)

SELECT_REPORTS = """
    SELECT trail, reason, reported_at, status, saved_test,
           full_name AS reporter_name, role AS reporter_role
    FROM wrong_answer_reports
    JOIN answer_trails USING (trail_id)
    JOIN employees ON employee_id = asked_by
"""


def save_report_if_new(trail_id: UUID, team: ReviewTeam, reason: str) -> bool:
    """Return False if this answer was reported before."""
    try:
        with psycopg.connect() as connection:
            connection.execute(
                "INSERT INTO wrong_answer_reports (trail_id, team, reason) VALUES (%s, %s, %s)",
                [trail_id, team, reason],
            )
    except UniqueViolation:
        return False
    return True


def read_reports_for(team: ReviewTeam) -> list[WrongAnswerReport]:
    """Open reports first, then the newest."""
    with psycopg.connect(row_factory=dict_row) as connection:
        rows = connection.execute(
            f"""{SELECT_REPORTS} WHERE team = %s
            ORDER BY status = 'open' DESC, reported_at DESC LIMIT %s""",
            [team, MAX_REPORTS_LISTED],
        ).fetchall()
    return [WrongAnswerReport.model_validate(row) for row in rows]


def read_report(trail_id: UUID, team: ReviewTeam) -> WrongAnswerReport | None:
    """None too when another team reviews it."""
    with psycopg.connect(row_factory=dict_row) as connection:
        row = connection.execute(
            f"{SELECT_REPORTS} WHERE trail_id = %s AND team = %s", [trail_id, team]
        ).fetchone()
    return WrongAnswerReport.model_validate(row) if row else None


def read_confirmed_reports() -> list[WrongAnswerReport]:
    with psycopg.connect(row_factory=dict_row) as connection:
        rows = connection.execute(
            f"{SELECT_REPORTS} WHERE status = 'confirmed' ORDER BY reported_at"
        ).fetchall()
    return [WrongAnswerReport.model_validate(row) for row in rows]


def confirm_if_open(trail_id: UUID, reviewed_by: str, saved_test: AnswerTest) -> bool:
    saved_test_json = ANSWER_TEST.dump_json(saved_test).decode()
    return close_if_open(trail_id, "confirmed", reviewed_by, saved_test_json)


def dismiss_if_open(trail_id: UUID, reviewed_by: str) -> bool:
    return close_if_open(trail_id, "dismissed", reviewed_by, None)


def close_if_open(
    trail_id: UUID, status: str, reviewed_by: str, saved_test_json: str | None
) -> bool:
    """Return False if someone else reviewed it first."""
    with psycopg.connect() as connection:
        closed = connection.execute(
            """
            UPDATE wrong_answer_reports
            SET status = %s, reviewed_by = %s, reviewed_at = now(), saved_test = %s
            WHERE trail_id = %s AND status = 'open'
            """,
            [status, reviewed_by, saved_test_json, trail_id],
        )
        return closed.rowcount == 1


def read_employee_names_and_ids() -> set[str]:
    """Every employee ID, and each part of every name."""
    with psycopg.connect() as connection:
        rows = connection.execute("SELECT employee_id, full_name FROM employees").fetchall()
    return {word for employee_id, name in rows for word in (employee_id, *name.split())}

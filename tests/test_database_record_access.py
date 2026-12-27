"""The second lock on employee records: the database hides rows even if the app's own check fails."""

import os

import psycopg
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from helpdesk.access_tokens import Identity
from helpdesk.mcp_server import employees, equipment, leave
from helpdesk.mcp_server.database import connect_as

pytestmark = pytest.mark.skipif(
    "PGHOST" not in os.environ,
    reason="needs the database: docker compose run --build --rm tests",
)

PRIYA_EMPLOYEE = Identity("E102", "employee")
RAHUL_HR = Identity("E201", "hr")
SARA_IT = Identity("E301", "it")

EVERYONE = {"E101", "E102", "E103", "E104", "E201", "E301"}
SOMEONE_ELSE = "E101"

# No WHERE, like a query that forgot to check whose records it reads.
WHOSE_ROWS = {
    "employees": "SELECT employee_id FROM employees",
    "leave": "SELECT employee_id FROM leave_balances",
    "equipment": "SELECT assigned_to FROM assets",
}


def whose_rows_are_visible(connection: psycopg.Connection, records: str) -> set[str | None]:
    return {owner for (owner,) in connection.execute(WHOSE_ROWS[records])}


@pytest.mark.parametrize(
    ("caller", "records", "visible"),
    [
        (PRIYA_EMPLOYEE, "employees", {"E102"}),
        (PRIYA_EMPLOYEE, "leave", {"E102"}),
        (PRIYA_EMPLOYEE, "equipment", {"E102"}),
        (RAHUL_HR, "employees", EVERYONE),
        (RAHUL_HR, "leave", EVERYONE),
        (RAHUL_HR, "equipment", {"E201"}),
        (SARA_IT, "employees", EVERYONE),
        (SARA_IT, "leave", {"E301"}),
        # Everyone who has equipment. What is in stock, assigned to nobody, stays hidden.
        (SARA_IT, "equipment", EVERYONE),
    ],
)
def test_the_database_shows_only_what_the_access_matrix_allows(caller, records, visible):
    with connect_as(caller) as connection:
        assert whose_rows_are_visible(connection, records) == visible


@pytest.mark.parametrize("records", WHOSE_ROWS)
def test_without_a_caller_the_database_shows_nothing(records):
    with psycopg.connect() as connection:
        assert whose_rows_are_visible(connection, records) == set()


def test_a_reused_connection_forgets_the_previous_caller():
    with connect_as(RAHUL_HR) as connection:
        assert whose_rows_are_visible(connection, "leave") == EVERYONE
        connection.commit()

        assert whose_rows_are_visible(connection, "leave") == set()


def test_the_mcp_database_user_cannot_skip_the_rules():
    with psycopg.connect() as connection:
        is_superuser, skips_rules, owns_tables = connection.execute(
            """
            SELECT rolsuper, rolbypassrls,
                   EXISTS (SELECT 1 FROM pg_tables
                           WHERE schemaname = 'public' AND pg_has_role(rolname, tableowner, 'MEMBER'))
            FROM pg_roles WHERE rolname = current_user
            """
        ).fetchone()

    assert (is_superuser, skips_rules, owns_tables) == (False, False, False)


@pytest.fixture
def broken_access_check(monkeypatch):
    """The bug this second lock exists for: the app's check lets everyone see everything."""
    monkeypatch.setattr(employees, "can_see_other_peoples", lambda *_: True)


@pytest.mark.parametrize(
    ("tool_module", "tool"),
    [(leave, leave.leave_get_balance), (equipment, equipment.assets_get_assigned)],
)
def test_an_employee_cannot_reach_a_colleague_through_a_broken_check(
    broken_access_check, monkeypatch, tool_module, tool
):
    monkeypatch.setattr(tool_module, "get_caller", lambda: PRIYA_EMPLOYEE)

    with pytest.raises(ToolError, match="No employee matches"):
        tool(SOMEONE_ELSE)


def test_hr_and_it_cannot_reach_each_others_records_through_a_broken_check(
    broken_access_check, monkeypatch
):
    monkeypatch.setattr(equipment, "get_caller", lambda: RAHUL_HR)
    monkeypatch.setattr(leave, "get_caller", lambda: SARA_IT)

    # HR and IT may know who works here, so the person is found, but without any records.
    assert equipment.assets_get_assigned(SOMEONE_ELSE).assets == []
    assert leave.leave_get_balance(SOMEONE_ELSE).balances == []

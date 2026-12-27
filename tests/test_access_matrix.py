"""Who can see whose records (the access matrix), checked against the running services."""

import os
from datetime import timedelta

import httpx2
import psycopg
import pytest

from helpdesk.access_tokens import Identity, issue_access_token
from tests.running_services import call_tool, log_in, needs_running_services

pytestmark = needs_running_services

PRIYA_EMPLOYEE = "priya@example.com"
RAHUL_HR = "rahul@example.com"
SARA_IT = "sara@example.com"
EMPLOYEE_ID = {PRIYA_EMPLOYEE: "E102", RAHUL_HR: "E201", SARA_IT: "E301"}

SOMEONE_ELSE = "E101"


@pytest.mark.parametrize("tool", ["leave_get_balance", "assets_get_assigned"])
@pytest.mark.parametrize("caller", [PRIYA_EMPLOYEE, RAHUL_HR, SARA_IT])
def test_everyone_sees_their_own_records(caller, tool):
    token = log_in(caller)

    without_naming_anyone = call_tool(token, tool, {})
    by_own_id = call_tool(token, tool, {"employee": EMPLOYEE_ID[caller]})

    assert without_naming_anyone.structured_content["employee_id"] == EMPLOYEE_ID[caller]
    assert by_own_id.structured_content == without_naming_anyone.structured_content


@pytest.mark.parametrize(
    ("caller", "tool"), [(RAHUL_HR, "leave_get_balance"), (SARA_IT, "assets_get_assigned")]
)
def test_the_responsible_role_sees_other_peoples_records(caller, tool):
    result = call_tool(log_in(caller), tool, {"employee": SOMEONE_ELSE})

    assert not result.is_error
    assert result.structured_content["employee_id"] == SOMEONE_ELSE


@pytest.mark.parametrize(
    ("caller", "tool"),
    [
        (PRIYA_EMPLOYEE, "leave_get_balance"),
        (PRIYA_EMPLOYEE, "assets_get_assigned"),
        (RAHUL_HR, "assets_get_assigned"),
        (SARA_IT, "leave_get_balance"),
    ],
)
def test_everyone_else_is_refused_without_learning_who_exists(caller, tool):
    token = log_in(caller)

    existing_id = call_tool(token, tool, {"employee": SOMEONE_ELSE})
    unknown_id = call_tool(token, tool, {"employee": "E999"})
    existing_name = call_tool(token, tool, {"employee": "Vikram Singh"})

    assert existing_id.is_error
    assert existing_id.structured_content is None
    assert "Not allowed" in existing_id.content[0].text
    assert existing_id.content == unknown_id.content == existing_name.content


def test_a_role_sent_with_the_tool_call_changes_nothing():
    result = call_tool(
        log_in(PRIYA_EMPLOYEE), "leave_get_balance", {"employee": SOMEONE_ELSE, "role": "hr"}
    )

    assert result.is_error
    assert result.structured_content is None


def test_leave_balance_matches_the_table():
    result = call_tool(log_in(PRIYA_EMPLOYEE), "leave_get_balance", {})

    assert result.structured_content == {
        "employee_id": "E102",
        "name": "Priya Nair",
        "balances": [
            {"leave_type": "annual", "entitled_days": 18, "used_days": 6.5, "days_left": 11.5},
            {"leave_type": "casual", "entitled_days": 6, "used_days": 1, "days_left": 5},
            {"leave_type": "sick", "entitled_days": 10, "used_days": 2, "days_left": 8},
        ],
    }


def test_assigned_equipment_matches_the_table():
    result = call_tool(log_in(SARA_IT), "assets_get_assigned", {"employee": "priya  nair"})

    assert result.structured_content == {
        "employee_id": "E102",
        "name": "Priya Nair",
        "assets": [
            {
                "asset_id": "A001",
                "asset_type": "laptop",
                "model": "ThinkPad T14",
                "serial_number": "SN-TEST-001",
            },
            {
                "asset_id": "A002",
                "asset_type": "monitor",
                "model": "Dell 24-inch",
                "serial_number": "SN-TEST-002",
            },
        ],
    }


def test_a_name_shared_by_several_people_asks_which_one():
    result = call_tool(log_in(RAHUL_HR), "leave_get_balance", {"employee": "Priya"})

    assert result.is_error
    assert "Priya Nair (E102), Priya Sharma (E104)" in result.content[0].text


def test_an_unknown_name_asks_for_the_employee_id():
    result = call_tool(log_in(RAHUL_HR), "leave_get_balance", {"employee": "Nobody"})

    assert result.is_error
    assert "No employee matches" in result.content[0].text


@pytest.mark.parametrize("token", ["missing", "forged", "expired"])
def test_the_mcp_server_rejects_a_bad_token(token):
    hr = Identity("E201", "hr")
    headers = {
        "missing": {},
        "forged": bearer(issue_access_token(hr, "a-key-the-forger-made-up-themselves", timedelta(1))),
        "expired": bearer(
            issue_access_token(hr, os.environ["TOKEN_SIGNING_KEY"], timedelta(seconds=-1))
        ),
    }[token]

    response = httpx2.post(os.environ["MCP_SERVER_URL"], headers=headers, json={})

    assert response.status_code == 401


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    "query",
    [
        "SELECT password_hash FROM logins",
        "SELECT government_id FROM employees",
        "SELECT phone FROM employees",
        "SELECT title FROM tickets",
        "SELECT trail FROM answer_trails",
        "UPDATE leave_balances SET used_days = 0",
    ],
)
def test_the_mcp_database_user_cannot_go_beyond_its_tools(query):
    # The tests connect with the same database user as the MCP server.
    with psycopg.connect() as connection, pytest.raises(psycopg.errors.InsufficientPrivilege):
        connection.execute(query)

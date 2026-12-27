from typing import Annotated

import psycopg
from mcp.server.mcpserver.exceptions import ToolError
from psycopg.rows import class_row
from pydantic import BaseModel, Field

from helpdesk.mcp_server.caller import get_caller
from helpdesk.mcp_server.database import connect_as
from helpdesk.mcp_server.employees import (
    Employee,
    explain_failed_lookup,
    find_employee_for_caller,
)

DESCRIPTION = """\
Get an employee's current leave balance: days entitled, used and left, for each type of leave. \
Use it for questions about how much leave a person has. Leave `employee` empty for the person \
asking. To look up someone else, pass their ID or name as the user gave it; the tool decides \
whether that is allowed. Do not use it for leave rules, such as notice periods; use \
policies_search for those. If a question needs both, call both. Report the numbers exactly as \
returned."""


class LeaveBalance(BaseModel):
    leave_type: str
    entitled_days: float
    used_days: float
    days_left: float


class EmployeeLeave(BaseModel):
    employee_id: str
    name: str
    balances: list[LeaveBalance]


def leave_get_balance(
    employee: Annotated[
        str, Field(description="Employee ID or name. Empty for the person asking.")
    ] = "",
) -> EmployeeLeave:
    caller = get_caller()
    with connect_as(caller) as connection:
        found = find_employee_for_caller(connection, caller, employee, "leave")
        if not isinstance(found, Employee):
            raise ToolError(explain_failed_lookup(found))
        balances = read_leave_balances(connection, found.employee_id)

    return EmployeeLeave(employee_id=found.employee_id, name=found.full_name, balances=balances)


def read_leave_balances(connection: psycopg.Connection, employee_id: str) -> list[LeaveBalance]:
    with connection.cursor(row_factory=class_row(LeaveBalance)) as cursor:
        return cursor.execute(
            """
            SELECT leave_type, entitled_days, used_days, entitled_days - used_days AS days_left
            FROM leave_balances WHERE employee_id = %s ORDER BY leave_type
            """,
            [employee_id],
        ).fetchall()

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
Get the company equipment assigned to a person, such as laptops and monitors. Use it for \
questions about what equipment someone has. Leave `employee` empty for the person asking. To \
look up someone else, pass their ID or name as the user gave it; the tool decides whether that \
is allowed. Do not use it for equipment rules, such as damage or replacement; use \
policies_search for those. Report the details exactly as returned."""


class Asset(BaseModel):
    asset_id: str
    asset_type: str
    model: str
    serial_number: str


class EmployeeEquipment(BaseModel):
    employee_id: str
    name: str
    assets: list[Asset]


def assets_get_assigned(
    employee: Annotated[
        str, Field(description="Employee ID or name. Empty for the person asking.")
    ] = "",
) -> EmployeeEquipment:
    caller = get_caller()
    with connect_as(caller) as connection:
        found = find_employee_for_caller(connection, caller, employee, "equipment")
        if not isinstance(found, Employee):
            raise ToolError(explain_failed_lookup(found))
        assets = read_assigned_assets(connection, found.employee_id)

    return EmployeeEquipment(employee_id=found.employee_id, name=found.full_name, assets=assets)


def read_assigned_assets(connection: psycopg.Connection, employee_id: str) -> list[Asset]:
    with connection.cursor(row_factory=class_row(Asset)) as cursor:
        return cursor.execute(
            """
            SELECT asset_id, asset_type, model, serial_number
            FROM assets WHERE assigned_to = %s ORDER BY asset_id
            """,
            [employee_id],
        ).fetchall()

"""Work out whose records a tool call is about, and whether the caller may see them."""

from dataclasses import dataclass
from typing import assert_never

import psycopg
from psycopg.rows import class_row

from helpdesk.access_tokens import Identity
from helpdesk.mcp_server.access import RecordType, can_see_other_peoples


@dataclass(frozen=True)
class Employee:
    employee_id: str
    full_name: str


@dataclass(frozen=True)
class NotAllowed:
    record_type: RecordType


@dataclass(frozen=True)
class NoSuchEmployee:
    pass


@dataclass(frozen=True)
class SeveralEmployeesMatch:
    employees: list[Employee]


FailedLookup = NotAllowed | NoSuchEmployee | SeveralEmployeesMatch


def find_employee_for_caller(
    connection: psycopg.Connection,
    caller: Identity,
    requested_employee: str,
    record_type: RecordType,
) -> Employee | FailedLookup:
    """`requested_employee` is an ID or a name; empty means the caller."""
    requested = " ".join(requested_employee.split())

    caller_record = read_employee(connection, caller.employee_id)
    own_id_and_name = (caller_record.employee_id.lower(), caller_record.full_name.lower())
    if not requested or requested.lower() in own_id_and_name:
        return caller_record

    # Decided before searching, so the answer can't reveal whether the other person exists.
    if not can_see_other_peoples(record_type, caller.role):
        return NotAllowed(record_type)

    matches = find_employees_by_id_or_name(connection, requested)
    match matches:
        case []:
            return NoSuchEmployee()
        case [employee]:
            return employee
        case _:
            return SeveralEmployeesMatch(matches)


def explain_failed_lookup(failure: FailedLookup) -> str:
    """Tell the agent what went wrong and what to do next."""
    match failure:
        case NotAllowed(record_type):
            return (
                f"Not allowed. The person asking may only see their own {record_type} records. "
                "Do not try again; tell them you can't share other people's."
            )
        case NoSuchEmployee():
            return "No employee matches that ID or name. Ask for the employee ID, such as E123."
        case SeveralEmployeesMatch(employees):
            options = ", ".join(f"{e.full_name} ({e.employee_id})" for e in employees)
            return f"Several employees match: {options}. Ask which one is meant, then use the ID."
        case _:
            assert_never(failure)


def read_employee(connection: psycopg.Connection, employee_id: str) -> Employee:
    with connection.cursor(row_factory=class_row(Employee)) as cursor:
        employee = cursor.execute(
            "SELECT employee_id, full_name FROM employees WHERE employee_id = %s", [employee_id]
        ).fetchone()
    if employee is None:
        raise LookupError(f"Employee {employee_id} has a valid token but no employees row")
    return employee


def find_employees_by_id_or_name(
    connection: psycopg.Connection, id_or_name: str
) -> list[Employee]:
    """Names match on whole words, so "Priya" and "nair" both find Priya Nair."""
    with connection.cursor(row_factory=class_row(Employee)) as cursor:
        return cursor.execute(
            """
            SELECT employee_id, full_name FROM employees
            WHERE lower(employee_id) = lower(%(id_or_name)s)
               OR string_to_array(lower(full_name), ' ')
                  @> string_to_array(lower(%(id_or_name)s), ' ')
            ORDER BY employee_id
            """,
            {"id_or_name": id_or_name},
        ).fetchall()

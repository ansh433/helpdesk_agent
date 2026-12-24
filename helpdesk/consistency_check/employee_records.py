from dataclasses import dataclass
from decimal import Decimal

import psycopg
from psycopg.rows import class_row


@dataclass(frozen=True)
class Employee:
    employee_id: str
    full_name: str
    phone: str
    role: str


@dataclass(frozen=True)
class LeaveBalance:
    employee_id: str
    leave_type: str
    entitled_days: int
    used_days: Decimal


@dataclass(frozen=True)
class Asset:
    asset_id: str
    asset_type: str
    assigned_to: str | None


@dataclass(frozen=True)
class EmployeeRecords:
    employees: list[Employee]
    leave_balances: list[LeaveBalance]
    assets: list[Asset]


def read_employee_records(connection: psycopg.Connection) -> EmployeeRecords:
    with connection.cursor(row_factory=class_row(Employee)) as cursor:
        employees = cursor.execute(
            "SELECT employee_id, full_name, phone, role FROM employees ORDER BY employee_id"
        ).fetchall()
    with connection.cursor(row_factory=class_row(LeaveBalance)) as cursor:
        leave_balances = cursor.execute(
            """
            SELECT employee_id, leave_type, entitled_days, used_days
            FROM leave_balances ORDER BY employee_id, leave_type
            """
        ).fetchall()
    with connection.cursor(row_factory=class_row(Asset)) as cursor:
        assets = cursor.execute(
            "SELECT asset_id, asset_type, assigned_to FROM assets ORDER BY asset_id"
        ).fetchall()
    return EmployeeRecords(employees, leave_balances, assets)

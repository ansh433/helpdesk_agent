"""Fail if the policy documents disagree with the database tables or the login on a shared fact."""

import sys

import psycopg

from helpdesk.consistency_check.conflicts import (
    find_equipment_conflicts,
    find_half_day_conflicts,
    find_leave_allowance_conflicts,
    find_leave_year_conflicts,
    find_login_lock_conflicts,
)
from helpdesk.consistency_check.employee_records import read_employee_records
from helpdesk.consistency_check.policy_documents import read_policy_documents
from helpdesk.login.credentials import read_login_lock


def main() -> None:
    documents = read_policy_documents()
    with psycopg.connect() as connection:
        records = read_employee_records(connection)

    conflicts_by_fact = {
        "Leave types and yearly allowance": find_leave_allowance_conflicts(documents, records),
        "Half days": find_half_day_conflicts(documents, records),
        "Leave year and no carry-over": find_leave_year_conflicts(documents, records),
        "Equipment types and limits": find_equipment_conflicts(documents, records),
        "Account lock after wrong passwords": find_login_lock_conflicts(documents, read_login_lock()),
    }

    for fact, conflicts in conflicts_by_fact.items():
        print(f"{'CONFLICT' if conflicts else 'ok':<10}{fact}")
        for conflict in conflicts:
            print(f"{'':<10}- {conflict}")

    if any(conflicts_by_fact.values()):
        sys.exit("Consistency check failed: the documents don't match the tables or the login.")
    print("Consistency check passed: the documents match the tables and the login.")


if __name__ == "__main__":
    main()

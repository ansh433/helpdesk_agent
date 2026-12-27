"""Change one side of each shared fact and confirm that the check notices."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from helpdesk.consistency_check.conflicts import (
    find_equipment_conflicts,
    find_half_day_conflicts,
    find_leave_allowance_conflicts,
    find_leave_year_conflicts,
    find_login_lock_conflicts,
)
from helpdesk.consistency_check.employee_records import (
    Asset,
    Employee,
    EmployeeRecords,
    LeaveBalance,
)
from helpdesk.consistency_check.policy_documents import read_policy_documents
from helpdesk.database_setup.sample_data import read_csv_rows
from helpdesk.login.credentials import LoginLock

ALL_CHECKS = [
    find_leave_allowance_conflicts,
    find_half_day_conflicts,
    find_leave_year_conflicts,
    find_equipment_conflicts,
]


@pytest.fixture
def documents():
    return read_policy_documents()


@pytest.fixture
def records():
    return EmployeeRecords(
        employees=[Employee(row["employee_id"]) for row in read_csv_rows("employees.csv")],
        leave_balances=[
            LeaveBalance(
                row["employee_id"],
                row["leave_type"],
                int(row["entitled_days"]),
                Decimal(row["used_days"]),
            )
            for row in read_csv_rows("leave_balances.csv")
        ],
        assets=[
            Asset(row["asset_id"], row["asset_type"], row["assigned_to"])
            for row in read_csv_rows("assets.csv")
        ],
    )


@pytest.mark.parametrize("find_conflicts", ALL_CHECKS)
def test_sample_data_and_documents_agree(find_conflicts, documents, records):
    assert find_conflicts(documents, records) == []


@pytest.mark.parametrize(
    ("find_conflicts", "document", "original", "changed"),
    [
        (find_leave_allowance_conflicts, "leave_policy", "| Annual | 18 |", "| Annual | 20 |"),
        (find_leave_allowance_conflicts, "leave_policy", "| Casual | 6 |", "| Casual | 6 |\n| Study | 5 |"),
        (find_half_day_conflicts, "leave_policy", "for every type of leave", "for annual leave only"),
        (find_leave_year_conflicts, "leave_policy", "1 January to 31 December", "1 April to 31 March"),
        (find_leave_year_conflicts, "leave_policy", "cannot be carried over", "can be carried over"),
        (find_equipment_conflicts, "laptop_policy", "| Monitor | 1 |", "| Monitor | 2 |"),
    ],
)
def test_changed_document_is_a_conflict(
    find_conflicts, document, original, changed, documents, records
):
    text = getattr(documents, document)
    assert original in text
    changed_documents = replace(documents, **{document: text.replace(original, changed)})

    assert find_conflicts(changed_documents, records)


def test_changed_leave_allowance_in_table_is_a_conflict(documents, records):
    first, *others = records.leave_balances
    changed = replace(records, leave_balances=[replace(first, entitled_days=20), *others])

    assert find_leave_allowance_conflicts(documents, changed)


def test_missing_leave_row_is_a_conflict(documents, records):
    changed = replace(records, leave_balances=records.leave_balances[1:])

    assert find_leave_allowance_conflicts(documents, changed)


def test_partial_day_in_table_is_a_conflict(documents, records):
    first, *others = records.leave_balances
    changed = replace(records, leave_balances=[replace(first, used_days=Decimal("1.2")), *others])

    assert find_half_day_conflicts(documents, changed)


@pytest.mark.parametrize("asset_type", ["phone", "laptop"])
def test_asset_outside_the_policy_is_a_conflict(asset_type, documents, records):
    extra_asset = Asset("A999", asset_type, "E102")
    changed = replace(records, assets=[*records.assets, extra_asset])

    assert find_equipment_conflicts(documents, changed)


@pytest.mark.parametrize(("max_attempts", "minutes", "conflicts"), [(5, 30, 0), (3, 30, 1), (5, 15, 1)])
def test_a_login_lock_that_differs_from_the_guide_is_a_conflict(
    max_attempts, minutes, conflicts, documents
):
    login_lock = LoginLock(max_attempts, timedelta(minutes=minutes))

    assert len(find_login_lock_conflicts(documents, login_lock)) == conflicts

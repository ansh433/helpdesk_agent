"""Change one side of each shared fact and confirm that the check notices."""

from dataclasses import replace
from decimal import Decimal

import pytest

from helpdesk.consistency_check.conflicts import (
    find_equipment_conflicts,
    find_half_day_conflicts,
    find_leave_allowance_conflicts,
    find_leave_year_conflicts,
    find_urgent_contact_conflicts,
)
from helpdesk.consistency_check.employee_records import (
    Asset,
    Employee,
    EmployeeRecords,
    LeaveBalance,
)
from helpdesk.consistency_check.policy_documents import read_policy_documents
from helpdesk.database_setup.sample_data import read_csv_rows

ALL_CHECKS = [
    find_leave_allowance_conflicts,
    find_half_day_conflicts,
    find_leave_year_conflicts,
    find_equipment_conflicts,
    find_urgent_contact_conflicts,
]


@pytest.fixture
def documents():
    return read_policy_documents()


@pytest.fixture
def records():
    return EmployeeRecords(
        employees=[
            Employee(row["employee_id"], row["full_name"], row["phone"], row["role"])
            for row in read_csv_rows("employees.csv")
        ],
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
        (find_urgent_contact_conflicts, "vpn_guide", "+91 90000 00301", "+91 90000 00999"),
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


def test_changed_contact_phone_in_table_is_a_conflict(documents, records):
    changed = replace(
        records,
        employees=[
            replace(e, phone="+91 90000 00999") if e.employee_id == "E301" else e
            for e in records.employees
        ],
    )

    assert find_urgent_contact_conflicts(documents, changed)

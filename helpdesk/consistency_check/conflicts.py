"""Each function covers one shared fact and returns a sentence per conflict found."""

import re
from collections import Counter

from helpdesk.consistency_check.employee_records import EmployeeRecords
from helpdesk.consistency_check.policy_documents import (
    PolicyDocuments,
    numbers_by_name,
    section_text,
)
from helpdesk.consistency_check.shared_facts import (
    EQUIPMENT_EVERY_EMPLOYEE_HAS,
    EQUIPMENT_LIMIT_PER_EMPLOYEE,
    LEAVE_YEAR,
    LEAVE_YEAR_END,
    URGENT_IT_CONTACT_ID,
    YEARLY_LEAVE_DAYS,
)

INDIAN_PHONE_NUMBER = re.compile(r"\+91 \d{5} \d{5}")


def find_leave_allowance_conflicts(
    documents: PolicyDocuments, records: EmployeeRecords
) -> list[str]:
    conflicts = []

    policy_allowances = numbers_by_name(section_text(documents.leave_policy, 1))
    if policy_allowances != YEARLY_LEAVE_DAYS:
        conflicts.append(
            f"Leave policy, section 1 gives {policy_allowances}, expected {YEARLY_LEAVE_DAYS}."
        )

    for employee in records.employees:
        table_allowances = {
            balance.leave_type: balance.entitled_days
            for balance in records.leave_balances
            if balance.employee_id == employee.employee_id
        }
        if table_allowances != YEARLY_LEAVE_DAYS:
            conflicts.append(
                f"leave_balances gives {employee.employee_id} {table_allowances}, "
                f"expected {YEARLY_LEAVE_DAYS}."
            )

    for balance in records.leave_balances:
        if balance.used_days > balance.entitled_days:
            conflicts.append(
                f"leave_balances shows {balance.employee_id} used {balance.used_days} "
                f"{balance.leave_type} days out of {balance.entitled_days}."
            )

    return conflicts


def find_half_day_conflicts(documents: PolicyDocuments, records: EmployeeRecords) -> list[str]:
    conflicts = []

    if "may take half days for every type of leave" not in section_text(documents.leave_policy, 4):
        conflicts.append("Leave policy, section 4 no longer allows half days for every type of leave.")

    for balance in records.leave_balances:
        is_whole_or_half = balance.used_days * 2 % 1 == 0
        if not is_whole_or_half:
            conflicts.append(
                f"leave_balances shows {balance.employee_id} used {balance.used_days} "
                f"{balance.leave_type} days, which is not a whole or half day."
            )

    return conflicts


def find_leave_year_conflicts(documents: PolicyDocuments, records: EmployeeRecords) -> list[str]:
    # The table side needs no check: it has no year or carry-over column to disagree with.
    conflicts = []

    if f"runs from {LEAVE_YEAR}" not in section_text(documents.leave_policy, 1):
        conflicts.append(f"Leave policy, section 1 does not say the leave year runs from {LEAVE_YEAR}.")

    unused_leave_rules = section_text(documents.leave_policy, 5)
    if "cannot be carried over" not in unused_leave_rules:
        conflicts.append("Leave policy, section 5 does not say that leave cannot be carried over.")
    if f"lapses on {LEAVE_YEAR_END}" not in unused_leave_rules:
        conflicts.append(f"Leave policy, section 5 does not say unused leave lapses on {LEAVE_YEAR_END}.")

    return conflicts


def find_equipment_conflicts(documents: PolicyDocuments, records: EmployeeRecords) -> list[str]:
    conflicts = []

    policy_limits = numbers_by_name(section_text(documents.laptop_policy, 1))
    if policy_limits != EQUIPMENT_LIMIT_PER_EMPLOYEE:
        conflicts.append(
            f"Laptop and software policy, section 1 gives {policy_limits}, "
            f"expected {EQUIPMENT_LIMIT_PER_EMPLOYEE}."
        )

    for asset in records.assets:
        if asset.asset_type not in EQUIPMENT_LIMIT_PER_EMPLOYEE:
            conflicts.append(
                f"assets lists {asset.asset_id} as a {asset.asset_type}, "
                "which the policy does not provide."
            )

    for employee in records.employees:
        assigned_counts = Counter(
            asset.asset_type
            for asset in records.assets
            if asset.assigned_to == employee.employee_id
        )
        for asset_type, limit in EQUIPMENT_LIMIT_PER_EMPLOYEE.items():
            if assigned_counts[asset_type] > limit:
                conflicts.append(
                    f"assets gives {employee.employee_id} {assigned_counts[asset_type]} "
                    f"{asset_type}s, but the limit is {limit}."
                )
        if assigned_counts[EQUIPMENT_EVERY_EMPLOYEE_HAS] == 0:
            conflicts.append(
                f"assets gives {employee.employee_id} no {EQUIPMENT_EVERY_EMPLOYEE_HAS}, "
                "but the policy provides one to every employee."
            )

    return conflicts


def find_urgent_contact_conflicts(
    documents: PolicyDocuments, records: EmployeeRecords
) -> list[str]:
    contact = next(
        (e for e in records.employees if e.employee_id == URGENT_IT_CONTACT_ID), None
    )
    if contact is None:
        return [f"employees has no {URGENT_IT_CONTACT_ID}, the urgent IT contact."]

    conflicts = []
    urgent_help = section_text(documents.vpn_guide, 5)

    if contact.role != "it":
        conflicts.append(f"employees gives {contact.employee_id} the role {contact.role}, expected it.")
    if contact.full_name not in urgent_help:
        conflicts.append(f"VPN and connection guide, section 5 does not name {contact.full_name}.")
    if INDIAN_PHONE_NUMBER.findall(urgent_help) != [contact.phone]:
        conflicts.append(
            f"VPN and connection guide, section 5 does not give the phone number "
            f"that employees has for {contact.employee_id}."
        )

    return conflicts

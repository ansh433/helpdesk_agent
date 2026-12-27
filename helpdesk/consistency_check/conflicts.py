"""Each function covers one shared fact and returns a sentence per conflict found."""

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
    YEARLY_LEAVE_DAYS,
)
from helpdesk.login.credentials import LoginLock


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


def find_login_lock_conflicts(documents: PolicyDocuments, login_lock: LoginLock) -> list[str]:
    conflicts = []
    locked_accounts = section_text(documents.password_guide, 4)
    minutes = f"{login_lock.duration.total_seconds() / 60:.0f} minutes"

    if f"after {login_lock.max_attempts} wrong password attempts" not in locked_accounts:
        conflicts.append(
            "Password and account guide, section 4 does not say that an account is locked after "
            f"{login_lock.max_attempts} wrong password attempts."
        )
    if f"lasts {minutes}" not in locked_accounts or f"after {minutes}" not in locked_accounts:
        conflicts.append(f"Password and account guide, section 4 does not say {minutes} everywhere.")

    return conflicts

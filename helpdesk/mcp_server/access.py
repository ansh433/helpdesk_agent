"""Who may see whose records. Every data tool asks here before reading any employee data."""

from typing import Literal

from helpdesk.access_tokens import Role

RecordType = Literal["leave", "equipment"]

ROLE_THAT_SEES_EVERYONES: dict[RecordType, Role] = {
    "leave": "hr",
    "equipment": "it",
}


def can_see_other_peoples(record_type: RecordType, role: Role) -> bool:
    """Your own records are always allowed; this decides about everyone else's."""
    return role == ROLE_THAT_SEES_EVERYONES[record_type]

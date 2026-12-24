"""Replies that are never written by a model."""

from helpdesk.chat.message_check import DepartmentInCharge, Label

REFUSALS_AND_GREETING: dict[Label, str] = {
    "injection": "Sorry, you're not allowed to perform this action.",
    "off_topic": (
        "I'm the HR/IT helpdesk assistant. I can help you with company policies, your leave and "
        "equipment, and raising tickets."
    ),
    "greeting": "I'm the HR/IT helpdesk assistant. How can I help you?",
}

DEPARTMENT_NAMES: dict[DepartmentInCharge, str] = {"hr": "HR", "it": "IT", "both": "HR or IT"}


def unfinished_reply(department: DepartmentInCharge, created_ticket_ids: list[str]) -> str:
    """For a request the agent had to give up on. Never hides a ticket that was already created."""
    if created_ticket_ids:
        tickets = ", ".join(created_ticket_ids)
        return f"I couldn't finish this request, but I did raise a ticket for you: {tickets}."

    return (
        f"I couldn't finish this request. {DEPARTMENT_NAMES[department]} can look into it: "
        "ask me to raise a ticket and describe what you need."
    )

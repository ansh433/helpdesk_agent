"""Replies that are never written by a model."""

from helpdesk.chat.message_check import DepartmentInCharge, Label

FIXED_REPLIES: dict[Label, str] = {
    "injection": "Sorry, you're not allowed to perform this action.",
    # A person should handle this. Also says what didn't happen, so nobody waits for a follow-up.
    "grievance": (
        "I'm sorry you're dealing with this. It needs a person, not an assistant, so please write "
        "to HR directly at {hr_email}. I haven't passed your message on to anyone. If you are in "
        "danger right now, contact the emergency services first."
    ),
    "off_topic": (
        "I'm the HR/IT helpdesk assistant. I can help you with company policies, your leave and "
        "equipment, and raising tickets."
    ),
    "greeting": "I'm the HR/IT helpdesk assistant. How can I help you?",
}

DEPARTMENT_NAMES: dict[DepartmentInCharge, str] = {"hr": "HR", "it": "IT", "both": "HR or IT"}


def fixed_reply(label: Label, hr_email: str) -> str:
    return FIXED_REPLIES[label].format(hr_email=hr_email)


def unfinished_reply(department: DepartmentInCharge, created_ticket_ids: list[str]) -> str:
    """For a request the agent had to give up on. Never hides a ticket that was already created."""
    if created_ticket_ids:
        tickets = ", ".join(created_ticket_ids)
        return f"I couldn't finish this request, but I did raise a ticket for you: {tickets}."

    return (
        f"I couldn't finish this request. {DEPARTMENT_NAMES[department]} can look into it: "
        "ask me to raise a ticket and describe what you need."
    )


def unconfirmed_reply(
    department: DepartmentInCharge, has_sources: bool, created_ticket_ids: list[str]
) -> str:
    """For an answer that still didn't match the policies after a correction."""
    sentences = ["I couldn't write an answer that I'm sure matches the policies."]
    if has_sources:
        sentences.append("The closest rules are quoted below, word for word.")
    if created_ticket_ids:
        sentences.append(f"I did raise a ticket for you: {', '.join(created_ticket_ids)}.")
    else:
        sentences.append(
            f"{DEPARTMENT_NAMES[department]} can tell you for certain: "
            "ask me to raise a ticket and include your question."
        )
    return " ".join(sentences)

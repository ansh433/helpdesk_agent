"""What is kept about one answer, so that someone can find out later why it was given."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, get_args
from uuid import UUID

from langchain_core.messages import ToolCall, ToolMessage
from pydantic import BaseModel

from helpdesk.access_tokens import Identity
from helpdesk.chat.citations import Source
from helpdesk.chat.message_check import DepartmentInCharge, Label, MessageCheck
from helpdesk.mcp_server.access import RecordType
from helpdesk.mcp_server.employees import NotAllowed, explain_failed_lookup
from helpdesk.mcp_server.equipment import assets_get_assigned
from helpdesk.mcp_server.leave import leave_get_balance
from helpdesk.policy_search.tool import PolicySearchResults

# What the second model call said about the agent's answer, and what was sent because of it.
AnswerCheckResult = Literal["passed", "corrected", "not_confirmed"]

NOT_ALLOWED_MESSAGES = [
    explain_failed_lookup(NotAllowed(record_type)) for record_type in get_args(RecordType)
]


@dataclass
class AnswerNotes:
    """Collected while a message is being answered. The trail is made from them afterwards."""

    message_check: MessageCheck | None = None
    tool_calls: list[tuple[ToolCall, ToolMessage]] = field(default_factory=list)
    removed_citations: list[str] = field(default_factory=list)
    is_finished: bool = True
    answer_check: AnswerCheckResult | None = None

    def remember_tool_call(self, call: ToolCall, result: ToolMessage) -> None:
        self.tool_calls.append((call, result))


class SectionFound(BaseModel):
    document: str
    section: str


class ToolStep(BaseModel):
    """Says whose records were read, but never what was in them."""

    tool: str
    result: Literal["returned", "nothing_found", "not_allowed", "error"]
    employee_id: str | None = None
    sections_found: list[SectionFound] = []
    ticket_id: str | None = None
    # Private: written by the model from what the person said.
    arguments: dict[str, Any] | None = None
    error: str | None = None


class AnswerTrail(BaseModel):
    trail_id: UUID
    answered_at: datetime
    asked_by: str

    label: Label
    department: DepartmentInCharge
    had_invisible_chars: bool
    steps: list[ToolStep]
    # False when the agent gave up or its answer wasn't confirmed, so the reply was a fixed one.
    is_finished: bool
    # None when there was nothing to check, or the check is switched off.
    answer_check: AnswerCheckResult | None = None
    cited_clauses: list[Source]
    removed_citation_count: int
    hid_private_details: bool

    # Private, like the arguments and errors in the steps. None when withheld.
    question: str | None
    answer: str | None
    removed_citations: list[str] | None


def show_trail_to(reader: Identity, trail: AnswerTrail) -> AnswerTrail | None:
    """The person who asked sees everything. HR sees how the answer was made, but no private text.

    An answer can hold leave or equipment details, which not every role may see. A question can
    hold anything a person tells the helpdesk about themselves.
    """
    if reader.employee_id == trail.asked_by:
        return trail
    if reader.role != "hr":
        return None
    return trail.model_copy(
        update={
            "question": None,
            "answer": None,
            "removed_citations": None,
            "steps": [
                step.model_copy(update={"arguments": None, "error": None}) for step in trail.steps
            ],
        }
    )


def describe_tool_call(call: ToolCall, result: ToolMessage) -> ToolStep:
    step = ToolStep(tool=call["name"], result="returned", arguments=call["args"])

    if result.status == "error":
        is_refused = any(message in result.text for message in NOT_ALLOWED_MESSAGES)
        return step.model_copy(
            update={"result": "not_allowed" if is_refused else "error", "error": result.text}
        )

    match step.tool:
        case "policies_search":
            passages = PolicySearchResults.model_validate_json(result.text).results
            return step.model_copy(
                update={
                    "result": "returned" if passages else "nothing_found",
                    "sections_found": [
                        SectionFound(document=passage.document, section=passage.section)
                        for passage in passages
                    ],
                }
            )
        case leave_get_balance.__name__ | assets_get_assigned.__name__:
            return step.model_copy(update={"employee_id": json.loads(result.text)["employee_id"]})
        case "tickets_create":
            return step.model_copy(update={"ticket_id": json.loads(result.text)["ticket_id"]})
        case _:
            # A tool that is added later still shows up, only without details.
            return step

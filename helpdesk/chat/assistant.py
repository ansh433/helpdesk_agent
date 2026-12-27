"""Answer one message: check it, let the agent work on it, check the answer, hide private details."""

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, assert_never
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

from helpdesk.access_tokens import Identity
from helpdesk.answer_trails.store import save_trail
from helpdesk.answer_trails.trail import AnswerNotes, AnswerTrail, describe_tool_call
from helpdesk.chat.agent import Agent, AgentAnswer, TurnCapReached
from helpdesk.chat.answer_check import AnswerChecker
from helpdesk.chat.citations import CheckedAnswer, Source, remove_unsupported_citations
from helpdesk.chat.fixed_replies import fixed_reply, unconfirmed_reply, unfinished_reply
from helpdesk.chat.message_check import DepartmentInCharge, Label, MessageChecker
from helpdesk.chat.message_cleanup import CleanedMessage
from helpdesk.chat.records_tools import connect_records_tools
from helpdesk.chat.redaction import Redactor
from helpdesk.mcp_server.equipment import EmployeeEquipment, assets_get_assigned
from helpdesk.mcp_server.leave import EmployeeLeave, leave_get_balance
from helpdesk.policy_search import tool as policy_search
from helpdesk.policy_search.tool import PoliciesSearch, PolicyPassage
from helpdesk.tickets import tool as tickets
from helpdesk.tickets.tool import CreatedTicket, create_tickets_create

logger = logging.getLogger(__name__)


class ChatReply(BaseModel):
    """The records and sources come from the tools, so the user can compare the answer with them."""

    answer: str
    label: Label
    sources: list[Source] = []
    leave: list[EmployeeLeave] = []
    equipment: list[EmployeeEquipment] = []
    created_tickets: list[CreatedTicket] = []
    # Where to look up how the answer was made. None when that wasn't saved.
    trail_id: UUID | None = None


@dataclass(frozen=True)
class ToolRecord:
    """What the tools really did during one request, to check the answer against."""

    passages: list[PolicyPassage] = field(default_factory=list)
    leave: list[EmployeeLeave] = field(default_factory=list)
    equipment: list[EmployeeEquipment] = field(default_factory=list)
    created_tickets: list[CreatedTicket] = field(default_factory=list)

    def remember_employee_record(self, tool_name: str, record: dict[str, Any]) -> None:
        """A record from a tool that isn't listed here is still used, but only in the answer."""
        match tool_name:
            case leave_get_balance.__name__:
                add_if_new(self.leave, EmployeeLeave.model_validate(record))
            case assets_get_assigned.__name__:
                add_if_new(self.equipment, EmployeeEquipment.model_validate(record))


def add_if_new[Record](records: list[Record], record: Record) -> None:
    """The agent may look up the same person twice."""
    if record not in records:
        records.append(record)


@dataclass(frozen=True)
class UnconfirmedAnswer:
    """Still said something that the tool results don't support, after one correction."""

    cited_sources: list[Source]


@dataclass(frozen=True)
class HelpdeskAssistant:
    message_checker: MessageChecker
    agent: Agent
    answer_checker: AnswerChecker | None  # None when the check is switched off
    redactor: Redactor
    policies_search: PoliciesSearch
    mcp_server_url: str
    company_timezone: ZoneInfo
    hr_email: str

    async def reply(
        self, message: CleanedMessage, caller: Identity, access_token: str
    ) -> ChatReply:
        """The only way out: every reply is redacted here, including fixed ones."""
        notes = AnswerNotes()
        reply = await self._write_reply(message, caller, access_token, notes)
        redacted_reply = self.redactor.redact_every_text(reply)
        # Who reported a grievance, or that anyone did, is kept nowhere.
        if reply.label == "grievance":
            return redacted_reply

        trail_id = await self._save_trail_if_possible(
            message, caller, notes, redacted_reply, hid_private_details=redacted_reply != reply
        )
        return redacted_reply.model_copy(update={"trail_id": trail_id})

    async def _save_trail_if_possible(
        self,
        message: CleanedMessage,
        caller: Identity,
        notes: AnswerNotes,
        reply: ChatReply,
        *,
        hid_private_details: bool,
    ) -> UUID | None:
        """A missing trail is a pity. A missing answer, perhaps about a new ticket, is worse."""
        try:
            trail = AnswerTrail(
                trail_id=uuid4(),
                answered_at=datetime.now(UTC),
                asked_by=caller.employee_id,
                label=reply.label,
                department=notes.message_check.department,
                had_invisible_chars=message.had_invisible_chars,
                steps=[describe_tool_call(call, result) for call, result in notes.tool_calls],
                is_finished=notes.is_finished,
                answer_check=notes.answer_check,
                cited_clauses=reply.sources,
                removed_citation_count=len(notes.removed_citations),
                hid_private_details=hid_private_details,
                question=message.text,
                answer=reply.answer,
                removed_citations=notes.removed_citations,
            )
            await save_trail(self.redactor.redact_every_text(trail))
        except Exception:
            logger.exception("Trail not saved")
            return None
        return trail.trail_id

    async def _write_reply(
        self, message: CleanedMessage, caller: Identity, access_token: str, notes: AnswerNotes
    ) -> ChatReply:
        message_check = await self.message_checker.check(message.text)
        notes.message_check = message_check
        logger.info(
            "chat employee=%s label=%s department=%s had_invisible_chars=%s",
            # Who reported a grievance is nobody's business but HR's.
            "withheld" if message_check.label == "grievance" else caller.employee_id,
            message_check.label,
            message_check.department,
            message.had_invisible_chars,
        )
        if message_check.label != "allowed":
            return ChatReply(
                answer=fixed_reply(message_check.label, self.hr_email), label=message_check.label
            )
        return await self._ask_agent(
            message.text, message_check.department, caller, access_token, notes
        )

    async def _ask_agent(
        self,
        question: str,
        department: DepartmentInCharge,
        caller: Identity,
        access_token: str,
        notes: AnswerNotes,
    ) -> ChatReply:
        tool_record = ToolRecord()
        today = datetime.now(self.company_timezone).date()
        try:
            async with connect_records_tools(
                self.mcp_server_url,
                access_token,
                self.agent.tool_timeout_seconds,
                tool_record.remember_employee_record,
            ) as records_tools:
                agent_outcome = await self.agent.answer(
                    question,
                    tools=[
                        *records_tools,
                        create_policies_search_tool(self.policies_search, tool_record),
                        create_ticket_tool(caller, tool_record),
                    ],
                    today=today,
                    remember_tool_call=notes.remember_tool_call,
                )
            outcome = (
                await self._confirm_answer(
                    question, agent_outcome, tool_record.passages, today, notes
                )
                if isinstance(agent_outcome, AgentAnswer)
                else agent_outcome
            )
        except Exception:
            # Without this, someone whose ticket was created would be told to try again.
            if not tool_record.created_tickets:
                raise
            logger.exception("Failed after creating a ticket")
            outcome = TurnCapReached()

        match outcome:
            case TurnCapReached():
                notes.is_finished = False
                ticket_ids = [ticket.ticket_id for ticket in tool_record.created_tickets]
                return ChatReply(
                    answer=unfinished_reply(department, ticket_ids),
                    label="allowed",
                    created_tickets=tool_record.created_tickets,
                )
            case UnconfirmedAnswer(cited_sources):
                notes.is_finished = False
                ticket_ids = [ticket.ticket_id for ticket in tool_record.created_tickets]
                return ChatReply(
                    answer=unconfirmed_reply(department, bool(cited_sources), ticket_ids),
                    label="allowed",
                    sources=cited_sources,
                    leave=tool_record.leave,
                    equipment=tool_record.equipment,
                    created_tickets=tool_record.created_tickets,
                )
            case CheckedAnswer(answer, sources):
                return ChatReply(
                    answer=answer,
                    label="allowed",
                    sources=sources,
                    leave=tool_record.leave,
                    equipment=tool_record.equipment,
                    created_tickets=tool_record.created_tickets,
                )
            case _:
                assert_never(outcome)

    async def _confirm_answer(
        self,
        question: str,
        agent_answer: AgentAnswer,
        passages: list[PolicyPassage],
        today: date,
        notes: AnswerNotes,
    ) -> CheckedAnswer | UnconfirmedAnswer:
        """Send an answer about policies only if a second model call finds support for all of it."""
        first = remove_and_record_unsupported_citations(agent_answer.text, passages, notes)
        # Without a policy in it, the answer only repeats records or a refusal.
        if self.answer_checker is None or not passages:
            return first

        unsupported = await self.answer_checker.find_unsupported_statements(
            question, agent_answer.tool_results, first.answer, today
        )
        if not unsupported:
            notes.answer_check = "passed"
            return first

        logger.warning("Correcting an answer with %d unsupported statements", len(unsupported))
        corrected_answer = await self.agent.correct_answer(
            agent_answer, [f"{check.statement} (found: {check.evidence})" for check in unsupported]
        )
        corrected = remove_and_record_unsupported_citations(corrected_answer.text, passages, notes)
        if corrected.answer and not await self.answer_checker.find_unsupported_statements(
            question, agent_answer.tool_results, corrected.answer, today
        ):
            notes.answer_check = "corrected"
            return corrected

        logger.warning("The corrected answer is still not supported")
        notes.answer_check = "not_confirmed"
        return UnconfirmedAnswer(
            [*first.sources, *(source for source in corrected.sources if source not in first.sources)]
        )


def remove_and_record_unsupported_citations(
    answer: str, passages: list[PolicyPassage], notes: AnswerNotes
) -> CheckedAnswer:
    checked = remove_unsupported_citations(answer, passages)
    notes.removed_citations.extend(checked.removed_citations)
    if checked.removed_citations:
        logger.warning("Removed citations: %s", checked.removed_citations)
    return checked


def create_policies_search_tool(search: PoliciesSearch, tool_record: ToolRecord) -> BaseTool:
    def policies_search(query: policy_search.Query) -> str:
        found = search(query)
        tool_record.passages.extend(found.results)
        return found.model_dump_json(exclude_none=True)

    return StructuredTool.from_function(policies_search, description=policy_search.DESCRIPTION)


def create_ticket_tool(caller: Identity, tool_record: ToolRecord) -> BaseTool:
    return StructuredTool.from_function(
        coroutine=create_tickets_create(caller.employee_id, tool_record.created_tickets.append),
        description=tickets.DESCRIPTION,
    )

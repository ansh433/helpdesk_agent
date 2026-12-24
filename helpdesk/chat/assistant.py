"""Answer one message: check it, let the agent work on it, check the answer, hide private details."""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import assert_never
from zoneinfo import ZoneInfo

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

from helpdesk.access_tokens import Identity
from helpdesk.chat.agent import Agent, AgentAnswer, TurnCapReached
from helpdesk.chat.citations import Source, remove_unsupported_citations
from helpdesk.chat.fixed_replies import fixed_reply, unfinished_reply
from helpdesk.chat.message_check import DepartmentInCharge, Label, MessageChecker
from helpdesk.chat.message_cleanup import CleanedMessage
from helpdesk.chat.records_tools import connect_records_tools
from helpdesk.chat.redaction import Redactor
from helpdesk.policy_search import tool as policy_search
from helpdesk.policy_search.tool import PoliciesSearch, PolicyPassage
from helpdesk.tickets import tool as tickets
from helpdesk.tickets.tool import create_tickets_create

logger = logging.getLogger(__name__)


class ChatReply(BaseModel):
    answer: str
    sources: list[Source]
    label: Label


@dataclass(frozen=True)
class ToolRecord:
    """What the tools really did during one request, to check the answer against."""

    passages: list[PolicyPassage] = field(default_factory=list)
    created_ticket_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class HelpdeskAssistant:
    message_checker: MessageChecker
    agent: Agent
    redactor: Redactor
    policies_search: PoliciesSearch
    mcp_server_url: str
    company_timezone: ZoneInfo
    hr_email: str

    async def reply(
        self, message: CleanedMessage, caller: Identity, access_token: str
    ) -> ChatReply:
        """The only way out: every reply is redacted here, including fixed ones."""
        reply = await self._write_reply(message, caller, access_token)
        return reply.model_copy(update={"answer": self.redactor.redact(reply.answer)})

    async def _write_reply(
        self, message: CleanedMessage, caller: Identity, access_token: str
    ) -> ChatReply:
        message_check = await self.message_checker.check(message.text)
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
                answer=fixed_reply(message_check.label, self.hr_email),
                sources=[],
                label=message_check.label,
            )
        return await self._ask_agent(message.text, message_check.department, caller, access_token)

    async def _ask_agent(
        self, question: str, department: DepartmentInCharge, caller: Identity, access_token: str
    ) -> ChatReply:
        tool_record = ToolRecord()
        try:
            async with connect_records_tools(
                self.mcp_server_url, access_token, self.agent.tool_timeout_seconds
            ) as records_tools:
                outcome = await self.agent.answer(
                    question,
                    tools=[
                        *records_tools,
                        create_policies_search_tool(self.policies_search, tool_record),
                        create_ticket_tool(caller, tool_record),
                    ],
                    today=datetime.now(self.company_timezone).date(),
                )
        except Exception:
            # Without this, someone whose ticket was created would be told to try again.
            if not tool_record.created_ticket_ids:
                raise
            logger.exception("Failed after creating a ticket")
            outcome = TurnCapReached()

        match outcome:
            case TurnCapReached():
                answer = unfinished_reply(department, tool_record.created_ticket_ids)
                return ChatReply(answer=answer, sources=[], label="allowed")
            case AgentAnswer(text):
                checked = remove_unsupported_citations(text, tool_record.passages)
                if checked.removed_citations:
                    logger.warning("Removed citations: %s", checked.removed_citations)
                return ChatReply(answer=checked.answer, sources=checked.sources, label="allowed")
            case _:
                assert_never(outcome)


def create_policies_search_tool(search: PoliciesSearch, tool_record: ToolRecord) -> BaseTool:
    def policies_search(query: policy_search.Query) -> str:
        found = search(query)
        tool_record.passages.extend(found.results)
        return found.model_dump_json(exclude_none=True)

    return StructuredTool.from_function(policies_search, description=policy_search.DESCRIPTION)


def create_ticket_tool(caller: Identity, tool_record: ToolRecord) -> BaseTool:
    return StructuredTool.from_function(
        coroutine=create_tickets_create(caller.employee_id, tool_record.created_ticket_ids.append),
        description=tickets.DESCRIPTION,
    )

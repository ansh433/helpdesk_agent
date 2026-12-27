"""Ask the agent the same question with the live and the edited policies, and compare the answers."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from helpdesk.chat.agent import Agent, AgentAnswer
from helpdesk.chat.assistant import ToolRecord, create_policies_search_tool
from helpdesk.chat.citations import CheckedAnswer, remove_citations, remove_unsupported_citations
from helpdesk.chat.models import ChatModel
from helpdesk.policy_preview.clause_changes import ClauseChange
from helpdesk.policy_search.tool import PoliciesSearch

logger = logging.getLogger(__name__)

# Low, so that a run stays within the model provider's calls per minute.
QUESTIONS_AT_ONCE = 2
# Being over that lasts up to a minute, which is longer than the provider's own retries.
ATTEMPTS = 4
SECONDS_BETWEEN_ATTEMPTS = 60

COMPARE_INSTRUCTIONS = """\
A company edited its policies. You get an employee's question and the helpdesk's answers before and \
after the edit. Decide whether the edit changes what the employee is told to do, may do, or gets.

It is a change if a number, date, limit, condition or approval differs, if one answer says yes and \
the other no, if a rule is new or missing, or if the new answer contradicts itself. It is not a \
change if only the wording, the order, the citations, an extra detail that agrees with the other \
answer, or the offer to raise a ticket differs.

If it is a change, say what it is about and give the old and the new rule, each in a few words, \
such as "Notice for long leave", "14 days" and "21 days"."""


class AnswerDifference(BaseModel):
    is_changed: bool
    topic: str = Field(description="What the change is about, in a few words.")
    before: str = Field(description="The old rule, in a few words.")
    after: str = Field(description="The new rule, in a few words.")


@dataclass(frozen=True)
class ComparedAnswers:
    question: str
    before: CheckedAnswer
    after: CheckedAnswer
    difference: AnswerDifference

    def cites(self, change: ClauseChange) -> bool:
        return any(
            source.document == change.document and source.clause == change.clause
            for source in [*self.before.sources, *self.after.sources]
        )


@dataclass(frozen=True)
class NotCompared:
    question: str


@dataclass(frozen=True)
class AnswerComparer:
    agent: Agent
    model: ChatModel
    today: date

    async def compare_all_answers(
        self, questions: list[str], live_search: PoliciesSearch, edited_search: PoliciesSearch
    ) -> list[ComparedAnswers | NotCompared]:
        free_slots = asyncio.Semaphore(QUESTIONS_AT_ONCE)

        async def compare_one(question: str) -> ComparedAnswers | NotCompared:
            async with free_slots:
                for attempt in range(1, ATTEMPTS + 1):
                    try:
                        return await self._compare(question, live_search, edited_search)
                    except Exception as error:
                        logger.warning("%s: attempt %d failed: %.200s", question, attempt, error)
                    if attempt < ATTEMPTS:
                        await asyncio.sleep(SECONDS_BETWEEN_ATTEMPTS)
                # The other answers are still worth seeing, and this one is reported.
                return NotCompared(question)

        return await asyncio.gather(*(compare_one(question) for question in questions))

    async def _compare(
        self, question: str, live_search: PoliciesSearch, edited_search: PoliciesSearch
    ) -> ComparedAnswers:
        before = await self._ask(question, live_search)
        after = await self._ask(question, edited_search)
        difference = await self.model.ask_for(
            AnswerDifference,
            [
                SystemMessage(COMPARE_INSTRUCTIONS),
                HumanMessage(
                    f"Question: {question}\n\nBefore:\n{remove_citations(before.answer)}\n\n"
                    f"After:\n{remove_citations(after.answer)}"
                ),
            ],
        )
        return ComparedAnswers(question, before, after, difference)

    async def _ask(self, question: str, search: PoliciesSearch) -> CheckedAnswer:
        tool_record = ToolRecord()
        policies_search = create_policies_search_tool(search, tool_record)
        outcome = await self.agent.answer(
            question, [policies_search], self.today, remember_tool_call=lambda *_: None
        )
        if not isinstance(outcome, AgentAnswer):
            raise RuntimeError("The agent didn't finish its answer.")
        return remove_unsupported_citations(outcome.text, tool_record.passages)

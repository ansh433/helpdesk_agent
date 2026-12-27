"""An assistant without models, to test what surrounds it."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from helpdesk.access_tokens import Identity, issue_access_token
from helpdesk.chat.agent import AgentAnswer
from helpdesk.chat.assistant import HelpdeskAssistant
from helpdesk.chat.message_check import MessageCheck
from helpdesk.chat.redaction import create_redactor
from helpdesk.policy_search.tool import PolicySearchResults

SIGNING_KEY = "a-signing-key-only-for-these-tests"
VALID_TOKEN = issue_access_token(Identity("E102", "employee"), SIGNING_KEY, timedelta(hours=1))


class StandInChecker:
    def __init__(self, label="allowed", department="hr"):
        self.verdict = MessageCheck(label=label, department=department)
        self.checked_messages = []

    async def check(self, message):
        self.checked_messages.append(message)
        return self.verdict


class BrokenChecker:
    async def check(self, message):
        raise TimeoutError


class StandInAgent:
    tool_timeout_seconds = 1

    def __init__(self, outcome=AgentAnswer("Yes.", ()), ticket_title=None, corrected_text=""):
        self.outcome = outcome
        self.ticket_title = ticket_title
        self.corrected_text = corrected_text
        self.was_asked = False
        self.today = None
        self.ticket_reply = None
        self.reported_problems = None

    async def answer(self, question, tools, today, remember_tool_call):
        self.was_asked = True
        self.today = today
        [policies_search] = [tool for tool in tools if tool.name == "policies_search"]
        policies_search.invoke({"query": question})
        if self.ticket_title:
            [tickets_create] = [tool for tool in tools if tool.name == "tickets_create"]
            self.ticket_reply = await tickets_create.ainvoke(
                {"title": self.ticket_title, "description": "b", "department": "it"}
            )
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    async def correct_answer(self, answer, problems):
        self.reported_problems = problems
        return AgentAnswer(self.corrected_text, answer.conversation)


def create_stand_in_assistant(checker=None, agent=None, answer_checker=None, passages=()):
    return HelpdeskAssistant(
        message_checker=checker or StandInChecker(),
        agent=agent or StandInAgent(),
        answer_checker=answer_checker,
        redactor=create_redactor("hr@example.com"),
        policies_search=lambda query: PolicySearchResults(results=list(passages)),
        mcp_server_url="http://unused",
        company_timezone=ZoneInfo("Asia/Kolkata"),
        hr_email="hr@example.com",
    )

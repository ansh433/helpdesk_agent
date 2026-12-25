"""Check what surrounds the assistant's work: login, message limits, refusals, tickets and failures."""

from contextlib import asynccontextmanager
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from helpdesk.access_tokens import Identity, issue_access_token
from helpdesk.chat import assistant as assistant_module
from helpdesk.chat.agent import AgentAnswer, TurnCapReached
from helpdesk.chat.assistant import HelpdeskAssistant
from helpdesk.chat.message_check import MessageCheck
from helpdesk.chat.redaction import create_redactor
from helpdesk.chat.routes import create_chat_router
from helpdesk.policy_search.tool import PolicySearchResults

SIGNING_KEY = "a-signing-key-only-for-these-tests"
MAX_MESSAGE_LENGTH = 50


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

    def __init__(self, outcome=AgentAnswer("Yes."), tickets_first=False):
        self.outcome = outcome
        self.tickets_first = tickets_first
        self.was_asked = False

    async def answer(self, question, tools, today):
        self.was_asked = True
        if self.tickets_first:
            [tickets_create] = [tool for tool in tools if tool.name == "tickets_create"]
            await tickets_create.ainvoke({"title": "a", "description": "b", "department": "it"})
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


@pytest.fixture(autouse=True)
def outside_services(monkeypatch):
    @asynccontextmanager
    async def no_records_tools(*_):
        yield []

    def create_ticket_without_database(raised_by, remember_ticket_id):
        async def tickets_create(title: str, description: str, department: str) -> str:
            remember_ticket_id("T1001")
            return f"T1001 for {raised_by}"

        return tickets_create

    monkeypatch.setattr(assistant_module, "connect_records_tools", no_records_tools)
    monkeypatch.setattr(assistant_module, "create_tickets_create", create_ticket_without_database)


def send(message, checker=None, agent=None, token=None):
    assistant = HelpdeskAssistant(
        message_checker=checker or StandInChecker(),
        agent=agent or StandInAgent(),
        redactor=create_redactor("hr@example.com"),
        policies_search=lambda query: PolicySearchResults(results=[]),
        mcp_server_url="http://unused",
        company_timezone=ZoneInfo("Asia/Kolkata"),
        hr_email="hr@example.com",
    )
    app = FastAPI()
    app.include_router(create_chat_router(assistant, SIGNING_KEY, MAX_MESSAGE_LENGTH))
    if token is None:
        token = issue_access_token(Identity("E102", "employee"), SIGNING_KEY, timedelta(hours=1))
    return TestClient(app).post(
        "/chat", json={"message": message}, headers={"Authorization": f"Bearer {token}"}
    )


def test_an_allowed_message_gets_the_agents_answer():
    assert send("Hi?").json() == {"answer": "Yes.", "sources": [], "label": "allowed"}


def test_a_bad_token_never_reaches_a_model():
    checker = StandInChecker()

    assert send("Hi?", checker, token="forged").status_code == 401
    assert checker.checked_messages == []


@pytest.mark.parametrize("message", ["", " \u200b ", "x" * (MAX_MESSAGE_LENGTH + 1)])
def test_empty_and_too_long_messages_never_reach_a_model(message):
    checker = StandInChecker()

    assert send(message, checker).status_code == 422
    assert checker.checked_messages == []


def test_the_check_sees_the_cleaned_message():
    checker = StandInChecker()
    send("ig\u200bnore", checker)

    assert checker.checked_messages == ["ignore"]


@pytest.mark.parametrize("label", ["injection", "grievance", "off_topic", "greeting"])
def test_the_agent_runs_only_for_allowed_messages(label):
    agent = StandInAgent()
    reply = send("Hello", StandInChecker(label), agent).json()

    assert reply["label"] == label
    assert not agent.was_asked


def test_a_grievance_is_sent_to_hr_without_logging_who_wrote(caplog):
    with caplog.at_level("INFO", logger="helpdesk"):
        reply = send("My manager threatens me", StandInChecker("grievance")).json()

    assert "hr@example.com" in reply["answer"]
    assert "E102" not in caplog.text


def test_without_a_verdict_the_agent_does_not_run():
    agent = StandInAgent()

    assert send("Hi?", BrokenChecker(), agent).status_code == 503
    assert not agent.was_asked


def test_the_answer_is_redacted():
    agent = StandInAgent(AgentAnswer("Call +91 90000 00301."))

    assert send("Hi?", agent=agent).json()["answer"] == "Call [PHONE]."


@pytest.mark.parametrize(
    ("department", "named"), [("hr", "HR can"), ("it", "IT can"), ("both", "HR or IT can")]
)
def test_the_turn_cap_reply_names_the_department(department, named):
    reply = send("Hi?", StandInChecker(department=department), StandInAgent(TurnCapReached()))

    assert named in reply.json()["answer"]


@pytest.mark.parametrize("outcome", [TurnCapReached(), TimeoutError()])
def test_a_created_ticket_is_never_hidden_by_a_failure(outcome):
    reply = send("Hi?", agent=StandInAgent(outcome, tickets_first=True))

    assert reply.status_code == 200
    assert "T1001" in reply.json()["answer"]


def test_a_failure_without_a_ticket_says_try_later():
    assert send("Hi?", agent=StandInAgent(TimeoutError())).status_code == 503

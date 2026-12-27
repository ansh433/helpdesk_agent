"""Check what surrounds the assistant's work: login, message limits, refusals, tickets and failures."""

from datetime import UTC, date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from helpdesk.chat import assistant as assistant_module
from helpdesk.chat.agent import AgentAnswer, TurnCapReached
from helpdesk.chat.routes import create_chat_router
from tests.stand_in_assistant import (
    SIGNING_KEY,
    VALID_TOKEN,
    BrokenChecker,
    StandInAgent,
    StandInChecker,
    create_stand_in_assistant,
)

MAX_MESSAGE_LENGTH = 50


pytestmark = pytest.mark.usefixtures("outside_services")


def send(message, checker=None, agent=None, token=VALID_TOKEN):
    assistant = create_stand_in_assistant(checker, agent)
    app = FastAPI()
    app.include_router(create_chat_router(assistant, SIGNING_KEY, MAX_MESSAGE_LENGTH))
    return TestClient(app).post(
        "/chat", json={"message": message}, headers={"Authorization": f"Bearer {token}"}
    )


def test_an_allowed_message_gets_the_agents_answer(saved_trails):
    assert send("Hi?").json() == {
        "answer": "Yes.",
        "label": "allowed",
        "sources": [],
        "leave": [],
        "equipment": [],
        "created_tickets": [],
        "trail_id": str(saved_trails[0].trail_id),
    }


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


def test_everything_in_the_reply_is_redacted():
    agent = StandInAgent(
        AgentAnswer("Call +91 90000 00301.", ()), ticket_title="Call me on 90000 00102"
    )
    reply = send("Hi?", agent=agent).json()

    assert reply["answer"] == "Call [PHONE]."
    assert reply["created_tickets"] == [
        {"ticket_id": "T1001", "title": "Call me on [PHONE]", "department": "it", "status": "open"}
    ]


@pytest.mark.parametrize(
    ("department", "named"), [("hr", "HR can"), ("it", "IT can"), ("both", "HR or IT can")]
)
def test_the_turn_cap_reply_names_the_department(department, named):
    reply = send("Hi?", StandInChecker(department=department), StandInAgent(TurnCapReached()))

    assert named in reply.json()["answer"]


@pytest.mark.parametrize("outcome", [TurnCapReached(), TimeoutError()])
def test_a_created_ticket_is_never_hidden_by_a_failure(outcome):
    reply = send("Hi?", agent=StandInAgent(outcome, ticket_title="Broken screen"))

    assert reply.status_code == 200
    assert "T1001" in reply.json()["answer"]
    assert reply.json()["created_tickets"][0]["ticket_id"] == "T1001"


def test_a_failure_without_a_ticket_says_try_later():
    assert send("Hi?", agent=StandInAgent(TimeoutError())).status_code == 503


def test_a_ticket_is_raised_by_the_person_logged_in():
    agent = StandInAgent(ticket_title="Broken screen")
    send("Hi?", agent=agent)

    assert agent.ticket_reply == "T1001 for E102"


def test_today_is_the_companys_date_not_the_servers(monkeypatch):
    class LateEveningInUtc(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 24, 20, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(assistant_module, "datetime", LateEveningInUtc)
    agent = StandInAgent()
    send("Hi?", agent=agent)

    assert agent.today == date(2026, 12, 25)

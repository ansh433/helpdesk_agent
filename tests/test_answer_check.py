"""Check what happens to an answer after the second model call has judged it. How well it judges is
measured by the answer check test, with the real model."""

import asyncio
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from helpdesk.app import is_answer_check_on
from helpdesk.chat.agent import AgentAnswer
from helpdesk.chat.answer_check import AnswerCheck, AnswerChecker, StatementCheck
from helpdesk.chat.routes import create_chat_router
from helpdesk.policy_search.tool import PolicyPassage
from tests.stand_in_assistant import (
    SIGNING_KEY,
    VALID_TOKEN,
    StandInAgent,
    create_stand_in_assistant,
)

PASSAGE = PolicyPassage(document="Desk policy", section="1. Desks", text="1.1 One desk each.")
GOOD_ANSWER = "You get one desk [Desk policy, 1.1]."
BAD_ANSWER = "You get two desks [Desk policy, 1.1]."

pytestmark = pytest.mark.usefixtures("outside_services")


class StandInAnswerChecker:
    """Finds a problem in every answer except the good one."""

    def __init__(self):
        self.checked_answers = []

    async def find_unsupported_statements(self, question, tool_results, answer, today):
        self.checked_answers.append(answer)
        if answer == GOOD_ANSWER:
            return []
        return [StatementCheck(statement=answer, evidence="One desk each.", is_supported=False)]


class BrokenAnswerChecker:
    async def find_unsupported_statements(self, question, tool_results, answer, today):
        raise TimeoutError


def ask(answer_checker, agent, passages=(PASSAGE,)):
    assistant = create_stand_in_assistant(
        agent=agent, answer_checker=answer_checker, passages=passages
    )
    app = FastAPI()
    app.include_router(create_chat_router(assistant, SIGNING_KEY, max_message_length=50))
    return TestClient(app).post(
        "/chat",
        json={"message": "How many desks?"},
        headers={"Authorization": f"Bearer {VALID_TOKEN}"},
    )


def agent_that_says(first, then="", ticket_title=None):
    return StandInAgent(AgentAnswer(first, ()), ticket_title, corrected_text=then)


def test_a_supported_answer_is_sent_unchanged():
    agent = agent_that_says(GOOD_ANSWER)

    assert ask(StandInAnswerChecker(), agent).json()["answer"] == GOOD_ANSWER
    assert agent.reported_problems is None


def test_an_unsupported_answer_is_corrected_once():
    agent = agent_that_says(BAD_ANSWER, then=GOOD_ANSWER)

    assert ask(StandInAnswerChecker(), agent).json()["answer"] == GOOD_ANSWER
    assert agent.reported_problems == [f"{BAD_ANSWER} (found: One desk each.)"]


@pytest.mark.parametrize("second_answer", [BAD_ANSWER, ""])
def test_when_the_correction_fails_the_rules_are_quoted_instead(second_answer):
    reply = ask(StandInAnswerChecker(), agent_that_says(BAD_ANSWER, then=second_answer)).json()

    assert "two desks" not in reply["answer"]
    assert "quoted below" in reply["answer"]
    assert reply["sources"] == [
        {"document": "Desk policy", "clause": "1.1", "text": "One desk each."}
    ]


@pytest.mark.parametrize(
    ("first_answer", "second_answer", "result", "is_finished"),
    [
        (GOOD_ANSWER, "", "passed", True),
        (BAD_ANSWER, GOOD_ANSWER, "corrected", True),
        (BAD_ANSWER, BAD_ANSWER, "not_confirmed", False),
    ],
)
def test_the_trail_keeps_the_result(saved_trails, first_answer, second_answer, result, is_finished):
    ask(StandInAnswerChecker(), agent_that_says(first_answer, then=second_answer))

    [trail] = saved_trails
    assert (trail.answer_check, trail.is_finished) == (result, is_finished)


def test_without_a_cited_rule_nothing_is_promised():
    reply = ask(StandInAnswerChecker(), agent_that_says("Two desks.", then="Three.")).json()

    assert "quoted below" not in reply["answer"]
    assert reply["sources"] == []


def test_an_answer_that_is_replaced_still_names_the_ticket():
    agent = agent_that_says(BAD_ANSWER, then=BAD_ANSWER, ticket_title="A desk")

    assert "T1001" in ask(StandInAnswerChecker(), agent).json()["answer"]


def test_an_answer_that_could_not_be_checked_is_not_sent():
    assert ask(BrokenAnswerChecker(), agent_that_says(GOOD_ANSWER)).status_code == 503


def test_an_answer_without_policies_is_not_checked(saved_trails):
    checker = StandInAnswerChecker()

    assert ask(checker, agent_that_says("Hello."), passages=()).json()["answer"] == "Hello."
    assert checker.checked_answers == []
    assert saved_trails[0].answer_check is None


def test_the_check_can_be_switched_off():
    assert ask(None, agent_that_says(BAD_ANSWER)).json()["answer"] == BAD_ANSWER


@pytest.mark.parametrize(("setting", "is_on"), [("on", True), ("OFF", False)])
def test_the_setting_is_on_or_off(monkeypatch, setting, is_on):
    monkeypatch.setenv("ANSWER_CHECK", setting)

    assert is_answer_check_on() == is_on


def test_a_misspelled_setting_does_not_switch_the_check_off(monkeypatch):
    monkeypatch.setenv("ANSWER_CHECK", "true")

    with pytest.raises(ValueError, match="ANSWER_CHECK"):
        is_answer_check_on()


def test_only_unsupported_statements_are_returned():
    supported = StatementCheck(statement="a", evidence="a", is_supported=True)
    unsupported = StatementCheck(statement="b", evidence="nothing", is_supported=False)

    class ScriptedModel:
        async def ask_for(self, answer_type, messages):
            self.request = messages[-1].content
            return AnswerCheck(statements=[supported, unsupported])

    model = ScriptedModel()
    found = asyncio.run(
        AnswerChecker(model).find_unsupported_statements(
            "How many?", ["1.1 One."], "Two.", date(2026, 12, 25)
        )
    )

    assert found == [unsupported]
    assert all(text in model.request for text in ("How many?", "1.1 One.", "Two."))

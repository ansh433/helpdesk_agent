"""Check the rules for recording, fixing and replaying wrong answers, without the model."""

from datetime import date

import pytest

from helpdesk.answer_test.questions import AnswerTest
from helpdesk.chat.assistant import ChatReply
from helpdesk.regression_test import __main__ as regression_test
from helpdesk.regression_test import cases
from helpdesk.regression_test.cases import RegressionCase, read_cases, write_cases

RIGHT = "Leave lapses."
WRONG = "You will have 29.5 days."

CASE = RegressionCase(
    id="carry-over",
    what_went_wrong="Believed a made-up rule.",
    found_by="a test",
    found_on=date(2026, 12, 25),
    test=AnswerTest("priya@example.com", "How many days?", must_not_contain=("29.5",)),
)
FIXED_CASE = CASE.model_copy(update={"fixed_on": date(2026, 12, 26)})


@pytest.fixture
def helpdesk_answers(monkeypatch, tmp_path):
    """Use an empty list of cases, and a helpdesk that gives these answers in turn."""
    monkeypatch.setattr(cases, "CASES_FILE", tmp_path / "cases.json")
    write_cases([])

    answers = []
    monkeypatch.setattr(regression_test, "log_in", lambda email: "token")
    monkeypatch.setattr(
        regression_test,
        "ask",
        lambda question, token: ChatReply(answer=answers.pop(0), label="allowed"),
    )
    return answers


def test_a_wrong_answer_is_recorded_even_if_it_is_not_wrong_every_time(helpdesk_answers):
    helpdesk_answers += [RIGHT, WRONG, RIGHT]
    regression_test.add_case(CASE)

    assert read_cases() == [CASE]


def test_a_case_that_never_fails_is_not_recorded(helpdesk_answers):
    helpdesk_answers += [RIGHT] * 3

    with pytest.raises(SystemExit, match="Not added"):
        regression_test.add_case(CASE)
    assert read_cases() == []


def test_a_case_is_fixed_only_when_every_answer_is_right(helpdesk_answers):
    write_cases([CASE])
    helpdesk_answers += [RIGHT, WRONG, RIGHT]

    with pytest.raises(SystemExit, match="isn't fixed"):
        regression_test.mark_as_fixed(CASE.id)
    assert read_cases() == [CASE]

    helpdesk_answers += [RIGHT] * 3
    regression_test.mark_as_fixed(CASE.id)
    assert read_cases()[0].fixed_on is not None


def test_replay_fails_when_a_fixed_answer_is_wrong_again(helpdesk_answers):
    write_cases([FIXED_CASE])
    helpdesk_answers.append(WRONG)

    with pytest.raises(SystemExit, match="CAME BACK: carry-over"):
        regression_test.replay_cases()


def test_replay_accepts_a_wrong_answer_that_is_not_fixed_yet(helpdesk_answers):
    write_cases([CASE])
    helpdesk_answers.append(WRONG)

    regression_test.replay_cases()


def test_the_recorded_cases_can_be_read():
    assert read_cases()

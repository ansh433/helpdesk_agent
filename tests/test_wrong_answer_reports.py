"""Check who sees a reported answer, and what may become a saved test."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import httpx2
import psycopg
import pytest

from helpdesk.answer_test.problems import find_problems
from helpdesk.answer_trails.trail import AnswerTrail, ToolStep
from helpdesk.chat.assistant import ChatReply
from helpdesk.chat.redaction import create_redactor
from helpdesk.regression_test import __main__ as regression_test
from helpdesk.regression_test import cases
from helpdesk.regression_test.cases import read_cases, write_cases
from helpdesk.wrong_answer_reports.report import WrongAnswerReport, create_test
from helpdesk.wrong_answer_reports.reviewer import (
    Reviewer,
    choose_reviewer,
    show_trail_to_reviewer,
)
from helpdesk.wrong_answer_reports.saved_test import find_objection
from tests.running_services import log_in, needs_running_services

REDACTOR = create_redactor("hr@example.com")
EMPLOYEE_NAMES_AND_IDS = {"E102", "Priya", "Nair"}


def create_trail(*tools, department="hr", asked_by="E102"):
    return AnswerTrail(
        trail_id=uuid4(),
        answered_at=datetime.now(UTC),
        asked_by=asked_by,
        label="allowed",
        department=department,
        had_invisible_chars=False,
        steps=[ToolStep(tool=tool, result="returned", arguments={"a": 1}) for tool in tools],
        is_finished=True,
        cited_clauses=[],
        removed_citation_count=0,
        hid_private_details=False,
        question="How many days next year?",
        answer="You will have 29.5 days.",
        removed_citations=[],
    )


@pytest.mark.parametrize(
    ("tools", "department", "team"),
    [
        ([], "hr", "hr"),
        (["policies_search"], "it", "it"),
        (["policies_search"], "both", "hr"),
        (["policies_search", "leave_get_balance"], "hr", "hr"),
        (["assets_get_assigned"], "it", "it"),
        # The records decide, even if the first check named the other department.
        (["leave_get_balance"], "it", "hr"),
        (["assets_get_assigned", "tickets_create"], "hr", "it"),
    ],
)
def test_a_report_goes_to_a_team_that_may_see_every_record_in_it(tools, department, team):
    trail = create_trail(*tools, department=department)

    assert choose_reviewer(trail) == Reviewer(team, can_read_text=True)
    assert show_trail_to_reviewer(trail) == trail


@pytest.mark.parametrize(
    "tools", [["leave_get_balance", "assets_get_assigned"], ["payslips_get_latest"]]
)
def test_the_text_is_withheld_when_no_team_may_see_all_of_it(tools):
    trail = create_trail(*tools)
    shown = show_trail_to_reviewer(trail)

    assert choose_reviewer(trail) == Reviewer("hr", can_read_text=False)
    assert (shown.question, shown.answer, shown.steps[0].arguments) == (None, None, None)


def object_to(question="How many days?", must_say="", must_not_say="", trail=None):
    test = create_test("employee", question, must_say, must_not_say)
    return find_objection(test, trail or create_trail(), REDACTOR, EMPLOYEE_NAMES_AND_IDS)


@pytest.mark.parametrize(
    "phrases", [{"must_say": "lapses"}, {"must_not_say": "29.5"}, {"must_say": "doesn’t"}]
)
def test_a_test_that_catches_the_reported_answer_is_accepted(phrases):
    assert object_to(**phrases) is None


@pytest.mark.parametrize(
    ("test", "objection"),
    [
        ({}, "Say what a right answer must say"),
        ({"must_say": "29.5"}, "would pass this test"),
        ({"question": "Does priya have leave?", "must_say": "lapses"}, "who it is about (Priya)"),
        ({"must_not_say": "E102"}, "who it is about (E102)"),
        ({"question": "Is 90000 00102 mine?", "must_say": "no"}, "Leave out private details"),
    ],
)
def test_a_test_that_is_useless_or_private_is_refused(test, objection):
    assert objection in object_to(**test)


def test_a_withheld_answer_cannot_be_guessed_through_the_check():
    withheld = show_trail_to_reviewer(create_trail("leave_get_balance", "assets_get_assigned"))

    assert object_to(must_say="29.5", trail=withheld) is None
    assert object_to(must_say="30.5", trail=withheld) is None


def test_a_phrase_typed_on_a_phone_matches_an_answer():
    test = create_test("employee", "Can I?", "doesn’t", "")

    assert find_problems(test, ChatReply(answer="It doesn't.", label="allowed")) == []


def test_confirmed_reports_are_added_once_and_without_the_reporter(monkeypatch, tmp_path):
    report = WrongAnswerReport(
        trail=create_trail(),
        reporter_name="Priya Nair",
        reporter_role="employee",
        reason="I only get 18 days",
        reported_at=datetime.now(UTC),
        status="confirmed",
        saved_test=create_test("employee", "Does leave carry over?", "lapses", "29.5"),
    )
    monkeypatch.setattr(cases, "CASES_FILE", tmp_path / "cases.json")
    monkeypatch.setattr(regression_test, "read_confirmed_reports", lambda: [report])
    write_cases([])

    regression_test.import_confirmed_reports()
    regression_test.import_confirmed_reports()

    [case] = read_cases()
    assert (case.test, case.fixed_on) == (report.saved_test, None)
    saved_text = cases.CASES_FILE.read_text()
    for private_text in ("Nair", "E102", "18 days", "You will have"):
        assert private_text not in saved_text


@pytest.fixture
def save_trail_for_test():
    """Save a trail for the running app, and remove it and its report afterwards."""
    trail_ids = []

    def save(trail):
        trail_ids.append(trail.trail_id)
        with psycopg.connect(os.environ["OWNER_DATABASE_URL"]) as connection:
            connection.execute(
                "INSERT INTO answer_trails (trail_id, asked_by, answered_at, trail)"
                " VALUES (%s, %s, %s, %s)",
                [trail.trail_id, trail.asked_by, trail.answered_at, trail.model_dump_json()],
            )
        return str(trail.trail_id)

    yield save
    with psycopg.connect(os.environ["OWNER_DATABASE_URL"]) as connection:
        for table in ("wrong_answer_reports", "answer_trails"):
            connection.execute(f"DELETE FROM {table} WHERE trail_id = ANY(%s)", [trail_ids])


def send(name, method, path, body=None):
    headers = {"Authorization": f"Bearer {log_in(f'{name}@example.com')}"}
    return httpx2.request(method, os.environ["APP_URL"] + path, headers=headers, json=body)


def listed_reports(name):
    reports = send(name, "GET", "/wrong-answer-reports").json()
    return {report["trail"]["trail_id"]: report for report in reports}


@needs_running_services
def test_a_report_is_reviewed_once_and_only_by_its_team(save_trail_for_test):
    trail_id = save_trail_for_test(create_trail("leave_get_balance"))
    report = {"trail_id": trail_id, "reason": "Call me on 90000 00102"}
    saved_test = {"question": "Does leave carry over?", "must_say": "lapses"}

    assert send("vikram", "POST", "/wrong-answer-reports", report).status_code == 404
    assert send("rahul", "GET", f"/answer-trails/{trail_id}/reviewer").status_code == 404
    assert send("priya", "GET", f"/answer-trails/{trail_id}/reviewer").json()["team"] == "hr"
    assert send("priya", "POST", "/wrong-answer-reports", report).status_code == 201
    assert send("priya", "POST", "/wrong-answer-reports", report).status_code == 409

    assert send("priya", "GET", "/wrong-answer-reports").status_code == 403
    assert trail_id not in listed_reports("sara")
    assert listed_reports("rahul")[trail_id]["reason"] == "Call me on [PHONE]"

    confirm, dismiss = (f"/wrong-answer-reports/{trail_id}/{it}" for it in ("confirm", "dismiss"))
    assert send("priya", "POST", dismiss).status_code == 403
    assert send("sara", "POST", dismiss).status_code == 404
    assert send("rahul", "POST", confirm, {"question": "How many?"}).status_code == 422
    assert send("rahul", "POST", confirm, saved_test).json()["status"] == "confirmed"
    assert send("rahul", "POST", dismiss).status_code == 409
    assert listed_reports("rahul")[trail_id]["saved_test"]["must_contain"] == ["lapses"]


@needs_running_services
def test_hr_reviews_a_mixed_answer_without_its_text(save_trail_for_test):
    trail_id = save_trail_for_test(create_trail("leave_get_balance", "assets_get_assigned"))
    send("priya", "POST", "/wrong-answer-reports", {"trail_id": trail_id})

    assert trail_id not in listed_reports("sara")
    assert listed_reports("rahul")[trail_id]["trail"]["answer"] is None


@needs_running_services
def test_the_mcp_database_user_cannot_read_reports():
    with psycopg.connect() as connection, pytest.raises(psycopg.errors.InsufficientPrivilege):
        connection.execute("SELECT 1 FROM wrong_answer_reports")

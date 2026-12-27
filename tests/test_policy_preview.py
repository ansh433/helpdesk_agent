"""Check what a preview shows and what goes live, with stand-ins for the models."""

import asyncio
import os
from dataclasses import replace
from datetime import date

import psycopg
import pytest

from helpdesk.chat.citations import CheckedAnswer, Source
from helpdesk.chat.redaction import create_redactor
from helpdesk.policy_preview import __main__ as policy_preview
from helpdesk.policy_preview import answer_changes
from helpdesk.policy_preview.answer_changes import (
    AnswerComparer,
    AnswerDifference,
    ComparedAnswers,
    NotCompared,
)
from helpdesk.policy_preview.clause_changes import ClauseChange, find_clause_changes
from helpdesk.policy_search import index
from helpdesk.policy_search.index import read_live_sections, replace_index_if_changed
from helpdesk.policy_search.sections import PolicySection
from helpdesk.policy_search.tool import PolicyPassage, PolicySearchResults
from tests.test_policy_search import create_stand_in_embedder

NOTICE = PolicySection("Leave policy", "3. Notice", "3.1 Ask 14 days early.\n\n3.2 Tell your manager.")
DAMAGE = PolicySection("Laptop policy", "2. Damage", "2.1 Report it.")
EDITED_NOTICE = replace(NOTICE, text=NOTICE.text.replace("14", "4"))
NOTICE_CHANGE = ClauseChange(
    "Leave policy", "3. Notice", "3.1", "Ask 14 days early.", "Ask 4 days early."
)


def test_only_the_edited_clause_is_shown():
    assert find_clause_changes([NOTICE, DAMAGE], [EDITED_NOTICE, DAMAGE]) == [NOTICE_CHANGE]


def test_new_removed_and_repeated_clauses_are_shown():
    repeated = replace(DAMAGE, text=DAMAGE.text + "\n\n2.1 Pay for it.")
    [added] = find_clause_changes([DAMAGE], [DAMAGE, NOTICE])[:1]
    [removed] = find_clause_changes([DAMAGE, NOTICE], [DAMAGE])[:1]
    [number_used_twice] = find_clause_changes([DAMAGE], [repeated])

    assert (added.before, added.after) == ("", "Ask 14 days early.")
    assert (removed.before, removed.after) == ("Ask 14 days early.", "")
    assert number_used_twice.after == "Report it.\nPay for it."


def test_an_edit_outside_the_clauses_is_shown_too():
    [change] = find_clause_changes([DAMAGE], [replace(DAMAGE, text="Read first:\n\n2.1 Report it.")])

    assert change.after.startswith("Read first:")


def test_an_edited_scope_is_shown_once_and_affects_the_whole_document():
    sections = [NOTICE, replace(NOTICE, section="4. Holidays")]
    edited = [replace(section, scope="Only after 80 days.") for section in sections]
    changes = find_clause_changes(sections, edited)

    def search(_):
        return PolicySearchResults(
            results=[PolicyPassage(document=NOTICE.document, section="4. Holidays", text="")]
        )

    assert changes == [ClauseChange(NOTICE.document, "Scope", "", "", "Only after 80 days.")]
    assert policy_preview.is_about_an_edited_section("Holidays?", changes, [search])


def compare_answers(is_changed, cited_clause="3.1"):
    source = Source(document="Leave policy", clause=cited_clause, text="")
    return ComparedAnswers(
        "How early?",
        CheckedAnswer("14 days", [source], []),
        CheckedAnswer("4 days, call 90000 00301", [source], []),
        AnswerDifference(is_changed=is_changed, topic="Notice", before="14 days", after="4 days"),
    )


def print_changes(capsys, *compared):
    policy_preview.print_answer_changes(list(compared), [NOTICE_CHANGE], create_redactor(""))
    return capsys.readouterr().out


def test_a_changed_answer_is_shown_without_private_details(capsys):
    printed = print_changes(capsys, compare_answers(is_changed=True))

    assert "Notice: 14 days  ->  4 days" in printed
    assert "00301" not in printed
    assert "NO CHANGED ANSWER" not in printed


@pytest.mark.parametrize(
    "compared", [compare_answers(is_changed=False), compare_answers(is_changed=True, cited_clause="9.9")]
)
def test_an_edit_that_no_changed_answer_shows_is_pointed_out(capsys, compared):
    assert "NO CHANGED ANSWER SHOWS THESE EDITS" in print_changes(capsys, compared)


def test_a_question_that_could_not_be_asked_is_reported(capsys, monkeypatch):
    monkeypatch.setattr(answer_changes, "SECONDS_BETWEEN_ATTEMPTS", 0)

    class BrokenAgent:
        async def answer(self, *_):
            raise TimeoutError

    comparer = AnswerComparer(BrokenAgent(), model=None, today=date(2026, 12, 27))
    compared = asyncio.run(comparer.compare_all_answers(["How early?"], None, None))

    assert compared == [NotCompared("How early?")]
    assert "COULD NOT BE ASKED" in print_changes(capsys, *compared)


@pytest.mark.parametrize(
    ("typed", "is_approved"), [("y", True), ("YES ", True), ("", False), ("n", False), ("ok", False)]
)
def test_only_a_clear_yes_approves(typed, is_approved):
    assert policy_preview.is_approved_by_a_person(lambda _: typed) is is_approved


def test_a_script_cannot_approve():
    def nobody_there(_):
        raise EOFError

    assert not policy_preview.is_approved_by_a_person(nobody_there)


needs_database = pytest.mark.skipif(
    "OWNER_DATABASE_URL" not in os.environ,
    reason="needs the database: docker compose run --build --rm tests",
)


@pytest.fixture
def live_connection(monkeypatch):
    """The live index holds NOTICE and DAMAGE, and every change is rolled back."""
    with psycopg.connect(os.environ["OWNER_DATABASE_URL"]) as connection:

        class SameConnection:
            def __enter__(self):
                return connection

            def __exit__(self, *_):
                pass

        connection.execute("DELETE FROM policy_sections")
        monkeypatch.setattr(index.psycopg, "connect", SameConnection)
        monkeypatch.setattr(index, "create_policy_embedder", lambda _: create_stand_in_embedder())
        monkeypatch.setenv("EMBEDDING_MODEL", "stand-in")
        yield connection
        connection.rollback()


@needs_database
def test_an_edited_policy_does_not_go_live_by_restarting(live_connection, monkeypatch, capsys):
    monkeypatch.setattr(index, "read_policy_sections", lambda: [NOTICE, DAMAGE])
    index.main()
    assert set(read_live_sections(live_connection)) == {NOTICE, DAMAGE}

    monkeypatch.setattr(index, "read_policy_sections", lambda: [EDITED_NOTICE, DAMAGE])
    index.main()
    assert set(read_live_sections(live_connection)) == {NOTICE, DAMAGE}
    assert "NOT live" in capsys.readouterr().out


@needs_database
def test_the_preview_leaves_the_live_policies_alone(live_connection):
    embedder = create_stand_in_embedder()
    replace_index_if_changed(live_connection, [NOTICE, DAMAGE], embedder)
    policy_preview.index_only_for_preview(live_connection, [EDITED_NOTICE, DAMAGE], embedder)

    live = live_connection.execute("SELECT section_text FROM public.policy_sections").fetchall()
    assert set(read_live_sections(live_connection)) == {EDITED_NOTICE, DAMAGE}
    assert {text for (text,) in live} == {NOTICE.text, DAMAGE.text}


@needs_database
def test_approving_makes_the_previewed_policies_live(live_connection):
    embedder = create_stand_in_embedder()
    replace_index_if_changed(live_connection, [NOTICE, DAMAGE], embedder)
    policy_preview.index_only_for_preview(live_connection, [EDITED_NOTICE, DAMAGE], embedder)
    policy_preview.make_previewed_policies_live(live_connection)

    live_connection.execute("DROP TABLE pg_temp.policy_sections")
    assert set(read_live_sections(live_connection)) == {EDITED_NOTICE, DAMAGE}

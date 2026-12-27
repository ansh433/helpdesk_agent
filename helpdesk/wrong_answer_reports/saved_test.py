"""Check a test before it is saved. It ends up in the repository, where every developer can read it."""

import re

from helpdesk.answer_test.problems import find_problems
from helpdesk.answer_test.questions import AnswerTest
from helpdesk.answer_trails.trail import AnswerTrail
from helpdesk.chat.assistant import ChatReply
from helpdesk.chat.redaction import Redactor


def find_objection(
    test: AnswerTest, trail: AnswerTrail, redactor: Redactor, employee_names_and_ids: set[str]
) -> str | None:
    """Why this test can't be saved, for the reviewer to read, or None if it can.

    `trail` is what the reviewer may see of the reported answer.
    """
    if not (test.must_contain or test.must_not_contain):
        return "Say what a right answer must say, or what it must not say."

    text = "\n".join([test.question, *test.must_contain, *test.must_not_contain])
    named = sorted(
        word
        for word in employee_names_and_ids
        if re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE)
    )
    if named:
        return f"Leave out who it is about ({', '.join(named)}). Developers can read saved tests."
    if redactor.redact(text) != text:
        return "Leave out private details, such as phone numbers and email addresses."

    # Saying whether it would pass would reveal what a withheld answer says.
    if trail.answer is None:
        return None
    reported_reply = ChatReply(answer=trail.answer, label=trail.label, sources=trail.cited_clauses)
    if not find_problems(test, reported_reply):
        return "The reported answer would pass this test, so it wouldn't catch the mistake."
    return None

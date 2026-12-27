"""An answer that an employee says is wrong, and what the team that reviewed it decided."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from helpdesk.access_tokens import Role
from helpdesk.answer_test.questions import EMPLOYEE, HR, IT, AnswerTest
from helpdesk.answer_trails.trail import AnswerTrail

ReportStatus = Literal["open", "confirmed", "dismissed"]

# A saved test never says who reported the answer. It is asked as a made-up person with their role.
TEST_ACCOUNTS: dict[Role, str] = {"employee": EMPLOYEE, "hr": HR, "it": IT}


class WrongAnswerReport(BaseModel):
    """`trail` says which answer it is about. There is at most one report for each answer."""

    trail: AnswerTrail
    reporter_name: str
    reporter_role: Role
    reason: str
    reported_at: datetime
    status: ReportStatus
    # Only for a confirmed report.
    saved_test: AnswerTest | None


def create_test(
    reporter_role: Role, question: str, must_say: str, must_not_say: str
) -> AnswerTest:
    return AnswerTest(
        asked_by=TEST_ACCOUNTS[reporter_role],
        question=question,
        must_contain=(use_plain_apostrophes(must_say),) if must_say else (),
        must_not_contain=(use_plain_apostrophes(must_not_say),) if must_not_say else (),
    )


def use_plain_apostrophes(phrase: str) -> str:
    """Phones type curly ones, but answers are checked with plain ones."""
    return phrase.replace("’", "'")

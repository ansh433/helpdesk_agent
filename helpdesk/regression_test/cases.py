"""The list of wrong answers that were found once, kept in regressions/cases.json."""

from datetime import date
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from helpdesk.answer_test.questions import AnswerTest

CASES_FILE = Path(__file__).parents[2] / "regressions" / "cases.json"


class RegressionCase(BaseModel):
    id: str
    what_went_wrong: str
    found_by: str
    found_on: date
    # Empty while the wrong answer is known but not fixed yet.
    fixed_on: date | None = None
    test: AnswerTest


CASE_LIST = TypeAdapter(list[RegressionCase])


def read_cases() -> list[RegressionCase]:
    cases = CASE_LIST.validate_json(CASES_FILE.read_bytes())
    ids = [case.id for case in cases]
    if repeated_ids := {case_id for case_id in ids if ids.count(case_id) > 1}:
        raise ValueError(f"{CASES_FILE.name} has more than one case called {repeated_ids}.")
    return cases


def write_cases(cases: list[RegressionCase]) -> None:
    cases_json = CASE_LIST.dump_json(cases, indent=2, exclude_defaults=True, ensure_ascii=False)
    CASES_FILE.write_bytes(cases_json + b"\n")

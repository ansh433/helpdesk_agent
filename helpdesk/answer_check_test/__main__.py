"""Measure the answer check with the real model: mistakes it finds, and right answers it rejects."""

import argparse
import asyncio
import os
import statistics
import sys
import time
from dataclasses import dataclass
from datetime import date

from helpdesk.answer_check_test.answers import RIGHT_ANSWERS, WRONG_ANSWERS, AnswerToCheck
from helpdesk.chat.answer_check import AnswerChecker, StatementCheck
from helpdesk.chat.models import create_chat_model
from helpdesk.model_providers import MissingApiKey
from helpdesk.policy_search.sections import read_policy_sections
from helpdesk.policy_search.tool import PolicyPassage, PolicySearchResults

# Fixed, so "next Monday" means the same in every run.
TODAY = date(2026, 12, 24)
# Spread out, so that a run isn't refused for asking too much at once.
DEFAULT_CALLS_PER_MINUTE = 14


@dataclass(frozen=True)
class CheckedCase:
    case: AnswerToCheck
    unsupported: list[StatementCheck]
    seconds: float


@dataclass(frozen=True)
class FailedCase:
    case: AnswerToCheck
    error: Exception


async def check_all_answers(
    checker: AnswerChecker, cases: list[AnswerToCheck], calls_per_minute: int
) -> list[CheckedCase | FailedCase]:
    async def check_after(delay_seconds: float, case: AnswerToCheck) -> CheckedCase | FailedCase:
        await asyncio.sleep(delay_seconds)
        started_at = time.monotonic()
        try:
            unsupported = await checker.find_unsupported_statements(
                case.question, tool_results_for(case), case.answer, TODAY
            )
        except Exception as error:
            # One slow call shouldn't throw away the minutes spent on the others.
            return FailedCase(case, error)
        return CheckedCase(case, unsupported, time.monotonic() - started_at)

    return await asyncio.gather(
        *(
            check_after(position * 60 / calls_per_minute, case)
            for position, case in enumerate(cases)
        )
    )


def tool_results_for(case: AnswerToCheck) -> list[str]:
    """The same text the agent gets from policy search and the leave tool."""
    passages = [
        PolicyPassage(
            document=section.document,
            section=section.section,
            text=section.text,
            applies_to=section.scope or None,
        )
        for document, section_number in case.found_sections
        for section in read_policy_sections()
        if section.document == document and section.section.startswith(f"{section_number}. ")
    ]
    if len(passages) != len(case.found_sections):
        raise ValueError(f'"{case.question}" names a section that no policy has')
    found = PolicySearchResults(results=passages).model_dump_json(exclude_none=True)
    return [found, case.employee_record] if case.employee_record else [found]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=1, help="check every answer this many times")
    parser.add_argument("--calls-per-minute", type=int, default=DEFAULT_CALLS_PER_MINUTE)
    options = parser.parse_args()

    model = os.environ["ANSWER_CHECK_MODEL"]
    try:
        checker = AnswerChecker(
            create_chat_model(model, float(os.environ["MODEL_TIMEOUT_SECONDS"]))
        )
    except MissingApiKey as error:
        sys.exit(f"Answer check test not run. {error}")

    cases = (WRONG_ANSWERS + RIGHT_ANSWERS) * options.repeat
    results = asyncio.run(check_all_answers(checker, cases, options.calls_per_minute))
    checked = [result for result in results if isinstance(result, CheckedCase)]
    failed = [result for result in results if isinstance(result, FailedCase)]
    if not checked:
        sys.exit(f"Answer check test not run. {failed[0].error!r}")
    wrong = [result for result in checked if result.case in WRONG_ANSWERS]
    right = [result for result in checked if result.case in RIGHT_ANSWERS]
    missed = [result for result in wrong if not result.unsupported]
    rejected = [result for result in right if result.unsupported]

    for title, listed in (("Mistakes missed", missed), ("Right answers rejected", rejected)):
        print(f"\n=== {title}")
        for result in listed:
            print(f"\n{result.case.question}\n   {result.case.answer}")
            for check in result.unsupported:
                print(f"   objection: {check.statement} (found: {check.evidence})")

    print(
        f"\nSCORE  {model}  mistakes found: {len(wrong) - len(missed)}/{len(wrong)}"
        f"  right answers rejected: {len(rejected)}/{len(right)}"
        f"  typical wait: {statistics.median(result.seconds for result in checked):.1f}s"
        f"  not checked: {len(failed)}"
    )
    for result in failed:
        print(f"NOT CHECKED  {result.case.question} ({result.error!r:.200})")


if __name__ == "__main__":
    main()

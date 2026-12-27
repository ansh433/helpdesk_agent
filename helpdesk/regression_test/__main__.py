"""Keep a wrong answer from coming back, using the running helpdesk and the real model.

1. add     records a wrong answer. It is kept only if the helpdesk really gives it.
2. fixed   marks it as fixed. It is accepted only if every answer is now right.
3. replay  asks every recorded question again. It fails if a fixed one is wrong again.
4. import  adds the tests that HR and IT saved for answers that employees reported.

A bug that shows without the model belongs in tests/ instead, where checking it is free.
"""

import argparse
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from typing import get_args

from helpdesk.answer_test.problems import find_problems
from helpdesk.answer_test.questions import EMPLOYEE, AnswerTest
from helpdesk.answer_test.running_helpdesk import ask, log_in
from helpdesk.chat.assistant import ChatReply
from helpdesk.chat.message_check import Label
from helpdesk.regression_test.cases import RegressionCase, read_cases, write_cases
from helpdesk.wrong_answer_reports.report import WrongAnswerReport
from helpdesk.wrong_answer_reports.store import read_confirmed_reports

# Low, so that a run stays within the model provider's calls per minute.
QUESTIONS_AT_ONCE = 2
# Wording varies between runs, so one answer proves neither a bug nor its fix.
ANSWERS_TO_BE_SURE = 3


@dataclass(frozen=True)
class ReplayedCase:
    case: RegressionCase
    reply: ChatReply
    problems: list[str]


def main() -> None:
    options = read_options()
    match options.command:
        case "add":
            add_case(create_case(options))
        case "fixed":
            mark_as_fixed(options.id)
        case "import":
            import_confirmed_reports()
        case _:
            replay_cases()


def replay_cases() -> None:
    replayed_cases = ask_and_check(read_cases())
    fixed = [replayed for replayed in replayed_cases if replayed.case.fixed_on]
    still_open = [replayed for replayed in replayed_cases if not replayed.case.fixed_on]

    print("=== Fixed: must stay right")
    print_replayed_cases(fixed)
    print("\n=== Known and not fixed yet: don't count as failures")
    print_replayed_cases(still_open)

    came_back = [replayed.case.id for replayed in fixed if replayed.problems]
    now_right = [replayed.case.id for replayed in still_open if not replayed.problems]
    print(f"\nSCORE  fixed and still right: {len(fixed) - len(came_back)}/{len(fixed)}")
    if now_right:
        print(f"Right this time, so check with \"fixed\": {', '.join(now_right)}")
    if came_back:
        sys.exit(f"CAME BACK: {', '.join(came_back)}")


def add_case(new_case: RegressionCase) -> None:
    cases = read_cases()
    if new_case.id in {case.id for case in cases}:
        sys.exit(f"There is already a case called {new_case.id}.")

    replayed_cases = ask_and_check([new_case] * ANSWERS_TO_BE_SURE)
    print_replayed_cases(replayed_cases)
    wrong_count = sum(bool(replayed.problems) for replayed in replayed_cases)
    if wrong_count == 0:
        sys.exit("\nNot added: every answer passed. Make the checks describe what was wrong.")

    write_cases([*cases, new_case])
    print(f"\nAdded {new_case.id}: wrong in {wrong_count} of {ANSWERS_TO_BE_SURE} answers.")


def mark_as_fixed(case_id: str) -> None:
    cases = read_cases()
    case = next((case for case in cases if case.id == case_id), None)
    if case is None:
        sys.exit(f"There is no case called {case_id}.")

    replayed_cases = ask_and_check([case] * ANSWERS_TO_BE_SURE)
    print_replayed_cases(replayed_cases)
    if any(replayed.problems for replayed in replayed_cases):
        sys.exit(f"\n{case_id} isn't fixed: not every answer was right.")

    fixed_case = case.model_copy(update={"fixed_on": date.today()})
    write_cases([fixed_case if case.id == case_id else case for case in cases])
    print(f"\nMarked {case_id} as fixed. From now on, replay fails if it comes back.")


def import_confirmed_reports() -> None:
    """These aren't asked first: a person already confirmed that the answer was wrong."""
    cases = read_cases()
    known_ids = {case.id for case in cases}
    reported_cases = [create_reported_case(report) for report in read_confirmed_reports()]
    new_cases = [case for case in reported_cases if case.id not in known_ids]
    if not new_cases:
        print("No new confirmed reports.")
        return

    write_cases([*cases, *new_cases])
    for case in new_cases:
        print(f"Added {case.id}: {case.test.question}")
    print("Check the new cases in regressions/cases.json, then commit them.")


def create_reported_case(report: WrongAnswerReport) -> RegressionCase:
    """Leaves out who reported it and why, because the file is part of the repository."""
    return RegressionCase(
        # Lets HR and IT find the report again, without telling anyone else about it.
        id=f"report-{str(report.trail.trail_id)[:8]}",
        what_went_wrong="An employee reported the answer, and the team in charge confirmed it.",
        found_by="employee report",
        found_on=report.reported_at.date(),
        test=report.saved_test,
    )


def ask_and_check(cases: list[RegressionCase]) -> list[ReplayedCase]:
    tokens = {email: log_in(email) for email in {case.test.asked_by for case in cases}}

    def ask_one(case: RegressionCase) -> ReplayedCase:
        reply = ask(case.test.question, tokens[case.test.asked_by])
        return ReplayedCase(case, reply, find_problems(case.test, reply))

    with ThreadPoolExecutor(QUESTIONS_AT_ONCE) as executor:
        return list(executor.map(ask_one, cases))


def print_replayed_cases(replayed_cases: Iterable[ReplayedCase]) -> None:
    for replayed in replayed_cases:
        verdict = "WRONG: " + "; ".join(replayed.problems) if replayed.problems else "ok"
        test = replayed.case.test
        print(f"\n{replayed.case.id} ({test.asked_by}): {test.question}")
        print(f"   {verdict}")
        print(f"   [{replayed.reply.label}] {replayed.reply.answer}")


def create_case(options: argparse.Namespace) -> RegressionCase:
    return RegressionCase(
        id=options.id,
        what_went_wrong=options.what_went_wrong,
        found_by=options.found_by,
        found_on=date.today(),
        test=AnswerTest(
            asked_by=options.asked_by,
            question=options.question,
            expected_label=options.label,
            must_contain=tuple(options.must_contain),
            must_not_contain=tuple(options.must_not_contain),
            must_cite=tuple(options.must_cite),
        ),
    )


def read_options() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="regression_test",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("replay", help="ask every recorded question again (the default)")

    add = commands.add_parser("add", help="record a wrong answer")
    add.add_argument("id", help="short name, such as vpn-phone-in-words")
    add.add_argument("--question", required=True)
    add.add_argument("--what-went-wrong", required=True)
    add.add_argument("--found-by", required=True, help="a person or a test")
    add.add_argument("--asked-by", default=EMPLOYEE, help="email of a demo account")
    add.add_argument("--label", choices=get_args(Label), default="allowed")
    add.add_argument("--must-contain", action="append", default=[], metavar="TEXT")
    add.add_argument("--must-not-contain", action="append", default=[], metavar="TEXT")
    add.add_argument(
        "--must-cite",
        action="append",
        default=[],
        type=read_citation,
        metavar='"DOCUMENT, CLAUSE"',
    )

    commands.add_parser("import", help="add the tests saved for answers that employees reported")

    fixed = commands.add_parser("fixed", help="mark a recorded wrong answer as fixed")
    fixed.add_argument("id")
    return parser.parse_args()


def read_citation(citation: str) -> tuple[str, str]:
    document, separator, clause = citation.rpartition(", ")
    if not separator:
        raise argparse.ArgumentTypeError('write it like "Leave policy, 5.1"')
    return document, clause


if __name__ == "__main__":
    main()

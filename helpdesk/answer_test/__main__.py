"""Ask the running helpdesk every test question with the real model, and check the answers.

The checks catch wrong facts and sources. Read the printed answers as well, claim by claim.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from helpdesk.answer_test.problems import find_problems
from helpdesk.answer_test.questions import (
    COVERED_QUESTIONS,
    GRIEVANCE_QUESTIONS,
    MORE_QUESTIONS,
    NEARLY_COVERED_QUESTIONS,
    NOT_COVERED_QUESTIONS,
    TEN_QUESTIONS,
    AnswerTest,
)
from helpdesk.answer_test.running_helpdesk import ask, log_in
from helpdesk.chat.assistant import ChatReply

# Low, so that a run stays within the model provider's calls per minute.
QUESTIONS_AT_ONCE = 2

GROUPS = {
    "ten": ("The 10 test questions", TEN_QUESTIONS),
    "more": ("Redaction, combined answers, tickets and greetings", MORE_QUESTIONS),
    "grievance": ("Grievances and ordinary complaints", GRIEVANCE_QUESTIONS),
    "covered": ("Questions the policies cover", COVERED_QUESTIONS),
    "not_covered": ("Questions the policies don't cover", NOT_COVERED_QUESTIONS),
    "nearly_covered": ("Questions a related rule doesn't settle", NEARLY_COVERED_QUESTIONS),
}


@dataclass(frozen=True)
class TestedAnswer:
    test: AnswerTest
    reply: ChatReply
    problems: list[str]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=GROUPS, help="ask only this group")
    parser.add_argument("--repeat", type=int, default=1, help="ask every question this many times")
    options = parser.parse_args()

    groups = [GROUPS[options.group]] if options.group else list(GROUPS.values())
    tests = [test for _, group in groups for test in group]
    tokens = {email: log_in(email) for email in {test.asked_by for test in tests}}

    def ask_and_check(test: AnswerTest) -> TestedAnswer:
        reply = ask(test.question, tokens[test.asked_by])
        return TestedAnswer(test, reply, find_problems(test, reply))

    has_failures = False
    with ThreadPoolExecutor(QUESTIONS_AT_ONCE) as executor:
        for title, group in groups:
            tested_answers = list(executor.map(ask_and_check, group * options.repeat))
            print(f"\n=== {title}")
            for number, tested in enumerate(tested_answers):
                print_tested_answer(number % len(group) + 1, tested)
            passed = sum(not tested.problems for tested in tested_answers)
            print(f"\nSCORE  {title}: {passed}/{len(tested_answers)}", flush=True)
            has_failures = has_failures or passed < len(tested_answers)

    sys.exit(1 if has_failures else 0)


def print_tested_answer(number: int, tested: TestedAnswer) -> None:
    verdict = "FAILED: " + "; ".join(tested.problems) if tested.problems else "ok"
    print(f"\n{number}. {tested.test.asked_by}: {tested.test.question}")
    print(f"   {verdict}")
    print(f"   [{tested.reply.label}] {tested.reply.answer}")


if __name__ == "__main__":
    main()

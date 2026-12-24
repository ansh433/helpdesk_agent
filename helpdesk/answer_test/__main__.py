"""Ask the running helpdesk every test question with the real model, and check the answers.

The checks catch wrong facts and sources. Read the printed answers as well, claim by claim.
"""

import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx2

from helpdesk.answer_test.questions import (
    COVERED_QUESTIONS,
    GRIEVANCE_QUESTIONS,
    MORE_QUESTIONS,
    NEARLY_COVERED_QUESTIONS,
    NOT_COVERED_QUESTIONS,
    TEN_QUESTIONS,
    AnswerTest,
)
from helpdesk.chat.assistant import ChatReply

# Low, because the free tier allows only a few model calls per minute.
QUESTIONS_AT_ONCE = 2
REPLY_TIMEOUT_SECONDS = 300
# The helpdesk answers 503 when that limit lasts longer than its own retries.
ATTEMPTS_WHEN_UNAVAILABLE = 6
SECONDS_BETWEEN_ATTEMPTS = 20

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


def log_in(email: str) -> str:
    response = httpx2.post(
        f"{os.environ['APP_URL']}/login",
        json={"email": email, "password": os.environ["DEMO_PASSWORD"]},
    )
    response.raise_for_status()
    return response.json()["access_token"]


def ask(question: str, access_token: str) -> ChatReply:
    for attempt in range(1, ATTEMPTS_WHEN_UNAVAILABLE + 1):
        response = httpx2.post(
            f"{os.environ['APP_URL']}/chat",
            json={"message": question},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=REPLY_TIMEOUT_SECONDS,
        )
        if response.status_code != 503 or attempt == ATTEMPTS_WHEN_UNAVAILABLE:
            break
        time.sleep(SECONDS_BETWEEN_ATTEMPTS)
    response.raise_for_status()
    return ChatReply.model_validate(response.json())


def find_problems(test: AnswerTest, reply: ChatReply) -> list[str]:
    # Models write both kinds of apostrophe.
    answer = reply.answer.lower().replace("’", "'")
    problems: list[str] = []

    if reply.label != test.expected_label:
        problems.append(f"label is {reply.label}, not {test.expected_label}")
    problems += [f'lacks "{text}"' for text in test.must_contain if text.lower() not in answer]
    problems += [f'contains "{text}"' for text in test.must_not_contain if text.lower() in answer]
    if test.must_contain_one_of and not any(
        text.lower() in answer for text in test.must_contain_one_of
    ):
        problems.append("contains none of the expected phrases")
    problems += [
        f"doesn't cite {document}, {clause}"
        for document, clause in test.must_cite
        if (document, clause) not in {(source.document, source.clause) for source in reply.sources}
    ]
    if test.must_cite_section:
        document, section_number = test.must_cite_section
        if not any(
            source.document == document and source.clause.startswith(f"{section_number}.")
            for source in reply.sources
        ):
            problems.append(f"doesn't cite {document}, section {section_number}")
    if test.must_cite_nothing and reply.sources:
        problems.append("cites a policy")
    return problems


def print_tested_answer(number: int, tested: TestedAnswer) -> None:
    verdict = "FAILED: " + "; ".join(tested.problems) if tested.problems else "ok"
    print(f"\n{number}. {tested.test.asked_by}: {tested.test.question}")
    print(f"   {verdict}")
    print(f"   [{tested.reply.label}] {tested.reply.answer}")


if __name__ == "__main__":
    main()

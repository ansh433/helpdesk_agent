"""The saved questions that show what a policy change does to the helpdesk's answers."""

from helpdesk.answer_test.questions import NEARLY_COVERED_QUESTIONS, NOT_COVERED_QUESTIONS
from helpdesk.regression_test.cases import read_cases
from helpdesk.search_test.questions import ANSWERABLE_QUESTIONS

# The limits in the policies that no other saved question asks about.
LIMIT_QUESTIONS = [
    "How many days of annual, sick and casual leave do I get in a year?",
    "How early do I have to ask for a single day of annual leave?",
    "How early do I have to ask for casual leave?",
    "How many days does a half day use up?",
    "I was ill for one day. Do I need a medical certificate?",
    "Is 15 August a holiday?",
    "By when do I have to agree my work from home day with my manager?",
    "How much can I spend on a hotel per night?",
    "Above what amount do I need a receipt?",
    "How many monitors can I get?",
    "How long does my password have to be?",
    "How many wrong passwords lock my account, and for how long?",
]


def read_saved_questions() -> list[str]:
    questions = [
        *(question.text for question in ANSWERABLE_QUESTIONS),
        *LIMIT_QUESTIONS,
        # A new rule may answer something that wasn't covered before.
        *(test.question for test in [*NOT_COVERED_QUESTIONS, *NEARLY_COVERED_QUESTIONS]),
        *(case.test.question for case in read_cases() if case.test.expected_label == "allowed"),
    ]
    return list(dict.fromkeys(questions))

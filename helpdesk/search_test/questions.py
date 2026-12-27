"""Questions worded the way employees talk, each with the section that answers it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class AnswerableQuestion:
    text: str
    document: str
    section: str


ANSWERABLE_QUESTIONS = [
    AnswerableQuestion(
        "How often can I stay home and work?", "Work from home policy", "1. Number of days"
    ),
    AnswerableQuestion(
        "What time do I have to be online when I'm at home?",
        "Work from home policy",
        "3. Core hours",
    ),
    AnswerableQuestion(
        "Can I work from my cousin's place in Dubai for a week?",
        "Work from home policy",
        "4. Equipment and security",
    ),
    AnswerableQuestion(
        "I want two weeks off in March, how early do I have to ask?", "Leave policy", "3. Notice"
    ),
    AnswerableQuestion(
        "What happens to my holidays if I don't use them by December?",
        "Leave policy",
        "5. Unused leave",
    ),
    AnswerableQuestion(
        "I've been down with fever for three days, do I need a note from the doctor?",
        "Leave policy",
        "6. Medical certificate",
    ),
    AnswerableQuestion(
        "How much can I spend on food when I'm visiting a client?", "Expense policy", "2. Limits"
    ),
    AnswerableQuestion(
        "I lost the bill for a 150 rupee auto ride, can I still get the money back?",
        "Expense policy",
        "3. Receipts",
    ),
    AnswerableQuestion(
        "I paid for a cab two months ago, is it too late to ask for the money?",
        "Expense policy",
        "4. Claims and payment",
    ),
    AnswerableQuestion(
        "I spilled coffee on my keyboard, what now?", "Laptop and software policy", "2. Damage"
    ),
    AnswerableQuestion(
        "Can I put Photoshop on my machine?", "Laptop and software policy", "5. Software"
    ),
    AnswerableQuestion(
        "I typed my password wrong too many times and now I can't get in",
        "Password and account guide",
        "4. Locked accounts",
    ),
    AnswerableQuestion(
        "Got a weird email saying I won a gift card, what should I do?",
        "Password and account guide",
        "5. Phishing",
    ),
    AnswerableQuestion(
        "VPN keeps failing, what can I try?",
        "VPN and connection guide",
        "3. If the VPN won't connect",
    ),
    AnswerableQuestion(
        "Which wifi should my own phone use at work?",
        "VPN and connection guide",
        "4. Office Wi-Fi",
    ),
]

UNANSWERABLE_QUESTIONS = [
    "How long is paternity leave?",
    "When do we get our yearly bonus?",
    "Does the company insurance cover my parents?",
    "The printer on my floor is jammed, how do I fix it?",
    "Who won the cricket match yesterday?",
]

# Weaknesses accepted so far. Any other miss fails the search test. Take a question out once search
# handles it, so that it can't be missed again unnoticed.
KNOWN_MISSES = frozenset({"I spilled coffee on my keyboard, what now?"})

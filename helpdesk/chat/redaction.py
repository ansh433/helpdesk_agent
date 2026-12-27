"""Hide private details in text that is about to leave the helpdesk."""

import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

# What people put between groups of digits. Never a line break, which starts something new.
SEPARATOR = r"[ \t\u00a0\u2009\u202f.()\u2010-\u2015-]{0,3}"

EMAIL = re.compile(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")

# Between digits that are written one by one there can be any mark, or a line break.
SPELLED_SEPARATOR = r"[\W_]{1,4}"
DIGIT_WORD = r"(?:(?:double|triple)[\W_]{1,4})?(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"

# Checked in this order, so a longer number isn't mistaken for a shorter kind.
PRIVATE_NUMBERS = [
    # Card: 4-4-4-4, or 4-6-5 for American Express, which starts with 34 or 37.
    (
        "[CARD]",
        re.compile(
            rf"(?<![\w])(?:\d{{4}}{SEPARATOR}\d{{4}}{SEPARATOR}\d{{4}}{SEPARATOR}\d{{4}}"
            rf"|3[47]\d{{2}}{SEPARATOR}\d{{6}}{SEPARATOR}\d{{5}})(?!\w)"
        ),
    ),
    # PAN: ABCDE1234F.
    (
        "[GOVERNMENT ID]",
        re.compile(
            rf"(?<![\w])[A-Z]{{5}}{SEPARATOR}\d{{4}}{SEPARATOR}[A-Z](?!\w)", re.IGNORECASE
        ),
    ),
    # Phone with a country code, a mobile number of 10 digits, or a landline starting with 0.
    (
        "[PHONE]",
        re.compile(
            rf"(?<![\w])(?:\+{SEPARATOR}\d(?:{SEPARATOR}\d){{8,14}}"
            rf"|(?:0|91{SEPARATOR})?[6-9](?:{SEPARATOR}\d){{9}}"
            rf"|0\d{{2,4}}{SEPARATOR}\d{{3,4}}{SEPARATOR}\d{{3,4}})(?!\w)"
        ),
    ),
    # Aadhaar: 1234 5678 9012.
    (
        "[GOVERNMENT ID]",
        re.compile(rf"(?<![\w])\d{{4}}{SEPARATOR}\d{{4}}{SEPARATOR}\d{{4}}(?!\w)"),
    ),
    # A number written digit by digit, such as 9/8/7/6 or "nine eight seven six".
    ("[PHONE]", re.compile(rf"\+?(?<!\w)\d(?:{SPELLED_SEPARATOR}\d){{9,}}(?!\w)")),
    (
        "[PHONE]",
        re.compile(
            rf"(?<!\w)(?:plus{SPELLED_SEPARATOR})?{DIGIT_WORD}"
            rf"(?:{SPELLED_SEPARATOR}{DIGIT_WORD}){{7,}}(?!\w)",
            re.IGNORECASE,
        ),
    ),
    # A mobile number whose two halves are kept apart by a slash or by formatting.
    ("[PHONE]", re.compile(r"\+?(?<!\d)(?:91[\s/_*-]{1,6})?[6-9]\d{4}[\s/_*]{1,6}\d{5}(?!\d)")),
    # Bank account, and any other number too long to be a date, an amount or a ticket.
    ("[ACCOUNT NUMBER]", re.compile(r"(?<![\w])\d{9,19}(?!\w)")),
]


@dataclass(frozen=True)
class Redactor:
    official_emails: frozenset[str]

    def redact(self, text: str) -> str:
        redacted = EMAIL.sub(self._hide_unless_official, text)
        for label, pattern in PRIVATE_NUMBERS:
            redacted = pattern.sub(label, redacted)
        return redacted

    def redact_every_text[Reply: BaseModel](self, reply: Reply) -> Reply:
        """Covers all fields, so one that is added later can't be forgotten."""
        return type(reply).model_validate(self._redact_texts_in(reply.model_dump()))

    def _redact_texts_in(self, value: Any) -> Any:
        match value:
            case str():
                return self.redact(value)
            case dict():
                return {key: self._redact_texts_in(item) for key, item in value.items()}
            case list():
                return [self._redact_texts_in(item) for item in value]
            case _:
                return value

    def _hide_unless_official(self, email: re.Match[str]) -> str:
        is_official = email.group().lower() in self.official_emails
        return email.group() if is_official else "[EMAIL]"


def create_redactor(official_emails: str) -> Redactor:
    """`official_emails` is a comma-separated list of company contacts that may be shown."""
    return Redactor(
        frozenset(email.strip().lower() for email in official_emails.split(",") if email.strip())
    )

"""Reword a written answer so it sounds right when read aloud."""

import re

from helpdesk.chat.citations import remove_citations

# What redaction leaves behind, such as [PHONE].
REDACTION_LABEL = re.compile(r"\[[A-Z ]+\]")

# Formatting marks, and angle brackets, which the speech model would take as a sound to make.
UNSPOKEN_MARKS = re.compile(r"[*_`#<>]")


def write_spoken_answer(redacted_answer: str) -> str:
    """The sources stay on the page: heard in the middle of a sentence, they only get in the way."""
    without_citations = remove_citations(redacted_answer)
    without_labels = REDACTION_LABEL.sub("a hidden detail", without_citations)
    return UNSPOKEN_MARKS.sub("", without_labels).strip()

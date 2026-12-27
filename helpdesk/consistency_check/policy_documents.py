import re
from dataclasses import dataclass

from helpdesk.policy_search.sections import POLICIES_FOLDER

NUMBERED_SECTION = re.compile(r"^## (\d+)\. .+$", re.MULTILINE)
NAME_AND_NUMBER_ROW = re.compile(r"^\| (\w+) \| (\d+) \|", re.MULTILINE)


@dataclass(frozen=True)
class PolicyDocuments:
    leave_policy: str
    laptop_policy: str
    password_guide: str


def read_policy_documents() -> PolicyDocuments:
    return PolicyDocuments(
        leave_policy=(POLICIES_FOLDER / "leave-policy.md").read_text(encoding="utf-8"),
        laptop_policy=(POLICIES_FOLDER / "laptop-and-software-policy.md").read_text(encoding="utf-8"),
        password_guide=(POLICIES_FOLDER / "password-and-account-guide.md").read_text(encoding="utf-8"),
    )


def section_text(document: str, section_number: int) -> str:
    """Return the text under a numbered heading, or "" if there is no such section."""
    headings = list(NUMBERED_SECTION.finditer(document))
    for heading, next_heading in zip(headings, [*headings[1:], None]):
        if int(heading.group(1)) == section_number:
            end = next_heading.start() if next_heading else len(document)
            return document[heading.end() : end]
    return ""


def numbers_by_name(section: str) -> dict[str, int]:
    """Read table rows such as "| Annual | 18 |" as {"annual": 18}."""
    return {name.lower(): int(number) for name, number in NAME_AND_NUMBER_ROW.findall(section)}

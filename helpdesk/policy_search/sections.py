import re
from dataclasses import dataclass
from pathlib import Path

POLICIES_FOLDER = Path(__file__).parents[2] / "policies"

DOCUMENT_TITLE = re.compile(r"^# (.+)$", re.MULTILINE)
SECTION_HEADING = re.compile(r"^## (.+)$", re.MULTILINE)
STARTS_WITH_SECTION_NUMBER = re.compile(r"\d+\.? ")


@dataclass(frozen=True)
class PolicySection:
    document: str
    section: str
    text: str
    scope: str = ""  # who and what the whole document applies to; empty when it doesn't say


def read_policy_sections() -> list[PolicySection]:
    return [
        policy_section
        for policy_file in sorted(POLICIES_FOLDER.glob("*.md"))
        for policy_section in split_into_sections(
            policy_file.read_text(encoding="utf-8"), policy_file.name
        )
    ]


def split_into_sections(markdown: str, file_name: str) -> list[PolicySection]:
    """Return the numbered sections, each with all its clauses.

    Unnumbered parts, such as Purpose, are left out: an answer couldn't cite a clause there. Scope goes
    with every section instead, because it decides whether the rules cover the person asking.
    """
    title = DOCUMENT_TITLE.search(markdown)
    if title is None:
        raise ValueError(f'{file_name} needs a title line that starts with "# "')

    headings = list(SECTION_HEADING.finditer(markdown))
    section_ends = [*(heading.start() for heading in headings[1:]), len(markdown)]
    texts = [
        (heading.group(1).strip(), markdown[heading.end() : section_end].strip())
        for heading, section_end in zip(headings, section_ends)
    ]
    scope = "\n\n".join(text for section, text in texts if section == "Scope")
    sections = [
        PolicySection(title.group(1).strip(), section, text, scope)
        for section, text in texts
        if STARTS_WITH_SECTION_NUMBER.match(section)
    ]
    if not sections:
        raise ValueError(f'{file_name} needs numbered sections, such as "## 1. Allowances"')
    return sections

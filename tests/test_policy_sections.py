import re

import pytest

from helpdesk.policy_search.sections import PolicySection, read_policy_sections, split_into_sections
from helpdesk.search_test.questions import ANSWERABLE_QUESTIONS

POLICY = """\
# Travel policy

| Owner | HR |

## Purpose

Why it exists.

## Scope

It applies to people with a badge.

## 1. Booking

1.1 Book early.

1.2 Except in emergencies.

## 2. Contact

2.1 Ask HR.
"""


SCOPE = "It applies to people with a badge."


def test_each_numbered_section_keeps_all_its_clauses_and_the_scope():
    assert split_into_sections(POLICY, "travel.md") == [
        PolicySection(
            "Travel policy", "1. Booking", "1.1 Book early.\n\n1.2 Except in emergencies.", SCOPE
        ),
        PolicySection("Travel policy", "2. Contact", "2.1 Ask HR.", SCOPE),
    ]


@pytest.mark.parametrize(
    "unusable", [POLICY.replace("# Travel policy", "Travel policy", 1), "# Travel policy\n\nText."]
)
def test_a_file_that_cannot_be_cited_is_reported_by_name(unusable):
    with pytest.raises(ValueError, match="travel.md"):
        split_into_sections(unusable, "travel.md")


def test_a_long_section_is_not_cut():
    long_clause = "1.1 " + "Book early. " * 500 + "Except in emergencies."
    [section] = split_into_sections(f"# Travel policy\n\n## 1. Booking\n\n{long_clause}", "travel.md")

    assert section.text == long_clause


def test_no_document_uses_a_clause_number_twice():
    """A citation would show the wrong rule."""
    clauses = [
        (section.document, clause)
        for section in read_policy_sections()
        for clause in re.findall(r"^(\d+\.\d+) ", section.text, re.MULTILINE)
    ]

    assert len(clauses) == len(set(clauses))


def test_policies_give_only_the_companys_own_email_addresses():
    text = " ".join(section.text for section in read_policy_sections())

    assert set(re.findall(r"[\w.+-]+@[\w.-]+\w", text)) == {"hr@example.com", "it@example.com"}


def test_every_search_test_question_points_to_a_real_section():
    real_sections = {(section.document, section.section) for section in read_policy_sections()}

    assert {(q.document, q.section) for q in ANSWERABLE_QUESTIONS} <= real_sections


def test_a_section_number_without_a_dot_is_not_dropped():
    policy = "# Travel policy\n\n## 1 Booking\n\n1.1 Book early.\n\n## 2. Contact\n\n2.1 Ask HR."

    assert len(split_into_sections(policy, "travel.md")) == 2

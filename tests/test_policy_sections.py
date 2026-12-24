import pytest

from helpdesk.policy_search.sections import PolicySection, read_policy_sections, split_into_sections
from helpdesk.search_test.questions import ANSWERABLE_QUESTIONS

POLICY = """\
# Travel policy

| Owner | HR |

## Purpose

Why it exists.

## 1. Booking

1.1 Book early.

1.2 Except in emergencies.

## 2. Contact

2.1 Ask HR.
"""


def test_each_numbered_section_keeps_all_its_clauses():
    assert split_into_sections(POLICY, "travel.md") == [
        PolicySection("Travel policy", "1. Booking", "1.1 Book early.\n\n1.2 Except in emergencies."),
        PolicySection("Travel policy", "2. Contact", "2.1 Ask HR."),
    ]


@pytest.mark.parametrize(
    "unusable", [POLICY.replace("# Travel policy", "Travel policy", 1), "# Travel policy\n\nText."]
)
def test_a_file_that_cannot_be_cited_is_reported_by_name(unusable):
    with pytest.raises(ValueError, match="travel.md"):
        split_into_sections(unusable, "travel.md")


def test_every_search_test_question_points_to_a_real_section():
    real_sections = {(section.document, section.section) for section in read_policy_sections()}

    assert {(q.document, q.section) for q in ANSWERABLE_QUESTIONS} <= real_sections

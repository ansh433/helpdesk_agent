"""Bugs that are known but not fixed yet. Each test describes the right behaviour.

They are expected to fail. Once one passes, pytest reports it as a failure, so that the fix is
noticed: move the test to the file for that part of the code, without the mark.
"""

import pytest

from helpdesk.chat.citations import remove_unsupported_citations
from helpdesk.policy_search.sections import split_into_sections
from helpdesk.policy_search.tool import PolicyPassage

known_weakness = pytest.mark.xfail(strict=True, raises=AssertionError)


@known_weakness
def test_a_section_number_without_a_dot_is_not_dropped():
    policy = "# Travel policy\n\n## 1 Booking\n\n1.1 Book early.\n\n## 2. Contact\n\n2.1 Ask HR."

    assert len(split_into_sections(policy, "travel.md")) == 2


@known_weakness
def test_a_document_with_a_comma_in_its_title_can_be_cited():
    title = "Travel, visa and relocation policy"
    passage = PolicyPassage(document=title, section="1. Visas", text="1.1 The company pays the fee.")
    checked = remove_unsupported_citations(f"The company pays [{title}, 1.1].", [passage])

    assert [source.clause for source in checked.sources] == ["1.1"]

import pytest

from helpdesk.chat.citations import Source, remove_unsupported_citations
from helpdesk.policy_search.tool import PolicyPassage

NOTICE = PolicyPassage(
    document="Leave policy", section="3. Notice", text="3.1 Ask 3 days before.\n\n3.2 Or 14 days."
)
DAMAGE = PolicyPassage(document="Laptop policy", section="2. Damage", text="2.1 Report damage.")


def check(answer):
    return remove_unsupported_citations(answer, [NOTICE, DAMAGE])


def test_returned_clauses_are_kept_and_listed_once():
    checked = check("Ask early [Leave policy, 3.1]. Really [leave policy, 3.1].")

    assert checked.answer == "Ask early [Leave policy, 3.1]. Really [Leave policy, 3.1]."
    assert checked.sources == [
        Source(document="Leave policy", clause="3.1", text="Ask 3 days before.")
    ]
    assert checked.removed_citations == []


def test_a_source_quotes_the_whole_clause_with_its_table():
    allowances = PolicyPassage(
        document="Leave policy",
        section="1. Allowances",
        text="1.1 You get:\n\n| Annual | 18 |\n| Sick | 10 |\n\n1.2 Ask early.",
    )
    checked = remove_unsupported_citations("18 days [Leave policy, 1.1].", [allowances])

    assert checked.sources[0].text == "You get:\n\n| Annual | 18 |\n| Sick | 10 |"


def test_a_clause_that_was_not_returned_is_removed():
    checked = check("Take a year off [Leave policy, 9.9].")

    assert checked.answer == "Take a year off."
    assert checked.sources == []
    assert checked.removed_citations == ["Leave policy, 9.9"]


def test_the_right_number_from_the_wrong_document_is_removed():
    assert check("Rule [Laptop policy, 3.1].").sources == []


@pytest.mark.parametrize(
    "citation",
    [
        "Leave policy, 3.1 and 3.2",
        "Leave policy, clauses 3.1 to 3.2",
        "Leave policy, 3.1 – 3.2",
        "Leave policy 3.1; Leave policy 3.2",
        "Leave policy, 3.1, and Leave policy, 3.2",
    ],
)
def test_other_ways_to_cite_two_clauses_are_understood(citation):
    assert check(f"Rule [{citation}].").answer == "Rule [Leave policy, 3.1; Leave policy, 3.2]."


def test_several_citations_in_one_pair_of_brackets_are_checked_one_by_one():
    checked = check("Rules [Leave policy, 3.1, 3.7, 3.2; Laptop policy, 2.1].")

    assert checked.answer == (
        "Rules [Leave policy, 3.1; Leave policy, 3.2; Laptop policy, 2.1]."
    )
    assert checked.removed_citations == ["Leave policy, 3.7"]


@pytest.mark.parametrize("citation", ["Leave policy", "Leave policy, section 3", "Dress code"])
def test_a_citation_without_a_clause_is_removed(citation):
    checked = check(f"Ask early [{citation}].")

    assert checked.answer == "Ask early."
    assert checked.removed_citations == [citation]


def test_a_document_with_a_comma_in_its_title_can_be_cited():
    title = "Travel, visa and relocation policy"
    passage = PolicyPassage(document=title, section="1. Visas", text="1.1 The company pays the fee.")
    checked = remove_unsupported_citations(f"The company pays [{title}, 1.1].", [passage])

    assert [source.clause for source in checked.sources] == ["1.1"]


@pytest.mark.parametrize("title", ["Security policy 2.0", "Travel and meals policy"])
def test_other_titles_that_look_like_citations_can_be_cited(title):
    passage = PolicyPassage(document=title, section="1. Rules", text="1.1 A.\n\n1.2 B.")
    checked = remove_unsupported_citations(f"Yes [{title}, 1.1 and 1.2].", [passage])

    assert checked.answer == f"Yes [{title}, 1.1; {title}, 1.2]."

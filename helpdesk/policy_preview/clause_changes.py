"""Compare two versions of the policies without a model, so that no edit can go unnoticed."""

from collections import defaultdict
from dataclasses import dataclass

from helpdesk.chat.citations import CLAUSE_WITH_TEXT
from helpdesk.policy_search.sections import PolicySection


SCOPE = "Scope"


@dataclass(frozen=True)
class ClauseChange:
    document: str
    section: str  # SCOPE when who the document applies to has changed
    clause: str  # empty when only the text around the clauses changed
    before: str  # empty when the clause is new
    after: str  # empty when the clause was removed


def find_clause_changes(
    before: list[PolicySection], after: list[PolicySection]
) -> list[ClauseChange]:
    texts_before = {(section.document, section.section): section.text for section in before}
    texts_after = {(section.document, section.section): section.text for section in after}
    changes = find_scope_changes(before, after)

    for document, section in dict.fromkeys([*texts_before, *texts_after]):
        text_before = texts_before.get((document, section), "")
        text_after = texts_after.get((document, section), "")
        if text_before == text_after:
            continue

        clauses_before, clauses_after = split_into_clauses(text_before), split_into_clauses(text_after)
        changed_clauses = [
            ClauseChange(
                document, section, clause, clauses_before.get(clause, ""), clauses_after.get(clause, "")
            )
            for clause in dict.fromkeys([*clauses_before, *clauses_after])
            if clauses_before.get(clause) != clauses_after.get(clause)
        ]
        changes += changed_clauses or [ClauseChange(document, section, "", text_before, text_after)]
    return changes


def find_scope_changes(
    before: list[PolicySection], after: list[PolicySection]
) -> list[ClauseChange]:
    scopes_before = {section.document: section.scope for section in before}
    scopes_after = {section.document: section.scope for section in after}
    return [
        ClauseChange(document, SCOPE, "", scopes_before.get(document, ""), scopes_after.get(document, ""))
        for document in dict.fromkeys([*scopes_before, *scopes_after])
        if scopes_before.get(document, "") != scopes_after.get(document, "")
    ]


def split_into_clauses(section_text: str) -> dict[str, str]:
    """A number that is used twice keeps both texts."""
    texts = defaultdict(list)
    for clause, text in CLAUSE_WITH_TEXT.findall(section_text):
        texts[clause].append(text.strip())
    return {clause: "\n".join(clause_texts) for clause, clause_texts in texts.items()}

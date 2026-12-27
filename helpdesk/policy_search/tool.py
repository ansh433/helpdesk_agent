from collections.abc import Callable
from typing import Annotated

import psycopg
from pydantic import BaseModel, Field

from helpdesk.policy_search.embeddings import PolicyEmbedder
from helpdesk.policy_search.search import (
    RankedSection,
    keep_relevant_sections,
    rank_sections_by_similarity,
)

DESCRIPTION = """\
Search the company's official HR and IT policies and guides. Use it for any question about company \
rules, what is allowed, or how to do something at work. Always search before saying a topic isn't \
covered. Do not use it for a person's own records, such as their leave balance or equipment. If a \
question covers two topics, search once for each. Answer only from the returned text and cite the \
document and clause. Check `applies_to` before you say that a rule covers someone: if it sets a \
condition that you can't confirm for them, say what the condition is. It has no clause to cite. If \
nothing relevant is returned, say the policies don't cover it and offer to raise a ticket."""

NOTHING_FOUND_MESSAGE = (
    "Nothing relevant was found. Tell the user the policies don't cover this, "
    "and offer to raise a ticket."
)


class PolicyPassage(BaseModel):
    document: str
    section: str
    text: str = Field(description="Exact wording. Each clause starts with its number.")
    applies_to: str | None = Field(
        default=None, description="Who and what the whole document applies to, if it says so."
    )


class PolicySearchResults(BaseModel):
    results: list[PolicyPassage]
    message: str | None = None


# Search compares meanings, so a few keywords match worse than the sentence the user wrote.
Query = Annotated[
    str, Field(description="The question to look up, as a full sentence in the user's own words.")
]
PoliciesSearch = Callable[[str], PolicySearchResults]


def create_policies_search(
    embedder: PolicyEmbedder, max_results: int, min_similarity: float
) -> PoliciesSearch:
    def rank_live_sections(question: str) -> list[RankedSection]:
        with psycopg.connect() as connection:
            return rank_sections_by_similarity(connection, embedder, question)

    return create_search_of(rank_live_sections, max_results, min_similarity)


def create_search_of(
    rank_sections: Callable[[str], list[RankedSection]], max_results: int, min_similarity: float
) -> PoliciesSearch:
    def policies_search(query: Query) -> PolicySearchResults:
        ranked_sections = rank_sections(query)
        passages = [
            PolicyPassage(
                document=found.document,
                section=found.section,
                text=found.text,
                applies_to=found.scope or None,
            )
            for found in keep_relevant_sections(ranked_sections, max_results, min_similarity)
        ]
        return PolicySearchResults(
            results=passages, message=None if passages else NOTHING_FOUND_MESSAGE
        )

    return policies_search

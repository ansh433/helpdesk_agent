from collections.abc import Callable
from dataclasses import dataclass

from helpdesk.policy_search.search import RankedSection, keep_relevant_sections
from helpdesk.search_test.questions import AnswerableQuestion

RankSections = Callable[[str], list[RankedSection]]


@dataclass(frozen=True)
class RankedAnswerable:
    question: AnswerableQuestion
    ranked_sections: list[RankedSection]
    expected_rank: int

    @property
    def expected_similarity(self) -> float:
        return self.ranked_sections[self.expected_rank - 1].similarity


@dataclass(frozen=True)
class RankedUnanswerable:
    question: str
    ranked_sections: list[RankedSection]


@dataclass(frozen=True)
class SearchScore:
    expected_section_found: int
    correctly_empty: int
    sections_returned: int


def rank_answerable(question: AnswerableQuestion, rank_sections: RankSections) -> RankedAnswerable:
    ranked_sections = rank_sections(question.text)
    names = [(ranked.document, ranked.section) for ranked in ranked_sections]
    expected = (question.document, question.section)
    if expected not in names:
        raise ValueError(
            f"No indexed section is called {question.document}, {question.section}. "
            "Correct the search test question."
        )
    return RankedAnswerable(question, ranked_sections, expected_rank=names.index(expected) + 1)


def is_expected_section_found(
    answerable: RankedAnswerable, max_results: int, min_similarity: float
) -> bool:
    return (
        answerable.expected_rank <= max_results
        and answerable.expected_similarity >= min_similarity
    )


def find_missed_questions(
    answerable: list[RankedAnswerable],
    unanswerable: list[RankedUnanswerable],
    max_results: int,
    min_similarity: float,
) -> set[str]:
    """Questions whose section wasn't found, or that should have found nothing but did."""
    return {
        ranked.question.text
        for ranked in answerable
        if not is_expected_section_found(ranked, max_results, min_similarity)
    } | {
        ranked.question
        for ranked in unanswerable
        if keep_relevant_sections(ranked.ranked_sections, max_results, min_similarity)
    }


def score_search(
    answerable: list[RankedAnswerable],
    unanswerable: list[RankedUnanswerable],
    max_results: int,
    min_similarity: float,
) -> SearchScore:
    def returned_count(ranked_sections: list[RankedSection]) -> int:
        return len(keep_relevant_sections(ranked_sections, max_results, min_similarity))

    return SearchScore(
        expected_section_found=sum(
            is_expected_section_found(ranked, max_results, min_similarity) for ranked in answerable
        ),
        correctly_empty=sum(returned_count(ranked.ranked_sections) == 0 for ranked in unanswerable),
        sections_returned=sum(
            returned_count(ranked.ranked_sections) for ranked in [*answerable, *unanswerable]
        ),
    )

"""Score policy search on everyday questions, using the real embedding model."""

import os
import sys

import psycopg

from helpdesk.model_providers import MissingApiKey
from helpdesk.policy_search.embeddings import create_policy_embedder
from helpdesk.policy_search.search import (
    PoliciesNotIndexed,
    RankedSection,
    keep_relevant_sections,
    rank_sections_by_similarity,
)
from helpdesk.search_test.questions import ANSWERABLE_QUESTIONS, KNOWN_MISSES, UNANSWERABLE_QUESTIONS
from helpdesk.search_test.score import (
    RankedAnswerable,
    RankedUnanswerable,
    find_missed_questions,
    is_expected_section_found,
    rank_answerable,
    score_search,
)

CUT_OFF_STEP = 0.02


def main() -> None:
    max_results = int(os.environ["POLICY_SEARCH_MAX_RESULTS"])
    min_similarity = float(os.environ["POLICY_SEARCH_MIN_SIMILARITY"])

    try:
        embedder = create_policy_embedder(os.environ["EMBEDDING_MODEL"])
        with psycopg.connect() as connection:

            def rank_sections(question: str) -> list[RankedSection]:
                return rank_sections_by_similarity(connection, embedder, question)

            answerable = [
                rank_answerable(question, rank_sections) for question in ANSWERABLE_QUESTIONS
            ]
            unanswerable = [
                RankedUnanswerable(question, rank_sections(question))
                for question in UNANSWERABLE_QUESTIONS
            ]
    except (MissingApiKey, PoliciesNotIndexed) as error:
        sys.exit(f"Search test not run. {error}")

    print(f"{embedder.model}, up to {max_results} sections, cut-off {min_similarity}\n")
    print_answerable(answerable, max_results, min_similarity)
    print_unanswerable(unanswerable, max_results, min_similarity)
    print_score_by_cut_off(answerable, unanswerable, max_results)

    score = score_search(answerable, unanswerable, max_results, min_similarity)
    print(
        f"\nSCORE  right section found: {score.expected_section_found}/{len(answerable)}"
        f"  correctly found nothing: {score.correctly_empty}/{len(unanswerable)}"
    )

    missed = find_missed_questions(answerable, unanswerable, max_results, min_similarity)
    if handled := KNOWN_MISSES - missed:
        print(f"No longer missed, so take out of KNOWN_MISSES: {', '.join(sorted(handled))}")
    if new_misses := missed - KNOWN_MISSES:
        sys.exit(f"NEWLY MISSED: {', '.join(sorted(new_misses))}")


def print_answerable(
    answerable: list[RankedAnswerable], max_results: int, min_similarity: float
) -> None:
    print("Questions the policies answer (place and similarity of the right section)")
    for ranked in answerable:
        is_found = is_expected_section_found(ranked, max_results, min_similarity)
        print(
            f"{'ok' if is_found else 'MISSED':<8}#{ranked.expected_rank:<3}"
            f"{ranked.expected_similarity:.3f}  {ranked.question.text}"
        )
        if ranked.expected_rank > 1:
            print(f"{'':<8}closest instead: {describe_closest(ranked.ranked_sections)}")


def print_unanswerable(
    unanswerable: list[RankedUnanswerable], max_results: int, min_similarity: float
) -> None:
    print("\nQuestions the policies don't answer (closest section)")
    for ranked in unanswerable:
        returned = keep_relevant_sections(ranked.ranked_sections, max_results, min_similarity)
        print(f"{f'{len(returned)} FOUND' if returned else 'ok':<8}{ranked.question}")
        print(f"{'':<8}closest: {describe_closest(ranked.ranked_sections)}")


def describe_closest(ranked_sections: list[RankedSection]) -> str:
    closest = ranked_sections[0]
    return f"{closest.similarity:.3f} {closest.document}, {closest.section}"


def print_score_by_cut_off(
    answerable: list[RankedAnswerable], unanswerable: list[RankedUnanswerable], max_results: int
) -> None:
    """Show every cut-off between the weakest right section and the strongest wrong match."""
    question_count = len(answerable) + len(unanswerable)
    boundaries = [
        *(ranked.expected_similarity for ranked in answerable),
        *(ranked.ranked_sections[0].similarity for ranked in unanswerable),
    ]
    first_step = int(min(boundaries) / CUT_OFF_STEP)
    last_step = int(max(boundaries) / CUT_OFF_STEP) + 1

    print("\nCut-off  right section found  correctly nothing  sections per question")
    for step in range(first_step, last_step + 1):
        cut_off = step * CUT_OFF_STEP
        score = score_search(answerable, unanswerable, max_results, cut_off)
        print(
            f"{cut_off:<9.2f}{score.expected_section_found:<21}{score.correctly_empty:<19}"
            f"{score.sections_returned / question_count:.1f}"
        )


if __name__ == "__main__":
    main()

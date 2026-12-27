from dataclasses import dataclass

import psycopg
from psycopg.rows import class_row

from helpdesk.policy_search.embeddings import PolicyEmbedder


class PoliciesNotIndexed(Exception):
    pass


@dataclass(frozen=True)
class RankedSection:
    document: str
    section: str
    text: str
    scope: str
    similarity: float


def rank_sections_by_similarity(
    connection: psycopg.Connection, embedder: PolicyEmbedder, question: str
) -> list[RankedSection]:
    """Return every section, closest to the question first."""
    # Comparing with every section is exact, and fast enough for hundreds of documents.
    with connection.cursor(row_factory=class_row(RankedSection)) as cursor:
        ranked_sections = cursor.execute(
            """
            SELECT document, section, section_text AS text, scope,
                1 - (embedding <=> %s::float8[]::vector) AS similarity
            FROM policy_sections WHERE embedding_model = %s
            ORDER BY similarity DESC, document, section
            """,
            [embedder.embed_question(question), embedder.model],
        ).fetchall()

    # Without this, a missing index would look like "the policies don't cover it".
    if not ranked_sections:
        raise PoliciesNotIndexed(
            f"No policies are indexed with {embedder.model}. "
            "Run: python -m helpdesk.policy_search.index"
        )
    return ranked_sections


def keep_relevant_sections(
    ranked_sections: list[RankedSection], max_results: int, min_similarity: float
) -> list[RankedSection]:
    return [
        ranked for ranked in ranked_sections[:max_results] if ranked.similarity >= min_similarity
    ]

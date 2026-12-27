"""Index the policies that the helpdesk answers from.

The first run indexes the policies folder. After that, a changed policy goes live only when a person
approves it in the policy preview; until then the helpdesk keeps answering from the approved text.
"""

import os
import sys

import psycopg
from psycopg.rows import class_row

from helpdesk.model_providers import MissingApiKey
from helpdesk.policy_search.embeddings import PolicyEmbedder, create_policy_embedder
from helpdesk.policy_search.sections import PolicySection, read_policy_sections


def replace_index_if_changed(
    connection: psycopg.Connection, sections: list[PolicySection], embedder: PolicyEmbedder
) -> bool:
    """Return whether the index had to be replaced."""
    formatted_sections = [embedder.format_section(section) for section in sections]
    # Skipping an unchanged index means a restart doesn't use up the provider's free quota.
    if is_index_up_to_date(connection, embedder.model, sections, formatted_sections):
        return False

    # Embedding only what changed keeps a small edit within the provider's free quota.
    embeddings = read_embeddings(connection, embedder.model)
    if new_sections := [text for text in formatted_sections if text not in embeddings]:
        new_embeddings = embedder.embed_formatted_sections(new_sections)
        embeddings |= zip(new_sections, new_embeddings, strict=True)

    with connection.transaction(), connection.cursor() as cursor:
        # Everything is replaced, because embeddings from different models can't be compared.
        cursor.execute("DELETE FROM policy_sections")
        cursor.executemany(
            """
            INSERT INTO policy_sections
                (document, section, section_text, scope, embedding_model, embedded_text, embedding)
            VALUES (%s, %s, %s, %s, %s, %s, %s::float8[]::vector)
            """,
            [
                (
                    section.document,
                    section.section,
                    section.text,
                    section.scope,
                    embedder.model,
                    formatted,
                    embeddings[formatted],
                )
                for section, formatted in zip(sections, formatted_sections, strict=True)
            ],
        )
    return True


def is_index_up_to_date(
    connection: psycopg.Connection,
    model: str,
    sections: list[PolicySection],
    formatted_sections: list[str],
) -> bool:
    indexed = connection.execute(
        "SELECT embedding_model, embedded_text, scope FROM policy_sections"
    ).fetchall()
    # The scope isn't embedded, so that it can't make every section of a document look alike.
    return sorted(indexed) == sorted(
        (model, formatted, section.scope)
        for section, formatted in zip(sections, formatted_sections, strict=True)
    )


def read_embeddings(connection: psycopg.Connection, model: str) -> dict[str, list[float]]:
    return dict(
        connection.execute(
            """
            SELECT embedded_text, embedding::real[] FROM policy_sections WHERE embedding_model = %s
            """,
            [model],
        ).fetchall()
    )


def read_live_sections(connection: psycopg.Connection) -> list[PolicySection]:
    with connection.cursor(row_factory=class_row(PolicySection)) as cursor:
        return cursor.execute(
            "SELECT document, section, section_text AS text, scope FROM policy_sections"
        ).fetchall()


def main() -> None:
    try:
        embedder = create_policy_embedder(os.environ["EMBEDDING_MODEL"])
    except MissingApiKey as error:
        sys.exit(f"Policies not indexed. {error}")

    with psycopg.connect() as connection:
        sections = read_policy_sections()
        live_sections = read_live_sections(connection)
        is_waiting_for_approval = bool(live_sections) and set(live_sections) != set(sections)
        if is_waiting_for_approval:
            sections = live_sections
        # Also needed for unchanged policies, when the embedding model has changed.
        was_replaced = replace_index_if_changed(connection, sections, embedder)

    document_count = len({section.document for section in sections})
    print(
        f"{'Indexed' if was_replaced else 'Already up to date:'} "
        f"{len(sections)} sections from {document_count} documents with {embedder.model}."
    )
    if is_waiting_for_approval:
        print(
            "The policies folder has changes that are NOT live. Review and approve them with: "
            "docker compose run --build --rm policy_preview"
        )


if __name__ == "__main__":
    main()

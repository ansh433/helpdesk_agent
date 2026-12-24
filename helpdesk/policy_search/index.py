"""Make the policy index match the policies folder. Run it again after adding or changing a policy."""

import os
import sys

import psycopg

from helpdesk.model_providers import MissingApiKey
from helpdesk.policy_search.embeddings import PolicyEmbedder, create_policy_embedder
from helpdesk.policy_search.sections import PolicySection, read_policy_sections


def replace_index_if_changed(
    connection: psycopg.Connection, sections: list[PolicySection], embedder: PolicyEmbedder
) -> bool:
    """Return whether the index had to be replaced."""
    formatted_sections = [embedder.format_section(section) for section in sections]
    # Skipping an unchanged index means a restart doesn't use up the provider's free quota.
    if is_index_up_to_date(connection, embedder.model, formatted_sections):
        return False

    embeddings = embedder.embed_formatted_sections(formatted_sections)
    with connection.transaction(), connection.cursor() as cursor:
        # Everything is replaced, because embeddings from different models can't be compared.
        cursor.execute("DELETE FROM policy_sections")
        cursor.executemany(
            """
            INSERT INTO policy_sections
                (document, section, section_text, embedding_model, embedded_text, embedding)
            VALUES (%s, %s, %s, %s, %s, %s::float8[]::vector)
            """,
            [
                (section.document, section.section, section.text, embedder.model, formatted, embedding)
                for section, formatted, embedding in zip(
                    sections, formatted_sections, embeddings, strict=True
                )
            ],
        )
    return True


def is_index_up_to_date(
    connection: psycopg.Connection, model: str, formatted_sections: list[str]
) -> bool:
    indexed = connection.execute(
        "SELECT embedding_model, embedded_text FROM policy_sections"
    ).fetchall()
    return sorted(indexed) == sorted((model, formatted) for formatted in formatted_sections)


def main() -> None:
    sections = read_policy_sections()
    try:
        embedder = create_policy_embedder(os.environ["EMBEDDING_MODEL"])
    except MissingApiKey as error:
        sys.exit(f"Policies not indexed. {error}")

    with psycopg.connect() as connection:
        was_replaced = replace_index_if_changed(connection, sections, embedder)

    document_count = len({section.document for section in sections})
    print(
        f"{'Indexed' if was_replaced else 'Already up to date:'} "
        f"{len(sections)} sections from {document_count} documents with {embedder.model}."
    )


if __name__ == "__main__":
    main()

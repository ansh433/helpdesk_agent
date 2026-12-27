"""Check indexing and search mechanics with stand-in embeddings. Quality is scored by the search test."""

import os
from dataclasses import replace

import psycopg
import pytest
from langchain_core.embeddings import Embeddings

from helpdesk.policy_search import tool
from helpdesk.policy_search.embeddings import PLAIN_FORMAT, PolicyEmbedder
from helpdesk.policy_search.index import replace_index_if_changed
from helpdesk.policy_search.search import PoliciesNotIndexed, rank_sections_by_similarity
from helpdesk.policy_search.sections import PolicySection
from helpdesk.policy_search.tool import NOTHING_FOUND_MESSAGE, create_policies_search

pytestmark = pytest.mark.skipif(
    "OWNER_DATABASE_URL" not in os.environ,
    reason="needs the database: docker compose run --build --rm tests",
)

LEAVE = PolicySection("Leave policy", "3. Notice", "3.1 Ask early for leave.", "It applies to employees.")
LAPTOP = PolicySection("Laptop policy", "2. Damage", "2.1 Report a broken laptop.")


class CountsTopicWords(Embeddings):
    def __init__(self):
        self.documents_embedded = 0

    def embed_documents(self, texts):
        self.documents_embedded += len(texts)
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        return [float(text.lower().count(word)) for word in ("leave", "laptop", "cricket")]


def create_stand_in_embedder(model="stand-in"):
    return PolicyEmbedder(model, CountsTopicWords(), PLAIN_FORMAT)


@pytest.fixture
def connection():
    with psycopg.connect(os.environ["OWNER_DATABASE_URL"]) as connection:
        connection.execute("DELETE FROM policy_sections")
        yield connection
        connection.rollback()


@pytest.fixture
def policies_search(connection, monkeypatch):
    class SameConnection:
        def __enter__(self):
            return connection

        def __exit__(self, *_):
            pass

    monkeypatch.setattr(tool.psycopg, "connect", SameConnection)
    embedder = create_stand_in_embedder()
    replace_index_if_changed(connection, [LEAVE, LAPTOP], embedder)
    return create_policies_search(embedder, max_results=4, min_similarity=0.5)


def test_search_returns_the_exact_section(policies_search):
    found = policies_search("How do I ask for leave?")

    assert [passage.model_dump() for passage in found.results] == [
        {
            "document": LEAVE.document,
            "section": LEAVE.section,
            "text": LEAVE.text,
            "applies_to": LEAVE.scope,
        }
    ]
    assert found.message is None


def test_nothing_similar_enough_says_what_to_do_next(policies_search):
    found = policies_search("Who won the cricket?")

    assert found.results == []
    assert found.message == NOTHING_FOUND_MESSAGE


def test_results_stop_at_the_maximum(connection, policies_search):
    search_one = create_policies_search(create_stand_in_embedder(), max_results=1, min_similarity=0)

    assert len(search_one("leave and laptop").results) == 1


def test_the_closest_section_comes_first(policies_search):
    found = policies_search("leave leave leave laptop laptop")

    assert [passage.section for passage in found.results] == [LEAVE.section, LAPTOP.section]


def test_an_edited_section_replaces_the_index(connection):
    embedder = create_stand_in_embedder()
    replace_index_if_changed(connection, [LEAVE, LAPTOP], embedder)
    edited = replace(LEAVE, text="3.1 Ask for leave a month early.")

    assert replace_index_if_changed(connection, [edited, LAPTOP], embedder)
    assert rank_sections_by_similarity(connection, embedder, "leave")[0].text == edited.text


def test_an_edited_scope_replaces_the_index_without_embedding_again(connection):
    embedder = create_stand_in_embedder()
    replace_index_if_changed(connection, [LEAVE, LAPTOP], embedder)
    edited = replace(LEAVE, scope="It applies after 80 days of service.")

    assert replace_index_if_changed(connection, [edited, LAPTOP], embedder)
    assert rank_sections_by_similarity(connection, embedder, "leave")[0].scope == edited.scope
    assert embedder.provider_client.documents_embedded == 2


def test_unchanged_policies_are_not_embedded_again(connection):
    embedder = create_stand_in_embedder()

    assert replace_index_if_changed(connection, [LEAVE, LAPTOP], embedder)
    assert not replace_index_if_changed(connection, [LEAVE, LAPTOP], embedder)
    assert embedder.provider_client.documents_embedded == 2


def test_removed_policy_and_changed_model_replace_the_index(connection):
    replace_index_if_changed(connection, [LEAVE, LAPTOP], create_stand_in_embedder())
    other_model = create_stand_in_embedder("other-model")

    assert replace_index_if_changed(connection, [LEAVE], other_model)
    ranked = rank_sections_by_similarity(connection, other_model, "laptop")
    assert [found.section for found in ranked] == [LEAVE.section]


def test_a_missing_index_is_an_error_not_an_empty_answer(connection):
    with pytest.raises(PoliciesNotIndexed):
        rank_sections_by_similarity(connection, create_stand_in_embedder(), "leave")

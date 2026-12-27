"""Show what an edited policy changes in the helpdesk's answers, before it goes live.

Compares the policies folder with the policies the helpdesk answers from now. Nothing goes live
unless a person answers "y" at the end.
"""

import asyncio
import os
import sys
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import psycopg
from langchain_core.embeddings import Embeddings

from helpdesk.chat.agent import Agent
from helpdesk.chat.models import create_chat_model
from helpdesk.chat.redaction import Redactor, create_redactor
from helpdesk.model_providers import MissingApiKey
from helpdesk.policy_preview.answer_changes import AnswerComparer, ComparedAnswers, NotCompared
from helpdesk.policy_preview.clause_changes import SCOPE, ClauseChange, find_clause_changes
from helpdesk.policy_preview.questions import read_saved_questions
from helpdesk.policy_search.embeddings import PolicyEmbedder, create_policy_embedder
from helpdesk.policy_search.index import read_live_sections, replace_index_if_changed
from helpdesk.policy_search.search import RankedSection, rank_sections_by_similarity
from helpdesk.policy_search.sections import PolicySection, read_policy_sections
from helpdesk.policy_search.tool import PoliciesSearch, create_search_of

# How many of the best search results decide what a question is about.
CLOSEST_SECTIONS = 2
SECONDS_BEFORE_SECOND_ATTEMPT = 60


def main() -> None:
    try:
        embedder = create_policy_embedder(os.environ["EMBEDDING_MODEL"])
        comparer = create_answer_comparer()
    except MissingApiKey as error:
        sys.exit(f"Preview not possible. {error}")
    redactor = create_redactor(os.environ["OFFICIAL_EMAILS"])

    # Autocommit, so that no transaction stays open while a person reads.
    with psycopg.connect(autocommit=True) as live, psycopg.connect(autocommit=True) as preview:
        edited_sections = read_policy_sections()
        clause_changes = find_clause_changes(read_live_sections(live), edited_sections)
        if not clause_changes:
            print("Nothing to preview: the helpdesk already answers from these policies.")
            return
        print_clause_changes(clause_changes, redactor)

        index_only_for_preview(preview, edited_sections, embedder)
        saved_questions = read_saved_questions()
        embedder_for_questions = remember_questions(embedder, saved_questions)
        live_search = create_search(live, embedder_for_questions)
        edited_search = create_search(preview, embedder_for_questions)

        questions = [
            question
            for question in saved_questions
            if is_about_an_edited_section(question, clause_changes, [live_search, edited_search])
        ]
        print(f"\nAsking {len(questions)} saved questions that these clauses may affect...", flush=True)
        compared = asyncio.run(comparer.compare_all_answers(questions, live_search, edited_search))
        print_answer_changes(compared, clause_changes, redactor)

        if is_approved_by_a_person():
            make_previewed_policies_live(preview)
            print("Approved: the helpdesk now answers from the edited policies.")
        else:
            print(
                "Not approved: the helpdesk keeps answering from the old policies. "
                "Correct the file and preview it again, or undo the edit."
            )


def create_answer_comparer() -> AnswerComparer:
    model = create_chat_model(os.environ["AGENT_MODEL"], float(os.environ["MODEL_TIMEOUT_SECONDS"]))
    agent = Agent(
        model=model,
        max_turns=int(os.environ["MAX_AGENT_TURNS"]),
        tool_timeout_seconds=float(os.environ["TOOL_TIMEOUT_SECONDS"]),
    )
    today = datetime.now(ZoneInfo(os.environ["COMPANY_TIMEZONE"])).date()
    return AnswerComparer(agent, model, today)


def index_only_for_preview(
    connection: psycopg.Connection, sections: list[PolicySection], embedder: PolicyEmbedder
) -> None:
    """A temporary table hides the real one of the same name, but only for this connection."""
    connection.execute("CREATE TEMP TABLE policy_sections AS SELECT * FROM policy_sections")
    replace_index_if_changed(connection, sections, embedder)


class RemembersQuestions(Embeddings):
    """Embeds the saved questions in one request, instead of one each for both versions."""

    def __init__(self, provider_client: Embeddings, saved_questions: list[str]):
        self.provider_client = provider_client
        embeddings = embed_within_limit(provider_client, saved_questions)
        self.known_questions = dict(zip(saved_questions, embeddings, strict=True))

    def embed_query(self, text: str) -> list[float]:
        if text not in self.known_questions:
            self.known_questions[text] = self.provider_client.embed_query(text)
        return self.known_questions[text]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.provider_client.embed_documents(texts)


def make_previewed_policies_live(connection: psycopg.Connection) -> None:
    """Copies exactly what was previewed, so this can't fail on a model call."""
    with connection.transaction():
        connection.execute("DELETE FROM public.policy_sections")
        connection.execute("INSERT INTO public.policy_sections SELECT * FROM pg_temp.policy_sections")


def remember_questions(embedder: PolicyEmbedder, saved_questions: list[str]) -> PolicyEmbedder:
    formatted_questions = [
        embedder.text_format.question.format(question=question) for question in saved_questions
    ]
    return replace(
        embedder, provider_client=RemembersQuestions(embedder.provider_client, formatted_questions)
    )


def embed_within_limit(provider_client: Embeddings, texts: list[str]) -> list[list[float]]:
    """The provider may refuse many questions at once, but accepts them a minute later."""
    try:
        return provider_client.embed_documents(texts)
    except Exception as error:
        print(f"\nTrying again in a minute, because embedding failed: {error!s:.200}", flush=True)
        time.sleep(SECONDS_BEFORE_SECOND_ATTEMPT)
        return provider_client.embed_documents(texts)


def create_search(connection: psycopg.Connection, embedder: PolicyEmbedder) -> PoliciesSearch:
    def rank_sections(question: str) -> list[RankedSection]:
        return rank_sections_by_similarity(connection, embedder, question)

    return create_search_of(
        rank_sections,
        max_results=int(os.environ["POLICY_SEARCH_MAX_RESULTS"]),
        min_similarity=float(os.environ["POLICY_SEARCH_MIN_SIMILARITY"]),
    )


def is_about_an_edited_section(
    question: str, clause_changes: list[ClauseChange], searches: list[PoliciesSearch]
) -> bool:
    """Asking everything would take long, and other answers can hardly change."""
    edited_sections = {(change.document, change.section) for change in clause_changes}
    return any(
        not edited_sections.isdisjoint(
            # A changed scope affects every section of its document.
            [(passage.document, passage.section), (passage.document, SCOPE)]
        )
        for search in searches
        for passage in search(question).results[:CLOSEST_SECTIONS]
    )


def print_clause_changes(clause_changes: list[ClauseChange], redactor: Redactor) -> None:
    print("=== Edited clauses")
    for change in clause_changes:
        print(f"\n{describe_clause(change)}")
        print(f"   before: {redactor.redact(change.before) or '(new)'}")
        print(f"   after:  {redactor.redact(change.after) or '(removed)'}")


def print_answer_changes(
    compared: list[ComparedAnswers | NotCompared],
    clause_changes: list[ClauseChange],
    redactor: Redactor,
) -> None:
    changed = [
        answers
        for answers in compared
        if isinstance(answers, ComparedAnswers) and answers.difference.is_changed
    ]
    print(f"\n=== Changed answers: {len(changed)} of {len(compared)}")
    for answers in changed:
        difference = redactor.redact_every_text(answers.difference)
        print(f"\n{difference.topic}: {difference.before}  ->  {difference.after}")
        print(f"   asked:  {answers.question}")
        print(f"   before: {redactor.redact(answers.before.answer)}")
        print(f"   after:  {redactor.redact(answers.after.answer)}")

    if not_compared := [a.question for a in compared if isinstance(a, NotCompared)]:
        print("\nCOULD NOT BE ASKED, so check these yourself:")
        print("\n".join(f"   {question}" for question in not_compared))
    if unseen := [c for c in clause_changes if not any(answers.cites(c) for answers in changed)]:
        print("\nNO CHANGED ANSWER SHOWS THESE EDITS, so read the clauses above:")
        print("\n".join(f"   {describe_clause(change)}" for change in unseen))


def describe_clause(change: ClauseChange) -> str:
    return f"{change.document}, {change.clause or f'section {change.section}'}"


def is_approved_by_a_person(read_answer: Callable[[str], str] = input) -> bool:
    try:
        return read_answer("\nMake these edits live? [y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:
        # Nobody is there to answer, for example in a script.
        print()
        return False


if __name__ == "__main__":
    main()

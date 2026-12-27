"""Turn text into embeddings. The only policy search code that knows about providers."""

from dataclasses import dataclass

from langchain.embeddings import init_embeddings
from langchain_core.embeddings import Embeddings

from helpdesk.model_connection import retry_connection_sync
from helpdesk.model_providers import require_api_key
from helpdesk.policy_search.sections import PolicySection


@dataclass(frozen=True)
class TextFormat:
    question: str
    section: str


PLAIN_FORMAT = TextFormat(question="{question}", section="{title}\n\n{text}")

# Some models expect questions and documents to be marked as such.
# https://ai.google.dev/gemini-api/docs/embeddings
MODEL_FORMATS = {
    "google_genai:gemini-embedding-2": TextFormat(
        question="task: search result | query: {question}",
        section="title: {title} | text: {text}",
    ),
}


@dataclass(frozen=True)
class PolicyEmbedder:
    model: str
    provider_client: Embeddings
    text_format: TextFormat

    def format_section(self, policy_section: PolicySection) -> str:
        return self.text_format.section.format(
            title=f"{policy_section.document}: {policy_section.section}", text=policy_section.text
        )

    def embed_formatted_sections(self, formatted_sections: list[str]) -> list[list[float]]:
        return retry_connection_sync(
            lambda: self.provider_client.embed_documents(formatted_sections)
        )

    def embed_question(self, question: str) -> list[float]:
        formatted_question = self.text_format.question.format(question=question)
        return retry_connection_sync(lambda: self.provider_client.embed_query(formatted_question))


def create_policy_embedder(model: str) -> PolicyEmbedder:
    """Connect to an embedding model, written as "provider:model"."""
    require_api_key(model)
    return PolicyEmbedder(
        model=model,
        provider_client=init_embeddings(model),
        text_format=MODEL_FORMATS.get(model, PLAIN_FORMAT),
    )

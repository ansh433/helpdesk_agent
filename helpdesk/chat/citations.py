"""Check in code that every clause an answer cites was really returned by policy search."""

import re
from dataclasses import dataclass

from pydantic import BaseModel

from helpdesk.policy_search.tool import PolicyPassage

CLAUSE_NUMBER = r"\d+\.\d+"
CLAUSE_AT_LINE_START = re.compile(rf"^({CLAUSE_NUMBER}) ", re.MULTILINE)

# The agent is told to write [Document name, 1.2]. Several clauses or documents may share brackets.
CITATION = re.compile(rf"\s*\[([^\[\]]*\b{CLAUSE_NUMBER}\b[^\[\]]*)\]")
CLAUSE_OR_DOCUMENT = re.compile(rf"\b({CLAUSE_NUMBER})\b|([^\W\d_][^,;\d]*)")


class Source(BaseModel, frozen=True):
    document: str
    clause: str


@dataclass(frozen=True)
class CheckedAnswer:
    answer: str
    sources: list[Source]
    removed_citations: list[str]


def remove_unsupported_citations(answer: str, passages: list[PolicyPassage]) -> CheckedAnswer:
    returned_clauses = {
        (passage.document.lower(), clause): Source(document=passage.document, clause=clause)
        for passage in passages
        for clause in CLAUSE_AT_LINE_START.findall(passage.text)
    }
    sources: list[Source] = []
    removed_citations: list[str] = []

    def keep_supported_clauses(citation: re.Match[str]) -> str:
        supported: list[Source] = []
        document = ""
        for clause, document_name in CLAUSE_OR_DOCUMENT.findall(citation.group(1)):
            if document_name:
                document = document_name.strip()
            elif source := returned_clauses.get((document.lower(), clause)):
                supported.append(source)
            else:
                removed_citations.append(f"{document}, {clause}")

        sources.extend(source for source in supported if source not in sources)
        if not supported:
            return ""
        return " [" + "; ".join(f"{s.document}, {s.clause}" for s in supported) + "]"

    checked_answer = CITATION.sub(keep_supported_clauses, answer).strip()
    return CheckedAnswer(checked_answer, sources, removed_citations)

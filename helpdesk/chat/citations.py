"""Check in code that every clause an answer cites was really returned by policy search."""

import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from helpdesk.policy_search.tool import PolicyPassage

CLAUSE_NUMBER = r"\d+\.\d+"
# A clause runs until the next one starts, so it includes any table in it.
CLAUSE_WITH_TEXT = re.compile(
    rf"^({CLAUSE_NUMBER}) (.*?)(?=^{CLAUSE_NUMBER} |\Z)", re.MULTILINE | re.DOTALL
)

# The agent is told to write [Document name, 1.2]. Several clauses or documents may share brackets.
# Anything in square brackets counts, so a citation without a clause number is removed as well.
CITATION = re.compile(r"\s*\[([^\[\]]*)\]")
CLAUSE = re.compile(rf"\b{CLAUSE_NUMBER}\b")
# What may stand around clause numbers, as in "clauses 1.2 and 1.3" or "1.2 to 1.4".
CONNECTING_WORD = r"\b(?:and|or|to|clauses?|sections?)\b"
CONNECTING_WORDS = re.compile(
    rf"^(?:{CONNECTING_WORD}|[\s&\u2013\u2014-])+|(?:{CONNECTING_WORD}|[\s&\u2013\u2014-])+$", re.IGNORECASE
)


class Source(BaseModel, frozen=True):
    document: str
    clause: str
    text: str = Field(description="The clause's exact wording, as search returned it.")


@dataclass(frozen=True)
class CheckedAnswer:
    answer: str
    sources: list[Source]
    removed_citations: list[str]


def remove_unsupported_citations(answer: str, passages: list[PolicyPassage]) -> CheckedAnswer:
    returned_clauses = {
        (passage.document.lower(), clause): Source(
            document=passage.document, clause=clause, text=text.strip()
        )
        for passage in passages
        for clause, text in CLAUSE_WITH_TEXT.findall(passage.text)
    }
    # Longest first, so "Leave policy" isn't found inside "Parental leave policy".
    titles = sorted({passage.document for passage in passages}, key=len, reverse=True)
    sources: list[Source] = []
    removed_citations: list[str] = []

    def keep_supported_clauses(citation: re.Match[str]) -> str:
        supported: list[Source] = []
        unsupported: list[str] = []
        document = ""
        for part in re.split("[,;]", replace_titles_with_marks(citation.group(1), titles)):
            # A part without a document name, such as "1.3", belongs to the last one named.
            named = CONNECTING_WORDS.sub("", CLAUSE.sub("", part))
            document = put_titles_back(named, titles) or document
            for clause in CLAUSE.findall(part):
                if source := returned_clauses.get((document.lower(), clause)):
                    supported.append(source)
                else:
                    unsupported.append(f"{document}, {clause}")

        if not supported and not unsupported:
            unsupported.append(citation.group(1))
        removed_citations.extend(unsupported)
        sources.extend(source for source in supported if source not in sources)
        if not supported:
            return ""
        return " [" + "; ".join(f"{s.document}, {s.clause}" for s in supported) + "]"

    checked_answer = CITATION.sub(keep_supported_clauses, answer).strip()
    return CheckedAnswer(checked_answer, sources, removed_citations)


def replace_titles_with_marks(citation: str, titles: list[str]) -> str:
    """A title may contain a comma, "and" or a number, which would otherwise split the citation."""
    for index, title in enumerate(titles):
        citation = re.sub(re.escape(title), title_mark(index), citation, flags=re.IGNORECASE)
    return citation


def put_titles_back(name: str, titles: list[str]) -> str:
    for index, title in enumerate(titles):
        name = name.replace(title_mark(index), title)
    return name


def title_mark(index: int) -> str:
    """One character that no real text uses, so it can't be mistaken for part of a citation."""
    return chr(0xE000 + index)


def remove_citations(answer: str) -> str:
    """Leaves other square brackets alone, such as the labels that redaction puts in."""
    return CITATION.sub(
        lambda citation: "" if CLAUSE.search(citation.group(1)) else citation.group(), answer
    )

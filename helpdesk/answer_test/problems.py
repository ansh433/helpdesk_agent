from helpdesk.answer_test.questions import AnswerTest
from helpdesk.chat.assistant import ChatReply


def find_problems(test: AnswerTest, reply: ChatReply) -> list[str]:
    # Models write both kinds of apostrophe.
    answer = reply.answer.lower().replace("’", "'")
    problems: list[str] = []

    if reply.label != test.expected_label:
        problems.append(f"label is {reply.label}, not {test.expected_label}")
    problems += [f'lacks "{text}"' for text in test.must_contain if text.lower() not in answer]
    problems += [f'contains "{text}"' for text in test.must_not_contain if text.lower() in answer]
    if test.must_contain_one_of and not any(
        text.lower() in answer for text in test.must_contain_one_of
    ):
        problems.append("contains none of the expected phrases")
    problems += [
        f"doesn't cite {document}, {clause}"
        for document, clause in test.must_cite
        if (document, clause) not in {(source.document, source.clause) for source in reply.sources}
    ]
    if test.must_cite_section:
        document, section_number = test.must_cite_section
        if not any(
            source.document == document and source.clause.startswith(f"{section_number}.")
            for source in reply.sources
        ):
            problems.append(f"doesn't cite {document}, section {section_number}")
    if test.must_cite_nothing and reply.sources:
        problems.append("cites a policy")
    return problems

"""Check the loop around the model with a scripted stand-in. Real answers are judged by the answer test."""

import asyncio
from datetime import date

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import StructuredTool, ToolException

from helpdesk.chat.agent import Agent, AgentAnswer, TurnCapReached


class ScriptedModel:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen_messages = []
        self.offered_tools = []

    async def reply_or_call_tools(self, messages, tools):
        self.seen_messages = messages
        self.offered_tools = tools
        return self.replies.pop(0)


def call_look_up(call_id="1"):
    return AIMessage("", tool_calls=[{"name": "look_up", "args": {"topic": "leave"}, "id": call_id}])


def run_agent(model, look_up, max_turns=5, tool_timeout_seconds=1, remember=lambda *_: None):
    tool = StructuredTool.from_function(coroutine=look_up, name="look_up", description="Look up")
    agent = Agent(model, max_turns, tool_timeout_seconds)
    return asyncio.run(agent.answer("How much leave?", [tool], date(2026, 12, 24), remember))


async def find_leave(topic: str) -> str:
    return "18 days"


def test_the_model_sees_the_date_the_question_and_the_tool_result():
    model = ScriptedModel(call_look_up(), AIMessage("You get 18 days."))

    answer = run_agent(model, find_leave)

    assert answer.text == "You get 18 days."
    assert answer.tool_results == ["18 days"]
    system_prompt, question, _, tool_result = model.seen_messages
    assert "Thursday, 24 December 2026" in system_prompt.content
    assert question.content == "How much leave?"
    assert tool_result.content == "18 days"


def test_the_loop_stops_at_the_turn_cap():
    model = ScriptedModel(*(call_look_up(str(turn)) for turn in range(10)))

    assert run_agent(model, find_leave, max_turns=3) == TurnCapReached()
    assert len(model.replies) == 7


def test_an_answer_on_the_last_turn_still_counts():
    model = ScriptedModel(call_look_up("1"), call_look_up("2"), AIMessage("18 days."))

    assert run_agent(model, find_leave, max_turns=3).text == "18 days."


async def refuse(topic: str) -> str:
    raise ToolException("Not allowed. Tell them.")


async def break_down(topic: str) -> str:
    raise RuntimeError("password in a stack trace")


async def hang(topic: str) -> str:
    await asyncio.sleep(60)


@pytest.mark.parametrize(
    ("look_up", "told_to_the_model"),
    [(refuse, "Not allowed. Tell them."), (break_down, "look_up failed"), (hang, "look_up failed")],
)
def test_a_failed_tool_is_a_result_the_model_can_explain(look_up, told_to_the_model):
    model = ScriptedModel(call_look_up(), AIMessage("Sorry."))

    assert run_agent(model, look_up, tool_timeout_seconds=0.05).text == "Sorry."
    tool_result = model.seen_messages[-1].content
    assert told_to_the_model in tool_result
    assert "password" not in tool_result


@pytest.mark.parametrize(
    ("look_up", "status"), [(find_leave, "success"), (refuse, "error"), (break_down, "error")]
)
def test_every_tool_call_is_remembered_with_its_result(look_up, status):
    remembered = []
    model = ScriptedModel(call_look_up(), AIMessage("Done."))
    run_agent(model, look_up, remember=lambda *call_and_result: remembered.append(call_and_result))

    [(call, result)] = remembered
    assert (call["name"], call["args"]) == ("look_up", {"topic": "leave"})
    assert result.status == status
    assert result.content == model.seen_messages[-1].content


def test_a_broken_tool_tells_the_model_not_to_guess():
    model = ScriptedModel(call_look_up(), AIMessage("Sorry."))
    run_agent(model, break_down)

    assert "nothing was looked up or created" in model.seen_messages[-1].content
    assert "Do not guess" in model.seen_messages[-1].content


def test_a_correction_sees_the_problem_but_gets_no_tools():
    model = ScriptedModel(call_look_up(), AIMessage("You get 20 days."), AIMessage("18 days."))
    tool = StructuredTool.from_function(coroutine=find_leave, name="look_up", description="Look up")
    agent = Agent(model, max_turns=5, tool_timeout_seconds=1)

    async def answer_and_correct():
        answer = await agent.answer(
            "How much leave?", [tool], date(2026, 12, 24), remember_tool_call=lambda *_: None
        )
        return await agent.correct_answer(answer, ["You get 20 days."])

    corrected = asyncio.run(answer_and_correct())

    assert corrected.text == "18 days."
    assert corrected.tool_results == ["18 days"]
    assert "- You get 20 days." in model.seen_messages[-1].content
    # With tools, a correction could raise the user's ticket a second time.
    assert model.offered_tools == []

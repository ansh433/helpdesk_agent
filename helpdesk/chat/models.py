"""Talk to a chat model. The provider is chosen in config, and every call has a time limit."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.tools import BaseTool
from pydantic import BaseModel

from helpdesk.model_providers import require_api_key


@dataclass(frozen=True)
class ChatModel:
    provider_client: BaseChatModel
    timeout_seconds: float

    async def ask_for[Answer: BaseModel](
        self, answer_type: type[Answer], messages: Sequence[BaseMessage]
    ) -> Answer:
        """Return an answer that is guaranteed to have the shape of `answer_type`."""
        structured_client = self.provider_client.with_structured_output(
            answer_type, method="json_schema"
        )
        async with asyncio.timeout(self.timeout_seconds):
            answer = await structured_client.ainvoke(messages)
        return answer_type.model_validate(answer)

    async def reply_or_call_tools(
        self, messages: Sequence[BaseMessage], tools: Sequence[BaseTool]
    ) -> AIMessage:
        async with asyncio.timeout(self.timeout_seconds):
            return await self.provider_client.bind_tools(tools).ainvoke(messages)


def create_chat_model(model: str, timeout_seconds: float) -> ChatModel:
    """Connect to a chat model, written as "provider:model"."""
    require_api_key(model)
    return ChatModel(
        # Temperature 0 keeps answers close to the source and the same from run to run.
        provider_client=init_chat_model(model, temperature=0),
        timeout_seconds=timeout_seconds,
    )

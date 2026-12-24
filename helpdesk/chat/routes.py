import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from helpdesk.chat.assistant import ChatReply, HelpdeskAssistant
from helpdesk.chat.message_cleanup import clean_message
from helpdesk.login.caller import Caller, create_caller_reader

logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    message: str


def create_chat_router(
    assistant: HelpdeskAssistant, token_signing_key: str, max_message_length: int
) -> APIRouter:
    router = APIRouter()
    read_caller = create_caller_reader(token_signing_key)

    @router.post("/chat")
    async def answer_message(
        request: ChatRequest, caller: Annotated[Caller, Depends(read_caller)]
    ) -> ChatReply:
        return await reply_to_message(assistant, request.message, caller, max_message_length)

    return router


async def reply_to_message(
    assistant: HelpdeskAssistant, raw_message: str, caller: Caller, max_message_length: int
) -> ChatReply:
    """Typed and spoken messages both go through here, so they get the same checks."""
    message = clean_message(raw_message)
    if not message.text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Please type a message.")
    if len(message.text) > max_message_length:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Please keep your message under {max_message_length} characters.",
        )

    try:
        return await assistant.reply(message, caller.identity, caller.access_token)
    except Exception as error:
        # Includes a failed input check: without its verdict, the agent must not run.
        logger.exception("No reply")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The assistant is temporarily unavailable. Please try again later.",
        ) from error

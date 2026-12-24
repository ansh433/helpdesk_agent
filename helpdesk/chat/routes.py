import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from helpdesk.access_tokens import read_access_token
from helpdesk.chat.assistant import ChatReply, HelpdeskAssistant
from helpdesk.chat.message_cleanup import clean_message

logger = logging.getLogger(__name__)

read_bearer_token = HTTPBearer(auto_error=False)


class ChatRequest(BaseModel):
    message: str


def create_chat_router(
    assistant: HelpdeskAssistant, token_signing_key: str, max_message_length: int
) -> APIRouter:
    router = APIRouter()

    @router.post("/chat")
    async def answer_message(
        request: ChatRequest,
        bearer_token: Annotated[HTTPAuthorizationCredentials | None, Depends(read_bearer_token)],
    ) -> ChatReply:
        access_token = bearer_token.credentials if bearer_token else ""
        caller = read_access_token(access_token, token_signing_key)
        if caller is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Please log in again.")

        message = clean_message(request.message)
        if not message.text:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Please type a message."
            )
        if len(message.text) > max_message_length:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Please keep your message under {max_message_length} characters.",
            )

        try:
            return await assistant.reply(message, caller, access_token)
        except Exception as error:
            # Includes a failed input check: without its verdict, the agent must not run.
            logger.exception("No reply")
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The assistant is temporarily unavailable. Please try again later.",
            ) from error

    return router

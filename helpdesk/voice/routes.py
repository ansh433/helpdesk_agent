import base64
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from helpdesk.chat.assistant import ChatReply, HelpdeskAssistant
from helpdesk.chat.routes import reply_to_message
from helpdesk.login.caller import Caller, create_caller_reader
from helpdesk.voice.speech_models import SpeechModels
from helpdesk.voice.spoken_answer import write_spoken_answer

logger = logging.getLogger(__name__)

# Browsers record speech at 6,000 to 20,000 bytes a second, so this leaves room.
MAX_BYTES_PER_SECOND = 32_000


class VoiceReply(ChatReply):
    heard_message: str
    # None when the answer couldn't be read aloud. It can still be read on the page.
    spoken_answer_wav_base64: str | None


def create_voice_router(
    assistant: HelpdeskAssistant,
    speech_models: SpeechModels,
    token_signing_key: str,
    max_message_length: int,
    max_recording_seconds: int,
) -> APIRouter:
    router = APIRouter()
    read_caller = create_caller_reader(token_signing_key)

    @router.post("/voice")
    async def answer_recording(
        request: Request, caller: Annotated[Caller, Depends(read_caller)]
    ) -> VoiceReply:
        recording = await read_recording(request, max_recording_seconds)
        heard_message = await transcribe_recording(
            speech_models, recording, request.headers.get("content-type", "")
        )
        reply = await reply_to_message(assistant, heard_message, caller, max_message_length)
        return VoiceReply(
            **reply.model_dump(),
            # Sent back to the page, so private details in it are hidden like in an answer.
            heard_message=assistant.redactor.redact(heard_message),
            spoken_answer_wav_base64=await speak_if_possible(speech_models, reply.answer),
        )

    return router


async def read_recording(request: Request, max_recording_seconds: int) -> bytes:
    recording = bytearray()
    async for chunk in request.stream():
        recording += chunk
        if len(recording) > max_recording_seconds * MAX_BYTES_PER_SECOND:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Please keep your recording under {max_recording_seconds} seconds.",
            )
    return bytes(recording)


async def transcribe_recording(
    speech_models: SpeechModels, recording: bytes, media_type: str
) -> str:
    if not media_type.startswith("audio/"):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Please send an audio recording."
        )
    try:
        heard_message = await speech_models.transcribe(recording, media_type) if recording else ""
    except Exception as error:
        logger.exception("Recording not transcribed")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            # Most failures here are the provider being busy, which passes quickly.
            detail="Voice is unavailable right now. Try again in a minute, or type your message.",
        ) from error

    if not heard_message:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="I didn't hear anything. Please try again, or type your message.",
        )
    return heard_message


async def speak_if_possible(speech_models: SpeechModels, answer: str) -> str | None:
    """Without speech the answer is still useful, and asking again could raise a second ticket."""
    try:
        spoken_answer = await speech_models.speak(write_spoken_answer(answer))
    except Exception:
        logger.exception("Answer not read aloud")
        return None
    return base64.b64encode(spoken_answer).decode()

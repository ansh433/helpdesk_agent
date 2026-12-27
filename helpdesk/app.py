"""Put the helpdesk app together from its settings."""

import logging
import os
from datetime import timedelta
from zoneinfo import ZoneInfo

from fastapi import FastAPI

from helpdesk.answer_trails.routes import create_answer_trails_router
from helpdesk.chat.agent import Agent
from helpdesk.chat.answer_check import AnswerChecker
from helpdesk.chat.assistant import HelpdeskAssistant
from helpdesk.chat.message_check import MessageChecker
from helpdesk.chat.models import create_chat_model
from helpdesk.chat.redaction import create_redactor
from helpdesk.chat.routes import create_chat_router
from helpdesk.login.credentials import read_login_lock
from helpdesk.login.routes import create_login_router
from helpdesk.model_providers import MissingApiKey
from helpdesk.page.routes import add_page
from helpdesk.policy_search.embeddings import create_policy_embedder
from helpdesk.policy_search.tool import create_policies_search
from helpdesk.request_size import LimitRequestSize
from helpdesk.voice.routes import create_voice_router
from helpdesk.voice.speech_models import SpeechModels, create_speech_models
from helpdesk.wrong_answer_reports.routes import create_wrong_answer_reports_router

logger = logging.getLogger("helpdesk")


def create_assistant() -> HelpdeskAssistant:
    model_timeout_seconds = float(os.environ["MODEL_TIMEOUT_SECONDS"])
    return HelpdeskAssistant(
        message_checker=MessageChecker(
            create_chat_model(os.environ["MESSAGE_CHECK_MODEL"], model_timeout_seconds)
        ),
        agent=Agent(
            model=create_chat_model(os.environ["AGENT_MODEL"], model_timeout_seconds),
            max_turns=int(os.environ["MAX_AGENT_TURNS"]),
            tool_timeout_seconds=float(os.environ["TOOL_TIMEOUT_SECONDS"]),
        ),
        answer_checker=(
            AnswerChecker(create_chat_model(os.environ["ANSWER_CHECK_MODEL"], model_timeout_seconds))
            if is_answer_check_on()
            else None
        ),
        redactor=create_redactor(os.environ["OFFICIAL_EMAILS"]),
        policies_search=create_policies_search(
            create_policy_embedder(os.environ["EMBEDDING_MODEL"]),
            max_results=int(os.environ["POLICY_SEARCH_MAX_RESULTS"]),
            min_similarity=float(os.environ["POLICY_SEARCH_MIN_SIMILARITY"]),
        ),
        mcp_server_url=os.environ["MCP_SERVER_URL"],
        company_timezone=ZoneInfo(os.environ["COMPANY_TIMEZONE"]),
        hr_email=os.environ["HR_EMAIL"],
    )


def is_answer_check_on() -> bool:
    """Any other spelling is a mistake, which must not switch a safety check off unnoticed."""
    match os.environ["ANSWER_CHECK"].lower():
        case "on":
            return True
        case "off":
            return False
        case other:
            raise ValueError(f'ANSWER_CHECK must be "on" or "off", not "{other}"')


def create_speech_models_if_possible() -> SpeechModels | None:
    """Without the speech provider's key, for example when only OpenAI is used, typing still works."""
    try:
        return create_speech_models(
            transcription_model=os.environ["TRANSCRIPTION_MODEL"],
            speech_model=os.environ["SPEECH_MODEL"],
            speech_voice=os.environ["SPEECH_VOICE"],
            timeout_seconds=float(os.environ["MODEL_TIMEOUT_SECONDS"]),
        )
    except MissingApiKey as error:
        logger.warning("Voice is off. %s", error)
        return None


def create_app() -> FastAPI:
    """Raise MissingApiKey if the helpdesk can't answer at all without a key that is missing."""
    logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
    logger.setLevel(logging.INFO)

    token_signing_key = os.environ["TOKEN_SIGNING_KEY"]
    max_message_length = int(os.environ["MAX_MESSAGE_LENGTH"])
    max_recording_seconds = int(os.environ["MAX_RECORDING_SECONDS"])

    assistant = create_assistant()
    speech_models = create_speech_models_if_possible()

    app = FastAPI(title="HR/IT helpdesk")
    app.add_middleware(
        LimitRequestSize,
        max_message_length=max_message_length,
        # Recordings are bigger, and limited by their length in seconds.
        paths_with_own_limit=frozenset({"/voice"}),
    )
    app.include_router(
        create_login_router(
            token_signing_key=token_signing_key,
            token_lifetime=timedelta(minutes=int(os.environ["TOKEN_LIFETIME_MINUTES"])),
            login_lock=read_login_lock(),
        )
    )
    app.include_router(
        create_chat_router(
            assistant,
            token_signing_key=token_signing_key,
            max_message_length=max_message_length,
        )
    )
    app.include_router(create_answer_trails_router(token_signing_key))
    app.include_router(create_wrong_answer_reports_router(token_signing_key, assistant.redactor))
    if speech_models is not None:
        app.include_router(
            create_voice_router(
                assistant,
                speech_models,
                token_signing_key=token_signing_key,
                max_message_length=max_message_length,
                max_recording_seconds=max_recording_seconds,
            )
        )
    add_page(
        app,
        demo_password=os.environ["DEMO_PASSWORD"],
        max_message_length=max_message_length,
        max_recording_seconds=max_recording_seconds,
        is_voice_available=speech_models is not None,
    )
    return app

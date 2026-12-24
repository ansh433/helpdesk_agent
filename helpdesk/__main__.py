"""Run the helpdesk app."""

import logging
import os
import sys
from datetime import timedelta
from zoneinfo import ZoneInfo

import uvicorn
from fastapi import FastAPI

from helpdesk.chat.agent import Agent
from helpdesk.chat.assistant import HelpdeskAssistant
from helpdesk.chat.message_check import MessageChecker
from helpdesk.chat.models import create_chat_model
from helpdesk.chat.redaction import create_redactor
from helpdesk.chat.routes import create_chat_router
from helpdesk.login.routes import create_login_router
from helpdesk.model_providers import MissingApiKey
from helpdesk.policy_search.embeddings import create_policy_embedder
from helpdesk.policy_search.tool import create_policies_search

PORT = 8000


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


def main() -> None:
    logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("helpdesk").setLevel(logging.INFO)

    token_signing_key = os.environ["TOKEN_SIGNING_KEY"]

    try:
        assistant = create_assistant()
    except MissingApiKey as error:
        sys.exit(f"Helpdesk not started. {error}")

    app = FastAPI(title="HR/IT helpdesk")
    app.include_router(
        create_login_router(
            token_signing_key=token_signing_key,
            token_lifetime=timedelta(minutes=int(os.environ["TOKEN_LIFETIME_MINUTES"])),
        )
    )
    app.include_router(
        create_chat_router(
            assistant,
            token_signing_key=token_signing_key,
            max_message_length=int(os.environ["MAX_MESSAGE_LENGTH"]),
        )
    )
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()

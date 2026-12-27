"""Ask the running helpdesk the way the page does: log in, then send one message."""

import os
import time

import httpx2

from helpdesk.chat.assistant import ChatReply

REPLY_TIMEOUT_SECONDS = 300
# The helpdesk answers 503 when the model provider is busy for longer than its own retries.
ATTEMPTS_WHEN_UNAVAILABLE = 6
SECONDS_BETWEEN_ATTEMPTS = 20


def log_in(email: str) -> str:
    response = httpx2.post(
        f"{os.environ['APP_URL']}/login",
        json={"email": email, "password": os.environ["DEMO_PASSWORD"]},
    )
    response.raise_for_status()
    return response.json()["access_token"]


def ask(question: str, access_token: str) -> ChatReply:
    for attempt in range(1, ATTEMPTS_WHEN_UNAVAILABLE + 1):
        response = httpx2.post(
            f"{os.environ['APP_URL']}/chat",
            json={"message": question},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=REPLY_TIMEOUT_SECONDS,
        )
        if response.status_code != 503 or attempt == ATTEMPTS_WHEN_UNAVAILABLE:
            break
        time.sleep(SECONDS_BETWEEN_ATTEMPTS)
    response.raise_for_status()
    return ChatReply.model_validate(response.json())

"""Try a model call again when the connection to the provider fails.

Only the one call is repeated. It changes nothing at the provider or here, unlike a whole request,
which may already have raised a ticket.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx2
from tenacity import (
    AsyncRetrying,
    Retrying,
    before_sleep_log,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)

ATTEMPTS = 4
# Doubles each time: 1, 2 and 4 seconds.
FIRST_WAIT_SECONDS = 1

NOT_CONNECTED = (httpx2.ConnectError, httpx2.ConnectTimeout)
DROPPED = (httpx2.ReadError, httpx2.WriteError, httpx2.RemoteProtocolError)
ANY_CONNECTION_ERROR = (*NOT_CONNECTED, *DROPPED)

ConnectionErrors = tuple[type[Exception], ...]


async def retry_connection[Result](
    call_model: Callable[[], Awaitable[Result]], errors: ConnectionErrors = ANY_CONNECTION_ERROR
) -> Result:
    # Without this, tenacity takes a lambda for an ordinary function and doesn't await its result.
    async def call_and_wait() -> Result:
        return await call_model()

    return await AsyncRetrying(**create_retry_rules(errors))(call_and_wait)


def retry_connection_sync[Result](call_model: Callable[[], Result]) -> Result:
    return Retrying(**create_retry_rules(ANY_CONNECTION_ERROR))(call_model)


def create_retry_rules(errors: ConnectionErrors) -> dict[str, Any]:
    return {
        "retry": retry_if_exception(lambda error: is_caused_by(error, errors)),
        "stop": stop_after_attempt(ATTEMPTS),
        "wait": wait_exponential(multiplier=FIRST_WAIT_SECONDS),
        "before_sleep": before_sleep_log(logger, logging.WARNING),
        "reraise": True,
    }


def is_caused_by(error: BaseException, kinds: ConnectionErrors) -> bool:
    """Some provider clients put their own error around the connection error."""
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, kinds):
            return True
        cause = cause.__cause__
    return False

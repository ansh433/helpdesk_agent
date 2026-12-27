"""Refuse a request that is too big before anything reads it, so it can't slow down everyone else."""

from fastapi import status
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# In JSON, one character takes at most 12 bytes, as an emoji written \ud83d\ude00.
MAX_BYTES_PER_CHARACTER = 12
# For the rest of the JSON, and for the few short fields of a login.
EXTRA_BYTES = 1000


class LimitRequestSize:
    """Works on the raw request, because the web framework would first read and parse all of it."""

    def __init__(self, app: ASGIApp, max_message_length: int, paths_with_own_limit: frozenset[str]):
        self.app = app
        self.max_bytes = max_message_length * MAX_BYTES_PER_CHARACTER + EXTRA_BYTES
        self.paths_with_own_limit = paths_with_own_limit
        self.refusal = JSONResponse(
            {"detail": f"Please keep your message under {max_message_length} characters."},
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            # Otherwise the server would go on receiving the rest of the message.
            headers={"Connection": "close"},
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in self.paths_with_own_limit:
            return await self.app(scope, receive, send)

        announced_bytes = Headers(scope=scope).get("content-length", "0")
        if announced_bytes.isdigit() and int(announced_bytes) > self.max_bytes:
            return await self.refusal(scope, receive, send)

        # The announced size can be missing or a lie, so what really arrives is counted too.
        received: list[Message] = []
        received_bytes = 0
        is_complete = False
        while not is_complete:
            message = await receive()
            received.append(message)
            received_bytes += len(message.get("body", b""))
            if received_bytes > self.max_bytes:
                return await self.refusal(scope, receive, send)
            is_complete = not message.get("more_body", False)

        async def receive_again() -> Message:
            return received.pop(0) if received else await receive()

        await self.app(scope, receive_again, send)

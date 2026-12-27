"""Work out who is sending a request, from the token they got at login."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from helpdesk.access_tokens import Identity, read_access_token

read_bearer_token = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Caller:
    identity: Identity
    access_token: str


def create_caller_reader(token_signing_key: str) -> Callable[..., Caller]:
    """A FastAPI dependency that refuses the request when the token isn't valid."""

    def read_caller(
        bearer_token: Annotated[HTTPAuthorizationCredentials | None, Depends(read_bearer_token)],
    ) -> Caller:
        access_token = bearer_token.credentials if bearer_token else ""
        identity = read_access_token(access_token, token_signing_key)
        if identity is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Please log in again.")
        return Caller(identity, access_token)

    return read_caller

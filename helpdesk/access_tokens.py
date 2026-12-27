"""The signed token that says who is asking. Issued at login, checked by the app and the MCP server."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, get_args

import jwt

Role = Literal["employee", "hr", "it"]

SIGNING_ALGORITHM = "HS256"


@dataclass(frozen=True)
class Identity:
    employee_id: str
    role: Role


def issue_access_token(identity: Identity, signing_key: str, lifetime: timedelta) -> str:
    issued_at = datetime.now(UTC)
    claims = {
        "sub": identity.employee_id,
        "role": identity.role,
        "iat": issued_at,
        "exp": issued_at + lifetime,
    }
    return jwt.encode(claims, signing_key, algorithm=SIGNING_ALGORITHM)


def read_access_token(token: str, signing_key: str) -> Identity | None:
    """Return who the token belongs to, or None if it is forged, expired or incomplete."""
    try:
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=[SIGNING_ALGORITHM],
            options={"require": ["sub", "role", "exp"]},
        )
    except jwt.InvalidTokenError:
        return None

    if claims["role"] not in get_args(Role):
        return None
    return Identity(employee_id=claims["sub"], role=claims["role"])

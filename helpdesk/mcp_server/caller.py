"""Who is calling. Comes only from the signed token in the request header, never from a tool input."""

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier

from helpdesk.access_tokens import Identity, read_access_token


class SignedTokenVerifier(TokenVerifier):
    """Checks the token on every request. The MCP library answers 401 when this returns None."""

    def __init__(self, signing_key: str) -> None:
        self._signing_key = signing_key

    async def verify_token(self, token: str) -> AccessToken | None:
        identity = read_access_token(token, self._signing_key)
        if identity is None:
            return None
        return AccessToken(
            token=token,
            client_id="helpdesk-app",
            scopes=[],
            subject=identity.employee_id,
            claims={"role": identity.role},
        )


def get_caller() -> Identity:
    access_token = get_access_token()
    if access_token is None:
        raise RuntimeError("A tool ran without a verified token")
    return Identity(employee_id=access_token.subject, role=access_token.claims["role"])

"""Run the MCP server: read-only tools for employee records."""

import os

import uvicorn
from mcp.server import MCPServer
from mcp.server.auth.settings import AuthSettings
from mcp.types import ToolAnnotations

from helpdesk.mcp_server import equipment, leave
from helpdesk.mcp_server.caller import SignedTokenVerifier

PORT = 8001

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)


def create_mcp_server(token_signing_key: str, token_issuer_url: str) -> MCPServer:
    server = MCPServer(
        "helpdesk-records",
        token_verifier=SignedTokenVerifier(token_signing_key),
        # No resource URL: the app attaches the user's token itself, so nothing has to discover
        # where to log in.
        auth=AuthSettings(issuer_url=token_issuer_url, resource_server_url=None),
    )
    server.tool(description=leave.DESCRIPTION, annotations=READ_ONLY)(leave.leave_get_balance)
    server.tool(description=equipment.DESCRIPTION, annotations=READ_ONLY)(
        equipment.assets_get_assigned
    )
    return server


def main() -> None:
    server = create_mcp_server(
        token_signing_key=os.environ["TOKEN_SIGNING_KEY"],
        token_issuer_url=os.environ["APP_URL"],
    )
    # Stateless: every request stands alone and carries its own token.
    # A non-local host turns off the library's localhost-only check, which would reject the app.
    # That check protects servers without login; this one needs a valid token on every request.
    app = server.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()

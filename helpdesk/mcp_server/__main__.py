"""Run the MCP server."""

import uvicorn

from helpdesk.mcp_server.app import create_mcp_app

PORT = 8001


def main() -> None:
    uvicorn.run(create_mcp_app(), host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()

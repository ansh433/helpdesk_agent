"""Talk to the running app and MCP server the way the finished helpdesk will: log in, then call tools."""

import asyncio
import os
from typing import Any

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult

needs_running_services = pytest.mark.skipif(
    "MCP_SERVER_URL" not in os.environ,
    reason="needs the running services: docker compose run --build --rm tests",
)


def post_login(email: str, password: str) -> httpx2.Response:
    return httpx2.post(
        f"{os.environ['APP_URL']}/login", json={"email": email, "password": password}
    )


def log_in(email: str) -> str:
    response = post_login(email, os.environ["DEMO_PASSWORD"])
    response.raise_for_status()
    return response.json()["access_token"]


def call_tool(token: str, tool: str, arguments: dict[str, Any]) -> CallToolResult:
    async def call() -> CallToolResult:
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx2.AsyncClient(headers=headers) as http_client:
            transport = streamable_http_client(os.environ["MCP_SERVER_URL"], http_client=http_client)
            async with Client(transport) as client:
                return await client.call_tool(tool, arguments)

    return asyncio.run(call())

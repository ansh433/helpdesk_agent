"""The MCP server's tools, in the form the agent uses. Which tools exist is up to the server."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from langchain_core.tools import BaseTool, StructuredTool, ToolException
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import Tool

# Called with the tool's name and the record it returned.
RememberRecord = Callable[[str, dict[str, Any]], None]


@asynccontextmanager
async def connect_records_tools(
    mcp_server_url: str,
    access_token: str,
    timeout_seconds: float,
    remember_record: RememberRecord,
) -> AsyncIterator[list[BaseTool]]:
    """Offer the server's tools for one request, made on behalf of the token's owner."""
    # The token is attached here, by code. The model never sees it.
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=timeout_seconds) as http_client:
        transport = streamable_http_client(mcp_server_url, http_client=http_client)
        async with Client(transport, read_timeout_seconds=timeout_seconds) as client:
            listed = await client.list_tools()
            yield [create_agent_tool(client, tool, remember_record) for tool in listed.tools]


def create_agent_tool(
    client: Client, tool: Tool, remember_record: RememberRecord
) -> BaseTool:
    async def call(**arguments: Any) -> str:
        result = await client.call_tool(tool.name, arguments)
        text = "\n".join(block.text for block in result.content if block.type == "text")
        if result.is_error:
            raise ToolException(text)
        if result.structured_content:
            remember_record(tool.name, result.structured_content)
        return text

    return StructuredTool(
        name=tool.name,
        description=tool.description or "",
        args_schema=tool.input_schema,
        coroutine=call,
    )

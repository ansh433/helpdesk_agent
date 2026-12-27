import asyncio
import json
import os

import pytest

from helpdesk.chat.records_tools import RecordsUnavailable, connect_records_tools
from tests.running_services import log_in, needs_running_services

CONNECT_TIMEOUT_SECONDS = 0.5


async def list_tools_of(mcp_server_url):
    async with connect_records_tools(
        mcp_server_url, "token", CONNECT_TIMEOUT_SECONDS, lambda *_: None
    ) as tools:
        return tools


async def list_tools_of_a_server_that_never_answers():
    async def never_answer(*_):
        await asyncio.sleep(60)

    server = await asyncio.start_server(never_answer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        return await list_tools_of(f"http://127.0.0.1:{port}/mcp")
    finally:
        server.close()


@pytest.mark.parametrize(
    "list_tools",
    [
        lambda: list_tools_of("http://127.0.0.1:1/mcp"),
        list_tools_of_a_server_that_never_answers,
    ],
    ids=["stopped", "hangs"],
)
def test_without_the_server_its_tools_are_offered_but_fail(list_tools):
    tools = asyncio.run(list_tools())

    assert [tool.name for tool in tools] == ["leave_get_balance", "assets_get_assigned"]
    for tool in tools:
        with pytest.raises(RecordsUnavailable):
            asyncio.run(tool.ainvoke({}))


@needs_running_services
def test_an_error_while_the_tools_are_in_use_is_not_hidden():
    async def fail_after_connecting():
        async with connect_records_tools(
            os.environ["MCP_SERVER_URL"], log_in("priya@example.com"), 10, lambda *_: None
        ):
            raise KeyError("model")

    # The connection reports it as part of a group.
    with pytest.raises((KeyError, ExceptionGroup)):
        asyncio.run(fail_after_connecting())


@needs_running_services
def test_the_stand_ins_match_the_servers_tools():
    """Otherwise a new or renamed tool would go missing whenever the server is down."""

    async def list_both():
        async with connect_records_tools(
            os.environ["MCP_SERVER_URL"], log_in("priya@example.com"), 10, lambda *_: None
        ) as tools:
            return tools, await list_tools_of("http://127.0.0.1:1/mcp")

    from_server, stand_ins = asyncio.run(list_both())

    assert {(tool.name, tool.description) for tool in from_server} == {
        (tool.name, tool.description) for tool in stand_ins
    }


@needs_running_services
def test_each_request_uses_its_own_login():
    """One person's login kept for the next request would show them someone else's records."""

    async def look_up_own_leave(token):
        async with connect_records_tools(
            os.environ["MCP_SERVER_URL"], token, 10, lambda *_: None
        ) as tools:
            [leave_get_balance] = [tool for tool in tools if tool.name == "leave_get_balance"]
            return json.loads(await leave_get_balance.ainvoke({}))["name"]

    async def look_up_both():
        return [
            await look_up_own_leave(log_in("priya@example.com")),
            await look_up_own_leave(log_in("sara@example.com")),
        ]

    assert asyncio.run(look_up_both()) == ["Priya Nair", "Sara Khan"]

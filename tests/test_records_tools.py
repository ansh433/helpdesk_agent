import asyncio
import json
import os

from helpdesk.chat.records_tools import connect_records_tools
from tests.running_services import log_in, needs_running_services

pytestmark = needs_running_services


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

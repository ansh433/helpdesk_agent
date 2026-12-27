"""What Vercel runs as the MCP server. It has no public address: only the app can reach it."""

import os

from helpdesk.database_setup.mcp_database_user import MCP_DATABASE_USER
from helpdesk.mcp_server.app import create_mcp_app
from helpdesk.vercel.settings import apply_shared_settings

apply_shared_settings()
# Vercel gives both services the database owner's login. This server uses its own read-only one.
os.environ["PGUSER"] = MCP_DATABASE_USER
os.environ["PGPASSWORD"] = os.environ["MCP_DATABASE_PASSWORD"]
os.environ["APP_URL"] = f"https://{os.environ.get('VERCEL_URL', 'localhost')}"

app = create_mcp_app()

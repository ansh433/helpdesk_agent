"""What Vercel runs as the app."""

import os

from helpdesk.app import create_app
from helpdesk.vercel.settings import apply_shared_settings

apply_shared_settings()
# Vercel gives the address of the private MCP service, without the path. It is unknown during the
# build, which also loads this file.
os.environ["MCP_SERVER_URL"] = os.environ.get("MCP_SERVICE_URL", "").rstrip("/") + "/mcp"

app = create_app()

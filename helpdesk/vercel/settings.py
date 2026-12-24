"""Fill in the settings that docker-compose.yml provides when the helpdesk runs on Vercel instead."""

import os
from pathlib import Path

DEFAULTS_FILE = Path(__file__).parents[2] / ".env.example"

# Public in .env.example, so online each needs a value of its own.
SECRETS = ("DEMO_PASSWORD", "MCP_DATABASE_PASSWORD", "TOKEN_SIGNING_KEY")


class UnsafeSecret(Exception):
    pass


def apply_shared_settings() -> None:
    """Use the defaults from .env.example for every setting Vercel doesn't have."""
    defaults = read_defaults(DEFAULTS_FILE.read_text(encoding="utf-8"))
    for name in SECRETS:
        if os.environ.get(name, "") in ("", defaults[name]):
            raise UnsafeSecret(
                f"Add {name} to the project's environment variables on Vercel, "
                "with a value that isn't in .env.example."
            )
    for name, value in defaults.items():
        os.environ.setdefault(name, value)

    # Neon's pooled address, the default, refuses the time limit in PGOPTIONS.
    os.environ["PGHOST"] = os.environ["PGHOST_UNPOOLED"]
    os.environ["PGSSLMODE"] = "require"
    os.environ["PGCONNECT_TIMEOUT"] = os.environ["DATABASE_CONNECT_TIMEOUT_SECONDS"]
    os.environ["PGOPTIONS"] = (
        f"-c statement_timeout={os.environ['DATABASE_QUERY_TIMEOUT_SECONDS']}s"
    )


def read_defaults(env_file_text: str) -> dict[str, str]:
    settings = (
        line.partition("=")
        for line in env_file_text.splitlines()
        if "=" in line and not line.startswith("#")
    )
    return {name: value for name, _, value in settings}

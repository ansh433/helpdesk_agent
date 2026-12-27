"""Create the tables and fill them with sample data. Safe to run again."""

import os
from pathlib import Path

import psycopg

from helpdesk.database_setup.mcp_database_user import set_up_mcp_database_user
from helpdesk.database_setup.sample_data import replace_sample_data

SCHEMA_FILE = Path(__file__).parent / "schema.sql"
RECORD_ACCESS_FILE = Path(__file__).parent / "record_access.sql"


def main() -> None:
    demo_password = os.environ["DEMO_PASSWORD"]
    mcp_database_password = os.environ["MCP_DATABASE_PASSWORD"]

    # The connection settings come from the standard PGHOST, PGUSER, ... variables.
    with psycopg.connect() as connection:
        connection.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        set_up_mcp_database_user(connection, mcp_database_password)
        replace_sample_data(connection, demo_password)
        connection.execute(RECORD_ACCESS_FILE.read_text(encoding="utf-8"))

    print("Database ready: tables created and sample data loaded.")


if __name__ == "__main__":
    main()

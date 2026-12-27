import psycopg
from psycopg import sql

MCP_DATABASE_USER = "helpdesk_mcp"


def set_up_mcp_database_user(connection: psycopg.Connection, password: str) -> None:
    """Give the MCP server a login that can read only what its tools return.

    It can't change anything, and it can't read passwords, tickets, emails, phones or government IDs.
    """
    user = sql.Identifier(MCP_DATABASE_USER)

    with connection.transaction():
        user_exists = connection.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s", [MCP_DATABASE_USER]
        ).fetchone()
        if not user_exists:
            connection.execute(sql.SQL("CREATE ROLE {}").format(user))

        connection.execute(
            sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(user, sql.Literal(password))
        )
        connection.execute(
            sql.SQL("GRANT SELECT (employee_id, full_name) ON employees TO {}").format(user)
        )
        connection.execute(sql.SQL("GRANT SELECT ON leave_balances, assets TO {}").format(user))

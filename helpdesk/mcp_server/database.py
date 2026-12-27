from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from helpdesk.access_tokens import Identity


@contextmanager
def connect_as(caller: Identity) -> Iterator[psycopg.Connection]:
    """Connect so that the database itself shows only the rows this caller may see.

    The rules are in database_setup/record_access.sql.
    """
    with psycopg.connect() as connection:
        # "true" makes the database forget the caller when the transaction ends, so a reused
        # connection can never carry one person's access over to the next.
        connection.execute(
            """
            SELECT set_config('helpdesk.caller_id', %s, true),
                   set_config('helpdesk.caller_role', %s, true)
            """,
            [caller.employee_id, caller.role],
        )
        yield connection

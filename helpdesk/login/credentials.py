from dataclasses import dataclass

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from helpdesk.access_tokens import Identity

password_hasher = PasswordHasher()

# Checked when the email is unknown, so that both kinds of failed login take equally long.
# Otherwise the response time would reveal which emails have an account.
UNKNOWN_EMAIL_HASH = password_hasher.hash("no account has this password")


@dataclass(frozen=True)
class LoggedInEmployee:
    identity: Identity
    full_name: str


def find_employee_by_credentials(
    connection: psycopg.Connection, email: str, password: str
) -> LoggedInEmployee | None:
    """Return who is logging in, or None if the email or password is wrong."""
    account = connection.execute(
        """
        SELECT employee_id, role, full_name, password_hash
        FROM employees JOIN logins USING (employee_id)
        WHERE lower(email) = lower(%s)
        """,
        [email.strip()],
    ).fetchone()

    if account is None:
        is_password_correct(password, UNKNOWN_EMAIL_HASH)
        return None

    employee_id, role, full_name, password_hash = account
    if not is_password_correct(password, password_hash):
        return None
    return LoggedInEmployee(Identity(employee_id, role), full_name)


def is_password_correct(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False

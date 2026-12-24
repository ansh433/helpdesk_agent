import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from helpdesk.access_tokens import Identity

password_hasher = PasswordHasher()

# Checked when the email is unknown, so that both kinds of failed login take equally long.
# Otherwise the response time would reveal which emails have an account.
UNKNOWN_EMAIL_HASH = password_hasher.hash("no account has this password")


def find_identity_by_credentials(
    connection: psycopg.Connection, email: str, password: str
) -> Identity | None:
    """Return who is logging in, or None if the email or password is wrong."""
    account = connection.execute(
        """
        SELECT employee_id, role, password_hash
        FROM employees JOIN logins USING (employee_id)
        WHERE lower(email) = lower(%s)
        """,
        [email.strip()],
    ).fetchone()

    if account is None:
        is_password_correct(password, UNKNOWN_EMAIL_HASH)
        return None

    employee_id, role, password_hash = account
    if not is_password_correct(password, password_hash):
        return None
    return Identity(employee_id, role)


def is_password_correct(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False

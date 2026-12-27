import os
from dataclasses import dataclass
from datetime import timedelta

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from helpdesk.access_tokens import Identity, Role

password_hasher = PasswordHasher()

# Checked when the email is unknown or the account is locked, so that every kind of failed login takes equally long.
# Otherwise the response time would reveal which emails have an account.
UNKNOWN_EMAIL_HASH = password_hasher.hash("no account has this password")


@dataclass(frozen=True)
class LoginLock:
    """After this many wrong passwords in a row, an account is locked for a while."""

    max_attempts: int
    duration: timedelta


def read_login_lock() -> LoginLock:
    return LoginLock(
        max_attempts=int(os.environ["MAX_LOGIN_ATTEMPTS"]),
        duration=timedelta(minutes=int(os.environ["LOGIN_LOCK_MINUTES"])),
    )


@dataclass(frozen=True)
class LoggedInEmployee:
    identity: Identity
    full_name: str


def log_in_with_password(
    connection: psycopg.Connection, email: str, password: str, lock: LoginLock
) -> LoggedInEmployee | None:
    """Return who is logging in, or None if the email or password is wrong or the account is locked."""
    account = count_attempt_unless_locked(connection, email, lock)
    if account is None:
        is_password_correct(password, UNKNOWN_EMAIL_HASH)
        return None

    employee_id, role, full_name, password_hash = account
    if not is_password_correct(password, password_hash):
        return None
    forget_failed_attempts(connection, employee_id)
    return LoggedInEmployee(Identity(employee_id, role), full_name)


def count_attempt_unless_locked(
    connection: psycopg.Connection, email: str, lock: LoginLock
) -> tuple[str, Role, str, str] | None:
    """Count the attempt before the password is checked, so guesses sent at once all count.

    An attempt on a locked account changes nothing, so guessing on can't keep the owner out longer.
    """
    # Committed right away, so that a slow password check doesn't hold up other logins.
    with connection.transaction():
        return connection.execute(
            """
            UPDATE logins SET
                failed_attempts = CASE WHEN locked_until IS NULL THEN failed_attempts + 1 ELSE 1 END,
                locked_until = CASE
                    WHEN locked_until IS NULL AND failed_attempts + 1 >= %(max_attempts)s
                    THEN now() + %(duration)s
                END
            FROM employees
            WHERE employees.employee_id = logins.employee_id
              AND lower(employees.email) = lower(%(email)s)
              AND (locked_until IS NULL OR locked_until <= now())
            RETURNING logins.employee_id, role, full_name, password_hash
            """,
            {"email": email.strip(), "max_attempts": lock.max_attempts, "duration": lock.duration},
        ).fetchone()


def forget_failed_attempts(connection: psycopg.Connection, employee_id: str) -> None:
    with connection.transaction():
        connection.execute(
            "UPDATE logins SET failed_attempts = 0, locked_until = NULL WHERE employee_id = %s",
            [employee_id],
        )


def is_password_correct(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False

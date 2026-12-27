import os
from contextlib import nullcontext
from datetime import timedelta

import psycopg
import pytest

from helpdesk.access_tokens import Identity, read_access_token
from helpdesk.login import credentials
from tests.running_services import log_in, needs_running_services, post_login

pytestmark = needs_running_services

LOCK = credentials.LoginLock(max_attempts=5, duration=timedelta(minutes=30))


def log_in_as(connection, email, password):
    return credentials.log_in_with_password(connection, email, password, LOCK)


@pytest.fixture
def connection():
    """Start with no failed logins, and roll everything back so that no account stays locked."""
    with (
        psycopg.connect(os.environ["OWNER_DATABASE_URL"]) as connection,
        connection.transaction(force_rollback=True),
    ):
        connection.execute("UPDATE logins SET failed_attempts = 0, locked_until = NULL")
        yield connection


@pytest.mark.parametrize(
    ("email", "identity"),
    [
        ("priya@example.com", Identity("E102", "employee")),
        ("rahul@example.com", Identity("E201", "hr")),
        ("sara@example.com", Identity("E301", "it")),
        ("Priya@Example.com", Identity("E102", "employee")),
    ],
)
def test_login_returns_a_token_for_that_person(email, identity):
    assert read_access_token(log_in(email), os.environ["TOKEN_SIGNING_KEY"]) == identity


def test_login_returns_the_name_for_the_page():
    login = post_login("priya@example.com", os.environ["DEMO_PASSWORD"]).json()

    assert login["full_name"] == "Priya Nair"


def test_wrong_password_and_unknown_email_get_the_same_answer():
    wrong_password = post_login("priya@example.com", "wrong")
    unknown_email = post_login("nobody@example.com", os.environ["DEMO_PASSWORD"])

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_an_unknown_email_takes_as_long_as_a_wrong_password(monkeypatch):
    class NoAccounts:
        transaction = nullcontext

        def execute(self, *_):
            return self

        def fetchone(self):
            return None

    checked_hashes = []
    monkeypatch.setattr(
        credentials, "is_password_correct", lambda _, password_hash: checked_hashes.append(password_hash)
    )

    assert log_in_as(NoAccounts(), "nobody@example.com", "x") is None
    assert checked_hashes == [credentials.UNKNOWN_EMAIL_HASH]


def test_five_wrong_passwords_lock_only_that_account(connection):
    right_password = os.environ["DEMO_PASSWORD"]
    for _ in range(LOCK.max_attempts):
        assert log_in_as(connection, "priya@example.com", "wrong") is None

    assert log_in_as(connection, "priya@example.com", right_password) is None
    assert log_in_as(connection, "sara@example.com", right_password) is not None


def test_the_lock_ends_by_itself_and_counting_starts_again(connection):
    for _ in range(LOCK.max_attempts):
        log_in_as(connection, "priya@example.com", "wrong")
    connection.execute("UPDATE logins SET locked_until = now() WHERE locked_until IS NOT NULL")

    assert log_in_as(connection, "priya@example.com", "wrong") is None
    assert log_in_as(connection, "priya@example.com", os.environ["DEMO_PASSWORD"]) is not None


def test_a_right_password_forgets_earlier_mistakes(connection):
    for password in ["wrong"] * 4 + [os.environ["DEMO_PASSWORD"]] + ["wrong"] * 4:
        log_in_as(connection, "priya@example.com", password)

    assert log_in_as(connection, "priya@example.com", os.environ["DEMO_PASSWORD"]) is not None


def test_guessing_on_does_not_make_the_lock_longer(connection):
    def read_end_of_lock():
        return connection.execute("SELECT max(locked_until) FROM logins").fetchone()

    for _ in range(LOCK.max_attempts):
        log_in_as(connection, "priya@example.com", "wrong")
    end_of_lock = read_end_of_lock()
    log_in_as(connection, "priya@example.com", "wrong")

    assert end_of_lock != (None,)
    assert read_end_of_lock() == end_of_lock

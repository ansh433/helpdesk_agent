import os

import pytest

from helpdesk.access_tokens import Identity, read_access_token
from helpdesk.login import credentials
from tests.running_services import log_in, needs_running_services, post_login

pytestmark = needs_running_services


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
        def execute(self, *_):
            return self

        def fetchone(self):
            return None

    checked_hashes = []
    monkeypatch.setattr(
        credentials, "is_password_correct", lambda _, password_hash: checked_hashes.append(password_hash)
    )

    assert credentials.find_employee_by_credentials(NoAccounts(), "nobody@example.com", "x") is None
    assert checked_hashes == [credentials.UNKNOWN_EMAIL_HASH]

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from helpdesk.access_tokens import Identity, issue_access_token, read_access_token

SIGNING_KEY = "a-signing-key-used-only-in-this-test"
PRIYA = Identity(employee_id="E102", role="employee")


def test_issued_token_says_who_it_belongs_to():
    token = issue_access_token(PRIYA, SIGNING_KEY, timedelta(minutes=60))

    assert read_access_token(token, SIGNING_KEY) == PRIYA


def test_expired_token_is_rejected():
    token = issue_access_token(PRIYA, SIGNING_KEY, timedelta(seconds=-1))

    assert read_access_token(token, SIGNING_KEY) is None


def test_token_signed_with_another_key_is_rejected():
    token = issue_access_token(PRIYA, "a-different-signing-key-of-the-forger", timedelta(minutes=60))

    assert read_access_token(token, SIGNING_KEY) is None


def test_unsigned_token_is_rejected():
    claims = {"sub": "E102", "role": "hr", "exp": datetime.now(UTC) + timedelta(minutes=60)}

    assert read_access_token(jwt.encode(claims, None, algorithm="none"), SIGNING_KEY) is None


@pytest.mark.parametrize(
    "wrong_claims", [{"sub": None}, {"role": None}, {"exp": None}, {"role": "manager"}]
)
def test_incomplete_token_is_rejected(wrong_claims):
    claims = {"sub": "E102", "role": "hr", "exp": datetime.now(UTC) + timedelta(minutes=60)}
    changed = {name: value for name, value in (claims | wrong_claims).items() if value is not None}

    assert read_access_token(jwt.encode(changed, SIGNING_KEY), SIGNING_KEY) is None

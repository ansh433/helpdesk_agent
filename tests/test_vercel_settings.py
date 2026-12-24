import os

import pytest

from helpdesk.vercel.settings import (
    DEFAULTS_FILE,
    SECRETS,
    UnsafeSecret,
    apply_shared_settings,
    read_defaults,
)


@pytest.fixture
def vercel_environment(monkeypatch):
    environment = {name: f"own-{name}" for name in SECRETS}
    environment |= {"PGHOST": "pooled.example", "PGHOST_UNPOOLED": "direct.example"}
    monkeypatch.setattr(os, "environ", environment)
    return environment


def test_missing_settings_get_the_shared_defaults(vercel_environment):
    vercel_environment["MAX_AGENT_TURNS"] = "3"

    apply_shared_settings()

    assert vercel_environment["MAX_AGENT_TURNS"] == "3"
    assert vercel_environment["TOOL_TIMEOUT_SECONDS"] == "15"
    assert vercel_environment["PGHOST"] == "direct.example"


@pytest.mark.parametrize("secret", SECRETS)
@pytest.mark.parametrize("is_missing", [True, False])
def test_public_or_missing_secrets_are_refused(vercel_environment, secret, is_missing):
    public_value = read_defaults(DEFAULTS_FILE.read_text(encoding="utf-8"))[secret]
    vercel_environment[secret] = "" if is_missing else public_value

    with pytest.raises(UnsafeSecret, match=secret):
        apply_shared_settings()

import csv
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from helpdesk.database_setup.sample_data import SAMPLE_DATA_FOLDER
from helpdesk.login.demo_accounts import DEMO_ACCOUNTS
from helpdesk.page import routes
from helpdesk.page.routes import add_page
from helpdesk.page.shortcuts import SHORTCUTS


def test_the_page_and_its_settings_are_served():
    app = FastAPI()
    add_page(
        app,
        demo_password="demo",
        max_message_length=50,
        max_recording_seconds=5,
        is_voice_available=False,
    )
    client = TestClient(app)

    assert "<title>HR/IT helpdesk</title>" in client.get("/").text
    assert client.get("/page.js").status_code == 200
    assert client.get("/page-settings").json()["is_voice_available"] is False


def test_shortcuts_are_found_by_what_follows_the_slash():
    commands = [shortcut.command for shortcut in SHORTCUTS]

    assert all(command.startswith("/") and command.islower() for command in commands)
    assert len(set(commands)) == len(commands)


def test_the_page_never_adds_text_as_html():
    """An answer or a policy could otherwise run code in the page."""
    scripts = list((Path(routes.__file__).parent / "static").glob("*.js"))
    adds_html = re.compile(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|setHTMLUnsafe")

    assert scripts
    assert [script.name for script in scripts if adds_html.search(script.read_text("utf-8"))] == []


def test_demo_buttons_match_the_sample_employees():
    with (SAMPLE_DATA_FOLDER / "employees.csv").open(encoding="utf-8", newline="") as csv_file:
        employees = {row["email"]: row for row in csv.DictReader(csv_file)}

    for account in DEMO_ACCOUNTS:
        employee = employees[account.email]
        assert employee["full_name"].startswith(account.first_name)
        assert employee["role"] == account.role

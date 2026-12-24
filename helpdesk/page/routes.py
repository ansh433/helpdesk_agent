from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from helpdesk.login.demo_accounts import DEMO_ACCOUNTS, DemoAccount
from helpdesk.page.shortcuts import SHORTCUTS, Shortcut

STATIC_FILES = Path(__file__).parent / "static"


class PageSettings(BaseModel):
    demo_accounts: list[DemoAccount]
    demo_password: str
    shortcuts: list[Shortcut]
    max_message_length: int
    max_recording_seconds: int
    is_voice_available: bool


def add_page(
    app: FastAPI,
    demo_password: str,
    max_message_length: int,
    max_recording_seconds: int,
    is_voice_available: bool,
) -> None:
    """Add this last: the page's files are served for every path that no other route claims."""
    page_settings = PageSettings(
        demo_accounts=DEMO_ACCOUNTS,
        demo_password=demo_password,
        shortcuts=SHORTCUTS,
        max_message_length=max_message_length,
        max_recording_seconds=max_recording_seconds,
        is_voice_available=is_voice_available,
    )
    router = APIRouter()

    @router.get("/page-settings")
    def read_page_settings() -> PageSettings:
        return page_settings

    app.include_router(router)
    app.mount("/", StaticFiles(directory=STATIC_FILES, html=True))

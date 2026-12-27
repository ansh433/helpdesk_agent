"""Common requests, offered on an empty page and when someone types "/" in the message box."""

from pydantic import BaseModel, Field


class Shortcut(BaseModel, frozen=True):
    command: str
    message: str
    is_complete: bool = Field(
        default=True, description="Whether it can be sent as it is, without more from the user."
    )


SHORTCUTS = [
    Shortcut(command="/leave", message="How much leave do I have left?"),
    Shortcut(command="/equipment", message="What equipment do I have?"),
    Shortcut(command="/notice", message="How much notice do I need to give for a week off?"),
    Shortcut(command="/ticket", message="Raise a ticket about ", is_complete=False),
    # The page itself recognises this message, followed by an ID. See static/trail.js.
    Shortcut(command="/answer", message="Look up answer ", is_complete=False),
]

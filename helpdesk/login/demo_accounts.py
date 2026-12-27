"""The accounts behind the login page's one-click buttons: one for each role."""

from pydantic import BaseModel

from helpdesk.access_tokens import Role


class DemoAccount(BaseModel, frozen=True):
    first_name: str
    role: Role
    email: str


DEMO_ACCOUNTS = [
    DemoAccount(first_name="Priya", role="employee", email="priya@example.com"),
    DemoAccount(first_name="Rahul", role="hr", email="rahul@example.com"),
    DemoAccount(first_name="Sara", role="it", email="sara@example.com"),
]

from datetime import timedelta
from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from helpdesk.access_tokens import Role, issue_access_token
from helpdesk.login.credentials import find_employee_by_credentials


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int
    employee_id: str
    full_name: str
    role: Role


def create_login_router(token_signing_key: str, token_lifetime: timedelta) -> APIRouter:
    router = APIRouter()

    @router.post("/login")
    def log_in(credentials: LoginRequest) -> LoginResponse:
        with psycopg.connect() as connection:
            employee = find_employee_by_credentials(
                connection, credentials.email, credentials.password
            )
        if employee is None:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, detail="The email or password is incorrect."
            )

        return LoginResponse(
            access_token=issue_access_token(
                employee.identity, token_signing_key, token_lifetime
            ),
            expires_in_seconds=int(token_lifetime.total_seconds()),
            employee_id=employee.identity.employee_id,
            full_name=employee.full_name,
            role=employee.identity.role,
        )

    return router

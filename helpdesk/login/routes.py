from datetime import timedelta
from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from helpdesk.access_tokens import Role, issue_access_token
from helpdesk.login.credentials import LoginLock, log_in_with_password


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


def create_login_router(
    token_signing_key: str, token_lifetime: timedelta, login_lock: LoginLock
) -> APIRouter:
    router = APIRouter()
    # The same words for every failure, so they don't reveal which emails have an account or
    # whether one is locked right now.
    login_failed_message = (
        "The email or password is incorrect, or the account is locked. After "
        f"{login_lock.max_attempts} wrong passwords, an account is locked for "
        f"{login_lock.duration.total_seconds() / 60:.0f} minutes."
    )

    @router.post("/login")
    def log_in(credentials: LoginRequest) -> LoginResponse:
        with psycopg.connect() as connection:
            employee = log_in_with_password(
                connection, credentials.email, credentials.password, login_lock
            )
        if employee is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=login_failed_message)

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

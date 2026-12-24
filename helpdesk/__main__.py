"""Run the helpdesk app."""

import os
from datetime import timedelta

import uvicorn
from fastapi import FastAPI

from helpdesk.login.routes import create_login_router

PORT = 8000


def main() -> None:
    app = FastAPI(title="HR/IT helpdesk")
    app.include_router(
        create_login_router(
            token_signing_key=os.environ["TOKEN_SIGNING_KEY"],
            token_lifetime=timedelta(minutes=int(os.environ["TOKEN_LIFETIME_MINUTES"])),
        )
    )
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()

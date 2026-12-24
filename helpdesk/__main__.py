"""Run the helpdesk app."""

import sys

import uvicorn

from helpdesk.app import create_app
from helpdesk.model_providers import MissingApiKey

PORT = 8000


def main() -> None:
    try:
        app = create_app()
    except MissingApiKey as error:
        sys.exit(f"Helpdesk not started. {error}")
    uvicorn.run(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()

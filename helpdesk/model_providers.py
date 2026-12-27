"""Which API key each model provider needs. Models are written in config as "provider:model"."""

import os

API_KEY_VARIABLES = {"google_genai": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}


class MissingApiKey(Exception):
    pass


def require_api_key(model: str) -> None:
    provider = model.partition(":")[0]
    api_key_variable = API_KEY_VARIABLES.get(provider)
    if api_key_variable is None:
        raise ValueError(
            f'The model "{model}" must start with one of: '
            + ", ".join(f"{known_provider}:" for known_provider in API_KEY_VARIABLES)
        )
    if not os.environ.get(api_key_variable):
        raise MissingApiKey(f"{model} needs {api_key_variable}. Add it to .env.")

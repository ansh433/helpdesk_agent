FROM python:3.13-slim AS app

RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY helpdesk ./helpdesk
COPY policies ./policies
COPY regressions ./regressions

FROM app AS tests

RUN uv sync --locked
COPY tests ./tests
# The settings tests compare with it.
COPY .env.example ./

# syntax=docker/dockerfile:1.7
FROM python:3.14-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

FROM python:3.14-slim-bookworm
RUN useradd --system --home /app app
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY volidam_bots ./volidam_bots
USER app
# The bot touches this file every 15 seconds while its event loop runs.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD test -n "$(find /tmp/bot.alive -mmin -1)" || exit 1
CMD ["python", "-m", "volidam_bots.customer"]

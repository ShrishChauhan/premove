# Build from the repo root: docker build -f api/Dockerfile .
FROM ghcr.io/astral-sh/uv:0.13.10 AS uv

FROM python:3.13-slim-trixie AS build
COPY --from=uv /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
WORKDIR /app

# Third-party packages first. This layer stays cached until uv.lock changes.
COPY pyproject.toml uv.lock ./
COPY api/pyproject.toml api/pyproject.toml
COPY workers/pyproject.toml workers/pyproject.toml
# uv checks the lock against every workspace member. The image installs premove-chess, never ml.
COPY ml/pyproject.toml ml/pyproject.toml
COPY packages/chess-core-py/pyproject.toml packages/chess-core-py/pyproject.toml
RUN uv sync --locked --no-dev --package premove-api --no-install-workspace

COPY packages/chess-core-py/src packages/chess-core-py/src
COPY api/src api/src
RUN uv sync --locked --no-dev --package premove-api --no-editable

# Same base as the build stage, because the venv links to its python.
FROM python:3.13-slim-trixie
RUN useradd --system --uid 10001 app
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"
WORKDIR /app
# The deploy runs `alembic upgrade head` in this image. Alembic reads [tool.alembic] in pyproject.toml.
COPY pyproject.toml ./
COPY api/migrations api/migrations
USER app
EXPOSE 8000
# Uvicorn reads WEB_CONCURRENCY as its default worker count, so no --workers flag.
# One process locally. compose.prod.yaml sets it from the size preset.
ENV WEB_CONCURRENCY=1
CMD ["uvicorn", "premove.main:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "info"]

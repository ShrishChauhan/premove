# Build from the repo root: docker build -f workers/Dockerfile .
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
RUN uv sync --locked --no-dev --package premove-workers --no-install-workspace

# The worker imports premove.settings and premove.jobs.names from api/.
# premove-api depends on premove-chess, so its source comes in too.
COPY packages/chess-core-py/src packages/chess-core-py/src
COPY api/src api/src
COPY workers/src workers/src
RUN uv sync --locked --no-dev --package premove-workers --no-editable

# Same base as the build stage, because the venv links to its python.
FROM python:3.13-slim-trixie
RUN useradd --system --uid 10001 app
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"
WORKDIR /app
USER app
CMD ["taskiq", "worker", "premove_workers.worker:broker", "--log-level", "INFO"]

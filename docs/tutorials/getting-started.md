# Getting started

This tutorial takes you from a fresh clone to a running stack and passing tests.

On Windows the default terminal is PowerShell. Every command below works in PowerShell and in Git Bash.

## Prerequisites

| Tool | Version | Check |
|---|---|---|
| Git | any recent | `git --version` |
| Docker Desktop | any recent, running | `docker compose version` |
| Node.js | 24 (see `.nvmrc`) | `node --version` |
| uv | 0.13 or newer. It installs Python 3.13 itself | `uv --version` |
| gitleaks | 8.30 or newer. The pre-commit hook calls it | `gitleaks version` |

## Start the stack

Run these from the repo root, in order.

1. `git clone https://github.com/ShrishChauhan/premove.git`, then `cd premove`.
2. `cp .env.example .env`. The placeholder values work locally.
3. `docker compose up -d` starts Postgres and Valkey. Wait until `docker compose ps` shows both `healthy`.
4. `uv sync` installs Python and the Python packages.
5. `uv run alembic upgrade head` creates the tables.
6. `npm ci` installs the JavaScript packages.
7. `uvx pre-commit install` adds the git hooks (gitleaks, ruff, file checks).
8. Start each process in its own terminal, from the repo root:
   - API: `uv run uvicorn premove.main:app --reload --host 127.0.0.1`
   - Worker: `uv run taskiq worker premove_workers.worker:broker --log-level INFO`
   - Scheduler, only to test cron jobs: `uv run taskiq scheduler premove_workers.worker:scheduler`
   - Web: `npm run dev -w @premove/web`
9. Open http://127.0.0.1:3000/status. It shows "API: ok, Postgres: up".

Use `127.0.0.1`, not `localhost`. On Windows `localhost` tries IPv6 first and each connection waits about 2 seconds.

## Run the tests

1. Once: `docker compose exec postgres createdb -U changeme premove_test`. Use your `POSTGRES_USER` if you changed it.
2. Python: `uv run pytest -q` and `uv run mypy`.
3. Web: `npm test -w @premove/web`.
4. Once: `npx playwright install chromium`.
5. End-to-end: `npm run build -w @premove/web`, then `npm run e2e -w @premove/web`. It reuses an API or web server already running on port 8000 or 3000.

## Full stack in Docker

`docker compose --profile full up -d --build` builds and starts api, worker, scheduler and web too. `docker compose --profile full ps` shows all six services `healthy`. Stop it with `docker compose --profile full down`.

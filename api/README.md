# API

## What it is
The Premove API: a FastAPI app on PostgreSQL. It owns all data access. It puts slow work on the Valkey queue for the worker.

## Entry points
- `src/premove/main.py`: `create_app` and the `app` that uvicorn runs.
- `src/premove/<module>/`: one folder per module. The module table is in `ARCHITECTURE.md`.
- `migrations/`: Alembic migrations for schema v1.
- `src/premove/openapi_export.py`: writes `openapi.json` for the API client.

## How to run it
Start Postgres and Valkey with `docker compose up -d`. Then run these commands from the repo root:

```
uv run alembic upgrade head
uv run uvicorn premove.main:app --reload --host 127.0.0.1
```

## How to test it
- `uv run pytest -q --tb=short` from the repo root. Database tests need `TEST_DATABASE_URL`.
- `uv run mypy` for types.

## Where to read more
- `docs/tutorials/getting-started.md`
- `docs/how-to/` for a new module, migration or API client update
- `docs/reference/schema-v1.md` and `docs/reference/environment.md`

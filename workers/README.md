# Workers

## What it is
The Premove worker: Taskiq tasks that run slow jobs from the Valkey queue.

## Entry points
- `src/premove_workers/worker.py`: the broker and the task registration.
- `src/premove_workers/tasks.py`: the task functions.
- Task names live in the API, in `api/src/premove/jobs/names.py`.

## How to run it
Start Valkey and Postgres with `docker compose up -d`. Then run from the repo root:

`uv run taskiq worker premove_workers.worker:broker --log-level INFO`

Set `DATABASE_URL` and `VALKEY_URL` first, in `.env` or the environment. The worker fails to start without them.

## How to test it
`uv run pytest -q --tb=short` from the repo root runs the worker tests with the API tests.

## Where to read more
- `ARCHITECTURE.md`, the invariant "The API never imports worker code"
- `docs/tutorials/getting-started.md`

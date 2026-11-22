# Workers

## What it is
The Premove worker: Taskiq tasks that run slow jobs from the Valkey queue.

## Entry points
- `src/premove_workers/worker.py`: the broker and the scheduler.
- `src/premove_workers/tasks.py`: the task functions, their cron labels and `register`.
- Task names live in the API, in `api/src/premove/jobs/names.py`.

## How to run it
Start Valkey and Postgres with `docker compose up -d`. Then run from the repo root:

`uv run taskiq worker premove_workers.worker:broker --log-level INFO`

The scheduler sends cron jobs to the queue. The nightly sync runs at 02:00 UTC. Start it in a second terminal:

`uv run taskiq scheduler premove_workers.worker:scheduler`

Run only one scheduler. Two schedulers send each cron job twice.

Set `DATABASE_URL` and `VALKEY_URL` first, in `.env` or the environment. The worker fails to start without them.

## How to test it
`uv run pytest -q --tb=short` from the repo root runs the worker tests with the API tests.

## Where to read more
- `ARCHITECTURE.md`, the invariant "The API never imports worker code"
- `docs/tutorials/getting-started.md`

# Workers

Taskiq workers on Valkey. Start Valkey and Postgres with `docker compose up -d`, then run from the repo root:

`uv run taskiq worker premove_workers.worker:broker --log-level INFO`

Set `DATABASE_URL` and `VALKEY_URL` first, in `.env` or the environment. The worker fails to start without them.

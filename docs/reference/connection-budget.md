# Connection budget

The most Postgres connections the production VM can open at once. Postgres allows 100 by default.

Each SQLAlchemy engine holds up to `DB_POOL_SIZE` connections, plus `DB_MAX_OVERFLOW` for bursts. Both default to 5.

| Client | Processes | Connections each | Total |
|---|---|---|---|
| API (`WEB_CONCURRENCY=2` in F8) | 2 | 5 + 5 | 20 |
| Worker | 2 | 5 + 5 | 20 |
| `/healthz` check | 2 (one per API process) | 1 | 2 |
| Scheduler | 1 | 0 (it only queues jobs) | 0 |
| Alembic migration | 1 | 1 | 1 |
| `psql` session | 1 | 1 | 1 |
| Puzzle loader (`NullPool`, run by hand) | 1 | 1 | 1 |
| Total | | | 45 |

45 of 100 leaves room for a second deploy running beside the first.

Recheck this table when a process count, a pool size or a client changes.

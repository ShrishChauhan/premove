# Add a database migration

This guide changes the database schema with Alembic. Alembic reads its settings from `[tool.alembic]` in the root `pyproject.toml`, so run every command from the repo root.

## Steps

1. Start the data stores: `docker compose up -d`.
2. Bring your database to the latest schema: `uv run alembic upgrade head`.
3. Change the models in `api/src/premove/db/models.py`.
4. Generate the migration file:

   ```
   uv run alembic revision --autogenerate -m "short description"
   ```

5. Open the new file in `api/migrations/versions/`. Read every line. Autogenerate misses some changes, for example `CHECK` constraints and server defaults. Add them by hand.
6. On Windows, Alembic writes CRLF line ends and unformatted code. Fix both:

   ```
   uvx pre-commit run --files api/migrations/versions/<new file>.py
   ```

7. Test the round trip: `uv run alembic downgrade -1`, then `uv run alembic upgrade head`.
8. Write constraint tests in `api/tests/` before you rely on the new rules.
9. Update `docs/reference/schema-v1.md`. Every column and rule in the table must match the migration.

## Rules

- Keys are `uuid DEFAULT uuidv7()`. Statuses are `text` with a `CHECK` constraint. See decision record 0006.
- Times are `timestamptz`.
- CI runs upgrade, downgrade and upgrade again. A migration with no working `downgrade()` fails CI.

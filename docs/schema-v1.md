# Schema v1

The Postgres schema, built in three sessions (5a, 5b, 5c in docs/phase-b-decisions.md). This file lists only the tables that exist. Models live in `api/src/premove/db/models.py`. Migrations live in `api/migrations/versions/`.

## Rules
- Primary keys: `uuid DEFAULT uuidv7()`. Postgres 18 has it built in. Ids are time-ordered and not guessable.
- All times are `timestamptz`. Every table has `created_at DEFAULT now()`.
- Status and kind fields are `text` with a `CHECK`, not Postgres enums. Adding a value is a one-line migration.
- Strings are `text`. Postgres stores `text` and `varchar` the same way.
- Deleting a user deletes their rows (`ON DELETE CASCADE`). Account deletion must remove personal data.
- Constraint names follow a fixed convention, so tests and migrations can name them:
  - `pk_<table>`, `fk_<table>_<column>_<referred table>`, `uq_<table>_<columns>`, `ck_<table>_<name>`, `ix_<table>_<column>`.
- Every rule lives in the database, and a test in `api/tests/test_schema_*.py` proves it.

## Tables

### users
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key, `uuidv7()` |
| email | text, nullable | Unique. Must be lowercase (`ck_users_email_lowercase`). Many users may have no email |
| display_name | text, nullable | A magic-link sign-up has an email before a name |
| timezone | text | Default `UTC`. An IANA name such as `Asia/Kolkata`. The API validates it |
| created_at | timestamptz | Default `now()` |

### auth_tokens
Magic sign-in links. No foreign key to `users`, because the email may not have an account yet.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| email | text | Must be lowercase |
| token_hash | bytea | SHA-256 of the token, exactly 32 bytes. Unique. The raw token is never stored |
| purpose | text | `sign_in` only |
| expires_at | timestamptz | Must be later than `created_at` |
| used_at | timestamptz, nullable | Set when the link is used |
| created_at | timestamptz | Default `now()` |

### linked_accounts
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| user_id | uuid | References `users`, cascade on delete. Indexed |
| provider | text | `lichess` only in phase 1 |
| provider_user_id | text | Unique together with `provider` |
| username | text | Display name on the provider |
| last_synced_at | timestamptz, nullable | Drives the incremental `since` import |
| created_at | timestamptz | Default `now()` |

## Commands
Run from the repo root. Alembic reads `[tool.alembic]` in `pyproject.toml` and `DATABASE_URL` from `.env`.
- Apply all migrations: `uv run alembic upgrade head`
- Remove all tables: `uv run alembic downgrade base`
- New migration after a model change: `uv run alembic revision --autogenerate -m "<what changed>"`. Review the file by hand. Autogenerate misses changes to CHECK constraints.
- Print the SQL without connecting: `uv run alembic upgrade head --sql`

## Tests
- DB tests use `TEST_DATABASE_URL`. The fixtures drop every table there, so they refuse a database whose name lacks `_test` or matches `DATABASE_URL`.
- One-time local setup: `docker compose exec postgres createdb -U <POSTGRES_USER> premove_test`.
- Each test runs in one transaction that is rolled back.
- `test_models_match_migration` fails when a model changes without a migration.

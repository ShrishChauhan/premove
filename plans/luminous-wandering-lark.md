# Session 5a: schema v1 tooling and account tables

- Status: in progress
- Session: 5a (part 1 of row 5 in docs/phase-b-decisions.md, if Decision 1 is accepted)
- Task: SQLAlchemy and Alembic setup, CI Postgres service, the first migration with `users`, `auth_tokens`, `linked_accounts`, constraint tests first, `docs/schema-v1.md`
- Branch: feat/schema-v1-accounts (Decision 1)
- Date: 2026-10-20

## Handoff summary
- Session 4 (Compose and Dockerfiles) merged to main as PR #4. Tree is clean on main.
- No failing tests. `uv run pytest -q` gave 10 passed.
- Open: local `.env` may still lack POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB. DB tests need them.
- Open in issues log: public /docs (Session 7), httpx2 warning, extra `.dockerignore` entries.
- Next step: Session 5, schema v1. It is too big for one 400-line session, so this plan splits it.

## Context
Row 5 asks for 12 tables, Alembic, constraint tests and a schema doc. My estimate is about 1,000 changed lines. Tooling is about 200 lines. Each table adds about 70 (model, migration, tests, doc). The guardrail caps a session at about 400 lines. So this plan builds the tooling plus the 3 account tables. Sessions 5b and 5c add the rest (Decision 1).

## Goal
- `uv run alembic upgrade head` creates `users`, `auth_tokens`, `linked_accounts` on Postgres 18. `downgrade base` removes them.
- Constraint tests prove each rule in the database itself, not only in Python.
- CI runs upgrade, downgrade, upgrade and the DB tests against a postgres:18 service container.

## Steps (in order, with file paths)
1. Create `feat/schema-v1-accounts` from main. The first commit includes Cowork's edit to `docs/issues-log.md` (Review change 3).
2. Add dependencies to `api/pyproject.toml`: `uv add --package premove-api "sqlalchemy[asyncio]>=2.1.5" "alembic>=1.20.0"`. This updates `uv.lock`.
3. Add `TEST_DATABASE_URL=postgresql://changeme:changeme@localhost:5432/premove_test` to `.env.example`. Shrish adds the same line to `.env`.
4. Write the tests first (see Tests). Run `uv run pytest -q --tb=short` and confirm they fail because tables do not exist.
5. `api/src/premove/db/__init__.py` (empty) and `api/src/premove/db/engine.py`: `asyncpg_url(url)` swaps `postgresql://` for `postgresql+asyncpg://`. SQLAlchemy needs the driver in the URL. Settings keep the plain URL that `/healthz` uses.
6. `api/src/premove/db/models.py`: `Base` with a `MetaData(naming_convention=...)`. Fixed constraint names make downgrades and later migrations predictable. Models `User`, `AuthToken`, `LinkedAccount` with typed `Mapped[...]` columns (design below).
7. Alembic config: `uv run alembic init --template pyproject_async api/migrations`. This writes a `[tool.alembic]` block into the root `pyproject.toml` with `script_location = "api/migrations"`, so no `alembic.ini` file is needed. If the template only writes `alembic.ini`, move it to `api/alembic.ini` and use `-c api/alembic.ini` in every command.
8. `api/migrations/env.py`: URL comes from `config.attributes["database_url"]` when tests pass one, else from `get_settings().database_url`. Both go through `asyncpg_url`. `target_metadata = Base.metadata`.
9. `uv run alembic revision --autogenerate -m "schema v1 accounts"`. Review it by hand. Check `server_default=sa.text("uuidv7()")`, every CHECK, every FK `ondelete`, and the `downgrade()` drop order.
10. Root `pyproject.toml`: add `api/migrations` to mypy `files`.
11. `api/tests/conftest.py`: add DB fixtures.
    - `TestDbSettings(BaseSettings)` reads `TEST_DATABASE_URL` from `.env` or the environment.
    - Guard (Review change 1): before any Alembic call, fail unless the database name in `TEST_DATABASE_URL` ends with `_test` and differs from the one in `DATABASE_URL`.
    - `migrated_db` (session scope, sync): `downgrade base`, then `upgrade head`, yield the URL, then `downgrade base`. Sync, because Alembic's async env calls `asyncio.run`, which fails inside a running loop.
    - `db` (function scope, async): opens an `AsyncConnection` in a transaction and rolls it back after each test, so tests do not see each other's rows.
    - `anyio_backend` returns `"asyncio"`. Async tests use the anyio pytest plugin, which is already installed with Starlette.
12. One-time local setup: `docker compose exec postgres createdb -U <POSTGRES_USER> premove_test`. Documented in `docs/schema-v1.md`.
13. `.github/workflows/ci.yml` `python` job: add a `postgres:18` service (user `ci`, password `ci`, db `premove`, port 5432, `pg_isready` health options). Job env: `DATABASE_URL` to `premove`, `TEST_DATABASE_URL` to `premove_test`, `VALKEY_URL` placeholder. The guard needs two different databases, so a step runs `createdb premove_test`. New step before Test: `uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head`.
14. `docs/schema-v1.md`: the rules (uuidv7, timestamptz, text plus CHECK, cascade policy, naming convention), the 3 tables, the commands, the one-time `createdb`.
15. `docs/phase-b-decisions.md`: split row 5 into 5a, 5b, 5c. Change the `games` unique key to (linked_account_id, provider_game_id) (Decision 2). Change the Tests tooling row to "pytest + the anyio plugin (ships with Starlette)" (Review change 2). Log the decisions in `docs/design-notes.md`.
16. Run every Done check locally. Commit.
17. Push `feat/schema-v1-accounts`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Table design (built this session)
All `id` columns: `uuid PRIMARY KEY DEFAULT uuidv7()`. All times: `timestamptz`. `created_at timestamptz NOT NULL DEFAULT now()` on every table.

| Table | Columns | Constraints |
|---|---|---|
| users | id, email text NULL, display_name text NULL, timezone text NOT NULL DEFAULT 'UTC', created_at | UNIQUE (email). CHECK email = lower(email). Several NULL emails are allowed |
| auth_tokens | id, email text NOT NULL, token_hash bytea NOT NULL, purpose text NOT NULL, expires_at, used_at NULL, created_at | UNIQUE (token_hash). CHECK octet_length(token_hash) = 32 (SHA-256). CHECK purpose IN ('sign_in'). CHECK expires_at > created_at. CHECK email = lower(email) |
| linked_accounts | id, user_id FK users ON DELETE CASCADE, provider text NOT NULL, provider_user_id text NOT NULL, username text NOT NULL, last_synced_at NULL, created_at | UNIQUE (provider, provider_user_id). CHECK provider IN ('lichess'). Index on user_id |

Notes in plain language:
- `display_name` is nullable. A magic-link sign-up knows the email before any name.
- `timezone` holds an IANA name like `Asia/Kolkata`. Postgres cannot check that cheaply, so the API validates it later.
- `auth_tokens` has no FK to users. A sign-in link goes to an email that may not have an account yet.
- Deleting a user deletes their linked accounts. Account deletion must remove personal data.

## Files to create or change
- Create: `api/src/premove/db/__init__.py`, `api/src/premove/db/engine.py`, `api/src/premove/db/models.py`
- Create: `api/migrations/env.py`, `api/migrations/script.py.mako`, `api/migrations/README`, `api/migrations/versions/<rev>_schema_v1_accounts.py`
- Create: `api/tests/test_migrations.py`, `api/tests/test_schema_accounts.py`, `docs/schema-v1.md`
- Change: `api/pyproject.toml`, `pyproject.toml`, `uv.lock`, `api/tests/conftest.py`, `.env.example`, `.github/workflows/ci.yml`
- Change: `docs/phase-b-decisions.md`, `docs/design-notes.md`
- Estimate: about 400 changed lines without `uv.lock`. About 100 of them are the generated migration.

## Tests (written first)
`api/tests/test_migrations.py`
- `test_upgrade_downgrade_round_trip`: upgrade head, downgrade base leaves only `alembic_version`, upgrade head again works.
- `test_guard_rejects_name_without_test_suffix` and `test_guard_rejects_dev_database` (Review change 1).
- `test_models_match_migration`: Alembic `compare_metadata` against `Base.metadata` returns no differences. CI fails if a model changes without a migration. It does not compare CHECKs, which the next file covers.

`api/tests/test_schema_accounts.py` (each insert that breaks a rule expects `IntegrityError`)
- `test_user_id_is_uuidv7`: inserted id has `.version == 7`.
- `test_user_created_at_defaults_to_now`
- `test_user_email_must_be_lowercase`
- `test_user_email_is_unique`
- `test_users_without_email_are_allowed`: two NULL emails insert.
- `test_auth_token_hash_must_be_32_bytes`
- `test_auth_token_purpose_rejects_unknown`
- `test_auth_token_expiry_must_follow_creation`
- `test_auth_token_hash_is_unique`
- `test_linked_account_unique_per_provider_user`
- `test_linked_account_provider_rejects_unknown`
- `test_deleting_user_deletes_linked_accounts`

## Done means (each check has a command and its expected result)
- `docker compose up -d --wait`: postgres and valkey healthy.
- `uv run alembic upgrade head`: exit 0. `docker compose exec postgres psql -U <user> -d premove -c '\dt'` lists `alembic_version`, `auth_tokens`, `linked_accounts`, `users`.
- `uv run alembic downgrade base`: exit 0. `\dt` lists only `alembic_version`.
- `uv run pytest -q --tb=short`: 10 old plus 16 new tests pass, 0 skipped.
- `uv run mypy`: no errors. `uvx pre-commit run --all-files`: passes.
- CI on the PR: `secrets`, `lint`, `python`, `docker` green. The `python` log shows the migrate step and the DB tests.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **Split row 5.** (a) One session, about 1,000 lines. (b) Two sessions, about 500 each. (c) Three sessions: 5a tooling plus accounts, 5b `games`, `move_analysis`, `eval_cache`, `items`, 5c `plans`, `sessions`, `attempts`, `skill_mastery`, `events`. **Recommend (c).** Each fits the 400-line rule, and each PR stays small enough to explain. Branches: `feat/schema-v1-accounts`, `feat/schema-v1-games`, `feat/schema-v1-training`.
2. **`games` unique key (affects 5b, decide now).** The doc says UNIQUE (provider, provider_game_id). Two of our users can play each other, so the same Lichess game belongs to both. `color` and `result` differ for each player. **Recommend UNIQUE (linked_account_id, provider_game_id).** Imports stay idempotent for each account, and both players get their own row.
3. **DB tests when Postgres is down locally.** (a) Fail with a clear message. (b) Skip. **Recommend (a).** The diff review forbids skipped tests, and a skip can hide a broken CI service.
4. **Async test runner.** (a) anyio pytest plugin, already installed with Starlette. (b) Add pytest-asyncio, as the Phase B tooling table says. **Recommend (a).** No new dependency, and FastAPI's own docs use it.

## Risks and things out of scope
- Out of scope: the other 9 tables, any endpoint or repository code that queries the DB, running migrations inside the Docker image or on deploy.
- `anyio` comes in through Starlette, not a direct dependency. If Starlette drops it, add it to dev dependencies then.
- SQLAlchemy 2.1.5 was released Oct 16. If it misbehaves, pin 2.1.4.
- If the `pyproject_async` template does not exist, step 7 falls back to `api/alembic.ini`.
- `uuidv7()` needs Postgres 18. Local Compose and CI both use postgres:18.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- `sqlalchemy[asyncio]` 2.1.5, MIT. Models and query layer, already chosen in docs/architecture-stack-and-costs.md. The extra pulls `greenlet` (MIT and PSF-2.0), which SQLAlchemy's async layer needs. Raw asyncpg has no models or schema diffing.
- `alembic` 1.20.0, MIT. Migrations, already chosen in the same doc. Hand-run SQL files have no version tracking or downgrade.
- CI service container `postgres:18` in the `python` job. Already planned in docs/phase-b-decisions.md (CI section). Constraint tests need a real Postgres.
- No new top-level folder. `api/migrations/` sits inside `api/`.

## Review (Cowork, 2026-10-20)
- Verdict: approve with changes
- Checklist: scope is a clean third of row 5, fixed decisions respected (uuidv7, timestamptz, text plus CHECK, no OAuth token storage), licenses MIT, tests first, about 400 lines. Splitting row 5 is the right call.

Required changes:
1. Test database guard. `migrated_db` runs `downgrade base`, which drops every table. Before any Alembic call, the fixture must check that the database name in `TEST_DATABASE_URL` ends with `_test` and differs from the one in `DATABASE_URL`. If not, fail with a clear message. This stops a typo in `.env` from wiping the dev database.
2. Record Decision 4: change the Tests row of the tooling table in docs/phase-b-decisions.md from "pytest + pytest-asyncio" to "pytest + the anyio plugin (ships with Starlette)".
3. Commit Cowork's uncommitted edit to docs/issues-log.md in the first commit on the branch.

Notes (no change needed):
- Accept all four Decisions as recommended. Decision 2 is a good catch: two of our users can share one Lichess game.
- `asyncpg_url` should leave a URL that already has `+asyncpg` unchanged.
- For Session 5b: if two accounts share a game, store the PGN in R2 once, keyed by provider and game id, and point both rows at it.
- Product question for later, not this session: should one user link only one Lichess account? If yes, add UNIQUE (user_id, provider) when sign-in ships.

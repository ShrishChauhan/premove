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

### games
One row per linked account. Two of our users who play each other each get their own row.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| linked_account_id | uuid | References `linked_accounts`, cascade on delete |
| provider_game_id | text | Unique together with `linked_account_id`. Imports stay idempotent |
| played_at | timestamptz | When the game started |
| speed | text | `ultra_bullet`, `bullet`, `blitz`, `rapid`, `classical` or `correspondence`. Our names, not Lichess spellings |
| color | text | `white` or `black`, the account owner's side |
| result | text | `win`, `loss` or `draw`, from the account owner's view. The importer skips aborted and unfinished games |
| pgn_key | text | R2 object key, built from provider and game id. A shared game is stored once |
| created_at | timestamptz | Default `now()` |

### move_analysis
One row per move of an analyzed game.
| Column | Type | Rule |
|---|---|---|
| game_id | uuid | References `games`, cascade on delete. Primary key with `ply` |
| ply | integer | 1 is White's first move. At least 1 |
| epd | text | Position before the move |
| move_uci | text | The move played, in UCI such as `e2e4` or `e7e8q` |
| best_move_uci | text | The engine's best move in `epd`. UCI |
| eval_cp | integer, nullable | Eval after the played move, in centipawns |
| mate | integer, nullable | Moves to mate after the played move. Exactly one of `eval_cp`, `mate` is set |
| clock_ms | integer, nullable | Clock after the move. Not negative. NULL when the game had no clock |
| think_ms | integer, nullable | Time spent on the move. Not negative |
| classification | text | `good`, `inaccuracy`, `mistake` or `blunder` |
| tags | text[] | Feature tags. Default empty. No fixed vocabulary yet |
| created_at | timestamptz | Default `now()` |

### eval_cache
Engine evals keyed by position, filled on demand.
| Column | Type | Rule |
|---|---|---|
| epd | text | Primary key. FEN without move counters, the same key as the Lichess eval DB |
| depth | integer | Search depth. At least 1 |
| eval_cp | integer, nullable | Eval of `epd` itself |
| mate | integer, nullable | Exactly one of `eval_cp`, `mate` is set |
| best_move_uci | text | UCI |
| source | text | `lichess` (eval DB or cloud eval) or `stockfish` (our browser engine) |
| created_at | timestamptz | Default `now()` |

### items
Training positions.
| Column | Type | Rule |
|---|---|---|
| id | uuid | Primary key |
| source | text | `user_game` or `lichess_puzzle` |
| epd | text | Starting position |
| solution_uci | text[] | One or more UCI moves, in order |
| themes | text[] | Theme tags. Default empty |
| origin_game_id | uuid, nullable | References `games`, cascade on delete. Indexed. Set exactly when `source` is `user_game` |
| created_at | timestamptz | Default `now()` |

## Eval conventions
- Evals are from White's view, as in the Lichess eval DB. Positive favors White.
- `mate` counts moves to mate. It is negative when Black mates.
- After a mating move the position has no eval. Store `mate = 0` with `eval_cp` NULL.
- A `move_analysis` row holds the eval after its move. The eval before it is the previous row's eval. For ply 1, use the start position.
- `eval_cache` holds the eval of its own `epd`.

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

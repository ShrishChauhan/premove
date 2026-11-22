# D3 part 1: game storage and Lichess export client

- Status: in progress
- Session: D3 part 1 of 4
- Task: game storage interface (Postgres first) and a Lichess games export client with rate-limit back-off
- Branch: feat/nightly-sync-store (new, from main)
- Date: 2026-11-23

## Context
- D2 is merged (#68, commit 17b8a44). HANDOFF next step is D3 per `docs/product/phase-d-decisions.md` row D3.
- The D3 row covers six things: scheduler, nightly import, back-off, bulk inserts, storage interface, and browser analysis with bulk upload (plus ADR 0014 line fields).
- What exists: a Taskiq broker with one `ping` task (`workers/src/premove_workers/worker.py`). The `games` and `linked_accounts.last_synced_at` columns exist. `api/src/premove/importer/` is an empty package.
- What is missing: the scheduler, any server-side import, PGN storage, a move-fact upload endpoint, and a table for ADR 0014 line fields. The browser engine also keeps only the first PV move (`web/lib/engine/uci.ts:35-37`).
- My estimate for all of D3 is about 1,500 changed lines. The 400-line rule splits it into four parts. This plan builds part 1 only.

## D3 split (each part is one session, one PR)
| Part | Branch | Scope | Docker |
|---|---|---|---|
| 1 (this plan) | feat/nightly-sync-store | `game_exports` table, rename `pgn_key` to `game_key`, `GameStore` interface with a Postgres class, Lichess export client with 429 back-off | Postgres for migration and store tests |
| 2 | feat/nightly-sync-job | Map export lines to `games` rows with `premove_chess.parse_game`, bulk insert with `ON CONFLICT DO NOTHING`, `since` with overlap, one account at a time with a pause, Taskiq scheduler and nightly cron task. Done means "a second run imports nothing new" | Postgres for sync tests. No Valkey (InMemoryBroker) |
| 3 | feat/move-facts-upload | API: `GET /games/pending-analysis` returns the stored export lines. `POST /games/analysis` takes move facts plus ADR 0014 lines (eval and full PV) and search settings (nodes, MultiPV, engine sha256). Migration for the line-search table. Rejects wrong settings | Postgres for API tests |
| 4 | feat/analyze-on-open | Web: keep the full PV in `uci.ts`, hash the engine file, analyze pending games on open, bulk upload. Vitest with a fake fetch and a fake engine | None |

## Goal
- Store each imported Lichess game once, behind one interface, so the R2 move at deploy changes one class.
- Fetch a user's games from Lichess with `since`, back off for a full minute on 429, and fail clearly on 404 and other errors.

## Steps (in order, with file paths)
1. `git switch -c feat/nightly-sync-store` from an up-to-date main.
2. Docker (Postgres only) runs from step 2 to step 11. Shrish starts Docker Desktop and quits the Claude desktop app first. Run `docker info`, then `docker compose up -d postgres`. Run `git grep -n pgn_key`. After the change, only old migration files may name it. Rename every other use and list it in the PR.
3. Tests first for the storage table: extend `api/tests/test_schema_games.py`. It inserts with `game_key` and adds a `game_exports` test (key primary key, body not null).
4. Models in `api/src/premove/db/models.py`:
   - Rename `Game.pgn_key` to `game_key`. The comment says it is the store key for the raw export line.
   - Add `GameExport` (`game_exports`): `key text` primary key, `body text` not null, `created_at`.
5. Migration via `docs/how-to/add-a-migration.md`: `uv run alembic revision --autogenerate -m "game exports"`. Autogenerate reads the rename as drop plus add, so write `op.alter_column(..., new_column_name=...)` by hand. Fix CRLF with `uvx pre-commit run --files <file>`. Round trip: `uv run alembic downgrade -1`, then `uv run alembic upgrade head`.
6. Tests first: `api/tests/test_game_store.py` (DB):
   - `put_many` stores new keys and returns how many were new.
   - A repeat `put_many` returns 0 and leaves the first body unchanged.
   - `get` returns the body, or `None` for an unknown key.
   - An empty mapping makes no query.
7. `api/src/premove/importer/store.py`:
   - `GameStore` Protocol: `put_many(items: Mapping[str, str]) -> int` and `get(key) -> str | None`.
   - `PostgresGameStore(conn)` runs one bulk `INSERT ... ON CONFLICT (key) DO NOTHING RETURNING key`.
   - `game_key(provider, game_id) -> str` returns `"lichess/<id>"`, so a game two users share is stored once.
8. Tests first: `api/tests/test_lichess_export.py` (no DB, `httpx.MockTransport`, a fake `sleep` that records its calls):
   - The request has the right path, `Accept: application/x-ndjson`, our user agent, and params `since` in ms, `max`, `clocks`, `evals`, `opening`, `division`, `accuracy` and `finished`. These match `web/lib/lichess/games.ts`, so both sides parse the same shape.
   - With no `since` and no `max`, those params are left out.
   - It yields non-blank lines in order.
   - On one 429, it sleeps 60 s and retries once, then succeeds.
   - Two 429s raise `LichessRateLimited`.
   - 404 raises `LichessAccountMissing`. Any other status raises `LichessExportError`.
9. `api/src/premove/importer/lichess.py`:
   - `EXPORT_USER_AGENT` reuses the D1 value in `premove.auth.lichess.USER_AGENT`, which Lichess accepts. A comment names the source. Then `export_client(settings) -> httpx.AsyncClient` with `base_url=settings.lichess_url` and a 30 s timeout.
   - `async def export_lines(client, username, *, since: datetime | None, max_games: int | None, sleep=asyncio.sleep) -> AsyncIterator[str]` streams with `client.stream` and `aiter_lines`.
   - The error classes are listed in step 8. `RATE_LIMIT_PAUSE_S = 60` is a named constant.
10. Manual live check, outside pytest and CI: a script in the job tmp dir runs `export_lines` for a known public account with `max_games=1` and prints only the line count. Record the result in HANDOFF. If it returns 404, stop and tell Shrish.
11. Docs (see Docs).
12. Checks: `uv run pytest -q --tb=short`, `uv run mypy`, `uvx pre-commit run --all-files`. Then `docker compose stop`.
13. Commit, push `feat/nightly-sync-store`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- Change: `api/src/premove/db/models.py`, `api/tests/test_schema_games.py`
- Create: `api/migrations/versions/<rev>_game_exports.py`, `api/src/premove/importer/store.py`, `api/src/premove/importer/lichess.py`, `api/tests/test_game_store.py`, `api/tests/test_lichess_export.py`
- Docs: `docs/reference/schema-v1.md`, `docs/product/phase-b-decisions.md` (games row), `docs/product/phase-d-decisions.md`, `ARCHITECTURE.md` (importer row)
- Estimate: about 330 changed lines, about half of them tests.

## Tests (written first for chess logic)
- No chess logic in this part. Storage and HTTP tests still come first (steps 3, 6, 8).
- `test_migrations.py` already runs upgrade, downgrade and upgrade on the new revision.

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short` with `TEST_DATABASE_URL` set: all pass, including the new store, export and schema tests.
- `uv run alembic downgrade -1 && uv run alembic upgrade head`: no errors.
- `uv run mypy`: no errors. `uvx pre-commit run --all-files`: clean (ruff, gitleaks, Vale).
- CI on the PR: all jobs green.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Docstrings on `GameStore`, `PostgresGameStore`, `game_key` and `export_lines`.
- `schema-v1.md`: the `game_key` column and a `game_exports` table section.
- `phase-b-decisions.md` games row: `game_key` points at the stored export line (Postgres now, R2 at deploy).
- `phase-d-decisions.md`: the four-part split under the D3 row, and a "D3 part 1 done" line.
- `ARCHITECTURE.md` importer row: "store and export client built. Sync job in D3 part 2".
- No ADR. Decision 3 in phase-d-decisions already settles Postgres first.

## Decisions for Shrish (plain language: options, recommendation, why)
1. **What to store per game.** (a) The raw Lichess export JSON line. (b) PGN text. Recommend (a). Both chess-core ports already parse it (`parse_game`), and it carries clocks, evals, ratings, speed and time control. ADR 0014 needs all of these. PGN needs a new parser on both sides.
2. **Column name.** Rename `games.pgn_key` to `game_key`, or keep `pgn_key`. Recommend the rename. The key no longer points at PGN, and the writing rules ask for one name per thing. No code reads the column yet, so the rename is cheap now.
3. **Split D3 into four parts as in the table above.** Recommend yes. One PR would be about 1,500 lines. Each part stays near 400 and has its own test target.
4. **First sync depth (part 2, decide now so the client fits).** With no `last_synced_at`, import the last 100 games (`max=100`). After that use `since = last_synced_at - 24 h` with no `max`. The overlap catches games that started before the last run and ended after it. `ON CONFLICT` drops the repeats. Recommend 100. The report uses 50, and the planner wants a little more history.

## Risks and things out of scope
- Out of scope: the sync job, scheduler, row mapping, upload endpoints and web changes (parts 2 to 4).
- A correspondence game that runs longer than the 24 h overlap can be missed. Accept this in Phase 1. Daily games are rare in the target users.
- Bodies in Postgres grow about 2 to 5 KB per game. That is fine until deploy. R2 replaces it behind `GameStore`.
- Docker: only Postgres, under the 3 GB cap. Stop it at the end.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- None. httpx and SQLAlchemy are already in `api/pyproject.toml`. Part 2 adds the workspace member `premove-chess` to the API. It is internal, and it is listed in that plan.

## Review (Cowork, 2026-11-23)

Verdict: approved with changes. Checklist items 1 to 11 pass. The four-part split keeps each PR near 400 lines with its own test target. Storing the raw export line fits ADR 0014 and reuses `parse_game` on both sides. No new dependency.

### Required changes
1. User agent. CLAUDE.md lessons: Lichess answers 404 to curl's default user agent and to HeadlessChrome. httpx sends `python-httpx/x.y` by default. A wrong user agent would surface as `LichessAccountMissing` for every user.
   - Set `EXPORT_USER_AGENT` to a value Lichess accepts. Reuse the value the web import or D1 sends, if one exists. Name the source in a comment.
   - Add one manual live check, outside pytest and CI: a short script or `uv run python -c` call that runs `export_lines` for a known public account with `max_games=1` and prints only the line count. Record the result in HANDOFF. If it returns 404, stop and tell Shrish.
2. Rename safety. Before the migration, run `git grep -n pgn_key`. After the change, only old migration files may still name it. If any code, fixture or test writes `pgn_key` (for example the D1 guest upload), rename it there too and list it in the PR.
3. Docker runs for the whole session, from step 2 to step 11, because the store and schema tests need Postgres. Shrish starts Docker Desktop and quits the Claude desktop app before the session. Step 2 starts with `docker info`. The free-RAM check from step 2 is no longer required (design notes, Nov 22).

### Decisions
1. Accepted (a): store the raw Lichess export JSON line.
2. Accepted: rename `pgn_key` to `game_key`.
3. Accepted: split D3 into four parts as in the table.
4. Accepted: the first sync imports the last 100 games. Later syncs use `since` with a 24 h overlap.

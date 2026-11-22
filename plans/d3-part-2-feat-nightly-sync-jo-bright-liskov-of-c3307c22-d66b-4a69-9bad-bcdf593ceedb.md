# Plan: D3 part 2, nightly sync job

- Status: draft
- Session: D3 part 2
- Task: Map export lines to `games` rows, bulk insert in chunks, `since` import, Taskiq scheduler and nightly job
- Branch: feat/nightly-sync-job (new, from main at 54a99d9, which holds PR #69)
- Date: 2026-11-23

## Context
Part 1 built the parts: `game_exports`, `GameStore`, and `export_lines` with 429 back-off. Nothing calls them yet. This session wires them into one nightly job. It fetches each linked Lichess account's new games, stores the raw lines and adds `games` rows. A second run must import nothing new. Row source: `docs/product/phase-d-decisions.md`, "D3 runs in four parts", part 2.

## Goal
- `sync_account` imports one account: first sync takes the last 100 games, later syncs use `last_synced_at` minus 24 h.
- Inserts run in chunks of 200 lines per statement, for both `game_exports` and `games`.
- `sync_all` runs every Lichess account in turn, one transaction per account.
- A Taskiq task `premove.nightly_sync` runs `sync_all`. A cron label schedules it daily at 02:00 UTC. `taskiq scheduler` sends it.

## Steps (in order, with file paths)
1. `git checkout main; git pull; git checkout -b feat/nightly-sync-job`. No Docker.
2. Tests first, no Docker: `api/tests/test_sync_mapping.py` for `game_row` and `chunks` (list under Tests). Run `uv run pytest -q --tb=short api/tests/test_sync_mapping.py`. Expect failures (module missing).
3. Write `api/src/premove/importer/sync.py`, part one (pure code, no DB):
   - Constants: `CHUNK_SIZE = 200`, `FIRST_SYNC_MAX_GAMES = 100`, `SINCE_OVERLAP = timedelta(hours=24)`, `KNOWN_SPEEDS` (the six values in the `games` check).
   - `GameRow` frozen dataclass: `provider_game_id`, `played_at`, `speed`, `color`, `result`, `line`.
   - `game_row(line: str, lichess_user_id: str) -> GameRow | None`. It reads only JSON fields: `id`, `variant`, `initialFen`, `moves`, `createdAt`, `speed`, `players.{white,black}.user.id`, `winner`. It returns None for bad JSON, a non-standard variant, an `initialFen`, no moves, an unknown speed, or a game the account did not play. These are the same skip rules as `premove_chess.parse_game`, without replaying moves. Matching uses `provider_user_id` (the Lichess id, lowercase), not the display username. Result: no `winner` is a draw, else win or loss from the owner's color.
   - `async def chunks(lines: AsyncIterator[str], size: int) -> AsyncIterator[list[str]]`.
   Step 2 tests pass.
4. Tests first, needs Docker (Postgres): `api/tests/test_sync.py` (list under Tests). Mock Lichess with `httpx.MockTransport`, as in `api/tests/test_lichess_export.py`. Reuse `insert_account` from `api/tests/test_schema_games.py` by copying its 10 lines into the new file, because test modules do not import each other here.
5. Write `sync.py`, part two (DB):
   - `AccountToSync` dataclass: `id`, `username`, `provider_user_id`, `last_synced_at`.
   - `async def sync_account(conn, client, account, *, now, chunk_size=CHUNK_SIZE, sleep=asyncio.sleep) -> SyncResult(new_games, skipped)`.
     - `since = last_synced_at - SINCE_OVERLAP` or None. `max_games = FIRST_SYNC_MAX_GAMES` only when `last_synced_at` is None.
     - For each chunk of `export_lines(...)`: map lines with `game_row`, then `PostgresGameStore(conn).put_many({game_key("lichess", id): line})`, then one `insert(Game).values([...]).on_conflict_do_nothing(index_elements=[linked_account_id, provider_game_id]).returning(Game.id)`. Count returned rows.
     - Then `UPDATE linked_accounts SET last_synced_at = now`. `now` is taken before the export starts, so a game that ends mid-export still falls inside the next window.
   - `async def sync_all(connect, client, *, now_fn, sleep) -> SyncSummary`. `connect` returns an async context manager that yields a connection in its own transaction (`engine.begin` in production). It selects Lichess accounts ordered by `last_synced_at NULLS FIRST`, then runs `sync_account` per account, one after another. Lichess asks for one request at a time.
     - `LichessAccountMissing` or `LichessExportError`: roll back that account, log it, go on.
     - `LichessRateLimited`: log and stop the run. The next night starts again.
   - Why one transaction per account: a failed export leaves no half-imported account, and `last_synced_at` stays unchanged, so the next night retries.
   Run `uv run pytest -q --tb=short api/tests/test_sync.py`. Needs Docker.
6. Worker, no Docker:
   - `api/src/premove/jobs/names.py`: add `NIGHTLY_SYNC = "premove.nightly_sync"`.
   - `workers/src/premove_workers/tasks.py`: add `async def nightly_sync() -> dict[str, int]`. It builds the engine (`create_async_engine(asyncpg_url(...))`, as in `api/src/premove/main.py`) and `export_client(settings)`, calls `sync_all(engine.begin, ...)`, closes both, and returns the summary counts. Add `NIGHTLY_SYNC_CRON = "0 2 * * *"` and `register(broker)`, which registers `ping` and `nightly_sync` with `schedule=[{"cron": NIGHTLY_SYNC_CRON}]`.
   - `workers/src/premove_workers/worker.py`: call `register(broker)`. Add `scheduler = TaskiqScheduler(broker, sources=[LabelScheduleSource(broker)])`. Both classes ship in `taskiq` 0.13.0, already installed (checked).
   - `workers/tests/test_tasks.py`: tests under Tests. Run `uv run pytest -q --tb=short workers/tests`.
7. `compose.yaml`: add a `scheduler` service in the `full` profile. It uses the worker image, `mem_limit: 128m`, and the command `taskiq scheduler premove_workers.worker:scheduler`. Healthcheck: the same Valkey ping as the worker. Check with `docker compose --profile full config --quiet`. Needs the Docker CLI only, not running containers. (See Decision 2.)
8. Live check, needs Docker (Postgres and Valkey): `docker compose up -d`. In one shell run the worker, in a second `uv run taskiq scheduler premove_workers.worker:scheduler`. Kick `premove.nightly_sync` once by hand with a 6-line script in the job tmp dir. Use a dev user linked to a public Lichess account. Check the counts in `games` and `game_exports`. Kick again: `new_games == 0`. Then `docker compose stop`.
9. Docs step (list under Docs). Run `uv run pre-commit run --all-files` after staging new files.
10. Full checks: `uv run pytest -q --tb=short --basetemp <job tmp>/pt` (Docker on), `uv run mypy`, `uv run ruff check`, `uv run ruff format --check`. Then `docker compose stop`.
11. Commit, push `feat/nightly-sync-job`, open the PR, confirm CI is green, run /handoff. /handoff comes before merge review.

## Files to create or change
- New: `api/src/premove/importer/sync.py` (~170 lines)
- New: `api/tests/test_sync_mapping.py`, `api/tests/test_sync.py`
- Change: `api/src/premove/jobs/names.py`, `workers/src/premove_workers/tasks.py`, `workers/src/premove_workers/worker.py`, `workers/tests/test_tasks.py`
- Change: `compose.yaml` (scheduler service)
- Docs: listed under Docs
- No migration. `linked_accounts.last_synced_at` and the `games` unique key already exist.
- Size estimate: about 420 changed lines, of which tests are about 220. If it runs over 450, the compose service moves to the deploy session.

## Tests (written first for chess logic)
`api/tests/test_sync_mapping.py` (no Docker):
- `game_row` maps a white win, a black loss and a draw from the owner's view.
- `played_at` is `createdAt` in UTC. `provider_game_id` is `id`. `line` is the input text unchanged.
- Matching ignores display-name case: uses `user.id`.
- Returns None for: bad JSON, `chess960`, `fromPosition`, an `initialFen`, empty `moves`, an unknown speed, a game without the owner.
- A game against an anonymous player or the AI still maps.
- `chunks` splits 5 lines at size 2 into 2, 2, 1, and yields nothing for no lines.

`api/tests/test_sync.py` (Docker: Postgres):
- First sync asks for `max=100` and no `since`. It stores rows in `games` and `game_exports` and sets `last_synced_at` to `now`.
- Second run with the same export: `new_games == 0`, row counts unchanged. The request carries `since` = first `now` minus 24 h and no `max`. This is the row's "Done means".
- Chunking: 5 lines at `chunk_size=2` store all 5 games.
- A skipped line is counted in `skipped` and stores nothing.
- A game two linked accounts share: one `game_exports` row, two `games` rows.
- `sync_all`: account A gets 404, account B imports. A keeps `last_synced_at` None. B is set.
- `sync_all`: two 429s on the first account stop the run. The second account makes no request.
- Mid-stream failure (500 on the request) leaves no rows for that account.

`workers/tests/test_tasks.py` (no Docker):
- `register` on an `InMemoryBroker` registers both task names.
- `LabelScheduleSource(broker).get_schedules()` returns one schedule for `premove.nightly_sync` with cron `0 2 * * *`.

## Done means (each check has a command and its expected result)
- `uv run pytest -q --tb=short --basetemp <job tmp>/pt` with Postgres up: all pass, about 190 tests (172 now).
- `uv run mypy`: no errors.
- `uv run ruff check` and `uv run ruff format --check`: clean.
- `docker compose --profile full config --quiet`: exit 0.
- Live check (step 8): second kick logs `new_games=0`.
- CI on the PR: all jobs green.

## Docs (what this change updates: docstrings, reference, how-to, ADR, README, glossary)
- Docstrings on every public name in `sync.py` and the new task.
- `workers/README.md`: the scheduler command, and that only one scheduler may run.
- `docs/tutorials/getting-started.md`: the scheduler line next to the worker line.
- `ARCHITECTURE.md`: importer row adds `sync.py`. Workers row names the nightly sync and the scheduler. `compose.yaml` row names the scheduler.
- `docs/product/phase-d-decisions.md`: "D3 part 2 done" line.
- `docs/product/design-notes.md`: one dated line on chunk size and one transaction per account.

## Decisions for Shrish (plain language: options, recommendation, why)
1. How to read an export line on the server.
   - A: a small reader in `sync.py` that reads only the needed JSON fields (recommended). No new dependency. The browser replays the moves in part 4 anyway.
   - B: add `premove-chess` to the API and call `parse_game`. One skip rule, but it pulls python-chess (GPL-3.0) into the API and replays every move twice.
2. The `scheduler` Compose service.
   - A: add it now in the `full` profile (recommended). The D3 row names the scheduler, and `full` should match production. About 12 lines.
   - B: leave it for the deploy session and run it natively only.
3. Nightly time: 02:00 UTC for every account (recommended). Per-timezone runs belong to D4 precompute and D6 cues.
4. Chunk size: 200 lines per statement (recommended). One export line can reach about 50 KB with clocks and evals, so 200 lines stay near 10 MB per statement.

## Risks and things out of scope
- Out of scope: pending-games API and move-facts upload (part 3), browser analysis on open (part 4), per-user schedule, the capacity governor.
- Two scheduler processes would queue the job twice. The insert is idempotent, so the cost is extra Lichess calls. README says to run one.
- A first sync over 100 games is not needed. Older games stay unimported by design.
- Many accounts make the run long, since Lichess asks for one request at a time. D8's batched mode handles scale.
- A user who changed their Lichess username: the export path uses `username`. A 404 is logged and skipped. Refreshing the name on sign-in is later work.

## Docker use
- Needs Postgres (Docker): steps 4, 5, 8, 10 (DB tests and the live check).
- Needs Valkey too: step 8 only.
- Docker CLI only, no containers: step 7.
- No Docker: steps 1, 2, 3, 6, 9.
- Stop containers after steps 5, 8 and 10. Quit the Claude desktop app before starting Docker.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- Service: a `scheduler` Compose service in the `full` profile (Decision 2). Reason: Taskiq sends cron jobs only from a separate `taskiq scheduler` process. It reuses the worker image and `taskiq` (MIT), already a dependency.
- No new packages. `TaskiqScheduler` and `LabelScheduleSource` ship in `taskiq` 0.13.0.

## Review (Cowork, 2026-11-23)

Verdict: approved with changes. Checklist items 1 to 11 pass. The skip rules match `parse_game`, the second-run test is the row's "Done means", and one transaction per account keeps a failed account clean. The scheduler service has a reason and adds no package.

### Required changes
1. Pause between accounts. `phase-d-decisions.md` (Nightly sync) says accounts run one by one "with a short pause". Add `ACCOUNT_PAUSE_S = 2` and call the injected `sleep` between accounts in `sync_all`. Test it with the fake sleep: two accounts give one pause, and a run stopped by 429 adds no extra pause.
2. Network errors. A dropped connection or a timeout mid-stream raises `httpx.HTTPError`, not `LichessExportError`. Treat it like `LichessExportError`: roll back that account, log it, go on. Replace the "500 on the request" test with two tests. A 500 leaves no rows. A stream that yields two lines and then raises `httpx.ReadError` also leaves no rows and keeps `last_synced_at` unchanged.
3. Logs and the live check print counts and account ids only, never export lines or game contents. For step 8, Shrish names the public Lichess account to link. Do not guess one. Insert the dev user and linked account with a short SQL script in the job tmp dir, and delete both after the check.

### Decisions
1. Accepted A: a small JSON reader in `sync.py`. The tests pin it to the same skip rules as `parse_game`.
2. Accepted A: the `scheduler` service in the `full` profile now.
3. Accepted: 02:00 UTC for every account.
4. Accepted: 200 lines per statement.

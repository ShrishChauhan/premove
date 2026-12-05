# Chess.com onboarding, part 2: Chess.com link and browser import, with the rating map

- Status: in progress. PR 2a done (#133). PR 2b done (#134). PR 2c built (steps 1 to 7, 9 to 11, #135). Step 8 (E2E spec) stopped: the e2e seed cannot make a user without Lichess.
- Session: CC2 in `docs/product/phase-f-decisions.md` (build order item 2 in `docs/product/chesscom-design.md`)
- Task: A Google-only user links a Chess.com username. The browser imports their public games. The planner reads their ratings on the Lichess scale.
- Branch: three PRs, each from main after the previous one merges. `feat/chesscom-parse` (2a), `feat/chesscom-link-api` (2b), `feat/chesscom-import-web` (2c).
- Date: 2026-12-05

## Context
- Part 1 (#131, #132) gave accounts without Lichess. A Google-only user has no games source yet.
- Design decisions (Dec 5): no username proof, shared usernames allowed, the server makes no Chess.com call, Chess.com `accuracies` are dropped.
- Today every import path assumes Lichess: `PROVIDER = "lichess"` in `importer/sync.py:26`, `_ready_account` in `games/imports.py:41`, the pending list `export` field, and both chess-core parsers read only Lichess JSON.
- `linked_accounts` has `uq_linked_accounts_provider_provider_user_id`. It blocks two users linking one Chess.com name.
- `_game_ratings` (`sessions/store.py:217`) mixes speeds and providers. Chess.com ratings sit on another scale.

## Goal
- A Google-only user enters a Chess.com username on the account page. The browser checks the name exists, then links it.
- On each home or session open, the browser reads the archives serially, newest first, and uploads raw games. First import: 100 games.
- The server stores each game with `provider = chesscom` in its key, Chess.com `daily` as `correspondence`, and no `accuracies`.
- The browser analyses Chess.com games from their PGN. The server replays the same PGN to check uploads.
- The planner maps Chess.com ratings to the Lichess scale per time class. Players never see the mapped value.
- Every page naming Chess.com says "Premove is not affiliated with Chess.com." The privacy page and data-deletion map cover the new data.

## Design (plain language)

### Stored game format
- The browser uploads each archive game as one JSON string, the same `lines` shape as Lichess.
- The server keeps a whitelist of fields and re-serializes them: `uuid`, `url`, `pgn`, `time_control`, `time_class`, `rated`, `rules`, `initial_setup`, `end_time`, and `white` and `black` (`username`, `rating`, `result`). Everything else is dropped, `accuracies` included. That one rule enforces "drop accuracies".
- The stored line stays Chess.com-shaped. Converting to the Lichess shape would invent fields like `status`. The provider tells each reader which parser to use.
- `provider_game_id` is `uuid`. Live and daily game numbers come from different series. The uuid is unique across both.

### Parsing (both chess-core packages)
- New `parseChesscomGame(raw)` in TS and `parse_chesscom_game(raw)` in Python. Both return the existing `Game` or `SkippedGame` types, so the analysis code stays the same.
- Skips: `rules` other than `chess` gives `variant`. A non-standard `initial_setup` or a `FEN` header gives `from-position`. Empty movetext gives `no-moves`. An illegal SAN gives `illegal-move`.
- Fields: `id` from `uuid`. `speed` from `time_class` (`daily` becomes `correspondence`). `perf` keeps `time_class`. `createdAt` from `end_time` in ms. `winner` from the side whose `result` is `win`. `status` is the loser's result code, or the draw code. `players` get `userId` as the lowercased username, `name`, `rating`. `clock` from `time_control` like `180+2`. Daily `1/86400` has no clock. No `opening`, no `division`. The analysis already falls back to `DEFAULT_MIDDLEGAME_PLY`.
- `%clk`: each move's comment holds the clock after that move, like Lichess `clocks[ply]`. `0:02:59.9` becomes 17990 cs.
- TS reads the movetext with a small tokenizer (headers, `{}` comments, move numbers, NAGs, result), then plays each SAN with chess.js like `parseMoves`. Why not chess.js `loadPgn`: it stores comments by position, so a repeated position loses a clock.
- Python reads the PGN with `chess.pgn` (python-chess, already a dependency). It keeps comments per move and reads `%clk` with `node.clock()`.
- Shared fixtures in `packages/chess-core/fixtures/chesscom/` with expected values. Both test suites read the same files. A repetition game catches the clock problem above.

### Data and API
- Migration:
  - The provider check allows `('lichess', 'chesscom')`.
  - Drop `uq_linked_accounts_provider_provider_user_id`. Add unique index `uq_linked_accounts_lichess_user` on `(provider, provider_user_id) WHERE provider = 'lichess'`.
  - Add unique `(user_id, provider)` as `uq_linked_accounts_user_id_provider`. One link per site per user. Existing data meets it: Lichess sign-in makes one user per Lichess account.
- `auth/oauth.py` `link_account`: the `ON CONFLICT` gains `index_where=LinkedAccount.provider == "lichess"`. Without it Postgres finds no matching index.
- New router `api/src/premove/games/linked.py`, prefix `/linked-accounts`:
  - `GET /linked-accounts` lists `{provider, username}` for the user. The web needs it to show the form or the linked name.
  - `PUT /linked-accounts/chesscom` with `{username}`. Format check `^[A-Za-z0-9_-]{3,25}$`, otherwise 422. No proof.
  - Same name, any case: 200, no change to games.
  - Different name: the old row goes (games and analyses cascade), its `game_exports` rows by key prefix go too, and a new row starts. 200.
  - User with a Lichess link: 409 "Linking a second site comes later." (Decision 2).
- `provider_user_id` for Chess.com is the lowercased username. The owner match in games uses it.
- `importer/chesscom.py`: `chesscom_row(line, username_lower) -> GameRow | None`. Same skip rules as the parser, without replaying moves. Result: `win`, draw codes (`agreed`, `repetition`, `stalemate`, `insufficient`, `50move`, `timevsinsufficient`) give `draw`, anything else `loss`. `played_at` from `end_time`. Owner rating clamped 0 to 4000 like `_owner_rating`.
- `importer/sync.py` `import_lines` gains the provider and a row reader. Lichess passes `game_row` as today. `game_key(provider, ...)` gets the right prefix.
- `games/imports.py`: `GET` and `POST /games/import/chesscom`, through `_ready_account(provider)`. Same 5-minute cooldown, same caps (`FIRST_SYNC_MAX_GAMES = 100`, `NEXT_SYNC_MAX_GAMES = 200`, 200 lines, 64 KB a line, 8 MiB body). 404 "No linked Chess.com account". No guest-upload conversion, which stays Lichess until part 3.
- `games/router.py`: `PendingGame` gains `provider`. `_replay` picks the parser by the provider read through the join to `linked_accounts`.

### Browser fetcher
- `web/lib/chesscom/games.ts`:
  - `GET https://api.chess.com/pub/player/{name}/games/archives`, then each monthly archive newest first.
  - One request at a time. The next starts after the previous one ends.
  - Stop at `max` games (100 first, 200 later), or at the first archive month older than `since_ms`, or after 24 archives (Decision 6).
  - Keep games with `end_time * 1000 >= since_ms`. Newest first.
  - Errors map like the Lichess fetcher: `not-found`, `rate-limited`, `cors-or-network`, `http`. The browser sends no special headers. The 2026-12-01 test needed none.
- `playerExists(name)`: `GET /pub/player/{name}`. The account form calls it before the PUT. The server makes no Chess.com call.
- `web/lib/import/`: `browserImport` runs the Lichess import, then the Chess.com one. A 404 plan skips quietly, so each user runs only their own site.

### Rating map
- Source: ChessGoals "Rating comparison" (https://chessgoals.com/rating-comparison/), page updated July 2026. It is built from about 20,000 player profiles. It is the only published Chess.com-to-Lichess table found.
- Its table keys on Chess.com blitz. Columns: Lichess bullet, blitz, rapid, classical. A second table keys on Chess.com blitz with Chess.com bullet and rapid. Joining them on Chess.com blitz gives Chess.com bullet, blitz and rapid against Lichess bullet, blitz and rapid.
- Data file `api/src/premove/sessions/chesscom_ratings.json`: `source`, `url`, `page_updated`, `retrieved`, and the rows as published. No formula in the file.
- `api/src/premove/sessions/rating_map.py`: `lichess_scale(provider, speed, rating) -> int`. Lichess passes through. Chess.com interpolates linearly between rows of its time class. Outside the range it shifts by the edge row's offset. `correspondence` uses the rapid pairs (Decision 4). Loaded once with `importlib.resources` and `@cache`.
- `_game_ratings` selects `rating`, `speed` and `provider`, and maps each rating. The mapped values feed only `rating_estimate`.

### Copy
- `web/lib/chesscom/copy.ts`: `NOT_AFFILIATED = "Premove is not affiliated with Chess.com."`.
- A vitest checks every `web/app/**/*.tsx` file that contains "Chess.com" also uses `NOT_AFFILIATED`. The rule then holds for part 3 too.

## PR split and size
Measured from #120 to #132: API PRs had 180 to 430 `api/src` lines, and tests ran 1.1 to 1.6 times the source. The client regeneration adds 100 to 600 generated lines.

| PR | Source lines (est.) | Test lines (est.) |
|---|---|---|
| 2a parse and rating map module | about 300 | about 350, plus fixtures |
| 2b link and import API | about 400 | about 550, plus generated client |
| 2c web | about 350 | about 350 |

About 1,050 source lines, so three PRs up front. 2a has no wiring. Behaviour stays the same until 2b. 2b stores data that 2c's pages show, so the privacy page lines ship in 2b with the data.

## Steps (in order, with file paths)

### PR 2a: `feat/chesscom-parse`
1. `git switch main && git pull && git switch -c feat/chesscom-parse`.
2. Re-test browser access (design risk 2) with Claude in Chrome from a neutral page: profile, archive list, latest archive. Record the date and result in `chesscom-design.md` section 2. Note the key set of one game for the fixtures. If access fails, stop and report.
3. Fixtures: `packages/chess-core/fixtures/chesscom/games.json` holds the archive games. `expected.json` holds per-game results. Games: blitz with increment and tenths clocks, daily, rapid with a promotion, a threefold repetition, a timeout loss, a draw by agreement, chess960 (`rules`), a from-position game, bad SAN. Synthetic games in the real archive shape with made-up usernames (Decision 5). Update `fixtures/README.md`.
4. Tests first, TS: `packages/chess-core/src/chesscom.test.ts` reads the shared fixtures. Python: `packages/chess-core-py/tests/test_chesscom.py` via `fixture_data.py`. Extend both fixture coverage checks.
5. `packages/chess-core/src/chesscom.ts` (`parseChesscomGame`, internal `readMovetext`, `clockCs`). Export from `src/index.ts`.
6. `packages/chess-core-py/src/premove_chess/chesscom.py` (`parse_chesscom_game`). Export from the package `__init__`.
7. Tests first: `api/tests/test_rating_map.py`. Lichess passes through. Each time class hits a published row exactly. Midpoints interpolate. The edges shift. Daily uses rapid. Each class's points rise strictly. The file names its source.
8. `api/src/premove/sessions/chesscom_ratings.json`, copied from the source page on the build day, with `retrieved` set. `api/src/premove/sessions/rating_map.py`. Check that the wheel includes the JSON: `uv build` in `api/` and list the wheel.
9. Docs for 2a (see Docs).
10. Checks: `npm run test -w packages/chess-core -- --run`, `npm run typecheck -w packages/chess-core`, `pytest -q --tb=short -p no:cacheprovider packages/chess-core-py/tests api/tests/test_rating_map.py --basetemp <job tmp>`, `ruff check`, `ruff format --check`, `mypy` on the touched packages.
11. Commit, push, open PR 2a with `gh pr create`. Confirm CI green. Run /handoff.

### PR 2b: `feat/chesscom-link-api` (after 2a merges)
1. `git switch main && git pull && git switch -c feat/chesscom-link-api`.
2. Tests first: `api/tests/test_schema_accounts.py`. Two users link one Chess.com name. Two Lichess rows with one id still fail on `uq_linked_accounts_lichess_user`. One user cannot hold two rows of one provider. `chesscom` passes the check. `test_migrations.py` runs up and down.
3. `api/src/premove/db/models.py`: constraints as in Design. Autogenerate the migration in `api/migrations/versions/`. Partial indexes need `postgresql_where`, so hand-check the script. Strip CR, then `ruff format`.
4. `auth/oauth.py`: `index_where` on the `ON CONFLICT`. `test_oauth.py` stays green.
5. Tests first: `api/tests/test_linked_accounts.py` (cases under Tests). Then `games/linked.py`, schemas in `games/schemas.py`, and a `MODULE_ROUTERS` entry in `main.py`.
6. Tests first: `api/tests/test_chesscom_mapping.py` for `chesscom_row`. Then `importer/chesscom.py`, and the `import_lines` change in `importer/sync.py`.
7. Tests first: `api/tests/test_chesscom_import.py` for the routes, pending list, replay and the stored whitelist. Then `games/imports.py` and `games/router.py`.
8. Tests first: `api/tests/test_store.py` (or the existing `load_inputs` test file) gains a mixed Lichess and Chess.com case. Then `_game_ratings` in `sessions/store.py`. Check that no response returns `game_ratings` or the estimate.
9. `privacy/tables.py`: check that `_game_exports` matches keys by account id, not a `lichess/` prefix. Fix it if it does not. Update the `EXPORT_LEAVES_OUT` docstring. `test_privacy.py` gains a Chess.com seed row in `user_seed.py`, which deletion and export must cover.
10. `api/tests/test_authz.py`: cases for the four new routes. `api/tests/test_no_lichess.py`: `EXPECTED` gains them (`GET /linked-accounts` 200, `PUT /linked-accounts/chesscom` 200, both Chess.com import routes 404). Both coverage guards stay green.
11. Regenerate `packages/api-client/openapi.json` and `src/schema.d.ts`. Web fixtures that build a `PendingGame` gain `provider` (lesson).
12. `web/app/privacy/page.tsx` lines (see Copy and Docs). `npm run format:check -w web`.
13. Docs for 2b.
14. Checks: the pytest files above from the repo root with Docker Postgres, then Docker stopped. `ruff check`, `ruff format --check`, `mypy api/src api/tests`. `npm run typecheck -w web`.
15. Commit, push, open PR 2b. CI green. /handoff.

### PR 2c: `feat/chesscom-import-web` (after 2b merges)
1. `git switch main && git pull && git switch -c feat/chesscom-import-web`.
2. Tests first: `web/lib/chesscom/games.test.ts` with a fake fetch. Cases: newest first, never two requests in flight, stop at `max`, stop at `since_ms`, stop at 24 archives, error mapping, `playerExists`. Then `web/lib/chesscom/games.ts`.
3. Tests first: `web/lib/import/api.test.ts` and `run-import.test.ts` gain the Chess.com plan and upload. `browserImport` runs both sites, and a 404 skips. A 429 Chess.com plan makes no Chess.com request (Cowork note, carried from 2b: 2b has no browser fetch code). Then `web/lib/import/api.ts` and `run-import.ts`.
4. Tests first: `web/lib/analysis/run-pending.test.ts`. A `chesscom` pending game parses with `parseChesscomGame`. Then `run-pending.ts`.
5. `web/lib/chesscom/copy.ts` and `web/lib/chesscom/copy.test.ts` (the file scan).
6. Account page: `web/app/account/linked-accounts.tsx` (client form) with tests. It shows the linked name, or a username box. On submit it runs `playerExists`, then the PUT. A changed name asks first: "Games from {old} will be removed." Lichess users see their Lichess name and no form. `account-view.tsx` and `page.tsx` load `GET /linked-accounts`.
7. Home `web/app/page.tsx`: a signed-in user with no linked account sees "Link your Chess.com username" with a link to `/account`, and the note. `web/app/session/session-client.tsx:111`: "Play a few rated games on Lichess" becomes "Play a few rated games".
8. E2E: `web/e2e/chesscom-import.spec.ts`. It mocks `api.chess.com` with `page.route`, links a name for a user without Lichess, and opens home. Then it checks the import upload. It uses the existing e2e sign-in seed. If that cannot make a user without Lichess, stop and report.
9. Docs for 2c. `npm run format:check -w web`.
10. Checks: `npm run test -w web -- --run <changed tests>`, `npm run typecheck -w web`, `npm run lint -w web`. Playwright and `next build` run in CI.
11. Commit, push, open PR 2c. CI green. /handoff.

## Files to create or change

PR 2a
- New: `packages/chess-core/src/chesscom.ts`, `packages/chess-core/src/chesscom.test.ts`, `packages/chess-core/fixtures/chesscom/games.json`, `packages/chess-core/fixtures/chesscom/expected.json`, `packages/chess-core-py/src/premove_chess/chesscom.py`, `packages/chess-core-py/tests/test_chesscom.py`, `api/src/premove/sessions/chesscom_ratings.json`, `api/src/premove/sessions/rating_map.py`, `api/tests/test_rating_map.py`.
- Change: `packages/chess-core/src/index.ts`, `packages/chess-core-py/src/premove_chess/__init__.py`, both fixture coverage tests, `packages/chess-core/fixtures/README.md`, `docs/product/chesscom-design.md`.

PR 2b
- New: migration `<rev>_linked_accounts_chesscom.py`, `api/src/premove/games/linked.py`, `api/src/premove/importer/chesscom.py`, `api/tests/test_linked_accounts.py`, `api/tests/test_chesscom_mapping.py`, `api/tests/test_chesscom_import.py`.
- Change: `db/models.py`, `auth/oauth.py`, `importer/sync.py`, `games/imports.py`, `games/router.py`, `games/schemas.py`, `sessions/store.py`, `privacy/tables.py`, `main.py`, `api/tests/test_schema_accounts.py`, `test_authz.py`, `test_no_lichess.py`, `user_seed.py`, the `load_inputs` test, `packages/api-client/*`, web `PendingGame` fixtures, `web/app/privacy/page.tsx`.

PR 2c
- New: `web/lib/chesscom/games.ts`, `games.test.ts`, `copy.ts`, `copy.test.ts`, `web/app/account/linked-accounts.tsx` and its test, `web/e2e/chesscom-import.spec.ts`.
- Change: `web/lib/import/api.ts`, `run-import.ts` and tests, `web/lib/analysis/run-pending.ts` and test, `web/app/account/account-view.tsx`, `web/app/account/page.tsx`, `web/app/page.tsx`, `web/app/session/session-client.tsx`.

## Tests (written first for chess logic)

PR 2a (shared fixtures, same expectations in TS and Python)
- Each fixture game gives the expected id, speed, winner, status, ply count, first and last UCI, and the clock list in cs.
- `daily` gives `correspondence` with no clock. `180+2` gives 18000 and 200 cs.
- The repetition game keeps a clock on every ply.
- Tenths in `%clk` give exact cs.
- chess960, from-position, empty and bad SAN games give their skip reasons.
- Output never holds `accuracies`.
- Rating map tests as in step 7.

PR 2b
- `test_linked_accounts.py`:
  - `test_link_chesscom_for_google_user`, `test_same_name_twice_is_no_change`, `test_case_change_keeps_games`.
  - `test_new_name_removes_old_games_and_exports`, `test_bad_format_422` (too short, too long, space, slash).
  - `test_lichess_user_gets_409`, `test_two_users_share_one_name`, `test_get_lists_own_links_only`.
- `test_chesscom_mapping.py`: owner by case-insensitive name, each result code, draw codes, speeds, rating clamp. Skips for a game the owner did not play, bad JSON, variant and no PGN.
- `test_chesscom_import.py`:
  - Plan: 100 the first time, then since and 200.
  - Upload stores rows and moves `last_synced_at`. Cooldown 429. 404 without a link.
  - The stored line holds only whitelisted keys, with no `accuracies`.
  - The key prefix is `chesscom/{account_id}/`.
  - The pending list gives `provider = chesscom`.
  - An analysis upload replays Chess.com PGN and accepts legal moves. It refuses a wrong ply with 422.
  - A shared name imports into each user's own account.
- `load_inputs`: a Chess.com blitz rating maps through the table. Lichess ratings stay the same.
- `test_schema_accounts.py`, `test_migrations.py`, `test_oauth.py`, `test_privacy.py`, `test_authz.py`, `test_no_lichess.py` as in the steps.

PR 2c
- Fetcher, import, run-pending, copy scan, account form (bad name, not found, linked, change confirm, Lichess user), home prompt.
- E2E spec.

## Done means (each check has a command and its expected result)
PR 2a
- `npm run test -w packages/chess-core -- --run`: all pass, Chess.com fixtures included.
- `pytest -q --tb=short packages/chess-core-py/tests api/tests/test_rating_map.py`: all pass.
- `uv build` in `api/`: the wheel lists `premove/sessions/chesscom_ratings.json`.
- CI on 2a: green.

PR 2b
- `pytest -q --tb=short api/tests/test_linked_accounts.py api/tests/test_chesscom_mapping.py api/tests/test_chesscom_import.py api/tests/test_schema_accounts.py api/tests/test_migrations.py api/tests/test_oauth.py api/tests/test_privacy.py api/tests/test_authz.py api/tests/test_no_lichess.py <load_inputs test>` from the repo root: all pass.
- `ruff check`, `ruff format --check`, `mypy api/src api/tests`: clean.
- CI on 2b: green, the API client check included.

PR 2c
- `npm run test -w web -- --run`, `npm run typecheck -w web`, `npm run lint -w web`, `npm run format:check -w web`: pass.
- CI on 2c: green, the new Playwright spec included. This meets the CC2 row: a Chess.com user gets a session from their games.

## Docs (what this change updates)
2a
- `chesscom-design.md`: section 2 re-test result and date. Section 6 names the source and the daily choice.
- `packages/chess-core/fixtures/README.md`: the Chess.com fixtures and why they are synthetic.
- Package docstrings for both parsers.

2b
- `docs/reference/schema-v1.md`: `linked_accounts` constraints, `chesscom` provider, Chess.com `provider_user_id`.
- `docs/reference/data-deletion.md`: the `games` row "Lichess or Chess.com game id". A "Chess.com" section: deletion removes our copy only, games stay on Chess.com, Premove holds no Chess.com login. A username change removes the old name's games.
- `web/app/privacy/page.tsx`:
  - Under "What we store when you sign in": "If you link Chess.com: your Chess.com username, and the public games we import: their ids, moves and game text, and our engine analysis. We do not keep Chess.com's accuracy scores."
  - A new "Chess.com access" section: we read public data from your browser, we hold no Chess.com login, and the not-affiliated line.
  - "Download your data" names Chess.com game ids.
- `ARCHITECTURE.md`: games module row (`/linked-accounts`, Chess.com import), import data flow with both sites.
- `api/README.md` routes list if it lists routes.
- `docs/product/phase-f-decisions.md`: CC2 row branch names.

2c
- `ARCHITECTURE.md` browser import flow: both sites, serial Chess.com requests.
- `docs/reference/glossary.md`: "rating map" (Chess.com rating on the Lichess scale, planner only).

## Decisions for Shrish (plain language: options, recommendation, why)
1. **PR split.** (a) Three PRs as above. (b) Two PRs, API and web. Recommend (a). About 1,050 source lines. Three PRs keep each near 400.
2. **A Lichess user links Chess.com.** (a) Refuse with 409 until part 4. (b) Allow it now. Recommend (a). You put "both sites on one account" after the launch. Allowing it now needs two imports on every open and a mixed-site planner, with no tester for it. The 409 is one check to delete later.
3. **Changing the Chess.com name.** (a) Replace the link and remove the old name's games, after a confirm in the form. (b) Refuse a change. Recommend (a). Typos happen, and old games of another player would train on the wrong person.
4. **Rating source and daily games.** ChessGoals is the only published table found. It keys on Chess.com blitz and does not cover daily. It shows no license terms, and the site carries Chess.com affiliate links. We copy the numbers with the source named and dated, and refit later from players who link both sites (part 4). For daily, (a) use the rapid pairs or (b) leave daily unmapped. Recommend (a). An unmapped daily rating would skew the median on the wrong scale.
5. **Fixture games.** (a) Synthetic games in the real archive shape with made-up names. (b) Your own real Chess.com games. Recommend (a). Real games name opponents, and fixtures stay in the repo for good. Step 2 checks the real shape.
6. **How far back the first import reads.** Recommend at most 24 monthly archives. A player with few recent games still gets games, and the request count stays bounded.

## Risks and things out of scope
- Out of scope: the guest report for Chess.com and the landing site choice (part 3). Both sites on one account and refitting the map (part 4). Any server call to Chess.com.
- Browser access to the PubAPI is not a documented promise. Step 2 of 2a re-tests it. A failure stops the build.
- Archive endpoints refresh every 12 to 24 hours. A game just played may not import until the next refresh. The 24-hour since overlap covers the gap.
- The rating map is rough: the source's own spread is about 90 points, and it keys on blitz. Puzzles may start too easy or too hard. The per-attempt Elo update in `rating_estimate` corrects it within 20 attempts.
- A shared username means anyone can train on a public player's games. Design section 4 accepts this. Nothing public shows those games.
- Chess.com PGN `%clk` has tenths. Lichess clocks use whole seconds in PGN, but cs in JSON. The parser keeps cs, so the clock code sees the same unit.
- `GameRow.played_at` uses `end_time` for Chess.com and the start time for Lichess. Only the order and the since window read it.
- If an existing `packages/chess-core` test relies on Lichess `status` names for reports, Chess.com status codes may need a small mapping. Step 4 of 2a checks this.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
- New external service: the Chess.com PubAPI, called only from the user's browser. Reason: Chess.com games are the task. Free, allowed for commercial use with the not-affiliated line (design section 2).
- New code dependency: None. chess.js and python-chess already parse moves. `chess.pgn` is part of python-chess.
- New top-level folder: None. New package data file `api/src/premove/sessions/chesscom_ratings.json`.

## Review (Cowork, 2026-12-05)

Verdict: approved. No required changes. Build PR 2a.

### Decisions
- 1: (a) three PRs. Agreed.
- 2: (a) 409 for Lichess users until part 4. Agreed.
- 3: (a) replace the link after a confirm, old games removed. Agreed.
- 4: (a) daily uses the rapid pairs. Agreed. Published numbers are facts; name and date the source as planned.
- 5: (a) synthetic fixtures. Agreed.
- 6: 24 archives at most. Agreed.

### Notes, not blocking
- 2a step 2: Cowork re-tested browser access on 2026-12-05 from a neutral page. Profile, archive list (234 archives) and the latest archive all answered 200 with no special headers. One game's keys: accuracies, black, end_time, fen, initial_setup, pgn, rated, rules, start_time, tcn, time_class, time_control, url, uuid, white. `%clk` present. Record this in chesscom-design.md section 2 and skip the repeat.
- Order in the browser: always ask the server for the plan first, then fetch from Chess.com. The 5-minute cooldown then also limits our calls to Chess.com, which matters for their "do not harm the service" condition. Add a test that a 429 plan makes no Chess.com request.
- Daily games have no clock. Any clock-based tag or practical-branch item must skip games without clocks. Check `analysis` and the planner treat a missing clock as "no data", not as zero.
- One monthly archive of a very active player can be several MB. Stop reading an archive's games once `max` is reached, and do not fetch the next archive. The plan already says so. Keep it in the fetcher test.

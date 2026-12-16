# D22 Kintsugi on old games

Design queue row D22 (`plans/design-queue.md`, evidence section #seam in the "Premove design loop" artifact). Branch `feat/game-seams`.

## Goal

Each game shows a strip of move tiles. A Not yet moment in an old game can be mended: the user later holds the same idea in a newer rated game. The old tile then gets a seam in the accent gradient. A tap shows both moments. Seams never fade. Unrepaired tiles stay plain, never red. Seams come only from certified receipts. Each user gets one arm for 4 weeks: seams or plain. Both arms are logged.

Done means: tests show seams come only from certified receipts. The growth doc holds three queries: opens of games older than a week, 4-week retention, and imports per user, per arm.

## What exists

- No screen lists a signed-in user's games. The home "Game receipt" card shows one moment (D2). The Collection card lists held moments of `hanging-piece` (D9). The report lists guest games in the browser only. So D22 adds the first games list: `/games`.
- Receipts are computed, not stored. `focus.receipt.moment` certifies one owner move. Held: a piece was loose before, none after, and the engine grades the move good. Not yet (`missed` in code): an inaccuracy or worse leaves a piece loose that the other side wins by SEE, 2 pawns or more (D2d). Audits D2a, D2c and D2d hold the rule at 0 wrong of 50.
- Only one cue has a receipt rule: hanging pieces. So only one idea can be mended today.
- Rated comes from the stored export line (`concepts.store._rated`, D9 decision 3).
- `move_analysis` holds the owner's analyzed moves, so tiles show those moves.
- D9 noted that D22 needs stored moments so seams never fade. D22 stores the repair pairs, not every moment. Decision 2.

## Matching rule: what "same moment" means

A seam joins one Not yet moment to one Held moment. Both come from `moment()`, so both are certified. They match when all of these hold:

1. Same idea: the hanging-pieces cue. It is the only certified receipt rule.
2. Same piece kind: the Not yet named a knight, so the Held must name a knight. The tap then reads as one story: "your knight was loose" and later "your knight was under attack, and you saved it". Any loose piece would pair a lost queen with a saved knight. Decision 1.
3. The user's side: both moves are the owner's. `moment()` reads owner moves only.
4. Order: the Held game was played after the Not yet game.
5. The Held game is rated, read from its stored export line. The Not yet game may be rated or casual: the row asks for a newer rated game only.
6. The Held game was played after the user's first completed session. Every session end shows the hanging-pieces cue, so the user had seen it. The D2 receipt uses the same bound.
7. One to one. Each Held mends at most one Not yet, and each Not yet gets at most one seam.

Pairing is greedy, oldest first. Held moments are taken oldest first. Each mends the oldest unmended Not yet of its piece kind. Oldest first puts the gold on the oldest cracks, and the result does not depend on the read order.

### Window

- Not yet candidates: moves graded inaccuracy or worse in the newest 100 analyzed games (`CRACK_GAMES`). Only non-good moves can be Not yet, so this read stays small.
- Held candidates: good moves in the newest 20 analyzed games after the first completed session (`MEND_GAMES`), as D9 reads.
- Moments already in a stored pair are skipped.
- Cost: `moment()` takes about 0.5 ms per move. About 500 non-good and 600 good moves stay near half a second. The pairing runs only on the list route, once per page open.
- A Not yet older than the newest 100 games can no longer get a seam. A found seam stays: it is stored.

## Arm and log (`events`, no new event table)

- `seam_arm(user_id)`: `seams` or `plain`, from the first byte of SHA-256 of `d22/<user id>`. Even means seams.
- `TRIAL_DAYS = 28`. The trial starts on the user's first `games_listed` day.
- Inside the trial, the seams arm sees seams and the plain arm sees plain tiles. After the trial, both arms see seams. A seam must never fade, so the seams arm keeps them. Decision 3.
- Pairs are found and stored in both arms. A plain-arm user sees their seams after the trial.
- `games_listed`: once per user and local day, on the first page of the list. Props: `day`, `arm`, `shown` (seams visible), `games`, `seams` (on the page).
- `game_opened`: each open of one game, from the open route. Props: `day`, `arm`, `shown`, `age_days` (local days since the game), `seams` (on that game).
- Props hold ids, days and counts only.

## Storage (migration)

Table `game_seams`, one row per repair pair:

- `id` uuid, `user_id` (users, cascade), `created_at`.
- `missed_game_id`, `missed_ply`: the Not yet move. `held_game_id`, `held_ply`: the Held move. Game keys cascade on game delete.
- `piece`: knight, bishop, rook or queen (check).
- `missed_text`, `held_text`: the receipt lines at pairing time, so a later rule change never rewrites a seam.
- Unique (`missed_game_id`, `missed_ply`) and unique (`held_game_id`, `held_ply`): one to one. `ply >= 1` checks. Index on `user_id`.
- Rows are never updated or deleted by the app. Account deletion removes them (`privacy.tables.USER_TABLES`). The export includes them.

## API (PR 1)

- `api/src/premove/games/seams.py`, pure: `SeamArm`, `seam_arm`, `in_trial`, `seams_shown(arm, first, day)`, `Crack` (a Not yet moment with its game time), `Mend` (a Held moment with its rated flag), `match_repairs(cracks, mends, since)` with the rule above.
- `api/src/premove/games/seam_store.py`: owner moves for both windows (reusing the `focus.store` query builder), rated flags, stored pairs, insert with `ON CONFLICT DO NOTHING`, the page of games with tiles, the day's `games_listed` check.
- `api/src/premove/games/strips.py`, router:
  - `GET /games/strips?before=<time>`: finds and stores new pairs, then returns the newest 20 analyzed games played before `before`, each with its tiles. Each tile: `ply`, `move_number`, `san`, `seam` (a seam id or null). `seams` lists each seam on the page with both moments: played time, speed, move number, move, the position after it and the stored line. In the plain arm inside the trial, `seam` stays null and `seams` is empty. `shown` says which. Logs `games_listed` on the first page once per day.
  - `POST /games/{game_id}/open`: logs `game_opened`. 204. 404 for a game that is not the caller's or not analyzed.
  - `CurrentUser` on both. Every query filters by the caller through `linked_accounts` or `game_seams.user_id`.
- The local day comes from `users.timezone`, as D9 reads it. No setup needed.
- Regenerate `packages/api-client`.

## Web (PR 2, after PR 1 merges)

- `/games` page, linked from the signed-in home as "Your games". Newest first, "Older games" loads the next page.
- Each game: speed, date, result, then the strip. Tiles are buttons in a list, move number and SAN. Plain tiles share one style. No red anywhere.
- A mended tile gets a seam: a thin line in the accent gradient across the tile. It is static. If PR 2 adds a draw-in, it runs only without `prefers-reduced-motion`.
- A tap on a mended tile opens a panel with both moments: "Then" (the Not yet, with its date) and "Later" (the Held, with its date). Each shows a read-only `Board` from the user's side, the move marked, and its stored line. A tap on a plain tile shows the move only.
- The first tile tap in a game calls the open route once per page view.
- Keyboard: Tab reaches each tile. Enter and Space open the panel. Escape closes it and returns focus to the tile. Arrow keys move along a strip.
- Screen readers: each strip is a labelled list ("Moves, blitz, Dec 2"). A tile reads "Move 14, Nd4". A mended tile adds "mended in your Dec 9 game". The panel is a labelled dialog.

## Metric queries (growth doc)

1. Opens of games older than a week: per arm, `game_opened` events with `age_days >= 7` inside the trial, per user, over users with a `games_listed` event.
2. 4-week retention: per arm, the share of users with a completed daily session on days 21 to 27 after their first `games_listed` day.
3. Imports do not drop: per arm, games stored per user inside the trial (`games.created_at`). Guard: the seams arm is not lower by more than 10%.

## Tests first

- `api/tests/test_game_seams.py` (pure), written before the code:
  - Arm: stable, near half over 200 ids, differs from the D21 arm on some ids. Trial edges at 27 and 28 days. `seams_shown` per arm inside and after the trial.
  - Matching: a Held after a Not yet of the same piece mends it. A different piece does not. A Held before the Not yet does not. A casual Held does not. A Held before the first completed session does not, and no session means no seam. One Held mends one Not yet, the oldest. Two Helds mend two. Stored moments are skipped.
  - Certified only: the inputs are built from real `ReceiptMove` positions through `moment()`. A position `moment()` does not certify gives no crack or mend, so no seam. A trade from the D2c table gives none.
- `api/tests/test_game_strips_routes.py` (DB, CI): a seeded Not yet in an old game and a rated Held after the first session give one stored seam and a mended tile. A casual Held gives none. A plain-arm user inside the trial sees no seam, and the row is still stored. After the trial they see it. A seam stays after 100 newer games. The list logs `games_listed` once per day. Open logs `game_opened` with `age_days`. Another user's game gives 404.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`: both routes.
- Privacy: `game_seams` in `USER_TABLES`, the deletion and export tests.

## Security

Two routes, both `CurrentUser`. Every query filters by the caller. The open route checks game ownership before it logs. No body on either route. Event props hold no personal data.

## Dependencies

None.

## Size and split

PR 1, API and storage: about 420 code lines (pure rule 110, store 140, routes and schemas 120, model and migration 50). Tests and the generated client extra. PR 2, web: about 300 lines. Over 400 in total, so two PRs. PR 2 branches from main after PR 1 merges. PR 1 alone changes no screen: the list route stores seams and logs `games_listed` only when called, and no screen calls it yet. So the trial starts with PR 2.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_game_seams.py`. DB tests run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`. Then web typecheck.
- PR 2: in `web/`, `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the three queries.
- `docs/reference/schema-v1.md`: the `game_seams` table.
- `ARCHITECTURE.md`: the games module row names the strips and seams.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D22 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D22. D19 and the session player's move toggle and end screen stay out.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. The engine grade and SEE certify every moment. No LLM. Reduced motion is respected.
3. Dependencies: pass. None.
4. License: pass. No GPL code. The board is our own `Board`.
5. Security: pass. Two routes, `CurrentUser`, owner-filtered queries, ownership checked before a log.
6. Tests: pass. Named above. The pure matching and arm tests come first.
7. Done means: pass. Pure and route tests show seams only from `moment()`. The growth doc holds the three queries.
8. Size: pass with a split. PR 1 about 420 code lines, PR 2 about 300.
9. No speculative code: pass. One table for pairs, no general moment table. One cue.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. What makes two moments the same? (a) The cue only. (b) The cue and the piece kind, recommended: the tap reads as one story. (c) Also the game phase or square. Too rare to show. Built: (b).
2. Store what? (a) Only the repair pairs with their lines, recommended: seams never fade, one small table. (b) Every certified moment, which D19 may need. That waits for D19. Built: (a).
3. After the 4 weeks? (a) Both arms see seams, recommended: the seams arm keeps its seams, and the plain arm gains the stored ones. (b) Nobody sees seams, as D21 ends its chips. That fades seams. Built: (a).
4. Must the Not yet game be rated too? (a) No, recommended: the row asks for a newer rated game only. (b) Yes, both rated. Built: (a).

## Status

PR 1 built 2026-12-16 on `feat/game-seams`. Local checks pass: ruff format and check, mypy on the CI config, the 21 pure seam tests, the D2 receipt pure tests and the table map test. Web typecheck passes on the regenerated client. DB tests (`test_game_strips_routes`, authz, no-Lichess, privacy, migrations) run in CI. Docker stayed off. No screenshots: PR 2 holds the screen.

Changes from the plan:

- The tables test seed (`api/tests/user_seed.py`) gains a seam row, and both its Lichess games get an analyzed move.
- `concepts.store.rated_games` now holds the rated read that D9 kept inline, so seams share it.
- `focus.store.seam_moves` reads good or not good owner moves through the D2 query builder.
- `SeamMoment` carries `ply`, so a tile matches its seam exactly.
- Pairs are found only on the first page. Older pages read stored seams.

Size: PR 1 adds about 700 API and migration lines with docstrings, about 500 without them. That is over the 420 planned, mostly the seam read with both moments (`page_seams`). A further split would ship a table with no route to fill it, so PR 1 stays one PR. Tests add about 560 lines.

PR 1 merged as #226.

PR 2 built 2026-12-16 on `feat/game-seams-web`, from main after PR 1. Local checks pass: web typecheck, lint, format and vitest on `lib/games` and `app/games` (15 tests). No e2e spec calls the new routes. No screenshots: no local dev server.

Changes from the Web section:

- The panel is a non-modal `role="dialog"` under the strip, not an overlay. Focus moves to its heading. Escape and Close return focus to the tile.
- Home and End also move along a strip.
- Nothing animates, so reduced motion needs nothing.

# D11 Ghost of your past move

Design queue row D11 (`plans/design-queue.md`, evidence section #ghost in the "Premove design loop" artifact). Branch `feat/ghost-move`.

## Goal

After a correct answer on an own-game item, the board shows the move the user played in the game as a faint ghost piece. A line reads "Dec 2, you. Today, you." with the game's real date. Never after a wrong answer. Each item gets an arm, ghost or none, stable per user and item. Both arms are logged.

## What exists

- An own-game item has `origin_game_id` and `origin_ply`. `move_analysis` holds the played move (`move_uci`) for that game and ply. `games.played_at` holds the game's time.
- `attempts` stores no move. A wrong move in an earlier attempt is lost when the item ends.
- The planner leaves out own-game moves the user already solved. So a correct answer on an own-game item happens once per item, on its first or a later showing.
- `GET /sessions/today` builds `TodayItem` rows in `today._answer` with one item query. The Valkey cache stores the answer. The route adds the D3 arm on the way out.
- `save_attempt` reads the item once for a new attempt and logs the D3 `punish_first` event for own-game items.
- `web/lib/session/player.ts` ends a solve in `solve()`: the why check on critical positions, else `done`. `done` sends the attempt and the runner moves on.
- `web/app/session/board.tsx` draws each piece as an `img` from `/pieces/<side><letter>.svg`, absolutely placed in its square button.

## Choice: which move is "last time's move"

The game move. Reasons:

1. The data holds it for every own-game item: `move_analysis.move_uci` at the item's ply. Its date is `games.played_at`.
2. The previous attempt's wrong move is not stored. Keeping it needs a migration and a new body field. It would also cover only items that came back after a miss, and start with no rows.
3. The game is the real "last time" this position came up for the user. Every own-game item re-tests a game position. The copy "Dec 2, you" then names a real game.

## Rules

- Arm: `ghost` or `none`, from the first byte of SHA-256 of `d11/<user id>/<item id>`. Even means ghost. The salt differs from D3 (`d3/`), so the two arms are independent.
- An item has a ghost move when it is an own-game item and its game move differs from the first solution move. A which-blunder item asks for the game move, so it never has one. A warm-up that asks for a good game move has none either.
- `TodayItem.ghost`: `{uci, played_at}` or None. `_answer` fills it from `move_analysis` and `games`. The route clears it on none-arm items, for cached and fresh answers alike. An entry cached before the release has no ghost, so it shows none for one day.
- Show rule: the player shows the ghost only when the attempt counts as correct (no wrong move, no hint, no skip) and the item has a ghost. Then a new phase `ghost` comes after the solve and after the why check, before `done`. A "Next" button ends it. The clock has stopped by then.
- Board in the ghost phase: the position after today's move, today's move marked as the last move. The piece from the game move's start square is drawn faint on its target square. Its label reads "<square> ghost <colour> <piece>, your move on <date>".
- Date line: "Dec 2, you. Today, you." Month short name and day in the browser's timezone. A game from another year adds the year: "Dec 2, 2025, you.". A game played the same local day reads "Earlier today, you. Now, you.".
- Motion: the ghost fades in over 300 ms under `prefers-reduced-motion: no-preference`. Under reduced motion it appears at once.

## Logging

- `save_attempt`: a new correct attempt on an item with a ghost move writes one `events` row, name `ghost_move`. Props: `session_id`, `item_id`, `arm`. The server computes the arm and the eligibility. Both arms log at the same moment, so exposure is equal.
- No new body field, no migration, no new route.

## API

- `api/src/premove/sessions/ghost.py`, pure: `GhostArm`, `ghost_arm(user_id, item_id)`, `has_ghost(source, game_move, solution)`, `with_ghosts(session, user_id)`, `ghost_props(...)`.
- `schemas.py`: `GhostMove` (`uci`, `played_at`) and `TodayItem.ghost: GhostMove | None = None`.
- `today.py`: `_answer` outer-joins `move_analysis` and `games` and fills `ghost` when `has_ghost` holds.
- `progress.py`: the item read adds the game move. A new correct attempt with a ghost move logs the event.
- `router.py`: `get_today` returns `with_ghosts(with_arms(...))`.
- OpenAPI changes, so regenerate `packages/api-client`.

## Web

- `web/lib/session/ghost.ts`, pure: `ghostLine(playedAt, now, timeZone?)` and `ghostPiece(startFen, uci)`.
- `web/lib/session/player.ts`: phase `ghost` with `fen` and today's `uci`. `solve()` takes the played move. `answer` in `why` and a solve without the why check go to `ghost` when the show rule holds. New action `next`.
- `web/app/session/board.tsx`: prop `ghost` (`square`, `piece`, `label`). Draws one faint `img` with `data-ghost`.
- `web/app/session/item-player.tsx`: the ghost phase shows the board, the date line in the status region and "Next".
- `web/app/globals.css`: `.board-ghost` opacity and the fade, inside the reduced-motion query.
- No change to `session-run.tsx`, the end screen or the planner order (D18 works there).

## Tests first

- `api/tests/test_session_ghost.py` (pure): the arm is stable, differs from the D3 arm on some items, both arms near half over 200 items, `has_ghost` false for puzzles, equal moves and missing moves, `with_ghosts` clears none-arm items only, props.
- `api/tests/test_session_progress.py` (DB, CI): a correct own-game attempt with a ghost move logs one `ghost_move` event, a wrong one logs none, a repeat logs none.
- `api/tests/test_sessions_today.py` (DB, CI): own-game items carry the game move and date in the ghost arm only.
- `web/lib/session/ghost.test.ts`: date line same year, other year, same day, timezone. Ghost piece from the start FEN.
- `web/lib/session/player.test.ts`: a correct own solve with a ghost goes to `ghost`, then `next` to `done`. A solve after a wrong move or a hint goes to `done`. No ghost field goes to `done`. The why check comes first.
- `web/app/session/board.test.tsx`: the ghost image and its label.
- `web/app/session/item-player.test.tsx`: the line and "Next" after a correct solve, none after a wrong move.

## Metric queries

Go in `docs/product/growth-retention-and-monetization.md`. Arms mix inside a session. Within sessions with the same number of exposures, the number shown is random. So the query groups sessions by exposures (1, 2, 3 or more) and compares sessions with one or more ghosts against sessions with none.

- Next-day return: the user has a session with an attempt on the next local day.
- Guard: skipped re-tests do not rise. The skip share of own-game attempts in the user's next session, same groups. Read a rise of 2 points or more as a fail.

## Security

No new route. `GET /sessions/today` and the attempts route keep `CurrentUser`. The ghost move comes from the user's own game, read through the user's own session items. The event row carries the caller's `user_id` only.

## Dependencies

None.

## Size

About 70 API code lines and 130 web code lines, plus the regenerated client, about 300 test lines and docs. One PR.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_ghost.py` passes. DB tests run in CI. Docker stays off.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json` and `npm run generate -w @premove/api-client` give the committed files.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, `npx vitest run lib/session app/session` pass.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the D11 return query and the skip guard.
- `docs/reference/glossary.md`: a "Ghost move" row.
- `ARCHITECTURE.md`: the sessions row names `ghost` and the event.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D11 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D11. The end screen and the runner order stay with D18.
2. Fixed decisions: pass. Stored engine-checked game data only. No LLM. FastAPI, Postgres, Next.js. Reduced motion respected.
3. Dependencies: pass. None.
4. License: pass. Our own board and piece set.
5. Security: pass. No new route. Both touched routes keep `CurrentUser`. The event is owner-scoped and covered by deletion and export.
6. Tests: pass. Named above. Arm, show rule and date line tests come first.
7. Done means: pass. Every correct own-game attempt with a ghost move logs its arm. The return and guard queries read both arms.
8. Size: pass. About 200 code lines.
9. No speculative code: pass. One arm function for this trial, as D3 has.
10. Plain language: pass. Choices and decisions listed.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Which move is the ghost? Options: (a) the game move, built, stored for every own-game item. (b) The previous attempt's wrong move: needs a migration and covers few items. Recommendation: (a).
2. When does the ghost show? Options: (a) any correct own-game item, built, since each re-tests a game position. (b) Only items the user saw in an earlier session. Fewer exposures, since a first-time correct item never comes back. Recommendation: (a).

## Status

Built 2026-12-16 on `feat/ghost-move`. Local checks pass: ruff format and check, mypy on the API config, the pure ghost tests, web typecheck, lint, format and vitest on `lib/session` and `app/session`. DB tests (progress, today) and e2e run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.

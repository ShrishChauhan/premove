# D24 Thin data feels like a start

Design queue row D24 (`plans/design-queue.md`, evidence section #thin). Branch `feat/thin-data`.

## Goal

With fewer than 5 imported games, Today leads with one real moment from the games there are. Then it names the bank positions "Positions like yours". Then a 5-step bar says "3 more games and they lead every session." The count is computed. Collection shows that moment's idea as the first card, met. No "not enough data" copy on Today or Collection. All of it shows only under 5 games. A cohort event lets the growth doc compare first-week return and second-session rate.

## How Today looks now with few games

- The home page (`web/app/page.tsx`) shows, signed in: the game receipt, today's focus, the session button, the week journey, the calibration line and the Collection link.
- The game receipt (`GET /focus/receipt`) reads only games after the first completed session. A new user sees no receipt.
- Today's focus (`GET /focus/today`) needs 2 misses of one kind, so a new user rarely sees it.
- The session already opens on a moment from the newest game (`last_game_moment`). Puzzles fill the core when own-game items run out. Nothing tells the user why.
- Collection lists every card as Locked until a session item meets it.
- "Not enough data" copy exists only on the guest report (`web/lib/report/format.ts`). The check-in says "Analyze a few games first." with 0 games, and `/train` says "Fewer than 4 positions of this idea yet." None of these are on Today. They stay. Decision 2 below.

## Rules (pure, `api/src/premove/focus/start.py`)

- `THIN_GAMES = 5`. Imported games count, analyzed or not, across the user's linked accounts.
- `start_bar(games)`: None at 5 or more. Else the filled steps, the games left and the text. "3 more games and they lead every session." One game left: "1 more game and they lead every session."
- `start_moment(moves)`: the certified moment to lead with. The moves are the owner's moves in the analyzed games, newest game first, in ply order. Each move goes through the D2 rule (`focus.receipt.moment`): the engine grade and the board detector must agree. The first held moment wins, so the newest game's held moment leads. With no held moment, the first missed one leads. None when no move is a moment. The answer keeps the D2 sample counts.
- `START_CARD = "hanging-piece"`: the idea of every certified moment. Only the hanging-pieces detector certifies moments today (`concepts.ladder.GAME_CARDS`).
- `START_EVENT = "thin_start"`: the cohort event.

## API

- `focus/store.py`:
  - `imported_games(conn, user_id)`: counts the user's games, capped at 5.
  - `start_moves(conn, user_id)`: the owner's moves in the newest 5 analyzed games, through the existing `_owner_moves`.
  - `meet_start_card(conn, user_id)`: inserts the `user_concepts` row for `hanging-piece`. A known card stays as it is.
  - `log_start(conn, user_id, games, concept_key)`: writes `thin_start` once per user and `concept_key`. The first show marks the cohort. The first show with a moment adds one more row with the card key.
  - `start_lead(conn, user_id)`: the Collection lead. `hanging-piece` when the user has under 5 games and a `thin_start` row with that key. Else None.
- `GET /focus/start` (`focus/router.py`): `StartAnswer.start` is null at 5 or more games. Else `ThinStart`: `games`, `left`, `bar`, and `moment`, a `GameReceipt` or null. A shown moment meets the card. `CurrentUser` checks auth. No setup needed.
- `GET /concepts` (`concepts/router.py`): `ConceptCollection.lead`, the key of the lead card or null.
- No migration. `user_concepts.item_id` is already nullable. Events are already a table.
- Regenerate the API client.

## Web

- `web/lib/focus/start.ts`: `getStart()`, the browser call. Never throws. Null on any failure.
- `web/app/thin-start.tsx`: the `ThinStart` card, first on the signed-in home, above the game receipt. "From your games": the header, Held or Not yet, a read-only `Board`, the moment text and the sample. Then "Positions like yours" with one line: "Then puzzles near your rating fill today's session." Then the bar: 5 static steps, `role="img"` with a label "2 of 5 games", and the bar text. No motion, so reduced motion needs nothing. Null, error and loading render nothing.
- `web/app/page.tsx`: `<ThinStart />` before `<GameReceipt />`.
- `web/app/collection/collection-client.tsx`: the lead card shows first, under "From your games", and leaves its category list. Its met line says "Met in your games."

## Metrics

`docs/product/growth-retention-and-monetization.md` gets the D24 query. Users whose first completed daily session is 8 or more days old, split by a `thin_start` row. Second-session rate: the share with 2 or more completed daily sessions. First-week return: the share with a completed daily session 1 to 7 days after the first. No gate: the row asks for logging only.

## Tests (first)

- `api/tests/test_focus_start.py`, pure, before the code:
  - The bar: 0 to 4 games give a bar with the right left count. 5 and 6 give None. One left is singular.
  - The moment: no moves give None. A held moment in an older game beats a miss in the newest. The newest held moment leads. A miss leads when no move held. Sample counts.
- Same file, database (CI): 401 signed out. Under 5 games with a held moment: the full answer, the card met, one `thin_start` row with the key, a second open writes no row. No analyzed game: a bar with no moment. 5 games: null. Another user's games do not count. Collection lead under 5 games, none at 5.
- `api/tests/test_authz.py` and `api/tests/test_no_lichess.py`: a case for `GET /focus/start`.
- `web/lib/focus/start.test.ts`: answer, null and network error.
- `web/app/thin-start.test.tsx`: the moment, the label, the bar text and steps, nothing on null.
- `web/app/collection/collection-client.test.tsx`: the lead card first with "Met in your games.".

## Dependencies

None.

## Size

About 110 API lines and 110 web lines. Tests, generated files and docs extra.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy api/src` pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_focus_start.py -k "not db"` passes. Database tests run in CI.
- Regenerated `packages/api-client` matches the committed files.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check` and vitest on the touched files pass.

## Docs

- `ARCHITECTURE.md`: the focus module row names `start`. The web focus row names the start card.
- `docs/product/growth-retention-and-monetization.md`: the D24 query.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: not edited on this branch. The row reaches main through another PR. The result is recorded here and in the PR body.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D24. The session player, its end screen and `/games` are other builds and stay untouched.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. The engine grade and the detector certify the moment. No LLM.
3. Dependencies: pass. None.
4. License: pass. No GPL code. The board is our own `Board`.
5. Security: pass. One new route with `CurrentUser`. Every query filters by the caller through `linked_accounts`, `events.user_id` or `user_concepts.user_id`. The authz and no-Lichess tests cover it.
6. Tests: pass. Named above. The under-5 rule, the moment pick and the bar count are tested first.
7. Done means: pass. Each check has a command.
8. Size: pass. About 220 code lines.
9. No speculative code: pass. One card, one detector, one event.
10. Plain language: pass. Decisions listed below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Which moment leads? Options: (a) newest held moment first, else the newest miss (built). (b) the D2 receipt order, misses first. Recommendation: (a). The row asks for a start. A miss still leads when no move held, so nothing is hidden when it is all there is.
2. "Not enough data" outside Today. Options: (a) leave the guest report's "Not enough data yet", the check-in's 0-game line and `/train`'s short-card line (built). (b) reword them too. Recommendation: (a). They are not on Today. The report line marks small rate samples by design.
3. Games at 0. Options: (a) show the bar and "Positions like yours" with no moment (built). (b) show nothing until one game exists. Recommendation: (a). "5 more games and they lead every session." is a start, and a Google user without a link sees why to link.

## Status

Built on `feat/thin-data`. Result for the D24 row: built, no gate. The row asks for logging only, and the growth doc query reads the cohort.

Local checks pass: ruff format and check, mypy, the 15 pure start tests and the route walk in `test_auth.py`. Web typecheck, lint, format and vitest on the touched files pass. Database tests run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.

Changes from the plan: `session-client.test.tsx`, `train-client.test.tsx` and `lib/concepts/api.test.ts` gained `lead: null` in their collection fixtures. The new field is required in the generated types. The session player files themselves are untouched.

# D9 Card ladder

Design queue row D9 (`plans/design-queue.md`, evidence section #cards in the "Premove design loop" artifact). Branch `feat/card-ladder`.

## Goal

Each Collection card climbs three steps: met, practised, seen in your games. Practised means 3 solves on 2 or more days. Seen means a certified receipt in a rated game. Only a card on the top step gets the accent edge. The card lists its game moments. Groups the user cannot fill yet stay hidden. The card leads with what it proves. Totals show only in Collection, never "+1 today".

Done means: a test seeds a receipt and checks the top step. No other path reaches it.

## How it works now

- `GET /concepts` (`concepts.router`) returns every library card with `unlocked` and `first_met_at`. A card unlocks on a played attempt (`sessions.progress._unlock_concepts`). `user_concepts` keeps the first item only.
- `concepts_for` decides which cards an item shows, from the detector and tags.
- `attempts.correct` already means solved with no hint and no skip (`AttemptBody` rule).
- Receipts are not stored. `GET /focus/receipt` computes them from `move_analysis` on each call. `focus.receipt.moment` certifies a move only when the engine grade and the board detector agree. Held means the cue held. Only the hanging-pieces cue has a receipt, so only the `hanging-piece` card can reach the top step for now.
- The Collection page lists each category with "unlocked / available", then its cards. Endgame shows "No cards yet". No card sheet exists yet: each card is one `article` on the page.

## Rated games: not stored

`games` has no `rated` column. The parsers read `rated` (`premove_chess.types.Game.rated`), and the stored export line keeps it. Lichess lines are stored whole. The Chess.com reader keeps `rated` in `STORED_KEYS`.

Smallest honest substitute: read `rated` from the stored export line through `GameStore.get_many`, only for games that hold a certified moment. A line without `"rated": true` does not count. No migration. `GameStore` is the interface the R2 store keeps at deploy, so the read survives the move. Cost: one keyed read of at most 20 lines per Collection load.

## Rules (pure, `api/src/premove/concepts/ladder.py`)

- `PRACTISE_SOLVES = 3`, `PRACTISE_DAYS = 2`.
- `type CardStep = Literal["met", "practised", "seen"]`.
- `reached_steps(met, solve_days, moments)`: the steps reached, in ladder order. Empty when not met. `met` always. `practised` when 3 or more solves fall on 2 or more local days. `seen` when at least one certified moment. The top step is the last one.
- Seen does not need practised first. A held moment in a rated game is the strongest proof the row names. Decision 1 below.
- `GAME_CARDS = {"hanging-piece"}`: cards with a receipt rule. Other cards never offer the top step.

## Moments (`focus.store`, `concepts.store`)

- `card_moves(conn, user_id, after, limit)`: the owner's good moves in the newest `limit` analyzed games played after `after`. A held move is graded good, so other moves are skipped. It shares one query builder with `receipt_moves`, which keeps its first-completed-session bound.
- Cost: `moment()` takes about 0.5 ms per move on the dev laptop. 20 games of good moves stay well under half a second.
- For `hanging-piece`, `after` is the card's `first_met_at`, so a moment counts only after the user met the idea. `LADDER_GAMES = 20`.
- A moment counts when `moment()` says held and the game's line says rated. A Not yet moment never counts and is not listed.
- The card lists its moments newest first: date, speed and `receipt_text`.
- Window: the newest 20 analyzed games after the card was met. A step can drop when 20 newer games hold no moment. Decision 2 below.

## Solves

One query: the user's correct attempts joined to their items, with `created_at`. `concepts_for` runs once per distinct item. Local days use `users.timezone`, so the route needs no setup.

## API change

`ConceptCard` gains:

- `step: CardStep | None`: the top step, null while locked.
- `reached: list[CardStep]`: every step reached. The web marks each one, so a seen card that is not practised does not show practised as done.
- `solves: int` and `solve_days: int`: the practised count.
- `game_step: bool`: the card has a receipt rule.
- `moments: list[CardMoment]`: `played_at`, `speed`, `text`. Empty unless seen.

`unlocked` and `first_met_at` stay. The route keeps `CurrentUser`. Regenerate the API client.

## Web

- `web/app/collection/collection-client.tsx`: each unlocked card leads with its proof line:
  - seen: "Seen in your games: held in N rated game(s)."
  - practised: "Practised: solved N times on D days."
  - met: "Met in a session."
- Under it a three-step ladder as an ordered list. A reached step says "done" to screen readers. A card without a game step shows two steps.
- A seen card gets the class `card-seen`: a left edge in the accent gradient. No other card gets it.
- A seen card lists its game moments under "In your games".
- Categories with 0 available cards are hidden. The count per category stays. No "+1 today" anywhere.
- Motion: none. The edge is static, so reduced motion needs nothing.

## Tests first

- `api/tests/test_concepts_ladder.py` (pure): locked gives None, met with no solves, 3 solves on 1 day stays met, 3 solves on 2 days is practised, 2 solves on 2 days stays met, many solves and no moment stay practised, one moment gives seen, a moment without met gives None.
- `api/tests/test_concepts_routes.py` (DB): a new user sees `step` null and empty moments. Three correct attempts on 2 days give practised. A seeded held receipt in a casual game leaves the step below seen. The same receipt in a rated game gives seen and lists the moment. A game played before the card was met does not count. Another user's games do not count.
- `web/app/collection/collection-client.test.tsx`: proof lines per step, the accent class only on a seen card, moments listed, an empty category hidden.

## Security

The route keeps `CurrentUser`. Every query filters by the caller's `user_id` through `linked_accounts` and `attempts.user_id`. No new table, so deletion and export need no change.

## Dependencies

None.

## Size

About 180 API lines and 90 web lines, tests and generated files extra. One PR.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths pass.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_concepts_ladder.py` passes. DB tests run in CI.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json` and `npm run generate -w @premove/api-client` give the committed files.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the collection test pass.

## Docs

- `ARCHITECTURE.md`: the concepts module row names the ladder.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D9 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D9. The card sheet button (D10), rules in words (D17) and the sky (D19) stay out.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. The engine and detector certify a moment. No LLM.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. One route, `CurrentUser`, owner-filtered queries.
6. Tests: pass. Named above. Pure ladder tests come first.
7. Done means: pass. The rated-receipt route test checks the top step. The casual-game and solves-only tests show no other path reaches it.
8. Size: pass. About 270 code lines.
9. No speculative code: pass. One card with a receipt rule. No moment table.
10. Plain language: pass. Decisions listed below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. Does seen need practised first? Options: (a) no, recommended, a held moment in a rated game is the stronger proof. (b) yes, a strict ladder. Built: (a).
2. Moments are computed from the newest 20 games after the card was met, not stored. Options: (a) compute, recommended for now, no migration. A step can drop after 20 games with no moment. (b) Store certified moments in a table, so a step never drops. D19 and D22 need that table anyway, so it lands with them. Built: (a).
3. Rated comes from the stored export line, not a `games.rated` column. Options: (a) read the line, recommended, no migration. (b) Add the column and backfill it. Built: (a).

## Status

Built on `feat/card-ladder`. Local checks pass: ruff format and check, mypy on the API config, the pure ladder tests, web typecheck, lint, format and vitest on the touched files. DB route tests run in CI. The API client is regenerated. Docker stayed off. No screenshots: no local dev server.

Changes from the plan: the DB reads live in a new `concepts/store.py`, not the router. The API also returns `reached`, so each ladder step shows its own proof. Two web test fixtures (`concept-card`, `session-client`) gained the new card fields.

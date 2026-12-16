# D18 End on a solve, tomorrow's question

Design queue row D18 (`plans/design-queue.md`, evidence section #end in the "Premove design loop" artifact). Branch `feat/end-on-solve`.

## Goal

The session ends on an item the user likely solves. The end card shows the knight hop and tomorrow's first position, blurred, with one coach question from the user's game. The next open starts on that position: "You left off here." No timer, no expiry. Each user gets one arm for 14 days: the end card or the plain end screen. Both arms are logged.

## What exists

- `compose` already ends on a close item: the solved item with the oldest last solve, else a puzzle 300 below the core target. The core target is the 85% Elo target, so the close puzzle predicts about 97%.
- When neither exists, the session ends on a core item. That item may be a hard own-game position.
- The warm-up is `last_game_moment`, a moment from the newest game.
- The end screen shows the lit route, "Session done", the next-game cue, the save state and links. The knight hop shows only on home (D4, `web/app/week-journey.tsx`).
- No end-of-session rating exists. Nothing asks the user to rate a session. So the "rating does not fall" check has no data. This plan does not add one (Decision 2).
- `events` holds analytics rows. D3 logs its arm there with no migration.

## Rules

### Ordering

- `predicted_success(item, estimate)`: the Elo chance for a puzzle, from its rating and the rating estimate. None for own-game items, which have no rating.
- `compose` keeps its close item last. When no close item exists, the core item with the highest known predicted success moves to the end. The warm-up and the stretch item never move. With no known chance, the order stays.

### Arm

- `end_card_arm(user_id)`: `card` or `plain`, from the first byte of SHA-256 of `d18/<user id>`. Even means card.
- `TRIAL_DAYS = 14`. `in_trial(first, now)`: true with no end card logged yet, or `now` under 14 days after the first one. After the trial, no arm is logged and the end screen stays plain (Decision 1).

### Tomorrow's item

- Picked when a daily session completes, in the card arm only.
- Candidates: the user's analyzed moves from the newest 20 games, minus moves used in the last 14 days and moves ever solved. Kinds: conversion miss, better move, anything here. Which-blunder needs its choice list, so it stays out.
- Order: newest game first, then a forcing best move first, then the larger win-chance drop, then the lower ply. The first one wins.
- The coach question is a template over stored facts. No LLM. Move number from the ply.
  - Conversion, winning before: "Move N of a recent game. You were winning here. Which move keeps it?"
  - Conversion, level before: "Move N of a recent game. The game was level here. Which move holds it?"
  - Better move: "Move N of a recent game. A check, capture or promotion was better than your move. Which one?"
  - Anything here: "Move N of a recent game. A quiet move was better than yours. Can you find it?"
- The item row is saved at once (the shared own-game insert). The event names its id.

### Log (event `end_card`, no migration)

- One event per daily session that completes inside the trial, in the same transaction as the completion. A repeat complete writes nothing.
- Props: `session_id`, `day`, `arm`, `item_id` (null in the plain arm or with no candidate), `question` (null likewise). No personal data.

### Next open

- `pending_left_off`: the user's newest `end_card` event with an item, while the user has no attempt on that item after the event. No expiry. A newer end card replaces it.
- `load_inputs` passes it to `compose` as `left_off`. It becomes the warm-up, ahead of `last_game_moment`. It keeps its stored kind.
- `GET /sessions/today` adds `left_off: {item_id, question}` when the pending item is the session's first item.

## Routes

- `POST /sessions/{id}/complete`: unchanged answer. The first completion writes the end card event.
- `GET /sessions/{id}/end-card` (new): `{arm, tomorrow: {epd, question} | null}`. 404 when the session is not the user's or has no end card. `CurrentUser`, owner-filtered.

## Web

- `web/lib/session/end-card.ts`: `getEndCard(sessionId)`, null on any failure.
- `web/app/session/end-card.tsx`: card arm only. The "This week" knight card (reused, it hops once on mount), then "Tomorrow starts here": a read-only board, blurred, hidden from screen readers, with the question in plain text. No countdown.
- `SessionRun` mounts it on the signed-in end screen once the save queue reports saved, so the completion is committed first.
- The intro shows "You left off here." and the question when `left_off` names the first item.
- Reduced motion: the hop already runs only without reduced motion. The blur is static. A short fade in runs only without reduced motion.

## Metric queries (growth doc)

1. Last-item solve rate: unskipped first-try solves on the last item of completed daily sessions. Target above 80%.
2. Return per arm: per `end_card` event, a completed daily session on the next local day, and one within 7 days.
3. Rating: none exists. The doc says so.

## Tests first

- `api/tests/test_session_end_card.py` (pure): arm stable and both arms over 200 ids, trial edges at 13 and 14 days, pick order (newest game, forcing, drop, ply), which-blunder and good moves never picked, empty gives None, each question template, the move number.
- `api/tests/test_session_compose.py` (pure): a left-off item becomes the warm-up with its kind and id. With no close item the likeliest puzzle ends the session, the warm-up stays first.
- `api/tests/test_session_end_card_routes.py` (DB): sign-in, card arm logs one event with an item and returns the position, plain arm logs a null item and no position, a repeat complete logs nothing more, no event after 14 days, another user's session is 404, the next day's session starts on the item with `left_off`, an attempt on it clears it.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`: the new route.
- `web/app/session/end-card.test.tsx`: card arm shows the board hidden from screen readers and the question. Plain and null show nothing.
- `web/app/session/session-client.test.tsx`: the intro shows "You left off here." with the question.

## Security

The new route uses `CurrentUser` and filters by `user_id`. The event lives in `events`, which deletion and export already cover. Props hold ids and a fixed-template question.

## Dependencies

None.

## Size

Planned: about 230 API lines and 150 web lines, docstrings included. Tests extra. One PR.

Built: 333 API lines and 115 web lines added, 15 removed, about 460 in all. Over 400 by about 15%. Kept as one PR: the API alone would start sessions on a left-off item with no intro line and log an arm with no card shown.

## Checks

- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_session_end_card.py api/tests/test_session_compose.py`. DB tests run in CI.
- `uv run python -m premove.openapi_export packages/api-client/openapi.json`, `npm run generate -w @premove/api-client`.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on the touched tests.

## Docs

- `docs/product/growth-retention-and-monetization.md`: the D18 queries.
- `ARCHITECTURE.md`: the sessions row and the web session row.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/design-queue.md`: the D18 row only.

## Self-review (docs/process/review-checklist.md, plan review)

1. Scope: pass. Only D18. The rating prompt and D19 stay out.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js, CSS motion with reduced motion respected. The question is a template over stored engine facts. No LLM call.
3. Dependencies: pass. None.
4. License: pass. No GPL code.
5. Security: pass. One new route with `CurrentUser`, owner-filtered. No new table.
6. Tests: pass. Named above. Pure tests for ordering, the pick and the arm come first.
7. Done means: pass. Both arms land in `events` as `end_card`. The growth doc queries read them and the last-item rate.
8. Size: pass with a note. Planned near 380 code lines. Built near 460, see Size.
9. No speculative code: pass. One arm function, one template set, no framework.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish

1. After 14 days, what does the user see? (a) The plain end screen, recommended, like D13: both arms meet one baseline and the gate picks. (b) Each user keeps their arm. Built: (a).
2. The row asks that the end-of-session rating does not fall. No rating exists. (a) Add a one-tap rating as its own design row, recommended. (b) Read next-day return as the proxy only. Built: neither. The growth doc says the check has no data.
3. The close item is the solved item with the oldest last solve. That is the one most likely forgotten. If the last-item rate stays under 80%, (a) prefer the easy puzzle as close, or (b) prefer the solved item with the newest solve. Built: no change until the query reads real data.

## Status

Built on `feat/end-on-solve`. Local checks pass: ruff format and check, mypy, the pure end card and compose tests, web typecheck, lint, format and vitest on the touched files. DB tests (end card routes, store, today, authz, no-Lichess) run in CI. The API client is regenerated. The e2e session mock answers the new route. Docker stayed off. No screenshots: no local dev server.

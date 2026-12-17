# Plan: G13, loss review

- Status: built 2026-12-17. PR open, waits for review.
- Row: G13 in `plans/phase-g-h-rows.md`. Deps: none.
- Branch: `feat/loss-review` from main.

## Goal
- After an imported loss, offer a 2-minute review of the loss's critical moment first.
- The offer sits behind a server flag. Each user gets one arm: review or control.
- Done means: the flag and arm are logged in both arms. Playwright plays both arms.
- Design is on hold. The offer reuses the D22 `/games` page and the D10 train page.

## What exists
- `GET /games/strips` (D22) lists analyzed games newest first, each with `result` (win, loss, draw).
- `POST /sessions/card` (D10) builds an extra session. `sessions.concept_key` marks it, so daily reads skip it. It writes no end card and counts one knight hop.
- `/train?card=` plays a card session with `SessionRun`.
- `recent_moves` reads the owner's analyzed moves of the newest 20 games, with both evals and the grade.
- `candidates.last_game_moment` picks a moment of the newest game by win-chance drop. `mover_drop` gives the drop.
- Feature flags: none as such. Server config values switch features off (`push_enabled`, `coach_llm_enabled`). G13 adds one bool setting.

## Definitions (reused)
- Imported loss: the newest analyzed game on the first strips page, with `games.result = 'loss'`. Analysis follows the browser import, so it is a newly imported game.
- Critical moment: the owner's mistake or blunder with the largest win-chance drop (`mover_drop`), ties to the lower ply. This is the coach design's `game_review` rule (win-chance swing). Inaccuracies do not count.
- A loss with no mistake or blunder gets no offer.

## Review
- Up to 2 items: the critical moment, then the next largest drop in the same game. About 2 minutes.
- Item kind as the planner sets it: conversion when it threw away a result, else better move when the best move is forcing, else anything here.
- Stored as an extra session with `concept_key = "loss-review:<game id>"`. No migration. Daily reads, end cards and the D18 log already skip a set `concept_key`. Decision 1.
- One row per game per local day, like a card. A completed review removes the offer.

## Flag and arm
- Setting `loss_review_enabled: bool = False`. `.env.example` sets it to true for local runs. Off: no offer, POST is 404.
- `review_arm(user_id)`: `review` or `control`, from the first byte of SHA-256 of `g13/<user id>`. Even means review.
- Control: no offer and POST is 404. The page looks as before.
- Event `loss_review_offer`, once per user and game, when the first strips page holds an eligible loss. Logged in both arms and with the flag off. Props: `day`, `arm`, `flag`, `shown`, `game_id`, `ply`. `shown` is the flag and the review arm.

## API
- `api/src/premove/sessions/loss_review.py` (pure): `review_arm`, `critical_moments(moves)`, `review_key`, `EVENT`.
- `today.loss_review_session(conn, user_id, game_id, now)`: mirrors `card_session`. Reads the game's owner moves from `recent_moves`. Empty answer when no moment.
- `GET /games/strips`: new field `review: LossReviewOffer | null` (`game_id`). Set on the first page in the review arm with the flag on. Logs the event.
- `POST /sessions/loss-review`, body `{game_id}`. `CurrentUser`. 404 when the flag is off, the arm is control, or the game is not the caller's analyzed loss. 409 without setup. Returns `TodaySession`.
- Regenerate `packages/api-client`.

## Web
- `web/lib/session/api.ts`: `startLossReview(gameId)`.
- `web/app/games/games-client.tsx`: with `review` set, one link above the list: "Your last game was a loss. Review the critical moment, 2 minutes." It goes to `/train?review=<game id>`.
- `web/app/train/train-client.tsx`: `?review=` posts the review and plays it. Heading "Review: your loss, N positions". Completed: "You reviewed this game."

## Metric (growth doc)
- Per arm, over the first `loss_review_offer` per user with `flag = true`: the share with a completed daily session in the 7 local days after the offer day. Only offers 7 days old count.
- Uptake in the review arm: offers with a completed `loss-review:<game>` session.
- Guard: the review arm's 7-day return is not lower than control by 3 points or more.

## Tests first
- `api/tests/test_loss_review.py` (pure): arm stable and near half over 200 ids, apart from the D22 arm on some ids. The largest drop first, then the next. Inaccuracies and good moves never count. At most 2. No error gives none. Kinds follow the planner.
- `api/tests/test_loss_review_routes.py` (DB, CI): 401 signed out. Flag off gives no offer, 404 on POST and logs `flag: false`. Control arm logs and gets no offer. Review arm gets the offer, logs once over two opens, and POST builds the session with `concept_key` set. A win gives no offer and 404. Another user's game is 404. A completed review removes the offer and writes no end card.
- `api/tests/test_authz.py`, `api/tests/test_no_lichess.py`: the new route.
- `web/app/games/games-client.test.tsx`: the link shows only with `review` set.
- `web/e2e/loss-review.spec.ts`: mocked API. Review arm: the link, the train page heading, Start. Control arm: no link. CI only.

## Security
- One new route, `CurrentUser`. Every query filters by the caller. The game ownership check runs before any build. Event props hold ids, days and flags only. No new table.

## Dependencies
None.

## Size
About 200 API lines and 70 web lines. Tests, the spec and the generated client extra. One PR.

## Checks
- `uv run ruff format --check api`, `uv run ruff check api`, `uv run mypy` on the CI paths. Expect clean.
- `uv run pytest -q --tb=short -p no:cacheprovider api/tests/test_loss_review.py`. Expect pass. DB tests run in CI.
- In `web/`: `npm run typecheck`, `npm run lint`, `npm run format:check`, vitest on `app/games` and `app/train`. Expect pass.

## Docs
- `docs/product/growth-retention-and-monetization.md`: the G13 query.
- `ARCHITECTURE.md`: sessions and games rows name the review.
- `docs/product/design-notes.md`, `docs/process/session-log.md`: one dated line each.
- `plans/phase-g-h-rows.md`: the G13 row only.

## Self-review (docs/process/review-checklist.md, plan review)
1. Scope: pass. Only G13. G3d's chat review stays out.
2. Fixed decisions: pass. FastAPI, Postgres, Next.js. Engine facts pick the moment. No LLM.
3. Dependencies: pass. None.
4. License: pass. No copied code.
5. Security: pass. `CurrentUser`, owner-filtered reads, no secrets. The flag is a plain bool.
6. Tests: pass. Named above, pure tests first.
7. Done means: pass. Route tests show the log in both arms and with the flag off. The spec plays both arms.
8. Size: pass. About 270 code lines.
9. No speculative code: pass. No screen for G3d. No new table.
10. Plain language: pass. Decisions below.
11. Docs: pass. Listed above.

## Decisions for Shrish
1. Where the review session lives. (a) `concept_key = "loss-review:<game>"`, recommended: no migration, and every extra-session rule already holds. (b) A new `sessions.review_game_id` column. Cleaner, but every daily read needs a second filter. Built: (a).
2. Where the offer shows. (a) On `/games`, recommended: design is on hold and the page lists the loss. (b) On home. Reaches more users, needs design. Built: (a).
3. Flag default. (a) Off in code, on in `.env.example`, recommended. (b) On in code. Built: (a).

## Status
Built 2026-12-17 on `feat/loss-review`. Local checks pass: ruff format and check, mypy, the 9 pure tests, web typecheck, lint, format and vitest on `app/games` and `app/train` (18 tests). DB route tests, authz, no-Lichess and the e2e spec run in CI. Docker stayed off.

Changes from the plan:
- `card_session` and `loss_review_session` share one read-or-build helper, `_extra_session`.
- The offer log lives in `sessions/loss_review_store.py`, beside `own_loss`.
- `StripsAnswer.review` defaults to null, so it is optional in the TypeScript client.
